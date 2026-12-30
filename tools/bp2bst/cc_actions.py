"""What Soong runs to build a variant of a C or C++ module: which files go into which, and in what order.

This follows the functions compile() and link() in build/soong/cc and depsToPaths() in cc.go. The options come from
cc_flags.py. An action has the name of Soong's rule, so that "check commands" can compare it with a Soong build.
"""

import os
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from .cc_deps import BINARY_TYPES, CC_TYPES, CLANG_TYPES, HEADER_TYPES, OBJECT_TYPES, CcVariant, _is_llndk, _is_public_stub
from .cc_flags import GENERATED_TYPES, CcFlags, Edge, Source, language
from .properties import Properties
from .tree import TreeModule

PREBUILT_OBJECT_TYPES = {"cc_prebuilt_object", "libclang_rt_prebuilt_object"}
# What a source file becomes, for those that a compiler cannot read: the directory and the extension
GENERATED = {".y": ("yacc", ".c"), ".yy": ("yacc", ".cpp"), ".l": ("lex", ".c"), ".ll": ("lex", ".cpp")}
OUT = "out/soong/"


@dataclass
class Action:
    rule: str
    outs: List[str]
    ins: List[str]
    vars: Dict[str, str] = field(default_factory=dict)
    implicits: List[str] = field(default_factory=list)  # other files that it reads, where Soong knows them


@dataclass
class Order:
    """Static libraries, each before those that it uses. This is a depset of the kind TOPOLOGICAL."""

    direct: List[str]
    transitive: List["Order"]

    def flatten(self) -> List[str]:
        found: Dict[str, None] = {}
        seen = set()
        stack = [(self, False)]
        while stack:
            node, done = stack.pop()
            if done:
                found.update(dict.fromkeys(reversed(node.direct)))
            elif id(node) not in seen:
                seen.add(id(node))
                stack.append((node, True))
                # The last one is visited first, so it goes on top
                stack += [(other, False) for other in node.transitive]
        return list(reversed(found))


@dataclass
class Build:
    """How a variant is built, and what others use of it."""

    actions: List[Action] = field(default_factory=list)
    output: str = ""  # what others link with
    final: str = ""  # what is installed, if that is another file
    toc: str = ""
    objects: List[str] = field(default_factory=list)  # in the archive
    reused: List[str] = field(default_factory=list)  # by the shared variant of the library
    archives: List[str] = field(default_factory=list)  # prebuilt ones, for those that contain this library
    order: Order = field(default_factory=lambda: Order([], []))
    rust: List["Build"] = field(default_factory=list)  # libraries in Rust that come with this static one


@dataclass
class Inputs:
    """The files of the dependencies."""

    objects: List[str] = field(default_factory=list)
    crt_begin: List[str] = field(default_factory=list)
    crt_end: List[str] = field(default_factory=list)
    whole_static: List[str] = field(default_factory=list)
    whole_objects: List[str] = field(default_factory=list)
    archives: List[str] = field(default_factory=list)
    static: List[str] = field(default_factory=list)
    late_static: List[str] = field(default_factory=list)
    early_shared: List[str] = field(default_factory=list)
    shared: List[str] = field(default_factory=list)
    late_shared: List[str] = field(default_factory=list)
    rust: List[Build] = field(default_factory=list)
    exported_rust: List[Build] = field(default_factory=list)
    order: Order = field(default_factory=lambda: Order([], []))
    hashed: bool = False  # contains the part of BoringSSL that checks itself


def unique(values: Iterable) -> List:
    return list(dict.fromkeys(values))


class CcActions:
    """Works out what to run for the modules of a tree."""

    def __init__(self, flags: CcFlags):
        self.flags = flags
        self.resolver = flags.resolver
        self._builds: Dict[Tuple[int, CcVariant], Build] = {}

    def build(self, module: TreeModule, variant: CcVariant) -> Build:
        key = (id(module), variant)
        if key not in self._builds:
            self._builds[key] = Build()  # for those that depend on themselves
            self._builds[key] = self._find_build(module, variant)
        return self._builds[key]

    def _find_build(self, module: TreeModule, variant: CcVariant) -> Build:
        kind = module.type
        if kind.startswith("rust_") or kind in ("aidl_rust_library", "sysprop_rust_library"):
            return self._rust_build(module, variant)
        if kind not in CC_TYPES | {"ndk_library"}:
            return Build()
        properties = self.resolver.properties(module, variant.target)
        if (module.is_prebuilt or kind in CLANG_TYPES) and not self._is_stub(module, properties, variant):
            return self._prebuilt(module, properties, variant)
        build = Build()
        inputs = self._inputs(module, variant)
        own = self._compile(module, properties, variant, build)
        if kind in OBJECT_TYPES:
            self._link_object(module, properties, variant, build, own + inputs.objects)
        elif kind in BINARY_TYPES:
            self._link_binary(module, properties, variant, build, inputs, own)
        elif variant.link == "shared":
            self._link_shared(module, properties, variant, build, inputs, inputs.objects + own)
        else:
            self._link_static(module, properties, variant, build, inputs, inputs.objects + own)
        return build

    @staticmethod
    def _is_stub(module: TreeModule, properties: Properties, variant: CcVariant) -> bool:
        if module.type == "ndk_library":
            return True
        if (module.is_prebuilt or module.type in CLANG_TYPES) and not (
                properties.group("stubs").string("symbol_file") or properties.group("llndk").string("symbol_file")):
            return False  # then there is only the library itself
        return module.type not in OBJECT_TYPES | BINARY_TYPES and variant.link == "shared" and (
            bool(variant.version) or _is_llndk(properties, variant) or _is_public_stub(properties, variant))

    # ---- Dependencies --------------------------------------------------------

    def _inputs(self, module: TreeModule, variant: CcVariant) -> Inputs:
        result = Inputs()
        properties = self.resolver.properties(module, variant.target)
        if self._is_stub(module, properties, variant):
            return result
        static: List[Edge] = []
        shared: List[Edge] = []
        for edge in self.flags.edges(module, variant):
            kind = edge.dep.kind
            if kind not in ("reuse", "whole static", "static", "runtime static", "shared", "sanitizer"):
                continue
            build = self.build(edge.module, edge.variant)
            if kind == "reuse":
                result.objects += build.reused
            elif kind in ("shared", "sanitizer"):
                if edge.late:
                    result.late_shared.append(build.output)
                elif kind == "sanitizer":
                    result.early_shared.append(build.output)
                else:
                    result.shared.append(build.output)
                    shared.append(edge)
            elif edge.module.type.startswith("rust_"):
                result.rust.append(build)
                if kind == "whole static":
                    result.exported_rust.append(build)
            else:
                result.rust += build.rust
                result.exported_rust += build.rust
                result.hashed |= self.resolver.properties(
                    edge.module, edge.variant.target).bool("inject_bssl_hash")
                if kind == "whole static":
                    result.whole_static.append(build.output)
                    if build.objects:
                        result.whole_objects += build.objects
                    else:
                        result.archives.append(build.output)
                    result.archives += build.archives
                elif edge.late:
                    result.late_static.append(build.output)
                else:
                    static.append(edge)
        for dep in self.resolver.deps(module, variant):
            if dep.kind not in ("object", "crt"):
                continue
            found, resolved = self.resolver.resolve(module, variant, dep)
            if found is None:
                continue
            files = result.objects if dep.kind == "object" else (
                result.crt_begin if dep.name.startswith("crtbegin") else result.crt_end)
            files.append(self.build(found, resolved).output)
        # See orderStaticModuleDeps()
        orders = [self.build(e.module, e.variant).order for e in static + shared]
        result.order = Order([], orders)
        wanted = {self.build(e.module, e.variant).output for e in static}
        result.static = [path for path in result.order.flatten() if path in wanted]
        for name in ("whole_objects", "archives", "objects"):
            setattr(result, name, unique(getattr(result, name)))
        for name in ("rust", "exported_rust"):
            setattr(result, name, list({b.output: b for b in getattr(result, name)}.values()))
        return result

    # ---- Compiling -----------------------------------------------------------

    def _generated(self, module: TreeModule, properties: Properties, variant: CcVariant, path: Source) -> str:
        """The file to compile for a source file, which may be generated from it."""
        base, extension = os.path.splitext(path)
        gen_dir = self.flags.gen_dir
        if extension in GENERATED:
            directory, extension = GENERATED[extension]
            return gen_dir(module, variant, directory, self._in_tree(base) + extension)
        relative = os.path.splitext(path.relative)[0]
        if extension == ".proto":
            proto = properties.group("proto")
            infix = "grpc.pb" if proto.string("plugin") == "protoc-gen-grpc-cpp-plugin" else "pb"
            suffix = f".{infix}.c" if proto.string("type").startswith("nanopb") else f".{infix}.cc"
            if proto.bool("canonical_path_from_root", True):
                relative = self._in_tree(base)
            return gen_dir(module, variant, "proto", relative + suffix)
        if extension == ".aidl":
            return gen_dir(module, variant, "aidl", relative + ".cpp")
        if extension == ".sysprop":
            return gen_dir(module, variant, "sysprop", path.relative + ".cpp")
        return path

    @staticmethod
    def _in_tree(path: str) -> str:
        return path.removeprefix(OUT)

    def _compile(self, module: TreeModule, properties: Properties, variant: CcVariant, build: Build) -> List[str]:
        """Add the actions that compile the module's own files. Returns the object files."""
        flags = self.flags
        if self._is_stub(module, properties, variant):
            return self._objects(module, variant, build, "", [flags.gen_dir(module, variant, "stub.c")])
        if module.type == "artless_denylist" and properties.string("symbol_file"):
            return self._objects(module, variant, build, "", [flags.gen_dir(module, variant, "stub.c")])
        if module.type in HEADER_TYPES:
            return []
        sources = [self._generated(module, properties, variant, p) for p in unique(flags.sources(module, variant))]
        if module.type in GENERATED_TYPES and not flags._reuses(module, variant):
            sources += self._library_sources(module, properties, variant)
        for name in properties.group("aidl").strings("libs"):
            sources += self._aidl_library(module, variant, name)
        objects = self._objects(module, variant, build, "", sources)
        build.reused = objects
        if variant.link:
            group = properties.group(variant.link)
            extra = unique(flags.expand(module, variant, group.strings("srcs"), []))
            objects = objects + self._objects(module, variant, build, f"{variant.link}_library", extra)
        return objects

    def _library_sources(self, module: TreeModule, properties: Properties, variant: CcVariant) -> List[str]:
        """What libraries consist of that are made from a declaration."""
        if module.type == "cc_aconfig_library":
            found = next((e for e in self.resolver.deps(module, variant) if e.kind == "aconfig"), None)
            declarations = self.resolver.find(found.name, module) if found else None
            if declarations is None:
                return []
            package = self.resolver.properties(declarations, variant.target).string("package")
            return [self.flags.gen_dir(module, variant, package.replace(".", "_") + ".cc")]
        name = properties.string("basename") or f"statslog_{properties.string('atoms_module')}"
        return [self.flags.gen_dir(module, variant, name + ".cpp")]

    def _aidl_library(self, module: TreeModule, variant: CcVariant, name: str) -> List[str]:
        library = self.resolver.find(name, module)
        if library is None or self.flags._reuses(module, variant):
            return []
        theirs = self.resolver.properties(library, variant.target)
        root = os.path.normpath(os.path.join(library.path, theirs.string("strip_import_prefix")))
        return [self.flags.gen_dir(module, variant, "aidl_library", os.path.splitext(os.path.relpath(p, root))[0] + ".cpp")
                for p in self.flags.expand(library, variant, theirs.strings("srcs"), [])]

    def _objects(self, module: TreeModule, variant: CcVariant, build: Build, directory: str,
                 sources: List[str]) -> List[str]:
        """See transformSourceToObj()."""
        result = []
        for path in sources:
            base, extension = os.path.splitext(path)
            if extension == ".o":
                result.append(path)
                continue
            if extension == ".rs":
                continue
            rule = "yasm" if extension == ".asm" else "cc"
            if extension == ".s" and "-xassembler-with-cpp" not in self.resolver.properties(
                    module, variant.target).strings("asflags"):
                rule = "ccNoDeps"
            out = self.flags.out_dir(module, variant, "obj", directory, self._in_tree(base) + ".o")
            build.actions.append(Action(rule, [out], [path], {"language": language(path) or "yasm"}))
            result.append(out)
        return result

    # ---- Linking -------------------------------------------------------------

    def _link_object(self, module, properties, variant, build: Build, objects: List[str]):
        name = module.name.removesuffix(".o") + ".o"
        output = self.flags.out_dir(module, variant, name)
        if properties.bool("crt") and variant.sdk and not variant.apex and not properties.bool("exclude_from_ndk_sysroot"):
            output = self.flags.ndk_file(module, variant, name)
        build.output = output
        prefix = properties.string("prefix_symbols")
        if len(objects) == 1 and not properties.string("linker_script"):
            if prefix:
                build.actions.append(Action("prefixSymbols", [output], objects, {"prefix": prefix}))
            else:
                build.actions.append(Action("Cp", [output], objects))
            return
        linked = self.flags.out_dir(module, variant, "addrsig", name)
        if prefix:
            unprefixed = self.flags.out_dir(module, variant, "unprefixed", name)
            build.actions.append(Action("prefixSymbols", [output], [unprefixed], {"prefix": prefix}))
            output = unprefixed
        build.actions.append(Action("partialLd", [linked], objects))
        build.actions.append(Action("noAddrSig", [output], [linked]))

    def _link_static(self, module, properties, variant, build: Build, inputs: Inputs, objects: List[str]):
        build.objects = inputs.whole_objects + objects
        build.archives = inputs.archives
        archives = list(inputs.archives)
        if properties.bool("force_rust_staticlib") and inputs.rust:
            archives.append(self._rust_library(module, variant, build, inputs))
        name = self.flags.library_name(module, properties, variant) + ".a"
        build.output = output = self.flags.out_dir(module, variant, name)
        if properties.bool("use_version_lib"):
            output = self._add_version(module, properties, variant, build, output, name)
        build.actions.append(Action("arWithLibs", [output], build.objects + archives, {"arLibs": " ".join(archives)})
                             if archives else Action("ar", [output], build.objects))
        build.order = Order([build.output], [inputs.order])
        build.rust = inputs.exported_rust

    def _link_shared(self, module, properties, variant, build: Build, inputs: Inputs, objects: List[str]):
        flags = self.flags
        name = flags.library_name(module, properties, variant) + ".so"
        output = flags.out_dir(module, variant, "before_final_validations", name)
        build.output = flags.out_dir(module, variant, name)
        build.actions.append(Action("Cp", [build.output], [output]))
        build.toc = f"{output}.toc"
        build.actions.append(Action("toc", [build.toc], [output]))
        if not self._is_stub(module, properties, variant):
            output = self._strip(module, properties, variant, build, output, name)
            output = self._inject_hash(module, properties, variant, build, inputs, output, name)
            if properties.bool("use_version_lib"):
                output = self._add_version(module, properties, variant, build, output, name)
        self._link(module, variant, build, inputs, objects, output, False)
        for edge in self.resolver.deps(module, variant):
            if edge.kind == "own static":
                found, resolved = self.resolver.resolve(module, variant, edge)
                build.order = self.build(found, resolved).order

    def _link_binary(self, module, properties, variant, build: Build, inputs: Inputs, objects: List[str]):
        name = (properties.string("stem") or module.name) + properties.string("suffix")
        build.output = output = self.flags.out_dir(module, variant, name)
        output = self._strip(module, properties, variant, build, output, name)
        prefix = properties.string("prefix_symbols")
        if prefix:
            unprefixed = self.flags.out_dir(module, variant, "unprefixed", name)
            build.actions.append(Action("prefixSymbols", [output], [unprefixed], {"prefix": prefix}))
            output = unprefixed
        output = self._inject_hash(module, properties, variant, build, inputs, output, name)
        if properties.bool("use_version_lib"):
            output = self._add_version(module, properties, variant, build, output, name)
        if properties.bool("static_executable"):
            inputs.early_shared, inputs.shared, inputs.late_shared = [], [], []
        self._link(module, variant, build, inputs, objects, output, True)
        if variant.target.lfi:
            self._sandbox(module, variant, build, output)

    def _sandbox(self, module, variant, build: Build, program: str):
        """See transformToLFISandboxedSources()."""
        flags, name = self.flags, f"{module.name}_box"
        verified = flags.gen_dir(module, variant, "lfi_bind_gendir", "lfi_verify.stamp")
        header = flags.gen_dir(module, variant, "lfi_bind_includedir", f"{name}.h")
        build.actions.append(Action("lfiVerify", [verified], [program]))
        build.actions.append(Action("lfiBind", [*flags.lfi_sources(module, variant), header], [program], {"name": name}))

    def _link(self, module, variant, build: Build, inputs: Inputs, objects: List[str], output: str, binary: bool):
        """See transformObjToDynamicBinary()."""
        whole, static = list(inputs.whole_static), list(inputs.static)
        if inputs.rust:
            # A library passes on all of a library in Rust that is in whole_static_libs
            all_of_it = not binary and any(
                e.dep.kind == "whole static" and e.module.type.startswith("rust_")
                for e in self.flags.edges(module, variant))
            (whole if all_of_it else static).append(self._rust_library(module, variant, build, inputs))
        libraries = ["-Wl,--whole-archive", *whole, "-Wl,--no-whole-archive"] if whole else []
        libraries += static
        late = inputs.late_static
        libraries += ["-Wl,--start-group", *late, "-Wl,--end-group"] if late and binary else late
        libraries += inputs.early_shared + inputs.shared + inputs.late_shared
        build.actions.append(Action("ld", [output], objects, {
            "crtBegin": " ".join(inputs.crt_begin), "crtEnd": " ".join(inputs.crt_end),
            "libFlags": " ".join(libraries)}))

    def _rust_library(self, module, variant, build: Build, inputs: Inputs) -> str:
        """Libraries in Rust are linked as one. See GenerateRustStaticlib()."""
        output = self.flags.out_dir(module, variant, "generated_rust_staticlib", "librustlibs.a")
        build.actions += self._rust_archive(module, variant, inputs.rust, output)
        return output

    def _rust_build(self, module: TreeModule, variant: CcVariant) -> Build:
        """See rust_actions.py."""
        return Build()

    def _rust_archive(self, module: TreeModule, variant: CcVariant, libraries: List[Build], output: str) -> List[Action]:
        return []

    def _strip(self, module, properties, variant, build: Build, output: str, name: str,
               source: Optional[str] = None) -> str:
        """Returns the name of the file before its symbols are removed. See NeedsStrip()."""
        strip = properties.group("strip")
        forced = any(strip.bool(n) for n in ("all", "keep_symbols", "keep_symbols_and_debug_frame"))
        if strip.bool("none") or not forced and not variant.target.is_device:
            return source or output
        if strip.bool("keep_symbols"):
            args = " --keep-symbols"
        elif strip.bool("keep_symbols_and_debug_frame"):
            args = " --keep-symbols-and-debug-frame"
        elif strip.strings("keep_symbols_list"):
            args = " -k " + ",".join(strip.strings("keep_symbols_list"))
        else:
            args = "" if strip.bool("all") else " --keep-mini-debug-info"
        if "mini" not in args:
            args = " --add-gnu-debuglink" + args
        unstripped = source or self.flags.out_dir(module, variant, "unstripped", name)
        build.actions.append(Action("strip", [output], [unstripped], {"args": args}))
        return unstripped

    def _inject_hash(self, module, properties, variant, build: Build, inputs: Inputs, output: str, name: str) -> str:
        if not properties.bool("inject_bssl_hash") and not inputs.hashed:
            return output
        unhashed = self.flags.out_dir(module, variant, "unhashed", name)
        build.actions.append(Action("injectCryptoHash", [output], [unhashed]))
        return unhashed

    def _add_version(self, module, properties, variant, build: Build, output: str, name: str) -> str:
        """The build number goes into the file. On a device this is only for what is published separately."""
        if variant.target.is_device:
            return output
        unversioned = self.flags.out_dir(module, variant, "unversioned", name)
        build.actions.append(Action("injectVersionSymbol", [output], [unversioned]))
        return unversioned

    # ---- Prebuilts -----------------------------------------------------------

    def _prebuilt(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Build:
        flags = self.flags
        build = Build()
        groups = [properties] + ([properties.group(variant.link)] if variant.link else [])
        names = [n for g in groups for n in g.strings("srcs") + g.group("sanitized").group("none").strings("srcs")]
        source = next(iter(flags.expand(module, variant, names, [])), "")
        if module.type in PREBUILT_OBJECT_TYPES:
            build.output = flags.out_dir(module, variant, self.resolver.tree.output_name(module) + ".o")
            build.actions.append(Action("CpExecutable", [build.output], [source]))
        elif module.type in HEADER_TYPES:
            build.output = flags.out_dir(module, variant, self.resolver.tree.output_name(module) + ".a")
            build.actions.append(Action("ar", [build.output], []))
        elif not source:
            return build
        elif module.type in BINARY_TYPES:
            name = (properties.string("stem") or module.name.removeprefix("prebuilt_")) + properties.string("suffix")
            self._copy(module, properties, variant, build, source, name)
        else:
            library = flags.library_name(module, properties, variant)
            prefix = properties.string("prefix_symbols")
            if prefix:
                prefixed = flags.out_dir(module, variant, "prefixed", os.path.relpath(source, module.path))
                build.actions.append(Action("prefixSymbols", [prefixed], [source], {"prefix": prefix}))
                source = prefixed
            if variant.link == "static":
                build.output = source
                build.order = Order([source], [])
            else:
                self._copy(module, properties, variant, build, source, library + ".so")
                build.toc = build.output + ".toc"
                build.actions.append(Action("toc", [build.toc], [build.output]))
        return build

    def _copy(self, module, properties, variant, build: Build, source: str, name: str):
        stripped = self.flags.out_dir(module, variant, "stripped", name)
        before = len(build.actions)
        if variant.target.is_device or module.type not in BINARY_TYPES:
            self._strip(module, properties, variant, build, stripped, name, source)
        build.output = self.flags.out_dir(module, variant, name)
        build.actions.append(Action(
            "CpExecutable", [build.output], [stripped if len(build.actions) > before else source]))
