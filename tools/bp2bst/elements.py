"""Writes the BuildStream elements that build modules as Soong does, one for each variant.

An element runs Soong's commands from the top of an Android tree, by way of a ninja file, so that its files can be
compared with those of a Soong build byte by byte. What it depends on follows from the paths in those commands: what is
below out/ comes from the element of another variant, directories with headers have an element each, and other files
are sources.
"""

import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .cc_actions import Action, CcActions, unique
from .cc_deps import BINARY_TYPES, CC_TYPES, CcVariant, _is_llndk, _is_public_stub, native_api_level
from .cc_flags import INTERMEDIATES, CcFlags, Source, shell_escape
from .git_tree import GitTree
from .other_deps import GENRULE_TYPES
from .properties import Properties
from .tree import TreeModule

HOST_OUT = "out/host/linux-x86"
BUILD_TOOLS = "prebuilts/build-tools/linux-x86/bin"
PYTHON = "prebuilts/build-tools/linux-x86/bin/py3-cmd"
API_LEVELS = "out/soong/api_levels.json"

# What the elements written by hand contain
PROVIDED = {
    "prebuilts/clang/host/linux-x86/": "android-tools/clang.bst",
    "prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8/": "android-tools/host-sysroot.bst",
    "prebuilts/build-tools/": "android-tools/base.bst",
    "build/soong/scripts/": "android-tools/base.bst",
    "build/soong/cc/config/": "android-tools/base.bst",
    f"{HOST_OUT}/bin/soong_strip": "android-tools/go-tools.bst",
    API_LEVELS: "android-tools/base.bst",
}
BASE = "android-tools/base.bst"
CLANG = "android-tools/clang.bst"
GO_TOOLS = "android-tools/go-tools.bst"

# What the aosp_tree source takes for headers
HEADER = re.compile(r"(^|/)[^/.]+$|\.(h|hh|hpp|hxx|h\+\+|H|inc|inl|def|ipp|tcc|td|in|x|macros|modulemap)$")


class Unsupported(Exception):
    """There is no way to build this kind of module yet."""


@dataclass
class Step:
    """Something to run, for the ninja file."""

    command: str
    outs: List[str]
    ins: List[str]
    language: str = ""  # of a source file to compile, instead of a command
    response: str = ""  # the content of $out.rsp


@dataclass
class Recipe:
    steps: List[Step] = field(default_factory=list)
    flags: Dict[str, str] = field(default_factory=dict)  # by language
    uses: List[str] = field(default_factory=list)  # paths other than the inputs of the steps
    include_dirs: List[str] = field(default_factory=list)
    installs: Dict[str, str] = field(default_factory=dict)  # below out/host
    runtime: List[str] = field(default_factory=list)  # paths of what a program needs when it runs
    texts: Dict[str, str] = field(default_factory=dict)  # files with a fixed content


def ninja_escape(text: str) -> str:
    return text.replace("$", "$$").replace("\n", " ")


def ninja_path(path: str) -> str:
    return path.replace("$", "$$").replace(":", "$:").replace(" ", "$ ")


class Elements:
    def __init__(self, actions: CcActions, files: GitTree, clang_dir: str):
        self.actions = actions
        self.flags: CcFlags = actions.flags
        self.resolver = actions.resolver
        self.files = files
        self.clang = f"{clang_dir}/bin"
        self._owners: Dict[str, Tuple[TreeModule, CcVariant]] = {}
        self._watch_directories()
        self.recipes: Dict[str, Recipe] = {}
        self._headers: Dict[str, List[str]] = {}
        self.unsupported: Dict[str, str] = {}
        self.missing: Dict[str, Set[str]] = {}

    def _watch_directories(self):
        """Note which variant each directory below out/ is of."""
        original = self.flags.out_dir

        def out_dir(module: TreeModule, variant: CcVariant, *parts: str) -> str:
            self._owners.setdefault(original(module, variant), (module, variant))
            return original(module, variant, *parts)

        self.flags.out_dir = out_dir

    def _owner(self, path: str) -> Optional[str]:
        while path and path not in self._owners:
            path = os.path.dirname(path)
        return path or None

    # ---- Going through the tree ----------------------------------------------

    def add(self, module: TreeModule, variant: CcVariant):
        """Work out how to build a variant, and all that it needs."""
        pending = [self.flags.out_dir(module, variant)]
        while pending:
            directory = pending.pop()
            if directory in self.recipes or directory in self.unsupported:
                continue
            try:
                recipe = self._recipe(*self._owners[directory])
            except Unsupported as error:
                self.unsupported[directory] = str(error)
                continue
            self.recipes[directory] = recipe
            pending += self._needed(directory, recipe)

    def _needed(self, directory: str, recipe: Recipe) -> List[str]:
        paths = [p for s in recipe.steps for p in s.ins] + recipe.uses + recipe.include_dirs + recipe.runtime
        owners = [self._owner(p) for p in unique(paths) if p.startswith("out/")]
        return [o for o in unique(owners) if o and o != directory]

    def _recipe(self, module: TreeModule, variant: CcVariant) -> Recipe:
        properties = self.resolver.properties(module, variant.target)
        if module.type in CC_TYPES | {"ndk_library"}:
            return self._native(module, properties, variant)
        if module.type in GENRULE_TYPES - {"gensrcs"}:
            return self._genrule(module, properties, variant)
        if module.type == "gensrcs":
            return self._gensrcs(module, properties, variant)
        if module.type == "python_binary_host":
            return self._python(module, properties, variant)
        raise Unsupported(module.type)

    # ---- C and C++ -----------------------------------------------------------

    def _native(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Recipe:
        recipe = Recipe()
        build = self.actions.build(module, variant)
        flags = self.flags.flags(module, variant)
        for action in build.actions:
            if action.rule in ("cc", "ccNoDeps"):
                language = action.vars["language"]
                if language not in recipe.flags:
                    recipe.flags[language] = " ".join(flags.compile(language))
                    self._add_options(recipe, flags.compile(language))
                recipe.steps.append(Step("", action.outs, action.ins, language))
                continue
            step = self._step(action)
            if action.rule in ("ld", "partialLd"):
                step.command += " " + " ".join(flags.link() + flags.extra_libs)
                self._add_options(recipe, flags.link())
            recipe.steps.append(step)
        self._generated_sources(module, properties, variant, recipe)
        if not variant.target.is_device and build.output and not variant.target.runs_arm:
            self._install(module, properties, variant, build.output, recipe)
        return recipe

    def _install(self, module, properties: Properties, variant: CcVariant, output: str, recipe: Recipe):
        """Programs for the build machine are used by others, with their libraries."""
        if module.type in BINARY_TYPES:
            directory = "bin"
        elif variant.link == "shared":
            directory = "lib64" if variant.target.is_64_bit else "lib"
        else:
            return
        recipe.installs[os.path.join(HOST_OUT, directory, os.path.basename(output))] = output
        for edge in self.flags.edges(module, variant):
            if edge.dep.kind == "shared":
                recipe.runtime.append(self.actions.build(edge.module, edge.variant).output)
        for dep in self.resolver.deps(module, variant):
            if dep.kind == "runtime":
                found, resolved = self.resolver.resolve(module, variant, dep)
                if found is not None:
                    recipe.runtime.append(self.actions.build(found, resolved).output)

    def _step(self, action: Action) -> Step:
        out, ins, values = action.outs[0], action.ins, action.vars
        clang, quoted = self.clang, " ".join(map(shell_escape, action.ins))
        rule = action.rule
        if rule == "ld":
            words = values["libFlags"].split()
            crt = values["crtBegin"].split() + values["crtEnd"].split()
            return Step(f"{clang}/clang++ {values['crtBegin']} @{out}.rsp {values['crtEnd']} -o {out}", [out],
                        ins + [w for w in words if not w.startswith("-")] + crt, response=f"{quoted} {values['libFlags']}")
        commands = {
            "partialLd": f"{clang}/clang++ -fuse-ld=lld -nostdlib -no-pie -Wl,-r {quoted} -o {out}",
            "noAddrSig": f"rm -f {out} && {clang}/llvm-objcopy --remove-section=.llvm_addrsig {quoted} {out}",
            "prefixSymbols": f"{clang}/llvm-objcopy --prefix-symbols={values.get('prefix')} {quoted} {out}",
            "strip": f"XZ={BUILD_TOOLS}/xz CREATE_MINIDEBUGINFO={BUILD_TOOLS}/create_minidebuginfo CLANG_BIN={clang} "
                     f"{HOST_OUT}/bin/soong_strip {values.get('args')} -i {quoted} -o {out}",
            "toc": f"CLANG_BIN={clang} build/soong/scripts/toc.sh --elf -i {quoted} -o {out}",
            "Cp": f"rm -f {out} && cp {quoted} {out}",
            "CpExecutable": f"rm -f {out} && cp -L {quoted} {out} && chmod +x {out}",
            "yasm": None, "rust": None, "injectCryptoHash": None, "injectVersionSymbol": None,
        }
        if rule == "ar":
            return Step(f"rm -f {out} && {clang}/llvm-ar crsPD --format=gnu {out} @{out}.rsp", [out], ins, response=quoted)
        if rule == "arWithLibs":
            archives = values["arLibs"].split()
            objects = " ".join(map(shell_escape, ins[:len(ins) - len(archives)]))
            return Step(f"rm -f {out} && {clang}/llvm-ar crsPD --format=gnu {out} @{out}.rsp && "
                        f"{clang}/llvm-ar cqsL --format=gnu {out} {values['arLibs']}", [out], ins, response=objects)
        if rule == "injectCryptoHash":
            tool = f"{HOST_OUT}/bin/bssl_inject_hash"
            return Step(f"{tool} -in-object {quoted} -o {out}", [out], ins + [tool])
        command = commands[rule]
        if command is None:
            raise Unsupported(f"rule {rule}")
        return Step(command, [out], ins)

    def _add_options(self, recipe: Recipe, options: List[str]):
        """Find what options refer to."""
        for option in options:
            match = re.match(r"(?:-I|-isystem |-iquote |-idirafter )(.+)", option)
            if match:
                recipe.include_dirs.append(match[1].strip("'"))
                continue
            for word in re.split(r"[=, ]", option):
                if "/" in word and not word.startswith(("/", "-", "\\", "'", "$")):
                    recipe.uses.append(word)

    # ---- Generated sources ---------------------------------------------------

    def _generated_sources(self, module, properties: Properties, variant: CcVariant, recipe: Recipe):
        actions = self.actions
        if actions._is_stub(module, properties, variant):
            recipe.steps.insert(0, self._stub_source(module, properties, variant, recipe))
            return
        if module.type in ("cc_aconfig_library",) or module.type.startswith("cc_atomslog"):
            raise Unsupported(module.type)
        for name in properties.group("aidl").strings("libs"):
            raise Unsupported(f"aidl_library {name}")
        if self.flags._reuses(module, variant):
            return
        for path in unique(self.flags.sources(module, variant)):
            extension = os.path.splitext(path)[1]
            generated = actions._generated(module, properties, variant, path)
            if generated == path:
                continue
            if extension == ".proto":
                recipe.steps.append(self._proto(module, properties, variant, path, generated, recipe))
            elif extension in (".l", ".ll"):
                options = " ".join(properties.group("lex").strings("flags"))
                recipe.steps.append(Step(
                    f"M4={BUILD_TOOLS}/m4 {BUILD_TOOLS}/flex {options} -o{generated} {path}", [generated], [path]))
            elif extension in (".y", ".yy"):
                recipe.steps.append(self._yacc(properties, path, generated))
            else:
                raise Unsupported(f"{extension} files")

    def _stub_source(self, module, properties: Properties, variant: CcVariant, recipe: Recipe) -> Step:
        """See ParseNativeAbiDefinition() and those that call it."""
        level = variant.version
        if module.type == "ndk_library":
            symbols, options = properties.string("symbol_file"), ""
        elif _is_llndk(properties, variant):
            symbols, options = properties.group("llndk").string("symbol_file"), "--llndk"
            if module.name == "libbinder_ndk" and variant.image == "product":
                options = "--systemapi"
            level = self.resolver.settings.platform_sdk_version_full.partition(".")[0]
        elif _is_public_stub(properties, variant):
            symbols, options, level = properties.group("vendor_public_library").string("symbol_file"), "", "current"
        else:
            symbols = properties.group("stubs").string("symbol_file")
            available = properties.strings("apex_available")
            in_platform = not available or "//apex_available:platform" in available
            options = "--systemapi" if in_platform else "--apex"
            if module.name not in self.resolver.ndk_libraries and "libclang_rt" not in module.name:
                options += " --no-ndk"
            if module.name in ("libc", "libm", "libdl", "libdl_android", "linker"):
                options = "--apex"
        if level.isdigit():
            level = native_api_level(level)
        path = self.flags._expand_name(module, variant, symbols)[0]
        gen_dir = self.flags.gen_dir(module, variant)
        outs = [os.path.join(gen_dir, name) for name in ("stub.c", "stub.map", "abi_symbol_list.txt")]
        tool = f"{HOST_OUT}/bin/ndkstubgen"
        recipe.uses.append(API_LEVELS)
        return Step(f"{tool} --arch {variant.target.arch} --api {level or 'current'} --api-map {API_LEVELS} {options} "
                    f"{path} {' '.join(outs)}", outs, [path, self._tool("ndkstubgen", module)])

    def _proto(self, module, properties: Properties, variant: CcVariant, path: Source, generated: str,
               recipe: Recipe) -> Step:
        proto = properties.group("proto")
        kind, plugin = proto.string("type"), proto.string("plugin")
        directory = self.flags.gen_dir(module, variant, "proto")
        options, ins = [], [path, self._tool("aprotoc", module)]
        if plugin:
            tool = self._tool(plugin if plugin.startswith("protoc-gen") else f"protoc-gen-{plugin}", module)
            output = f"--{plugin}_out=:{directory}"
            options.append(f"--plugin=protoc-gen-{plugin}={HOST_OUT}/bin/{os.path.basename(tool)}")
            ins.append(tool)
        elif kind.startswith("nanopb"):
            raise Unsupported("nanopb")
        else:
            output = f"--cpp_out={'lite' if kind == 'lite' else ''}:{directory}"
        includes = [os.path.normpath(os.path.join(module.path, d)) for d in proto.strings("local_include_dirs")]
        includes += proto.strings("include_dirs")
        base = "." if proto.bool("canonical_path_from_root", True) else path.removesuffix(path.relative).rstrip("/")
        for include in includes:
            ins += self.files.find(f"{include}/**/*.proto")
        ins += [p for p in self.flags.sources(module, variant) if p.endswith(".proto")]
        ins += self.flags.expand(module, variant, proto.strings("additional_deps"), [])
        header = os.path.splitext(generated)[0] + ".h"
        return Step(f"{HOST_OUT}/bin/aprotoc {output} -I {base} {' '.join(f'-I{i}' for i in includes)} "
                    f"{' '.join(options)} {path}", [generated, header], unique(ins))

    def _yacc(self, properties: Properties, path: str, generated: str) -> Step:
        yacc = properties.group("yacc")
        base = os.path.splitext(generated)[0]
        directory = os.path.dirname(generated)
        outs = [generated, f"{base}.h"] + [f"{directory}/{n}.hh" for n in ("location", "position")
                                          if yacc.bool(f"gen_{n}_hh")]
        return Step(f"BISON_PKGDATADIR=prebuilts/build-tools/common/bison M4={BUILD_TOOLS}/m4 {BUILD_TOOLS}/bison -d "
                    f"{' '.join(yacc.strings('flags'))} --defines={base}.h -o {generated} {path}", outs, [path])

    # ---- Other modules -------------------------------------------------------

    def _tool(self, name: str, module: TreeModule) -> str:
        """The output of a program for the build machine."""
        found = self.resolver.find(name, module)
        if found is None:
            raise Unsupported(f"tool {name}")
        target = next(t for t in self.resolver.targets if not t.is_device and t.is_64_bit)
        return self.flags.out_dir(found, CcVariant(target), name)

    def _genrule(self, module, properties: Properties, variant: CcVariant) -> Recipe:
        recipe = Recipe()
        labels: Dict[str, List[str]] = {}
        first = ""
        tools = []
        for name in properties.strings("tools"):
            label = name.removeprefix(":")
            path = self._tool(label.partition("{")[0].rpartition(":")[2], module)
            tools.append(path)
            labels[label] = [f"{HOST_OUT}/bin/{os.path.basename(path)}"]
            first = first or label
        for name in properties.strings("tool_files"):
            labels[name] = self.flags._expand_name(module, variant, name)
            tools += labels[name]
            first = first or name
        srcs = []
        for name in properties.strings("srcs"):
            labels[name] = self.flags.expand(module, variant, [name], properties.strings("exclude_srcs"))
            srcs += labels[name]
        for name in ("device_first_srcs", "device_common_srcs", "common_os_srcs"):
            if properties.strings(name):
                raise Unsupported(f"genrule with {name}")
        outs = self.flags._outputs(module, variant)
        for path in outs:
            labels[path.relative] = [path]
        gen_dir = self.flags.gen_dir(module, variant)

        def replacement(match):
            name = match[1] or match[2]
            if match[0] == "$$":
                return "$"
            kind, _, label = name.partition(" ")
            if kind in ("location", "locations"):
                paths = labels.get(label.strip() or first)
                if paths is None:
                    raise Unsupported(f"genrule with label {label}")
                return " ".join(map(shell_escape, paths))
            values = {"in": srcs, "out": outs, "genDir": [gen_dir]}
            if kind not in values:
                raise Unsupported(f"genrule with $({name})")
            return " ".join(map(shell_escape, values[kind]))

        command = re.sub(r"\$\$|\$\(([^)]*)\)|\$\{([^}]*)\}", replacement, properties.string("cmd"))
        recipe.steps.append(Step(command, list(outs), unique(srcs + tools)))
        return recipe

    def _gensrcs(self, module, properties: Properties, variant: CcVariant) -> Recipe:
        raise Unsupported("gensrcs")

    def _python(self, module, properties: Properties, variant: CcVariant) -> Recipe:
        """Instead of an archive with an interpreter, this makes a script that runs the files."""
        recipe = Recipe()
        root = f"{HOST_OUT}/python/{module.name}"
        out_dir = self.flags.out_dir(module, variant, "python")
        seen: Set[int] = set()

        def add(library: TreeModule):
            if id(library) in seen:
                return
            seen.add(id(library))
            own = self.resolver.properties(library, variant.target)
            files = self.flags.expand(library, variant, own.strings("srcs") + own.strings("data"),
                                      own.strings("exclude_srcs"))
            for path in files:
                if path.endswith(".proto"):
                    raise Unsupported("Python with .proto files")
                target = os.path.normpath(os.path.join(own.string("pkg_path"), path.relative))
                recipe.steps.append(Step(f"cp {path} {out_dir}/{target}", [f"{out_dir}/{target}"], [path]))
                recipe.installs[f"{root}/{target}"] = f"{out_dir}/{target}"
            for name in own.strings("libs"):
                found = self.resolver.find(name, library)
                if found is None:
                    raise Unsupported(f"Python library {name}")
                add(found)

        add(module)
        main = os.path.normpath(os.path.join(
            properties.string("pkg_path"), properties.string("main") or f"{module.name}.py"))
        script = self.flags.out_dir(module, variant, module.name)
        recipe.texts[script] = (f"#!/bin/sh\nPYTHONPATH={root}${{PYTHONPATH:+:$PYTHONPATH}} "
                                f"exec {PYTHON} -s {root}/{main} \"$@\"\n")
        recipe.installs[f"{HOST_OUT}/bin/{module.name}"] = script
        return recipe

    # ---- Writing -------------------------------------------------------------

    @staticmethod
    def element_name(directory: str) -> str:
        """For a directory below out/."""
        return "android/modules/" + os.path.relpath(directory, INTERMEDIATES) + ".bst"

    @staticmethod
    def headers_name(directory: str) -> str:
        return f"android/headers/{directory}.bst"

    def write(self, root: str):
        """Write all elements below a directory of a BuildStream project."""
        include_dirs = {d for r in self.recipes.values() for d in r.include_dirs + self._source_dirs(r)
                        if not d.startswith("out/") and not self._provider(d)}
        links: Dict[str, List[str]] = {}
        pending = [self.files.real_path(d) for d in include_dirs]
        while pending:
            directory = pending.pop()
            if directory not in links and self.files.is_directory(directory):
                links[directory] = self._linked(directory)
                pending += links[directory]
        nested: Dict[str, List[str]] = {d: [] for d in sorted(links)}
        for directory in nested:
            parent = os.path.dirname(directory)
            while parent and parent not in links:
                parent = os.path.dirname(parent)
            if parent:
                nested[parent].append(directory)
        for directory, inner in nested.items():
            self._write_headers(root, directory, inner)
        # Links can lead back and forth, so what they lead to can't be dependencies of the elements with the headers
        self._headers = {d: self._reached(d, links, nested) for d in links}
        for directory, recipe in self.recipes.items():
            self._write_recipe(root, directory, recipe)

    @staticmethod
    def _reached(directory: str, links: Dict[str, List[str]], nested: Dict[str, List[str]]) -> List[str]:
        """A directory and all those that links in it lead to."""
        result, seen, pending = [directory], {directory}, [directory]
        while pending:
            current = pending.pop()
            for other in links[current] + nested[current]:
                if other not in seen:
                    seen.add(other)
                    pending.append(other)
                    if other not in nested[current]:
                        result.append(other)
        return result

    def _linked(self, directory: str) -> List[str]:
        """The other directories that symbolic links below a directory lead to."""
        result = []
        for link, target in self.files.links_below(directory).items():
            target = self.files.real_path(target)
            if not self.files.is_directory(target):
                if not HEADER.search(link):
                    continue
                target = os.path.dirname(target)
            if self._provider(target):
                continue
            inside = os.path.join(target, "").startswith(os.path.join(directory, ""))
            if not inside and self.files.is_directory(target):
                result.append(target)
        return unique(result)

    @staticmethod
    def _source_dirs(recipe: Recipe) -> List[str]:
        """Files can include those next to them."""
        return [os.path.dirname(p) for s in recipe.steps if s.language for p in s.ins if not p.startswith("out/")]

    @staticmethod
    def _provider(path: str) -> Optional[str]:
        for prefix, element in PROVIDED.items():
            if path.startswith(prefix) or path + "/" == prefix:
                return element
        return None

    @staticmethod
    def _write(root: str, name: str, text: str):
        path = os.path.join(root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def _write_headers(self, root: str, directory: str, nested: List[str]):
        projects = self.files.projects_below(directory)
        own = [directory] if self.files.project_of(directory) else []
        covered = tuple(os.path.join(d, "") for d in nested)
        places = own + [p for p in projects if p != directory and not os.path.join(p, "").startswith(covered)]
        lines = ["kind: import", ""]
        if nested:
            lines += ["runtime-depends:" if places else "depends:"]
            lines += [f"- {_quote(self.headers_name(d))}" for d in nested] + [""]
        if places:
            lines += ["sources:", "- kind: aosp_tree", "  directory: aosp", "  headers:"]
            lines += [f"  - {_quote(d)}" for d in places]
            if nested:
                lines += ["  except:"] + [f"  - {_quote(d)}" for d in nested]
        else:
            lines[0] = "kind: stack"
        self._write(root, self.headers_name(directory), "\n".join(lines) + "\n")

    def _write_recipe(self, root: str, directory: str, recipe: Recipe):
        name = self.element_name(directory)
        ninja = os.path.splitext(name)[0] + ".ninja"
        depends: Dict[str, None] = {BASE: None}
        runtime: Dict[str, None] = {}
        files: Dict[str, None] = {}
        made = {p for s in recipe.steps for p in s.outs} | set(recipe.texts)
        if any(s.language or self.clang in s.command for s in recipe.steps):
            depends[CLANG] = None
        if any("soong_strip" in s.command for s in recipe.steps):
            depends[GO_TOOLS] = None

        def need(path: str, where: Dict[str, None]):
            if path in made:
                return
            provider = self._provider(path)
            if provider:
                where[provider] = None
            elif path.startswith("out/"):
                owner = self._owner(path)
                if owner in self.recipes:
                    if owner != directory:
                        where[self.element_name(owner)] = None
                else:
                    self.missing.setdefault(name, set()).add(path)
            elif self.files.is_file(path) or self.files.is_directory(path):
                files[path] = None
                if self.files.real_path(path) != path:
                    need(self.files.real_path(path), where)
            elif self.files.link_in(path):
                need(self.files.link_in(path), where)
                need(self.files.real_path(path), where)
            else:
                self.missing.setdefault(name, set()).add(path)

        for step in recipe.steps:
            for path in step.ins:
                need(path, depends)
        for path in recipe.uses:
            need(path, depends)
        for path in unique(recipe.include_dirs + self._source_dirs(recipe)):
            if path.startswith("out/") or self._provider(path):
                need(path, depends)
                continue
            if self.files.link_in(path):
                files[self.files.link_in(path)] = None
            for other in self._headers.get(self.files.real_path(path), []):
                depends[self.headers_name(other)] = None
        for path in recipe.runtime:
            need(path, runtime)

        lines = ["kind: aosp_ninja", "", "build-depends:"] + [f"- {_quote(d)}" for d in depends]
        if runtime:
            lines += ["", "runtime-depends:"] + [f"- {_quote(d)}" for d in runtime]
        lines += ["", "sources:", "- kind: local", f"  path: {_quote(os.path.join('elements', ninja))}"]
        if files:
            lines += ["- kind: aosp_tree", "  files:"] + [f"  - {_quote(p)}" for p in files]
        lines += ["", "config:", f"  ninja-file: {_quote(os.path.basename(ninja))}", f"  output: {_quote(directory)}"]
        if recipe.installs:
            lines += ["  installs:"] + [f"    {_quote(k)}: {_quote(v)}" for k, v in recipe.installs.items()]
        self._write(root, name, "\n".join(lines) + "\n")
        self._write(root, ninja, self._ninja(recipe))

    def _ninja(self, recipe: Recipe) -> str:
        lines = ["builddir = /tmp/ninja", "", "rule run", "  command = $cmd", "  description = $out", "",
                 "rule run_rsp", "  command = $cmd", "  description = $out", "  rspfile = $out.rsp",
                 "  rspfile_content = $response", "",
                 # The options can be too many for a command line
                 "rule cc", f"  command = PWD=/proc/self/cwd {self.clang}/$compiler -c @$out.flags -o $out $in",
                 "  description = $in", "  rspfile = $out.flags", "  rspfile_content = $flags", ""]
        for language, options in recipe.flags.items():
            lines += [f"flags_{language.replace('+', 'x')} = {ninja_escape(options)}"]
        generated = [p for s in recipe.steps if not s.language for p in s.outs if "/gen/" in p]
        generated += [p for p in recipe.texts if "/gen/" in p]
        for path, text in recipe.texts.items():
            # printf understands octal escapes in its argument for %b
            content = "".join(c if c.isalnum() or c in " /=#{}:.-_" else f"\\0{ord(c):03o}" for c in text)
            lines += ["", f"build {ninja_path(path)}: run",
                      f"  cmd = {ninja_escape(f'''printf %b '{content}' > {path} && chmod +x {path}''')}"]
        for step in recipe.steps:
            outs, ins = " ".join(map(ninja_path, step.outs)), " ".join(map(ninja_path, unique(step.ins)))
            if step.language:
                compiler = "clang++" if step.language == "c++" else "clang"
                order = " || " + " ".join(map(ninja_path, generated)) if generated else ""
                lines += ["", f"build {outs}: cc {ins}{order}", f"  compiler = {compiler}",
                          f"  flags = $flags_{step.language.replace('+', 'x')}"]
                continue
            lines += ["", f"build {outs}: {'run_rsp' if step.response else 'run'} {ins}",
                      f"  cmd = {ninja_escape(step.command)}"]
            if step.response:
                lines.append(f"  response = {ninja_escape(step.response)}")
        return "\n".join(lines) + "\n"


def _quote(text: str) -> str:
    return text if re.fullmatch(r"[A-Za-z][\w/.+-]*", text) else json.dumps(text)


def load_api_levels(android_dir: str) -> Dict[str, int]:
    """The numbers of the releases, for API_LEVELS: see getApiLevelsMapReleasedVersions()."""
    with open(os.path.join(android_dir, "api_levels.go"), encoding="utf-8") as f:
        source = f.read()
    body = re.search(r"func getApiLevelsMapReleasedVersions.*?\{\n(.*?)\n\t\}, nil", source, re.S)[1]
    return {name: int(level) for name, level in re.findall(r'"([^"]+)":\s*(\d+)', body)}
