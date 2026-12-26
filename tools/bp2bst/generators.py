"""How to generate sources from declarations: AIDL, HIDL, feature flags, system properties, XML schemas and so on."""

import json
import os
import re
import shlex
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from .cc_actions import unique
from .cc_deps import CcVariant
from .cc_flags import NO_VARIANT, CcFlags, Exports, Source, shell_escape
from .generate import SDK_CODENAMES
from .properties import Properties
from .tree import TreeModule

# The programs that make file systems prefer this time of BuildStream's sandbox to the one that they are told
OWN_TIME = "unset SOURCE_DATE_EPOCH && "
HOST_OUT = "out/host/linux-x86"
HOST_SYSROOT = "prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8/sysroot"
SBOX_OUT = "./out"  # where a command in a sandbox of Soong writes to
BUILD_TOOLS = "prebuilts/build-tools/linux-x86/bin"
JDK = "prebuilts/jdk/jdk25/linux-x86"
RUST_TOOLCHAIN = "prebuilts/rust-toolchain/linux-x86/1.96.0"
HASHES = "@HASHES@"
VERSION_SUFFIX = re.compile(r"-V(\d+)$")


class Unsupported(Exception):
    """There is no way to build this kind of module yet."""


@dataclass
class Step:
    """A command, run from the top of the tree. For compiling a file: only its language, which stands for options."""

    command: str
    outs: List[str]
    ins: List[str]
    language: str = ""
    response: Optional[str] = None  # the content of $out.rsp
    suffix: str = ".rsp"  # or another file next to the output
    response_file: str = ""  # or one elsewhere
    directories: Tuple[str, ...] = ()  # others that the command writes to, which are not kept


@dataclass
class Recipe:
    """What a variant needs, and what to run for it."""

    steps: List[Step] = field(default_factory=list)
    flags: Dict[str, str] = field(default_factory=dict)  # options for each language
    texts: Dict[str, str] = field(default_factory=dict)  # files to write
    include_dirs: List[str] = field(default_factory=list)
    uses: List[str] = field(default_factory=list)  # other files that commands read
    installs: Dict[str, str] = field(default_factory=dict)  # other places for its files
    runtime: List[str] = field(default_factory=list)  # what is needed along with it
    crate: List[str] = field(default_factory=list)  # the sources of a Rust crate


def aidl_type(path: str) -> str:
    """The name of an interface without the I. See aidl_to_cpp_common.cpp."""
    name = os.path.splitext(os.path.basename(path))[0]
    return name[1:] if len(name) >= 2 and name[0] == "I" and name[1].upper() == name[1] else name


# What the tblgen programs make, by the end of the name: see outToGenerator()
TBLGEN = {
    "AttrDump.inc": "clang-attr-dump", "AttrImpl.inc": "clang-attr-impl",
    "AttrHasAttributeImpl.inc": "clang-attr-has-attribute-impl", "AttrList.inc": "clang-attr-list",
    "AttrSpellingListIndex.inc": "clang-attr-spelling-index", "AttrPCHRead.inc": "clang-attr-pch-read",
    "AttrPCHWrite.inc": "clang-attr-pch-write", "Attrs.inc": "clang-attr-classes",
    "AttrParserStringSwitches.inc": "clang-attr-parser-string-switches", "AttrVisitor.inc": "clang-attr-ast-visitor",
    "AttrParsedAttrKinds.inc": "clang-attr-parsed-attr-kinds", "AttrParsedAttrImpl.inc": "clang-attr-parsed-attr-impl",
    "AttrParsedAttrList.inc": "clang-attr-parsed-attr-list",
    "AttrTemplateInstantiate.inc": "clang-attr-template-instantiate", "Checkers.inc": "clang-sa-checkers",
    "CommentCommandInfo.inc": "clang-comment-command-info", "CommentCommandList.inc": "clang-comment-command-list",
    "CommentHTMLNamedCharacterReferences.inc": "clang-comment-html-named-character-references",
    "CommentHTMLTagsProperties.inc": "clang-comment-html-tags-properties",
    "CommentHTMLTags.inc": "clang-comment-html-tags", "CommentNodes.inc": "clang-comment-nodes",
    "DiagnosticGroups.inc": "clang-diag-groups", "DiagnosticIndexName.inc": "clang-diag-groups",
    "DeclNodes.inc": "clang-decl-nodes", "StmtNodes.inc": "clang-stmt-nodes", "arm_neon.inc": "arm-neon-sema",
    "arm_neon.h": "arm-neon", "GenRegisterInfo.inc": "register-info", "GenInstrInfo.inc": "instr-info",
    "GenAsmWriter.inc": "asm-writer", "GenAsmWriter1.inc": "asm-writer -asmwriternum=1",
    "GenAsmMatcher.inc": "asm-matcher", "GenCodeEmitter.inc": "emitter", "GenMCCodeEmitter.inc": "emitter",
    "GenMCPseudoLowering.inc": "pseudo-lowering", "GenDAGISel.inc": "dag-isel",
    "GenDisassemblerTables.inc": "disassembler", "GenSystemOperands.inc": "searchable-tables",
    "GenEDInfo.inc": "enhanced-disassembly-info", "GenFastISel.inc": "fast-isel", "GenSubtargetInfo.inc": "subtarget",
    "GenCallingConv.inc": "callingconv", "GenIntrinsics.inc": "intrinsics", "GenDecoderTables.inc": "arm-decoder",
    "Options.inc": "opt-parser-defs", "Attributes.inc": "attrs", "AttributesCompatFunc.inc": "attrs",
    "Intrinsics.gen": "intrinsic",
}


def _tblgen_option(name: str) -> str:
    match = re.fullmatch(r"Diagnostic(\w+)Kinds\.inc", name)
    if match:
        return f"-gen-clang-diags-defs -clang-component={match[1]}"
    option = TBLGEN.get(name) or next((v for k, v in TBLGEN.items() if k[0] in "GO" and name.endswith(k)), None)
    if option is None:
        raise Unsupported(f"tblgen for {name}")
    return f"-gen-{option}"


def one_line(command: str) -> str:
    """Ninja has no way to write a line break in a command."""
    if "\n" not in command:
        return command
    for old, new in (("\\", "\\\\"), ("%", "%%"), ("\n", "\\n")):
        command = command.replace(old, new)
    return f'bash -c "$(printf {shlex.quote(command)})"'


def in_sbox(command: str, directory: str, outs: List[str], copied: Iterable[str] = ()) -> str:
    """Have the outputs written where Soong's sandbox has them, as generated files quote their own names.

    The command runs in a directory with links to the tree, but with an out/ that it can write to. If it also writes
    next to its input, only copies of the files in "copied" are in out/soong.
    """
    made = [out.replace(directory, SBOX_OUT, 1) for out in outs]
    command, links = command.replace(directory, SBOX_OUT), ' && ln -s "$PWD"/out/* $T/out'
    if re.search(rf"-D {re.escape(SBOX_OUT)}(?![\w./-])", command):  # all of out/ goes into an archive
        links = ' && export TOP="$PWD"'
        command = re.sub(r"(?<![\w./-])out/(host|soong)/", r"$TOP/out/\1/", command)
    folders = " ".join(unique(map(os.path.dirname, made)))
    copy = f"rm $T/out/soong && cp --parents {' '.join(copied)} $T && " if copied else ""
    return ('T=$(mktemp -d) && ln -s "$PWD"/* $T && rm $T/out && mkdir $T/out' + links + " && "
            f"{copy}(cd $T && mkdir -p {folders} && {command}) && "
            + " && ".join(f"mv $T/{a} {b}" for a, b in zip(made, outs)) + " && rm -r $T")


class Generators:
    """For the modules of a tree."""

    def __init__(self, flags: CcFlags, tool):
        self.flags = flags
        self.resolver = flags.resolver
        self._tool = tool  # finds the output of a program for the build machine
        self._value_sets: Dict[int, Dict[str, List[str]]] = {}

    def _files(self, directories: Iterable[str], extension: str) -> List[str]:
        return [p for d in directories for p in self.resolver.settings.files(f"{d}/**/*{extension}" if d != "."
                                                                            else f"**/*{extension}")]

    def _release_flag(self, name: str):
        return self.resolver.config.release_flags.get(name)

    # ---- Feature flags -------------------------------------------------------

    def aconfig_library(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Step:
        declarations = self.resolver.find(properties.string("aconfig_declarations"), module)
        if declarations is None:
            raise Unsupported("aconfig library without declarations")
        package = self.resolver.properties(declarations, variant.target).string("package")
        gen_dir = self.flags.gen_dir(module, variant)
        name = package.replace(".", "_")
        cache = self._aconfig_cache(declarations)
        return Step(f"{HOST_OUT}/bin/aconfig create-cpp-lib --mode {properties.string('mode', 'production')} "
                    f"--package {package} --cache {cache} --out {gen_dir}",
                    [f"{gen_dir}/{name}.cc", f"{gen_dir}/include/{name}.h"], [cache, self._tool("aconfig", module)])

    def _aconfig_cache(self, declarations: TreeModule) -> str:
        return self.flags.out_dir(declarations, NO_VARIANT, f"{declarations.name}.aconfig.pb")

    def aconfig_declarations(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Recipe:
        """See aconfig/aconfig_declarations.go. Those for other releases are not made."""
        package = properties.string("package")
        sources = self.flags.expand(module, variant, properties.strings("srcs"), [])
        values = []
        for name in self.resolver.settings.aconfig_value_sets:
            value_set = self.resolver.find(name, module)
            values += self._aconfig_values(value_set).get(package, []) if value_set else []
        groups = [self._aconfig_cache(found) for name in properties.strings("group_declarations")
                  if (found := self.resolver.find(name, module)) is not None]
        options = [f"--declarations {p}" for p in sources] + [f"--values {p}" for p in values]
        command = [f"{HOST_OUT}/bin/aconfig create-cache --package {package}"]
        if properties.string("container"):
            command.append(f"--container {properties.string('container')}")
        out = self._aconfig_cache(module)
        command.append(f"@{out}.rsp")
        permission = self._release_flag("RELEASE_ACONFIG_FLAG_DEFAULT_PERMISSION")
        command += [f"--default-permission {permission}"] if permission else []
        command.append(f"--allow-read-write {self._yes(not self._release_flag('RELEASE_ACONFIG_REQUIRE_ALL_READ_ONLY'))}")
        # build/tools is a link to build/make/tools that repo makes
        namespaces = str(self._release_flag("RELEASE_MAINLINE_BETA_NAMESPACE_CONFIG") or "").replace(
            "build/tools/", "build/make/tools/", 1)
        command += [f"--mainline-beta-namespace-config {namespaces}"] if namespaces else []
        command.append(f"--force-read-only {self._yes(self._release_flag('RELEASE_CONFIG_FORCE_READ_ONLY'))}")
        command += [f"--group-cache {p}" for p in groups] + [f"--cache {out}"]
        ins = sources + values + groups + ([namespaces] if namespaces else []) + [self._tool("aconfig", module)]
        return Recipe([Step(" ".join(command), [out], ins, response=" ".join(options))])

    def aconfig_dump(self, module: TreeModule, output: str) -> Recipe:
        """The states of flags as text, for resources that depend on them."""
        cache, tool = self._aconfig_cache(module), f"{HOST_OUT}/bin/aconfig"
        return Recipe([Step(
            f"{tool} dump-cache --dedup --format='{{fully_qualified_name}}:{{permission}}={{state:bool}}' "
            f"--cache {cache} --out {output}", [output], [cache, self._tool("aconfig", module)])])

    def aconfig_group(self, module: TreeModule, caches: List[str], output: str) -> Recipe:
        """All flags of a group in one file."""
        options = " ".join(f"--cache {p}" for p in caches)
        return Recipe([Step(f"{HOST_OUT}/bin/aconfig dump-cache --dedup --format protobuf {options} --out {output}",
                            [output], caches + [self._tool("aconfig", module)])])

    def preprocess(self, module: TreeModule, properties: Properties, variant: CcVariant, clang: str) -> Recipe:
        """See cc/cc_preprocess_no_configuration.go."""
        source, = self.flags.expand(module, variant, properties.strings("srcs"), [])
        output, = self.flags.outputs(module, variant)
        compiler = "clang" if source.endswith(".c") else "clang++"
        options = " ".join(properties.strings("cflags"))
        return Recipe([Step(f"{clang}/{compiler} -c {options} -I{module.path} -o {output} {source}", [output], [source])],
                      include_dirs=[module.path])

    @staticmethod
    def _yes(value) -> str:
        return "true" if value else "false"

    def _aconfig_values(self, value_set: TreeModule) -> Dict[str, List[str]]:
        """The files of an aconfig_value_set, by package. See aconfig/aconfig_value_set.go."""
        key = id(value_set)
        if key not in self._value_sets:
            target = self.resolver.common_target(device=True)
            own = self.resolver.properties(value_set, target)
            names = set()
            prefix = value_set.name.replace("aconfig_value_set", "aconfig-values", 1)
            for path in self.flags.expand(value_set, NO_VARIANT, own.strings("srcs"), []):
                directory, slash, _ = os.path.relpath(path, value_set.path).partition("/")
                if slash:
                    names.add(f"{prefix}-{directory}-all")
            result: Dict[str, List[str]] = {}
            for name in sorted(names) + own.strings("values"):
                found = self.resolver.find(name, value_set)
                if found is None:
                    raise Unsupported(f"aconfig_values {name}")
                values = self.resolver.properties(found, target)
                result[values.string("package")] = self.flags.expand(found, NO_VARIANT, values.strings("srcs"), [])
            self._value_sets[key] = result
        return self._value_sets[key]

    # ---- In C and C++ modules ------------------------------------------------

    def atoms_library(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Step:
        """See atomsapigen/cc_atomslog_library.go."""
        gen_dir = self.flags.gen_dir(module, variant)
        atoms = properties.string("atoms_module")
        name = properties.string("basename") or f"statslog_{atoms}"
        tool = f"{HOST_OUT}/bin/stats-log-api-gen"
        header, source = f"{gen_dir}/include/{name}.h", f"{gen_dir}/{name}.cpp"
        options = ["--omitExtraSrcs"] + ([f"--module {atoms}"] if atoms else [])
        version = self.flags.min_sdk_version(module, properties, variant)
        if version:
            options.append(f"--minApiLevel {version if version.isdigit() else 10000}")
        if properties.string("interface"):
            options.append(f"--interface {properties.string('interface')}")
        if properties.strings("proto_srcs"):
            raise Unsupported("atoms with proto_srcs")
        options += ["--type-safe"] if properties.string("gen_type") == "typesafe" else []
        namespace, options = f"--namespace {properties.string('namespace')}", " ".join(options)
        return Step(f"{tool} --header {header} {namespace} {options} && "
                    f"{tool} --cpp {source} {namespace} --importHeader {name}.h {options}",
                    [source, header], [self._tool("stats-log-api-gen", module)])

    def sysprop(self, module: TreeModule, variant: CcVariant, path: Source, generated: str) -> Step:
        gen_dir, name = self.flags.gen_dir(module, variant), path.relative + ".h"
        headers = [f"{gen_dir}/{d}/include/{name}" for d in ("sysprop", "sysprop/public")]
        return Step(f"{HOST_OUT}/bin/sysprop_cpp --header-dir={os.path.dirname(headers[0])} "
                    f"--public-header-dir={os.path.dirname(headers[1])} --source-dir={os.path.dirname(generated)} "
                    f"--include-name={name} {path}", [generated] + headers, [path, self._tool("sysprop_cpp", module)])

    def aidl(self, module: TreeModule, properties: Properties, variant: CcVariant, paths: List[Source]) -> List[Step]:
        """The .aidl files in srcs, and those of the libraries. See genAidl() and compilerFlags()."""
        own = properties.group("aidl")
        options = own.strings("flags")
        includes = self.flags._paths(module, own.strings("local_include_dirs")) + [
            os.path.normpath(d) for d in own.strings("include_dirs")]
        libraries = [self.resolver.find(n, module) for n in own.strings("libs")]
        if None in libraries:
            raise Unsupported("AIDL libraries that do not exist")
        for library in libraries:
            includes += [d for d in self._aidl_dirs(library) if d not in includes]
        options += [f"-I{d}" for d in includes]
        options += ["-t"] if own.bool("generate_traces", True) else []
        version = self.flags.min_sdk_version(module, properties, variant) or "platform_apis"
        options.append(f"--min_sdk_version={version}")
        ins = self._files(includes, ".aidl")
        steps = []
        for path in paths:
            root = path.removesuffix(path.relative)
            near = [] if root.startswith("out/") else self._files([root.rstrip("/") or "."], ".aidl")
            steps.append(self._aidl_cpp(module, variant, "aidl", path, options + [f"-I{root}"], ins + near))
        for library in libraries:
            theirs = self.resolver.properties(library, variant.target)
            top = os.path.normpath(os.path.join(library.path, theirs.string("strip_import_prefix")))
            for path in self.flags.expand(library, variant, theirs.strings("srcs"), []):
                steps.append(self._aidl_cpp(module, variant, "aidl_library", Source(path, os.path.relpath(path, top)),
                                            options, ins))
        return steps

    def _aidl_dirs(self, library: TreeModule) -> List[str]:
        """The directories that the files of an aidl_library include others from."""
        properties = self.resolver.properties(library, self.resolver.common_target(device=True))
        result = [os.path.normpath(os.path.join(library.path, properties.string("strip_import_prefix")))]
        for name in properties.strings("deps"):
            found = self.resolver.find(name, library)
            if found is not None:
                result += [d for d in self._aidl_dirs(found) if d not in result]
        return result

    def _aidl_cpp(self, module, variant, directory: str, path: Source, options: List[str], ins: List[str]) -> Step:
        out_dir = self.flags.gen_dir(module, variant, directory)
        base = os.path.join(out_dir, os.path.splitext(path.relative)[0])
        folder, name = os.path.dirname(base), aidl_type(path)
        outs = [f"{base}.cpp", f"{base}.h", f"{folder}/Bn{name}.h", f"{folder}/Bp{name}.h"]
        return Step(in_sbox(f"{HOST_OUT}/bin/aidl-cpp --ninja {' '.join(options)} {path} {out_dir} {outs[0]}",
                            out_dir, outs), outs,
                    [path, self._tool("aidl-cpp", module)] + ins)

    # ---- AIDL interfaces: system/tools/aidl/build ----------------------------

    def _aidl_imports(self, module: TreeModule, own: Properties, version: str, following: str) -> List[str]:
        """The preprocessed files of what a version of an interface imports. See getImports() and getDeps()."""
        names = own.strings("imports")
        for entry in own.maps("versions_with_info"):
            if entry.string("version") == version:
                names = entry.strings("imports")
        stable = not own.bool("unstable") and version not in ("", following)
        result = []
        for name in names:
            match = VERSION_SUFFIX.search(name)
            found = self.resolver.find(f"{VERSION_SUFFIX.sub('', name)}_interface", module)
            if found is None:
                raise Unsupported(f"AIDL interface {name}")
            result.append(self._preprocessed(found, match[1] if match else "latest" if stable else ""))
        return result

    @staticmethod
    def _aidl_versions(own: Properties) -> Tuple[List[str], str]:
        """The frozen versions, and the next one."""
        versions = own.strings("versions") or [e.string("version") for e in own.maps("versions_with_info")]
        return versions, "" if own.bool("unstable") else str(int(versions[-1]) + 1) if versions else "1"

    def _interface(self, module: TreeModule) -> Properties:
        return self.resolver.properties(module, self.resolver.common_target(device=True))

    def _preprocessed(self, interface: TreeModule, version: str) -> str:
        versions, following = self._aidl_versions(self._interface(interface))
        if version == "latest":
            version = versions[-1] if versions else following
        return self.flags.out_dir(interface, NO_VARIANT, version or following, "preprocessed.aidl")

    def aidl_interface(self, module: TreeModule) -> Recipe:
        """What other interfaces need of this one. See buildPreprocessed()."""
        own, recipe = self._interface(module), Recipe()
        versions, following = self._aidl_versions(own)
        name = module.name
        includes = own.strings("include_dirs")
        headers = [d for n in own.strings("headers") if (found := self.resolver.find(n, module)) is not None
                   for d in self._aidl_dirs(found)]
        near = self._files(includes + headers + [
            os.path.normpath(os.path.join(module.path, own.string("local_include_dir")))], ".aidl")
        for version in [*versions, following]:
            names, root = own.strings("srcs"), own.string("local_include_dir")
            if version != following:
                root = f"aidl_api/{name}/{version}"
                names = [os.path.relpath(p, module.path) for p in self._files([f"{module.path}/{root}"], ".aidl")]
            sources, directories = self.flags.aidl_sources(module, names, root)
            if not sources:
                continue
            imports = self._aidl_imports(module, own, version, following)
            out = self._preprocessed(module, version)
            options = ["--structured"] if not own.bool("unstable") else []
            options += [f"--stability {own.string('stability')}"] if own.string("stability") else []
            options += [f"-p{p}" for p in imports] + [f"-I{d}" for d in directories + includes + headers + includes]
            recipe.steps.append(Step(f"{HOST_OUT}/bin/aidl --preprocess {out} {' '.join(options)} {' '.join(sources)}",
                                     [out], [*sources, *imports, *near, self._tool("aidl", module)]))
        return recipe

    def aidl_metadata(self, module: TreeModule) -> Recipe:
        """A list of all interfaces with their versions, which goes into some programs.

        Whether an interface has changes since its last version is known without looking at its sources if it says that it
        is frozen or that it is not. Soong compares the few others, and here they count as changed.
        """
        out, = self.flags.outputs(module, NO_VARIANT)
        commands, inputs = ["echo '['"], []
        settings = self.resolver.settings
        namespaces = ["", *(settings.variables.get("NamespacesToExport") or [])]
        interfaces = sorted((m for m in self.resolver.tree.all_modules() if m.type == "aidl_interface"
                             and m.namespace in namespaces), key=lambda m: m.name)
        for interface in interfaces:
            own = self._interface(interface)
            if not own.bool("enabled", True):
                continue
            versions = self._aidl_versions(own)[0]
            sources = self.flags.aidl_sources(interface, own.strings("srcs"), own.string("local_include_dir"))[0]
            types = ", ".join(json.dumps(os.path.splitext(p.relative)[0].replace("/", ".")) for p in sources)
            hashes = [] if own.bool("unstable") else [
                p for v in versions for p in settings.files(f"{interface.path}/aidl_api/{interface.name}/{v}/.hash")]
            changed = own.bool("unstable") or not versions or not own.bool("frozen")
            unfrozen = own.bool("always_use_unfrozen") or bool(
                self.resolver.config.release_flags.get("RELEASE_AIDL_USE_UNFROZEN"))
            read = f"$(sed 's/.*/\"&\",/' {' '.join(hashes)} | tr '\\n' ' ' | sed 's/, $//')" if hashes else ""
            lines = [f'"name": "{interface.name}",', f'"stability": "{own.string("stability")}",', f'"types": [{types}],',
                     f'"hashes": [{HASHES}],', f'"has_development": {self._yes(changed)},',
                     f'"use_unfrozen": {self._yes(unfrozen)},', f'"versions": [{", ".join(versions)}]']
            commands += ["echo ','"] * (len(commands) > 1) + ["echo '{'"]
            commands += [f"echo '{line}'".replace(HASHES, f"'\"{read}\"'") for line in lines] + ["echo '}'"]
            inputs += hashes
        script = self.flags.out_dir(module, NO_VARIANT, "aidl_metadata.sh")
        return Recipe([Step(f"sh -e {script} > {out}", [out], [script, *inputs])],
                      texts={script: "\n".join([*commands, "echo ']'"]) + "\n"})

    def aidl_gen_rule(self, module: TreeModule) -> Recipe:
        own, recipe = self._interface(module), Recipe()
        interface = self.resolver.find(f"{own.string('base_name')}_interface", module)
        if interface is None:
            raise Unsupported("AIDL sources without an interface")
        theirs = self._interface(interface)
        versions, following = self._aidl_versions(theirs)
        version, lang, unstable = own.string("version"), own.string("lang"), own.bool("unstable")
        sources, directories = self.flags.aidl_sources(module, own.strings("srcs"), own.string("aidl_root"))
        imports = self._aidl_imports(interface, theirs, version, following)
        includes = theirs.strings("include_dirs")
        includes = includes + [d for n in own.strings("headers") if (found := self.resolver.find(n, module)) is not None
                               for d in self._aidl_dirs(found)]
        gen_dir = self.flags.gen_dir(module, NO_VARIANT)
        near = self._files(includes + [
            os.path.normpath(os.path.join(module.path, theirs.string("local_include_dir")))], ".aidl")
        near += [*sources, *imports]
        frozen = False
        options = own.strings("flags")
        if not unstable:
            root = os.path.normpath(os.path.join(module.path, own.string("aidl_root")))
            options += ["--structured", f"--version {version or 1}"]
            hash_file = f"{root}/.hash"
            frozen = bool(self.resolver.settings.files(hash_file))
            options.append(f"--hash $(tail -1 '{hash_file}')" if frozen else "--hash notfrozen")
            near += [hash_file] if frozen else []
        options += [option for name, option in (("gen_rpc", "--rpc"), ("gen_trace", "-t"), ("gen_mockall", "--mockall"))
                    if own.bool(name)]
        options += [f"--stability {own.string('stability')}"] if own.string("stability") else []
        level = own.string("min_sdk_version") or "current"
        level = "platform_apis" if own.bool("platform_apis") else SDK_CODENAMES.get(level, level)
        options.append(f"--min_sdk_version {level}")
        options += [f"-p{p}" for p in imports]
        if version.isdigit() and int(version) > 1 and not unstable and not frozen \
                and not self._release_flag("RELEASE_AIDL_USE_UNFROZEN") and not theirs.bool("always_use_unfrozen"):
            previous = f"{module.path}/aidl_api/{own.string('base_name')}/{int(version) - 1}"
            options += [f"--previous_api_dir={previous}", f"--previous_hash $(tail -1 '{previous}/.hash')"]
            near += self._files([previous], ".aidl") + [f"{previous}/.hash"]
        options += ["--log"] if own.bool("gen_log") and lang not in ("java", "rust") else []
        search = " ".join([f"-I{d}" for d in includes] + [f"-N{d}" for d in directories])
        prefix = "aidl/" if lang == "ndk" else ""
        for path, out in zip(sources, self.flags.outputs(module, NO_VARIANT)):
            outs = [str(out)]
            if lang not in ("java", "rust"):
                if lang != "cpp-analyzer":
                    folder = os.path.dirname(f"{gen_dir}/include/{prefix}{out.relative}")
                    base = os.path.splitext(os.path.basename(out))[0]
                    outs += [f"{folder}/{n}.h" for n in (base, f"Bp{aidl_type(path)}", f"Bn{aidl_type(path)}")]
            command = f"{HOST_OUT}/bin/aidl --lang={lang} {' '.join(options)} --ninja "
            if lang in ("java", "rust"):
                command += f"-d {out}.d -o {gen_dir} {search} {path}"
            else:
                # The files are moved, as in Soong, since they quote the command that made them
                staging, headers = f"{gen_dir}/staging", f"{gen_dir}/include/staging"
                moves = [(f"{staging}/{out.relative}", out)] + [
                    (f"{headers}/{os.path.relpath(h, f'{gen_dir}/include')}", h) for h in outs[1:]]
                command = (f"mkdir -p {staging} {headers} && {command}-d {moves[0][0]}.d -h {headers} -o {staging} "
                           f"{search} {path}") + "".join(f" && mv {a} {b}" for a, b in moves)
            recipe.steps.append(Step(command, outs, [path, *near, self._tool("aidl", module)]))
        if lang in ("cpp", "ndk") and version and not unstable:
            name = own.string("base_name")
            macro = "AIDL_VERSION_" + re.sub(r"[.-]", "_", name).upper()
            recipe.texts[f"{gen_dir}/include/{prefix}{name}.h"] = f"#pragma once\n#define {macro} {version}\n\n"
        return recipe

    # ---- HIDL: system/tools/hidl/build ----------------------------------------

    def hidl_gen_rule(self, module: TreeModule) -> Recipe:
        own = self._interface(module)
        language = own.string("language")
        outs = self.flags.outputs(module, NO_VARIANT)
        if language not in ("c++-sources", "c++-headers", "java", "java-constants"):
            raise Unsupported(f"HIDL in {language}")
        options, ins = [], self.flags._paths(module, own.strings("inputs")) + [self._tool("hidl-gen", module)]
        direct = [own.string("fq_name")] + own.strings("interfaces")
        pending, seen = list(direct), set()
        while pending:  # hidl-gen also reads what those import
            name = pending.pop(0)
            if name in seen:
                continue
            seen.add(name)
            found = self.resolver.find(f"{name}_interface", module)
            if found is None:
                raise Unsupported(f"HIDL interface {name}")
            theirs = self._interface(found)
            pending += theirs.strings("interfaces")
            root = self.resolver.find(theirs.string("root"), found)
            if root is None:
                raise Unsupported(f"HIDL root {theirs.string('root')}")
            path = self._interface(root).string("path") or root.path
            options += [f"-r{theirs.string('root')}:{path}"] if name in direct else []
            package, _, version = name.partition("@")
            ins += self._files([f"{path}/{package.removeprefix(theirs.string('root') + '.').replace('.', '/')}/{version}"],
                               ".hal")
            ins += self.resolver.settings.files(f"{path}/current.txt")
        root = self.resolver.find(own.string("root"), module)
        if root is not None:
            options += ["-F"] if self._interface(root).bool("require_frozen") else []
        gen_dir = self.flags.gen_dir(module, NO_VARIANT)
        place = f"{gen_dir}/srcs" if language == "java" else gen_dir
        command = (f"{HOST_OUT}/bin/hidl-gen -R -p . -d {gen_dir}/deps.d -o {place} -L {language} "
                   f"{' '.join(dict.fromkeys(options))} {own.string('fq_name')}")
        if language == "java":
            command += f" && {HOST_OUT}/bin/soong_zip -o {place}.srcjar -C {place} -D {place}"
            ins.append(self._tool("soong_zip", module))
        return Recipe([Step(command, outs, ins)])

    # ---- Others --------------------------------------------------------------

    def notice(self, module: TreeModule) -> Recipe:
        """The texts of licences.

        Soong takes those of everything that a module is made from, in another layout. These are only the licences in the
        directory of the module, until there is metadata about licences.
        """
        texts, variant = [], self.flags.device_common
        for name in self.resolver.properties(module, variant.target).strings("for"):
            found = self.resolver.find(name, module)
            for licence in self.resolver.tree.all_modules():
                if found is not None and licence.type == "license" and licence.path == found.path:
                    own = self.resolver.properties(licence, variant.target)
                    texts += self.flags.expand(licence, NO_VARIANT, own.strings("license_text"), [])
        if not texts:
            raise Unsupported("gen_notice without a licence")
        output, = self.flags.outputs(module, variant)
        return Recipe([Step(f"cat {' '.join(unique(texts))} > {output}", [output], unique(texts))])

    def xsd_config(self, module: TreeModule) -> Recipe:
        """The C++ sources and headers. See system/tools/xsdc/build/xsdc.go."""
        own, sources = self._interface(module), self._xsd_files(module)
        copy = self.flags.gen_dir(module, NO_VARIANT, f"{module.name}.xsd")
        return Recipe([
            Step(self._xsdc(own, sources[0], self.flags.gen_dir(module, NO_VARIANT, "cpp"), "-c"),
                 self.flags.xsd_outputs(module, own) + self.flags.xsd_outputs(module, own, "include/", ".h"), sources),
            Step(f"cp {sources[0]} {copy}", [copy], sources[:1])])

    def xsd_java(self, module: TreeModule) -> Recipe:
        """The Java sources. These are an element of their own, as few modules need them."""
        sources, output = self._xsd_files(module), self.flags.xsd_srcjar(module)
        directory = f"{os.path.dirname(output)}/xsdc"
        return Recipe([Step(
            f"mkdir -p {directory} && {self._xsdc(self._interface(module), sources[0], directory, '-j')} && "
            f"{HOST_OUT}/bin/soong_zip -jar -o {output} -C {directory} -D {directory} && rm -r {directory}",
            [output], [*sources, self._tool("soong_zip", module)])])

    def _xsd_files(self, module: TreeModule) -> List[str]:
        own = self._interface(module)
        return [*self.flags.expand(module, NO_VARIANT, own.strings("srcs"), []),
                *self.flags.expand(module, NO_VARIANT, own.strings("include_files"), []), f"{HOST_OUT}/bin/xsdc"]

    @staticmethod
    def _xsdc(own: Properties, source: str, out_dir: str, language: str) -> str:
        options = ["-w"] if own.bool("gen_writer") else []
        options += [option for name, option in (
            ("nullability", "-n"), ("gen_has", "-g"), ("enums_only", "-e"), ("parser_only", "-x"),
            ("boolean_getter", "-b"), ("tinyxml", "-t")) if own.bool(name)]
        options += [f"-r {n}" for n in own.strings("root_elements")]
        return (f"PATH={JDK}/bin:$PATH {HOST_OUT}/bin/xsdc {source} -p {own.string('package_name')} -o {out_dir} "
                f"{language} {' '.join(options)}")

    def ndk_headers(self) -> Recipe:
        """All those that the NDK consists of: see ndk_headers.go."""
        recipe = Recipe()
        for module in self.resolver.tree.all_modules():
            if module.type != "ndk_headers":
                continue
            properties = self._interface(module)
            start = os.path.normpath(os.path.join(module.path, properties.string("from")))
            directory = os.path.join("out/soong/ndk/sysroot/usr/include", properties.string("to"))
            for path in self.flags.expand(module, NO_VARIANT, properties.strings("srcs"), properties.strings("exclude_srcs")):
                out = os.path.normpath(os.path.join(directory, os.path.relpath(path, start)))
                recipe.steps.append(Step(f"cp {path} {out}", [out], [path]))
        return recipe

    def tblgen(self, module: TreeModule) -> Recipe:
        """Those that external/llvm and external/clang bring along for Soong."""
        name = module.type.replace("_", "-")
        properties = self._interface(module)
        source = os.path.join(module.path, properties.string("in"))
        directories = [module.path, "external/llvm/include", "external/llvm/lib/Target"]
        directories += ["external/clang/include"] if name == "clang-tblgen" else []
        directories.append(os.path.dirname(source))
        ins = [source, self._tool(name, module), *self._files(directories, ".td")]
        includes = " ".join(f"-I {d}" for d in directories)
        return Recipe([Step(f"{HOST_OUT}/bin/{name} {includes} {_tblgen_option(os.path.basename(out))} -o {out} {source}",
                            [out], ins) for out in self.flags.outputs(module, NO_VARIANT)])

    def bpf(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Recipe:
        """Programs for the kernel, of the types bpf and libbpf_prog. See bpf/bpf.go and bpf/libbpf/libbpf_prog.go."""
        with_libbpf = module.type == "libbpf_prog"
        clang = f"{self.flags.defaults.clang_dir}/bin"
        uapi, local = "bionic/libc/kernel/uapi", self.flags._paths(module, properties.strings("local_include_dirs"))
        system = ["bionic/libc/include", uapi]
        flags = ["-nostdlibinc", "-no-canonical-prefixes", "-O2", "-Wall", "-Werror", "-Wextra"]
        arch, debug = [], ["-g", "-fdebug-prefix-map=/proc/self/cwd="]
        if with_libbpf:
            flags.append("-DENABLE_LIBBPF")
            system.append("bionic/libc/kernel/android/uapi")
            name = "x86" if variant.target.arch.startswith("x86") else "arm64"
            arch = [f"-D__TARGET_ARCH_{name}", f"-isystem {uapi}/asm-{name}"]
            dirs = [module.path]
            for dep in self.resolver.deps(module, variant):
                found, resolved = self.resolver.resolve(module, variant, dep)
                if found is not None and dep.kind != "source":
                    dirs += [d.path for d in self.flags.exports(found, resolved).dirs]
            flags += [f"-isystem {d}" for d in system] + [f"-I {dirs[0]}", *debug, *arch] + [f"-I {d}" for d in dirs[1:] + local]
            dirs += local
            system.append(f"{uapi}/asm-{name}")
        else:
            system += [f"{uapi}/asm-arm64", "bionic/libc/kernel/android/uapi"]
            dirs = ["system/core/libcutils/include", module.path, *local, *properties.strings("include_dirs")]
            flags += [f"-isystem {d}" for d in system] + [f"-I {d}" for d in dirs]
        flags += properties.strings("cflags")
        with_debug = with_libbpf or properties.bool("btf", True)
        flags += debug if with_debug and not with_libbpf else []
        strip = "--strip-unneeded --remove-section=.rel.BTF --remove-section=.rel.BTF.ext" if with_libbpf else "-g"
        recipe = Recipe(include_dirs=[*system, *dirs])
        sources = self.flags.expand(module, variant, properties.strings("srcs"), [])
        for path, out in zip(sources, self.flags.outputs(module, variant)):
            made = self.flags.out_dir(module, variant, "obj", "unstripped", os.path.splitext(path.removeprefix("out/soong/"))[0] + os.path.splitext(out)[1])
            recipe.steps.append(Step(
                f"PWD=/proc/self/cwd {clang}/clang --target=bpf -mcpu=v1 -c {' '.join(map(shell_escape, flags))} "
                f"-MD -MF {made}.d -o {made} {path}", [made], [path]))
            if with_debug:
                recipe.steps.append(Step(f"{clang}/llvm-strip {strip} {made} -o {out}", [out], [made]))
        return recipe

    def gensrcs(self, module: TreeModule, properties: Properties, variant: CcVariant, expand) -> Recipe:
        """Runs the command for each source. See NewGenSrcs()."""
        recipe = Recipe()
        sources = self.flags.expand(module, variant, properties.strings("srcs"), properties.strings("exclude_srcs"))
        for path, out in zip(sources, self.flags.outputs(module, variant)):
            if any(s.outs == [out] for s in recipe.steps):
                continue  # a file can be in several groups
            command, ins = expand([path], [out])
            recipe.steps.append(Step(
                one_line(command) if "\n" in command else f"bash -c {shlex.quote(command)}", [out], [path, *ins]))
        recipe.uses = [*sources, *self.flags.expand(module, variant, properties.strings("data"), [])]
        return recipe

    # ---- Sources in Rust -----------------------------------------------------

    def rust_source(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Recipe:
        kind, outs = module.type, self.flags.rust_sources(module, variant)
        if kind == "rust_aconfig_library":
            declarations = self.resolver.find(properties.string("aconfig_declarations"), module)
            if declarations is None:
                raise Unsupported("aconfig library without declarations")
            package = self.resolver.properties(declarations, variant.target).string("package")
            cache = self._aconfig_cache(declarations)
            return Recipe([Step(
                f"{HOST_OUT}/bin/aconfig create-rust-lib --mode {properties.string('mode', 'production')} "
                f"--package {package} --cache {cache} --out {self.flags.gen_dir(module, variant)}", outs,
                [cache, self._tool("aconfig", module)])])
        if kind == "aidl_rust_library":
            return self._aidl_rust(module, properties, outs)
        if kind.startswith("rust_protobuf"):
            return self._rust_protobuf(module, properties, variant, outs)
        if kind.startswith("rust_bindgen"):
            return self._bindgen(module, properties, variant, outs)
        if kind == "sysprop_rust_library":
            return self._sysprop_rust(module, properties, variant, outs)
        raise Unsupported(kind)

    def _sysprop_rust(self, module, properties: Properties, variant: CcVariant, outs: List[Source]) -> Recipe:
        """See sysprop_library.go."""
        recipe, tool = Recipe(), self._tool("sysprop_rust", module)
        lines = ["//! Autogenerated system property accessors."]
        paths = self.flags.expand(module, variant, properties.strings("sysprop_srcs"), [])
        for path, out in zip(paths, outs[1:]):
            directory = os.path.dirname(out)
            recipe.steps.append(Step(f"{HOST_OUT}/bin/sysprop_rust --scope {properties.string('scope')} "
                                     f"--rust-output-dir {directory} {path}", [out], [path, tool]))
            lines.append(f"pub mod {os.path.basename(directory)};")
        recipe.texts[outs[0]] = "\n".join(lines) + "\n"
        return recipe

    def sysprop_java(self, module: TreeModule) -> Recipe:
        """See sysprop_library.go."""
        own, recipe = self._interface(module), Recipe()
        tools = [self._tool(n, module) for n in ("sysprop_java", "soong_zip")]
        paths = self.flags.expand(module, NO_VARIANT, own.strings("srcs"), [])
        for path, out in zip(paths, self.flags.outputs(module, NO_VARIANT)):
            recipe.steps.append(Step(
                f"rm -rf {out}.tmp && mkdir -p {out}.tmp && "
                f"{HOST_OUT}/bin/sysprop_java --scope {own.string('scope')} --java-output-dir {out}.tmp {path} && "
                f"{HOST_OUT}/bin/soong_zip -jar -o {out} -C {out}.tmp -D {out}.tmp && rm -rf {out}.tmp",
                [out], [path, *tools]))
        return recipe

    def system_features(self, module: TreeModule) -> Recipe:
        """See systemfeatures/system_features.go."""
        settings, prefix = self.flags.settings, "RELEASE_SYSTEM_FEATURE_"
        out, = self.flags.outputs(module, NO_VARIANT)
        rules = os.path.join(os.path.dirname(out), "proguard.options")
        features = [f"--feature={name.removeprefix(prefix)}:{value}"
                    for name, value in sorted(settings.release_flags.items()) if name.startswith(prefix)]
        sources: Dict[str, str] = {}
        for source, target in settings.copied_files:
            if re.search(r"(^|/)etc/(permissions|sysconfig)/[^/]+\.xml$", target, re.IGNORECASE):
                sources.setdefault(target, source)
        files = sorted(set(sources.values()))
        options = features + ["--readonly=true"] + [f"--unavailable-feature-xml-files={','.join(files)}"] * bool(files)
        name = "systemfeatures-gen-tool"
        return Recipe([Step(
            f"PATH={JDK}/bin:$PATH {HOST_OUT}/bin/{name} {self._interface(module).string('full_class_name')} {' '.join(options)} "
            f"--output={out} --output-proguard-rules={rules}", [out, rules], [*files, self._tool(name, module)])])

    def _aidl_rust(self, module: TreeModule, properties: Properties, outs: List[Source]) -> Recipe:
        """See aidl_rust_source_provider.go."""
        source = self.resolver.find(properties.string("source_gen"), module)
        if source is None:
            raise Unsupported("AIDL library without sources")
        ins = self.flags.outputs(source, NO_VARIANT)
        imports = [f"-I{re.sub('[-.]', '_', VERSION_SUFFIX.sub('', n))}"
                   for n in properties.group("aidl_interface").strings("imports")]
        tool = self._tool("aidl_rust_glue", module)
        return Recipe([Step(f"{HOST_OUT}/bin/aidl_rust_glue {outs[0]} {self.flags.gen_dir(source, NO_VARIANT)} "
                            f"{' '.join(ins + imports)}", outs, [*ins, tool])])

    def _rust_protobuf(self, module, properties: Properties, variant: CcVariant, outs: List[Source]) -> Recipe:
        """See rust/protobuf.go."""
        protos, services = (self.flags.expand(module, variant, properties.strings(n), [])
                            for n in ("protos", "grpc_protos"))
        directory = os.path.dirname(outs[0])
        extra = properties.strings("proto_flags")
        includes = []
        for option, following in zip(extra, [*extra[1:], ""]):
            path = following if option == "-I" else option[2:].strip() if option.startswith("-I") else ""
            includes += [path] if path and "$" not in path else []
        needed = list(includes)
        plugin = self._tool("protoc-gen-rs", module)
        options = [f"-I{d}" for d in includes] + [f"--plugin=protoc-gen-rs={HOST_OUT}/bin/protoc-gen-rs"]
        ins = [*protos, *services, plugin, self._tool("aprotoc", module)]
        # Those of C libraries, and those of the .proto files of other libraries in Rust
        for dep in self.resolver.deps(module, variant):
            if dep.kind not in ("header", "static", "whole static", "shared", "rustlib"):
                continue
            found, resolved = self.resolver.resolve(module, variant, dep)
            if found is None:
                continue
            if dep.kind != "rustlib":
                directories = [d.path for d in self.flags.exports(found, resolved).dirs]
            elif found.type.startswith("rust_protobuf"):
                theirs = self.resolver.properties(found, variant.target)
                files = self.flags.expand(found, resolved, theirs.strings("protos") + theirs.strings("grpc_protos"), [])
                directories = self.flags._paths(found, theirs.strings("exported_include_dirs"))
                directories += [p.removesuffix(p.relative) for p in files]
                ins += files
            else:
                continue
            options += [f"-I{d}" for d in directories if f"-I{d}" not in options]
            needed += directories
        options += extra
        ins += self._files(dict.fromkeys(d.rstrip("/") for d in needed if d), ".proto")
        recipe = Recipe()
        for path in protos + services:
            name = os.path.splitext(os.path.basename(path))[0]
            made, command = [f"{directory}/{name}.rs"], list(options)
            if path in services:
                made.append(f"{directory}/{name}_grpc.rs")
                command += [f"--grpc_out={directory}", f"--plugin=protoc-gen-grpc={HOST_OUT}/bin/grpc_rust_plugin"]
                ins.append(self._tool("grpc_rust_plugin", module))
            root = "." if properties.bool("canonical_path_from_root") else path.removesuffix(path.relative)
            recipe.steps.append(Step(f"{HOST_OUT}/bin/aprotoc --rs_out=:{directory} -I {root} {' '.join(command)} {path}",
                                     made, [path, *ins]))
        names = [[os.path.splitext(os.path.basename(p))[0] for p in paths] for paths in (protos, services)]
        lines = ["// @Soong generated Source"] + [f"pub mod {n};" for n in names[0]]
        lines += [line for n in names[1] for line in (f"pub mod {n};", f"pub mod {n}_grpc;")]
        if services:
            lines += ["pub mod empty {", "    pub use protobuf::well_known_types::empty::Empty;", "}",
                      "pub mod wrappers {", "    pub use protobuf::well_known_types::wrappers::*;", "}"]
        recipe.texts[outs[0]] = "\n".join(lines) + "\n"
        return recipe

    def _bindgen(self, module: TreeModule, properties: Properties, variant: CcVariant, outs: List[Source]) -> Recipe:
        """See rust/bindgen.go."""
        config, target = self.flags.defaults, variant.target
        toolchain = config.target(target)
        options = list(config.flags["commonGlobalCflags"])
        options += config.flags["deviceGlobalCflags"] + ["-nostdlibinc"] if target.is_device else []
        options += [f"-target {self._triple(target)}", *toolchain["cflags"], *toolchain["late"]]
        if variant.image in ("vendor", "product"):
            options += ["-D__ANDROID_VNDK__", f"-D__ANDROID_{variant.image.upper()}__",
                        f"-D__ANDROID_VENDOR_API__={self.resolver.settings.vendor_api_level}"]
        options += ["-D__ANDROID_RECOVERY__"] if variant.image == "recovery" else []
        options += ["-D__ANDROID_APEX__"] if variant.apex else []
        options += ["-D__ANDROID_NATIVE_BRIDGE__"] if target.native_bridge else []
        exports = Exports()
        for dep in self.resolver.deps(module, variant):
            if dep.kind in ("header", "static", "whole static", "shared"):
                found, resolved = self.resolver.resolve(module, variant, dep)
                if found is not None:
                    exports.add(self.flags.exports(found, resolved))
        recipe = Recipe()
        directories = [list(dict.fromkeys(d.path for d in dirs)) for dirs in (exports.dirs, exports.system_dirs)]
        options += dict.fromkeys(exports.flags)
        options += [f"-I{d}" for d in directories[0]] + [f"-isystem {d}" for d in directories[1]]
        local = self.flags._paths(module, properties.strings("local_include_dirs"))
        options += [shell_escape(f) for f in properties.strings("cflags")] + [f"-I{d}" for d in local]
        wrapper = self.flags._expand_name(module, variant, properties.string("wrapper_src"))[0]
        named = [m[1] for f in properties.strings("cflags") for m in [re.match(r"-I\s*(\S+)$", f)] if m]
        recipe.include_dirs = [*directories[0], *directories[1], *local, *named, os.path.dirname(wrapper)]
        if not target.is_device:
            recipe.uses.append(HOST_SYSROOT)

        c_std, cpp_std = properties.string("c_std"), properties.string("cpp_std")
        is_cpp = properties.map.get("cpp_std") is not None or not c_std and wrapper.endswith((".hpp", ".hh"))
        standard = cpp_std if is_cpp else c_std
        if standard in ("", "default"):
            standard = config.cpp_std if is_cpp else config.c_std
        elif standard == "experimental":
            standard = config.experimental_cpp_std if is_cpp else config.experimental_c_std
        options.append(f"-std={standard}")
        options += ["-x c++", *map(shell_escape, properties.strings("cppflags"))] if is_cpp else ["-x c"]
        options += ["-Wno-unused-command-line-argument", "-Wno-unknown-warning-option", "-Wno-pragma-once-outside-header"]

        rust = f"--rust-target {self._rust_version}"
        flags = ["--blocklist-type max_align_t", rust, *map(shell_escape, properties.strings("bindgen_flags"))]
        functions = str(outs[1]) if len(outs) > 1 else ""
        if functions:
            flags.append(f"--experimental --wrap-static-fns --wrap-static-fns-path={functions}")
        files = self.flags._paths(module, properties.strings("bindgen_flag_files"))
        name = properties.string("custom_bindgen") or "bindgen"
        postprocess = f"{HOST_OUT}/bin/bindgen_postprocess"
        rustfmt = f"{RUST_TOOLCHAIN}/bin/rustfmt"
        clang = config.clang_dir
        recipe.steps.append(Step(
            f"CLANG_PATH={clang}/bin/clang LIBCLANG_PATH={clang}/lib/ RUSTFMT={rustfmt} {HOST_OUT}/bin/{name} "
            f"{' '.join(flags)} $(cat {' '.join(['/dev/null', *files])}) {wrapper} -o {outs[0]} -- -MD -MF {outs[0]}.d "
            f"{' '.join(options)} && {postprocess} '{functions}' '{wrapper}'",
            list(outs), [wrapper, *files, self._tool(name, module), postprocess, rustfmt, f"{clang}/lib/libclang.so"]))
        return recipe

    @staticmethod
    def _triple(target) -> str:
        return {"arm64": "aarch64", "arm": "armv7a", "x86": "i686"}.get(target.arch, target.arch) + (
            ("-linux-androideabi" if target.arch == "arm" else "-linux-android") if target.is_device
            else "-unknown-linux-gnu")

    _rust_version = RUST_TOOLCHAIN.rpartition("/")[2]
