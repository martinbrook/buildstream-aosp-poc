"""The options that Soong gives to the compiler and the linker for a variant of a C or C++ module.

This follows the functions compilerFlags(), linkerFlags() and flags() in build/soong/cc, in the order of
GenerateAndroidBuildActions(). Paths are relative to the top of the tree, as in Soong, and generated files are
where Soong puts them, below out/soong/.intermediates. "check commands" compares this with a Soong build.
"""

import functools
import os
import re
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, Iterable, List, NamedTuple, Optional, Set, Tuple

from .cc_deps import (BINARY_TYPES, BUILTINS, CC_TYPES, HEADER_TYPES, OBJECT_TYPES, TEST_LIBRARY_TYPES, TEST_TYPES,
                      CcVariant, Dep, _has_optimizations, _is_llndk, _is_public_stub, _Lists,
                      native_api_level)
from .java_deps import JAVA_TYPES
from .other_deps import GENRULE_TYPES, OtherResolver
from .properties import Properties
from .rust_deps import SOURCE_TYPES
from .soong_flags import go_string_list, go_variant_flags
from .tree import TreeModule
from .variants import Target

# Libraries that generate their only source file and a header
# Of what is the same for all architectures
NO_VARIANT = CcVariant(Target("", ""))
BPF_TYPES = {"bpf", "libbpf_prog"}
GENERATED_TYPES = {
    "cc_aconfig_library", "cc_atomslog_library", "cc_atomslog_library_shared", "cc_atomslog_library_static"}

INTERMEDIATES = "out/soong/.intermediates"
FUTURE_API_LEVEL = "10000"

GLOBAL_INCLUDE_DIRS = [
    "system/core/include", "system/logging/liblog/include", "system/media/audio/include",
    "hardware/libhardware/include", "hardware/libhardware_legacy/include", "hardware/ril/include",
    "frameworks/native/include", "frameworks/native/opengl/include", "frameworks/av/include"]
STUB_CFLAGS = [
    "-Wno-incompatible-library-redeclaration", "-Wno-incomplete-setjmp-declaration", "-Wno-builtin-requires-header",
    "-Wno-invalid-noreturn", "-Wall", "-Werror", "-fno-unwind-tables"]
UNDEFINED = ["bool", "integer-divide-by-zero", "object-size", "return", "returns-nonnull-attribute", "shift-exponent",
             "unreachable", "vla-bound"]

NOT_THIRD_PARTY = re.compile(r"vendor/[^/]*google[^/]*/|hardware/(google|interfaces|libhardware[^/]*|ril)/")

# The names of architectures in the paths of the compiler
CLANG_ARCHES = {"arm64": "aarch64", "x86": "i386"}
TRIPLES = {"arm64": "aarch64-linux-android", "x86_64": "x86_64-linux-android", "x86": "i686-linux-android",
           "arm": "armv7a-linux-androideabi"}
HOST_TRIPLES = {"x86_64": "x86_64-linux-gnu", "x86": "i686-linux-gnu"}


class Source(str):
    """A path that knows how the module that lists it calls it: Rel() in Soong. Some generated files are named so."""

    relative: str

    def __new__(cls, path: str, relative: str):
        result = super().__new__(cls, path)
        result.relative = relative
        return result


class Dir(NamedTuple):
    """An include directory. Soong takes two for different ones if they are not named alike, relative to their modules."""

    path: str
    relative: str = ""


@dataclass
class Exports:
    """What a library passes on to those that use it."""

    dirs: List[Dir] = field(default_factory=list)
    system_dirs: List[Dir] = field(default_factory=list)
    flags: List[str] = field(default_factory=list)

    def add(self, other: "Exports"):
        self.dirs += other.dirs
        self.system_dirs += other.system_dirs
        self.flags += other.flags

    def unique(self) -> "Exports":
        return Exports(*(list(dict.fromkeys(v)) for v in (self.dirs, self.system_dirs, self.flags)))


@dataclass
class Group:
    common: List[str] = field(default_factory=list)
    c: List[str] = field(default_factory=list)  # for C and C++
    conly: List[str] = field(default_factory=list)
    cpp: List[str] = field(default_factory=list)
    asm: List[str] = field(default_factory=list)
    yasm: List[str] = field(default_factory=list)  # for .asm files
    ld: List[str] = field(default_factory=list)


@dataclass
class Flags:
    glob: Group = field(default_factory=Group)
    local: Group = field(default_factory=Group)
    system: List[str] = field(default_factory=list)
    no_override: List[str] = field(default_factory=list)
    extra_libs: List[str] = field(default_factory=list)

    def compile(self, language: str) -> List[str]:
        """The options for "c", "c++", "asm" or "yasm": see transformSourceToObj()."""
        ours, theirs = self.glob, self.local
        if language == "yasm":
            return ours.yasm + theirs.yasm
        if language == "asm":
            return ours.common + ours.asm + theirs.common + theirs.asm + self.system
        own = ("conly", "cpp")[language == "c++"]
        return (ours.common + ours.c + getattr(ours, own) + theirs.common + theirs.c + getattr(theirs, own)
                + self.system + self.no_override)

    def link(self) -> List[str]:
        return self.glob.ld + self.local.ld


class Defaults:
    """The options that are in Soong itself, read from its sources."""

    def __init__(self, soong_dir: str, release_flags: Dict[str, object], page_size: str = "4096",
                 page_size_macro: bool = True):
        self._sources: Dict[str, str] = {}
        self._directory = soong_dir
        flags = {name: self._list("global.go", name) for name in (
            "commonGlobalCflags", "commonGlobalConlyflags", "commonGlobalAsflags", "deviceGlobalCflags",
            "commonGlobalLdflags", "deviceGlobalCppflags", "deviceGlobalLdflags", "hostGlobalCflags",
            "hostGlobalCppflags", "commonGlobalCppflags", "noOverrideGlobalCflags", "noOverride64GlobalCflags",
            "extraTestsCflags", "noOverrideTestsGlobalCflags", "extraExternalCflags", "noOverrideExternalGlobalCflags")}
        flags["deviceGlobalLdflags"] += flags["commonGlobalLdflags"]
        flags["commonGlobalCflags"] += [
            "-fdebug-prefix-map=/proc/self/cwd=", "-ftrivial-auto-var-init=zero", "-g"]
        if release_flags.get("RELEASE_LIBCXX_HARDENING_MODE") == "FAST":
            flags["commonGlobalCppflags"].append("-D_LIBCPP_HARDENING_MODE=_LIBCPP_HARDENING_MODE_FAST")
        if release_flags.get("RELEASE_SOONG_FNO_COMMON_FOR_3P_CODE") is not True:
            flags["noOverrideExternalGlobalCflags"].append("-fcommon")
        self.flags = flags
        constants = self._source("global.go")
        self.clang_version = str(release_flags.get("RELEASE_BUILD_CLANG_VERSION") or self._constant(
            constants, "ClangDefaultVersion"))
        self.cpp_std = str(release_flags.get("RELEASE_BUILD_CPP_STD_VERSION") or self._constant(
            constants, "CppDefaultStdVersion"))
        self.c_std = self._constant(constants, "CStdVersion")
        self.experimental_c_std = self._constant(constants, "ExperimentalCStdVersion")
        self.experimental_cpp_std = self._constant(constants, "ExperimentalCppStdVersion")
        self.unknown = set(self._strings("clang.go", r"var ClangUnknownCflags = sorted\(\[\]string\{(.*?)\n\}\)"))
        self.page_size = page_size
        self.page_size_macro = page_size_macro
        self._targets: Dict[Target, Dict[str, List[str]]] = {}

    @property
    def clang_dir(self) -> str:
        return f"prebuilts/clang/host/linux-x86/{self.clang_version}"

    def _source(self, name: str) -> str:
        if name not in self._sources:
            directory = os.path.join(self._directory, "android" if name == "arch_list.go" else "cc/config")
            with open(os.path.join(directory, name), encoding="utf-8") as f:
                self._sources[name] = f.read()
        return self._sources[name]

    def _list(self, file: str, name: str) -> List[str]:
        return go_string_list(self._source(file), name)

    @staticmethod
    def _constant(source: str, name: str) -> str:
        return re.search(r'^\s*%s\s*=\s*"([^"]*)"' % name, source, re.MULTILINE)[1]

    def _strings(self, file: str, pattern: str) -> List[str]:
        match = re.search(pattern, self._source(file), re.DOTALL)
        return re.findall(r'"([^"]*)"', re.sub(r"//.*", "", match[1])) if match else []

    def features(self, target: Target) -> List[str]:
        """What the processors of an architecture variant can do."""
        variant = "".join(target.variants[:1])
        section = {"x86_64": "X86_64", "arm64": "Arm64", "x86": "X86", "arm": "Arm"}[target.arch]
        block = re.search(r"var androidArchFeatureMap = .*?\n\t%s: \{(.*?)\n\t\}," % section, self._source("arch_list.go"), re.DOTALL)
        entry = re.search(r'"%s":\s*\{(.*?)\}' % re.escape(variant), block[1], re.DOTALL) if block and variant else None
        return re.findall(r'"([^"]*)"', entry[1]) if entry else []

    def target(self, target: Target) -> Dict[str, List[str]]:
        """The options for a toolchain: "cflags", "ldflags" and those that come later, as "late"."""
        if target not in self._targets:
            self._targets[target] = self._device(target) if target.is_device else self._host(target)
        return self._targets[target]

    def _device(self, target: Target) -> Dict[str, List[str]]:
        if target.lfi:
            # See arm64_lfi_device.go: the same for all processors
            result = self._device(Target(target.os, target.arch, arch_variation=f"{target.arch}_armv8-a-branchprot_cortex-a53"))
            return {**result, "cflags": result["cflags"] + ["-mno-outline-atomics"]}
        file, arch = f"{target.arch}_device.go", target.arch
        source = self._source(file)
        late = ["-m64"] if arch == "x86_64" else []
        for variant in target.variants:
            late += go_variant_flags(source, variant)
        for feature in self.features(target):
            found = re.search(r'"%s":\s*(?:\[\]string)?\{\s*("-m[^}]*)\}' % feature, source)
            late += re.findall(r'"([^"]*)"', found[1]) if found else []
        macro = "-D__BIONIC_DEPRECATED_PAGE_SIZE_MACRO" if self.page_size_macro else "-D__BIONIC_NO_PAGE_SIZE_MACRO"
        ldflags = self._list(file, f"{arch}Ldflags") + [f"-Wl,-z,max-page-size={self.page_size}"]
        late_ld = {"x86_64": ["-m64"], "arm64": ldflags}.get(arch, [])
        if arch == "arm64" and "cortex-a53" in target.variants:
            late_ld = late_ld + ["-Wl,--fix-cortex-a53-843419"]
        if "branchprot" in self.features(target):
            late_ld = late_ld + ["-Wl,-z,bti-report=error"]
        return {
            "cflags": self._list(file, f"{arch}Cflags") + [macro], "ldflags": ldflags, "late": late, "late ld": late_ld}

    @property
    def glibc_root(self) -> str:
        return "prebuilts/gcc/linux-x86/host/" + re.search(
            r"host/(x86_64-linux-glibc[^\"]*)", self._source("x86_linux_host.go"))[1]

    def host_options(self, name: str) -> List[str]:
        return [f.replace("${LinuxGlibcRoot}", self.glibc_root) for f in self._list("x86_linux_host.go", name)]

    def _host(self, target: Target) -> Dict[str, List[str]]:
        values = self.host_options
        bits = "-m64" if target.is_64_bit else "-m32"
        return {
            "cflags": ["-Wa,--noexecstack", "-fPIC", "-fno-omit-frame-pointer", "-U_FORTIFY_SOURCE",
                       "-D_FORTIFY_SOURCE=3", "-fstack-protector", "-fstack-protector-strong"]
            + values("linuxX8664Cflags" if target.is_64_bit else "linuxX86Cflags") + values("linuxGlibcCflags"),
            "ldflags": values("linuxLdflags") + [bits] + values("linuxGlibcLdflags"),
            "late": [], "late ld": [],
        }


@dataclass(frozen=True)
class Edge:
    """A dependency that adds options, with the variant that it refers to."""

    dep: Dep
    module: TreeModule
    variant: CcVariant
    reexport: bool = False
    late: bool = False  # after the others when linking


def shell_escape(flag: str) -> str:
    """See proptools.ShellEscape(). Spaces are kept, as in "-include file"."""
    if re.fullmatch(r"[\w@%+=:,./-]*|[\w+=,./ -]*", flag, re.ASCII):
        return flag
    return "'" + flag.replace("'", "'\\''") + "'"


def is_third_party(path: str) -> bool:
    """For a directory without a slash at the end, so that hardware/ril is one but hardware/ril/include is not."""
    return path.startswith(("external/", "vendor/", "hardware/")) and not NOT_THIRD_PARTY.match(path)


def last_unique(names: Iterable[str]) -> List[str]:
    return list(reversed(dict.fromkeys(reversed(list(names)))))


def source_variant(variant: CcVariant) -> CcVariant:
    """The one that generates the sources of a library in Rust."""
    return replace(variant, rust="source", link="", std="", afdo="", lto="")


class CcFlags:
    """Works out options for the modules of a tree."""

    def __init__(self, resolver: OtherResolver, defaults: Defaults):
        self.resolver = resolver
        self.defaults = defaults
        self.settings = resolver.settings
        self._exports: Dict[Tuple[int, CcVariant], Exports] = {}
        self._edges: Dict[Tuple[int, CcVariant], List[Edge]] = {}
        self._sources: Dict[Tuple[int, CcVariant], List[str]] = {}
        # Finds the files of a Java module with a tag like ".jar": see java_actions.py
        self.java_outputs: Optional[Callable[[TreeModule, CcVariant, str], List[str]]] = None
        # The same for modules of other types: see sepolicy.py
        self.file_types: Dict[str, Callable[[TreeModule, CcVariant, str], List[str]]] = {}
        self._globs: Dict[str, List[str]] = {}

    # ---- Files ---------------------------------------------------------------

    def out_dir(self, module: TreeModule, variant: CcVariant, *parts: str) -> str:
        """Where a module puts its files."""
        name = self.resolver.tree.output_name(module)
        return os.path.normpath(os.path.join(INTERMEDIATES, module.path, name, variant.name, *parts))

    def ndk_file(self, module: TreeModule, variant: CcVariant, name: str) -> str:
        """Where the NDK has a file for the API level of a variant."""
        triple = {"arm64": "aarch64-linux-android", "arm": "arm-linux-androideabi", "x86": "i686-linux-android"}.get(
            variant.target.arch, f"{variant.target.arch}-linux-android")
        return f"out/soong/ndk/sysroot/usr/lib/{triple}/{variant.version}/{name}"

    def gen_dir(self, module: TreeModule, variant: CcVariant, *parts: str) -> str:
        """Where a module puts what it generates."""
        return self.out_dir(module, variant, "gen", *parts)

    def _paths(self, module: TreeModule, names: Iterable[str]) -> List[str]:
        return [os.path.normpath(os.path.join(module.path, name)) for name in names if not name.startswith(":")]

    def _dirs(self, module: TreeModule, names: Iterable[str]) -> List[Dir]:
        """Those of a property. As in PathsForModuleSrc(), none is listed twice."""
        return list(dict.fromkeys(
            Dir(os.path.normpath(os.path.join(module.path, name)), os.path.normpath(name)) for name in names))

    def glob(self, pattern: str) -> List[str]:
        if pattern not in self._globs:
            self._globs[pattern] = self.settings.files(pattern) if re.search(r"[*?\[]", pattern) else [pattern]
        return self._globs[pattern]

    def expand(self, module: TreeModule, variant: CcVariant, names: List[str], excluded: List[str]) -> List[str]:
        """The files that a list like srcs stands for, each once. See PathsForModuleSrc()."""
        left_out = {p for name in excluded for p in self._expand_name(module, variant, name)}
        return list(dict.fromkeys(
            p for name in names for p in self._expand_name(module, variant, name) if p not in left_out))

    def _expand_name(self, module: TreeModule, variant: CcVariant, name: str) -> List[str]:
        match = re.match(r"((?://[^:]*)?):([^:{}]+)(?:\{(.*)\})?$", name)
        if match is None:
            return [Source(p, os.path.relpath(p, module.path))
                    for p in self.glob(os.path.normpath(os.path.join(module.path, name)))]
        found, resolved = self.resolver.resolve(
            module, variant, Dep("source", f"{match[1]}:{match[2]}" if match[1] else match[2]))
        if found is None:
            return []
        if self.java_outputs is not None and found.type in JAVA_TYPES | {"aconfig_declarations_group"}:
            return self.java_outputs(found, resolved, match[3] or "")
        if found.type in self.file_types:
            return self.file_types[found.type](found, resolved, match[3] or "")
        if found.type == "xsd_config" and (match[3] == "java" or module.type in JAVA_TYPES | {"filegroup"}):
            return [self.xsd_srcjar(found)]
        if found.type == "java_system_features_srcs" and match[3] == ".proguardFlagsFiles":
            return [Source(self.gen_dir(found, resolved, "proguard.options"), "proguard.options")]
        key = (id(found), resolved)
        if key not in self._sources:
            self._sources[key] = []  # for those that name themselves
            self._sources[key] = self.outputs(found, resolved)
        return self._sources[key]

    @functools.cached_property
    def device_common(self) -> CcVariant:
        """For properties such as "device_common_srcs", which can be of a module for the build machine."""
        return CcVariant(self.resolver.common_target(device=True))

    @functools.cached_property
    def device_first(self) -> CcVariant:
        """The same for the first architecture of the device."""
        return CcVariant(next(t for t in self.resolver.targets if t.is_device and not t.native_bridge))

    def outputs(self, module: TreeModule, variant: CcVariant) -> List[str]:
        properties = self.resolver.properties(module, variant.target)
        if module.type == "filegroup":
            root = os.path.join(module.path, properties.string("path"))
            return [Source(p, os.path.relpath(p, root) if properties.string("path") else p.relative) for p in
                    self.expand(module, variant, properties.strings("srcs"), properties.strings("exclude_srcs"))
                    + self.expand(module, self.device_first, properties.strings("device_first_srcs"), [])
                    + self.expand(module, self.device_common, properties.strings("device_common_srcs"), [])]
        if module.type == "cc_preprocess_no_configuration":
            source, = self.expand(module, variant, properties.strings("srcs"), [])
            return [Source(self.out_dir(module, variant, os.path.basename(source)), os.path.basename(source))]
        if module.type == "gen_notice":
            name = properties.string("stem", module.name) + properties.string("suffix")
            return [Source(self.out_dir(module, variant, name), name)]
        if module.type == "gensrcs":
            names = [self._output_name(properties, p) for p in
                     self.expand(module, variant, properties.strings("srcs"), properties.strings("exclude_srcs"))]
            return [Source(self.gen_dir(module, variant, "gensrcs", name), name) for name in names]
        if module.type in GENRULE_TYPES:
            return [Source(self.gen_dir(module, variant, name), name) for name in properties.strings("out")]
        if module.type in BPF_TYPES:
            extension = ".o" if module.type == "bpf" else ".bpf"
            place = ["obj"] if module.type != "bpf" or properties.bool("btf", True) else ["obj", "unstripped"]
            names = [os.path.splitext(p.removeprefix("out/soong/"))[0] + extension
                     for p in self.expand(module, variant, properties.strings("srcs"), [])]
            return [Source(self.out_dir(module, variant, *place, n), os.path.basename(n)) for n in names]
        if module.type in SOURCE_TYPES:
            return self.rust_sources(module, variant)
        if module.type in OBJECT_TYPES:
            name = module.name.removesuffix(".o") + ".o"
            return [Source(self.out_dir(module, variant, name), name)]
        if module.type == "aidl_gen_rule":
            extension = {"java": ".java", "rust": ".rs"}.get(properties.string("lang"), ".cpp")
            names = [os.path.splitext(p.relative)[0] + extension for p in
                     self.aidl_sources(module, properties.strings("srcs"), properties.string("aidl_root"))[0]]
            return [Source(self.gen_dir(module, NO_VARIANT, n), n) for n in names]
        if module.type == "hidl_gen_rule":
            return [Source(self.gen_dir(module, NO_VARIANT, n), n) for n in properties.strings("outputs")]
        if module.type == "sysprop_java_gen_rule":
            names = [os.path.splitext(p)[0] + ".srcjar" for p in
                     self.expand(module, variant, properties.strings("srcs"), [])]
            return [Source(self.gen_dir(module, variant, "sysprop", n), n) for n in names]
        if module.type == "java_system_features_srcs":
            name = properties.string("full_class_name").rpartition(".")[2] + ".java"
            return [Source(self.gen_dir(module, variant, name), name)]
        if module.type == "aidl_interfaces_metadata":
            return [Source(self.out_dir(module, NO_VARIANT, "aidl_metadata.json"), "aidl_metadata.json")]
        if module.type == "target_fs_config_gen_filegroup":
            return [Source(p, p) for p in self.settings.variables.get("TargetFSConfigGen") or [
                self.gen_dir(module, NO_VARIANT, "empty")]]
        if module.type == "xsd_config":
            return self.xsd_outputs(module, properties)
        if module.type in ("llvm_tblgen", "clang_tblgen"):
            return [Source(self.gen_dir(module, NO_VARIANT, n), n) for n in properties.strings("outs")]
        return []

    @staticmethod
    def _output_name(properties: Properties, path: Source) -> str:
        """Of a gensrcs module, for a source file."""
        extension = properties.string("output_extension")
        template = properties.string("output") or (f"$(in:fullpath/base).{extension}" if extension else "$(in)")
        base = os.path.splitext(path)[0]
        for name, value in (("in", path), ("in:base", os.path.basename(base)), ("in:fullpath/base", base),
                            ("in:relpath/base", os.path.splitext(path.relative)[0])):
            template = template.replace(f"$({name})", value)
        return template

    def rust_sources(self, module: TreeModule, variant: CcVariant) -> List[str]:
        """The files that a module with a "source" variant generates, the root of the crate first."""
        properties = self.resolver.properties(module, variant.target)
        variant = source_variant(variant)
        kind, stem = module.type, properties.string("source_stem")
        if kind == "rust_aconfig_library":
            names = ["gen/src/lib.rs"]
        elif kind.startswith("rust_protobuf"):
            files = [self.expand(module, variant, properties.strings(n), []) for n in ("protos", "grpc_protos")]
            protos, services = ([os.path.basename(p).removesuffix(".proto") for p in paths] for paths in files)
            names = [f"mod_{stem}.rs"] + [f"{n}.rs" for n in protos]
            names += [n for name in services for n in (f"{name}.rs", f"{name}_grpc.rs")]
        elif kind == "sysprop_rust_library":
            files = self.expand(module, variant, properties.strings("sysprop_srcs"), [])
            names = ["src/lib.rs"] + [
                f"src/{os.path.basename(p).removesuffix('.sysprop').lower()}/mod.rs" for p in files]
        elif kind.startswith("rust_bindgen"):
            names = [f"{stem}.rs"] + ([f"{stem}.c"] if properties.bool("handle_static_inline") else [])
        else:
            names = [f"{stem}.rs"]
        return [Source(self.out_dir(module, variant, name), name) for name in names]

    def aidl_sources(self, module: TreeModule, names: List[str], root: str) -> Tuple[List[Source], List[str]]:
        """The files with their names in packages, and the directories that these start in. See getPaths()."""
        top = os.path.normpath(os.path.join(module.path, root))
        sources: List[Source] = []
        for name in names:
            for path in self.expand(module, NO_VARIANT, [name], []):
                sources.append(path if name.startswith(":") else Source(path, os.path.relpath(path, top)))
        directories = dict.fromkeys(p.removesuffix(p.relative).rstrip("/") for p in sources if p.endswith(".aidl"))
        return sources, [d for d in directories if d]

    def xsd_outputs(self, module: TreeModule, properties: Properties, directory: str = "",
                    extension: str = ".cpp") -> List[Source]:
        stem = properties.string("package_name").replace(".", "_")
        names = [f"{stem}_enums"] if properties.bool("enums_only") else [stem] if properties.bool("parser_only") else [
            stem, f"{stem}_enums"]
        names = [directory + n + extension for n in names]
        return [Source(self.gen_dir(module, NO_VARIANT, "cpp", n), n) for n in names]

    def xsd_srcjar(self, module: TreeModule) -> Source:
        """The Java sources of an xsd_config."""
        package = self.resolver.properties(module, self.device_common.target).string("package_name")
        name = f"{package.replace('.', '_')}_xsdcgen.srcjar"
        return Source(self.gen_dir(module, NO_VARIANT, "java", name), name)

    def sources(self, module: TreeModule, variant: CcVariant) -> List[str]:
        """The files to compile, or to generate those from, without the ones of only static or shared libraries."""
        properties = self.resolver.properties(module, variant.target)
        if self._reuses(module, variant):
            return []
        image = properties.target(variant.image) if variant.image else Properties.empty()
        result = self.expand(module, variant, properties.strings("srcs") + image.strings("srcs"),
                             properties.strings("exclude_srcs") + image.strings("exclude_srcs"))
        for edge in self.edges(module, variant):
            if edge.dep.kind == "generated" and edge.dep.name in properties.strings("generated_sources") \
                    and edge.dep.name not in image.strings("exclude_generated_sources"):
                result += self.outputs(edge.module, edge.variant)
            elif edge.dep.kind == "lfi":
                result += [Source(p, os.path.basename(p)) for p in self.lfi_sources(edge.module, edge.variant)]
        return result

    def lfi_sources(self, module: TreeModule, variant: CcVariant) -> List[str]:
        """What a library that contains a program in a sandbox compiles for it. The header is elsewhere."""
        return [self.gen_dir(module, variant, "lfi_bind_gendir", n) for n in ("init.c", "trampolines.S")]

    def _reuses(self, module: TreeModule, variant: CcVariant) -> bool:
        """Whether a shared library consists of the object files of the static one."""
        return any(edge.dep.kind == "reuse" for edge in self.edges(module, variant))

    def _compiles(self, module: TreeModule, variant: CcVariant) -> bool:
        """Whether it has sources for both variants of a library."""
        if self._reuses(module, variant):
            return False
        return bool(self._extensions(module, variant)) or bool(
            self.resolver.properties(module, variant.target).strings("generated_sources"))

    def _extensions(self, module: TreeModule, variant: CcVariant) -> Set[str]:
        """Those of the source files, also of files that do not exist here."""
        if module.type in GENERATED_TYPES:
            return {".cc"}
        properties = self.resolver.properties(module, variant.target)
        if self._reuses(module, variant):  # then Soong only looks at the names in srcs
            return {os.path.splitext(name)[1] for name in properties.strings("srcs")}
        return {os.path.splitext(p)[1] for p in self.sources(module, variant) + properties.strings("srcs")}

    # ---- What other modules add ----------------------------------------------

    def edges(self, module: TreeModule, variant: CcVariant) -> List[Edge]:
        """What a module depends on for its options, in the order of DepsMutator()."""
        key = (id(module), variant)
        if key not in self._edges:
            self._edges[key] = self._find_edges(module, variant)
        return self._edges[key]

    def _find_edges(self, module: TreeModule, variant: CcVariant) -> List[Edge]:
        resolver = self.resolver
        properties = resolver.properties(module, variant.target)
        lists = resolver._lists(module, properties, variant) if module.type in CC_TYPES else None
        # Soong uses the last of those that are named more than once
        order: Dict[Tuple[int, str], int] = {}
        if lists is not None:
            for rank, names in ((1, lists.headers), (2, lists.whole_static), (3, lists.static), (4, lists.shared),
                                (5, lists.late_static), (6, lists.late_shared)):
                for name in last_unique(names):
                    order[rank, name.partition("#")[0]] = len(order)
        reexported = self._reexported(module, properties, variant)
        excluded = properties.target("apex" if variant.apex else "non_apex")
        excluded = {*excluded.strings("exclude_shared_libs"), *excluded.strings("exclude_static_libs")}
        found = []
        for index, dep in enumerate(resolver.deps(module, variant)):
            if dep.kind in ("shared", "static") and dep.name in excluded:
                continue
            reexport = False
            if dep.kind == "reuse":
                rank, reexport = 0, not variant.version
            elif dep.kind == "header":
                rank, reexport = 1, dep.name in reexported or module.type == "ndk_library" \
                    or _is_public_stub(properties, variant)
            elif dep.kind == "whole static":
                rank, reexport = 2, True
            elif dep.kind == "static":
                rank = 3 if (3, dep.name) in order else 5
                reexport = dep.name in reexported
                named = properties.strings("static_libs") + properties.group(variant.link).strings("static_libs")
                if dep.name == "libunwind" and dep.name not in named and not self._uses_sdk(properties, variant) \
                        and not (module.type in BINARY_TYPES and properties.bool("static_executable")) \
                        and int(self._apex_level(variant)) > 29:
                    continue  # it is part of the platform since then
            elif dep.kind == "shared":
                if dep.name.endswith(".ndk"):
                    rank = 8
                else:
                    rank = 4 if (4, dep.name) in order else 6
                    reexport = dep.name in reexported
            elif dep.kind == "generated":
                rank = 7
                reexport = dep.name in reexported
            elif dep.kind == "aidl":
                rank = 9
            elif dep.kind == "lfi":
                rank = 12
            elif dep.kind == "sanitizer":
                rank = 11
            elif dep.kind == "runtime static":
                rank = 10
            else:
                continue
            other, resolved = resolver.resolve(module, variant, dep)
            if other is None:
                continue
            if rank in (4, 6, 11) and not dep.version and not dep.implementation:
                resolved = self._stubs(module, properties, variant, other, resolved)
            ranks = [rank]
            if rank == 3 and (5, dep.name) in order:
                ranks.append(5)  # a static program has the C library on its own and in the group at the end
            found += [(r, order.get((r, dep.name), index), Edge(dep, other, resolved, reexport, r in (5, 6))) for r in ranks]
        return [edge for _, _, edge in sorted(found, key=lambda e: e[:2])]

    def stubs_of(self, module: TreeModule, variant: CcVariant, other: TreeModule, resolved: CcVariant) -> CcVariant:
        """The variant of a shared library that another one uses."""
        return self._stubs(module, self.resolver.properties(module, variant.target), variant, other, resolved)

    def _stubs(self, module: TreeModule, properties: Properties, variant: CcVariant, other: TreeModule,
               resolved: CcVariant) -> CcVariant:
        """The variant to link with, which may be that with the stubs: see ShouldUseStubForApex()."""
        versions = self.resolver.stub_versions(other, resolved) if other.type in CC_TYPES else []
        if not versions:
            return resolved
        if not variant.apex or variant.apex.endswith("_p"):  # those that use the APIs of the platform
            theirs = self.resolver.properties(other, resolved.target)
            available = theirs.strings("apex_available") + theirs.group("shared").strings("apex_available")
            if not available or "//apex_available:platform" in available or properties.bool("bootstrap"):
                return resolved
        return replace(resolved.unsanitized, version=versions[-1], apex="", sabi=False)

    def _reexported(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Set[str]:
        groups = [properties] + ([properties.group(variant.link)] if variant.link else [])
        result = {name.partition("#")[0] for group in groups for kind in ("shared", "static", "header")
                  for name in group.strings(f"export_{kind}_lib_headers")}
        result |= set(properties.strings("export_generated_headers"))
        result |= set(self.resolver._imported(module, properties))
        proto = _Lists()
        self.resolver._add_proto(proto, properties, self._uses_sdk(properties, variant))
        return result | set(proto.shared + proto.static)

    def exports(self, module: TreeModule, variant: CcVariant) -> Exports:
        key = (id(module), variant)
        if key not in self._exports:
            self._exports[key] = Exports()  # for those that depend on themselves
            self._exports[key] = self._find_exports(module, variant).unique()
        return self._exports[key]

    def _find_exports(self, module: TreeModule, variant: CcVariant) -> Exports:
        kind = module.type
        properties = self.resolver.properties(module, variant.target)
        if kind in GENRULE_TYPES:
            names = properties.strings("export_include_dirs")
            sub = ["gensrcs"] if kind == "gensrcs" else []
            if names:
                return Exports([Dir(self.gen_dir(module, variant, *parts), name and os.path.normpath(name)) for name in names
                                for parts in ((*sub, module.path, name), (*sub, name))])
            return Exports([Dir(self.gen_dir(module, variant, *sub))])
        if kind == "aidl_gen_rule":
            return Exports([Dir(self.gen_dir(module, variant, "include"))])
        if kind == "xsd_config":
            return Exports([Dir(self.gen_dir(module, variant, "cpp", "include"))])
        if kind == "hidl_gen_rule":
            return Exports([Dir(self.gen_dir(module, variant))])
        if kind.startswith("rust_"):
            result = Exports(self._dirs(module, properties.strings("include_dirs") + properties.strings(
                "export_include_dirs")))
            for name in properties.strings("export_header_lib_headers"):
                header = Dep("header", name)
                found, resolved = self.resolver.resolve(module, variant, header)
                if found is not None:
                    result.add(self.exports(found, resolved))
            return result
        if kind == "aidl_library":
            return Exports()
        if kind not in CC_TYPES | {"ndk_library"}:
            return Exports([Dir(self.gen_dir(module, variant))])

        dirs = self._own_exports(module, properties, variant)
        system_dirs = self._dirs(module, properties.strings("export_system_include_dirs"))
        llndk = properties.group("llndk")
        if _is_llndk(properties, variant):
            if llndk.map.get("override_export_include_dirs") is not None:
                dirs = self._dirs(module, llndk.strings("override_export_include_dirs"))
            if llndk.bool("export_headers_as_system"):
                dirs, system_dirs = [], system_dirs + dirs
        elif _is_public_stub(properties, variant):
            public = properties.group("vendor_public_library")
            if public.map.get("override_export_include_dirs") is not None:
                dirs = self._dirs(module, public.strings("override_export_include_dirs"))
        result = Exports(dirs, system_dirs)
        reexported = Exports()
        for edge in self.edges(module, variant):
            if edge.dep.kind == "lfi":
                continue
            if edge.reexport:
                reexported.add(self.exports(edge.module, edge.variant))
        result.add(reexported.unique())
        result.dirs += [Dir(self.gen_dir(e.module, e.variant, "lfi_bind_includedir"))
                        for e in self.edges(module, variant) if e.dep.kind == "lfi"]
        if kind in GENERATED_TYPES:
            result.dirs.append(Dir(self.gen_dir(module, variant, "include")))
        extensions = self._extensions(module, variant) if kind not in HEADER_TYPES else set()
        if properties.group("aidl").bool("export_aidl_headers"):
            result.dirs += map(Dir, self._aidl_dirs(module, properties, variant, extensions))
        if properties.group("proto").bool("export_proto_headers") and ".proto" in extensions:
            result.dirs += map(Dir, self._proto_dirs(module, properties, variant))
        if ".sysprop" in extensions:
            sysprop = properties.group("sysprop").optional_bool("platform")
            public = sysprop is not None and variant.target.is_device and (
                properties.bool("product_specific") or sysprop and variant.image == "vendor")
            result.dirs.append(Dir(self.gen_dir(module, variant, "sysprop/public" if public else "sysprop", "include")))
        if kind == "kernel_headers" and variant.target.is_device:
            result.system_dirs += map(Dir, self.settings.kernel_headers)
        if variant.version and kind in CC_TYPES - OBJECT_TYPES - {"ndk_library"}:
            name = re.sub(r"[^a-zA-Z0-9_]", "_", module.name).upper()
            level = FUTURE_API_LEVEL if not variant.version.isdigit() else variant.version
            result.flags.append(f"-D__{name}_API__={level}")
        return result

    def _own_exports(self, module: TreeModule, properties: Properties, variant: CcVariant) -> List[Dir]:
        names = properties.strings("export_include_dirs")
        if variant.image in ("vendor", "product"):
            image = properties.target(variant.image)
            if image.map.get("override_export_include_dirs") is not None:
                names = image.strings("override_export_include_dirs")
        return self._dirs(module, names) + [Dir(d) for d in self._clang_dirs(module, variant.target)]

    def _clang_dirs(self, module: TreeModule, target: Target) -> List[str]:
        """What the load hooks in prebuilts/clang/host/linux-x86/soong add."""
        if not module.type.startswith(("llvm_prebuilt_library", "ndk_prebuilt_")):
            return []
        clang = self.defaults.clang_dir
        if module.name in ("libclang-cpp_host", "libsimpleperf_readelf"):
            return [f"{clang}/include"]
        if module.name in ("ndk_libc++_shared", "ndk_libc++_static"):
            kind = "ndk"
        elif module.name in ("libc++", "libc++_static", "libc++_static_noexcept"):
            kind = "platform"
        elif module.name == "libFuzzer":
            return [f"{clang}/prebuilt_include/llvm/lib/Fuzzer"]
        else:
            return []
        arch = CLANG_ARCHES.get(target.arch, target.arch)
        if target.is_device:
            return [f"{clang}/android_libc++/{kind}/{arch}/include/c++/v1", f"{clang}/include/c++/v1"]
        return [f"{clang}/include/{arch}-unknown-linux-gnu/c++/v1", f"{clang}/include/c++/v1"]

    def _aidl_dirs(self, module, properties, variant, extensions) -> List[str]:
        names = (["aidl"] if ".aidl" in extensions else []) + (
            ["aidl_library"] if properties.group("aidl").strings("libs") else [])
        return [self.gen_dir(module, variant, name) for name in names]

    def _proto_dirs(self, module, properties, variant) -> List[str]:
        proto = self.gen_dir(module, variant, "proto")
        from_root = properties.group("proto").bool("canonical_path_from_root", True)
        return ([os.path.join(proto, module.path)] if from_root else []) + [proto]

    # ---- Options ---------------------------------------------------------------

    def _uses_sdk(self, properties: Properties, variant: CcVariant) -> bool:
        return variant.sdk or self.resolver._uses_sdk(properties, variant)

    @staticmethod
    def _apex_level(variant: CcVariant) -> str:
        match = re.match(r"apex(\d+)", variant.apex)
        return match[1] if match else FUTURE_API_LEVEL

    def min_sdk_version(self, module: TreeModule, properties: Properties, variant: CcVariant) -> str:
        """See MinSdkVersion() in cc.go."""
        sdk_version = properties.string("sdk_version") if self._uses_sdk(properties, variant) else ""
        crt = module.type in OBJECT_TYPES and properties.bool("crt")
        if crt and variant.sdk:
            return variant.version
        version = properties.string("min_sdk_version")
        if version == "apex_inherit" and variant.apex:
            version = self._apex_level(variant)
            version = "current" if version == FUTURE_API_LEVEL else version
        if version in ("apex_inherit", ""):
            version = sdk_version
        if variant.image in ("vendor", "product") and version in ("", "current"):
            version = self.settings.platform_sdk_version_full.partition(".")[0]
        if crt:
            version = self._apex_level(variant) if variant.apex else FUTURE_API_LEVEL
        if sdk_version.isdigit() and version.isdigit() and int(sdk_version) < int(version):
            return sdk_version
        return version

    def triple(self, module: TreeModule, properties: Properties, variant: CcVariant) -> str:
        target = variant.target
        if not target.is_device:
            return HOST_TRIPLES[target.arch]
        if target.lfi:
            return "aarch64_lfi-unknown-linux-android30"
        version = self.min_sdk_version(module, properties, variant)
        level = native_api_level(version) if version not in ("", "current") else FUTURE_API_LEVEL
        return TRIPLES[target.arch] + (level.partition(".")[0] if level[0].isdigit() else FUTURE_API_LEVEL)

    def flags(self, module: TreeModule, variant: CcVariant) -> Flags:
        properties = self.resolver.properties(module, variant.target)
        flags = Flags()
        inherited = Exports()
        stubs = module.type == "ndk_library" or _is_public_stub(properties, variant) or (
            bool(variant.version) and module.type not in OBJECT_TYPES)
        ld_flags = []
        for edge in self.edges(module, variant):
            if edge.dep.kind in ("reuse", "aidl", "lfi"):
                continue
            inherited.add(self.exports(edge.module, edge.variant))
            if not stubs and (edge.dep.kind == "runtime static" or edge.dep.name == BUILTINS):
                ld_flags.append("-Wl,--exclude-libs=" + os.path.basename(
                    self.resolver.properties(edge.module, variant.target).strings("srcs")[0]))
        inherited = inherited.unique()
        if module.type in GENERATED_TYPES:
            inherited.dirs.append(Dir(self.gen_dir(module, variant, "include")))

        self._compiler_flags(module, properties, variant, flags)
        if module.type not in OBJECT_TYPES | BINARY_TYPES | {"ndk_library"}:
            if _is_llndk(properties, variant):
                flags.local = Group()
        if stubs:
            for name in ("common", "c"):
                values = getattr(flags.local, name)
                setattr(flags.local, name, [f for f in values if not f.startswith("-include ")])
            flags.glob.c += STUB_CFLAGS
            if "-fvisibility=hidden" in flags.local.c:
                flags.local.c.append("-fvisibility=default")
        self._linker_flags(module, properties, variant, flags, stubs)
        self._stl_flags(module, properties, variant, flags, stubs)
        if not stubs:
            self._sanitizer_flags(module, properties, variant, flags)
        if _has_optimizations(module) and module.type != "ndk_library":
            self._optimization_flags(module, properties, variant, flags)
        for name in ("c", "cpp", "conly"):
            setattr(flags.local, name, [f for f in getattr(flags.local, name) if f not in ILLEGAL])
        flags.local.common += (inherited.flags + [f"-I{d.path}" for d in inherited.dirs]
                               + [f"-isystem {d.path}" for d in inherited.system_dirs])
        flags.local.ld += ld_flags
        if module.type in BINARY_TYPES and variant.target.is_device and not properties.bool("static_executable"):
            linker = properties.string("dynamic_linker") or "/system/bin/" + (
                "bootstrap/" if properties.bool("bootstrap") and variant.image not in (
                    "recovery", "ramdisk", "vendor_ramdisk", "ota_recovery_ramdisk") else ""
            ) + ("linker64" if variant.target.is_64_bit else "linker")
            flags.local.ld.append(f"-Wl,-dynamic-linker,{linker}")
        if module.type == "artless_denylist" and properties.string("symbol_file"):
            if "-fvisibility=hidden" in flags.local.c:
                flags.local.c.append("-fvisibility=default")
            flags.local.conly.append("-fno-builtin")
        if stubs:
            flags.local.conly.append("-fno-builtin")
            unversioned = properties.group("llndk").bool("unversioned") if _is_llndk(properties, variant) else (
                not variant.version and properties.group("vendor_public_library").bool("unversioned"))
            if module.type == "ndk_library":
                until = native_api_level(properties.string("unversioned_until", "minimum"))
                unversioned = variant.version.isdigit() and (not until.isdigit() or int(variant.version) < int(until))
            if not unversioned:
                flags.local.ld.append(f"-Wl,--version-script,{self.gen_dir(module, variant, 'stub.map')}")
        return flags

    def rust_stub(self, module: TreeModule, variant: CcVariant, name: str) -> Flags:
        """For a library in Rust with only its symbols: see getApiStubsCcFlags() in rust/library.go."""
        properties, toolchain = self.resolver.properties(module, variant.target), self.defaults.target(variant.target)
        triple = "-target " + self.triple(module, properties, variant)
        flags = Flags()
        flags.glob.ld = [*self.defaults.flags["deviceGlobalLdflags"], "-Wl,--no-undefined", *toolchain["ldflags"],
                         *toolchain["late ld"], "-nostdlib", "-Wl,--gc-sections", "-shared", f"-Wl,-soname,{name}", triple]
        flags.glob.c = ["-fPIC", *STUB_CFLAGS, triple]
        flags.local.conly = ["-fno-builtin"]
        return flags

    def _compiler_flags(self, module: TreeModule, properties: Properties, variant: CcVariant, flags: Flags):
        target, path, defaults = variant.target, module.path, self.defaults.flags
        ours, own = flags.glob, flags.local
        toolchain = self.defaults.target(target)
        hod = "device" if target.is_device else "host"
        use_sdk = self._uses_sdk(properties, variant)
        in_vendor_or_product = variant.image in ("vendor", "product")
        extensions = self._extensions(module, variant) if module.type != "ndk_library" else set()
        is_test = module.type in TEST_TYPES | TEST_LIBRARY_TYPES

        # Include directories
        if module.type not in BINARY_TYPES | OBJECT_TYPES:
            own.common += [f"-I{d.path}" for d in self._own_exports(module, properties, variant)]
        own.common += [f"-I{d.path}" for d in self._dirs(module, properties.strings("local_include_dirs"))]
        own.common += [f"-I{os.path.normpath(d)}" for d in properties.strings("include_dirs")]
        if properties.bool("include_build_directory", True):
            own.common.append(f"-I{path or '.'}")
        includes = list(own.common)
        if not target.is_device or not (use_sdk or in_vendor_or_product):
            flags.system += [f"-I{d}" for d in GLOBAL_INCLUDE_DIRS]
        if use_sdk:
            flags.system.append("--sysroot out/soong/ndk/sysroot")
        elif target.is_device:
            ours.common.append("-nostdlibinc")

        # What it is for
        if in_vendor_or_product:
            ours.common += ["-D__ANDROID_VNDK__", f"-D__ANDROID_{variant.image.upper()}__",
                            f"-D__ANDROID_VENDOR_API__={self.settings.vendor_api_level}"]
        if variant.image in ("recovery", "ota_recovery_ramdisk"):
            ours.common.append("-D__ANDROID_RECOVERY__")
        if variant.image in ("recovery", "ramdisk", "vendor_ramdisk", "ota_recovery_ramdisk"):
            ours.common.append("-D__ANDROID_RAMDISK__")
        if variant.apex:
            ours.common.append("-D__ANDROID_APEX__")
            if target.arch == "arm64":
                ours.c += ["-fstack-protector-strong", "-mbranch-protection=standard"]
                ours.c += ["-mstack-protector-guard=global"] if target.lfi else []
        if target.native_bridge:
            ours.common.append("-D__ANDROID_NATIVE_BRIDGE__")

        # The options of the module
        unknown = self.defaults.unknown
        cflags = [shell_escape(f) for f in properties.strings("cflags") if f not in unknown]
        if properties.bool("clang_verify"):
            cflags += ["-Xclang", "-verify"]
        own.c = cflags
        own.cpp = [shell_escape(f) for f in properties.strings("cppflags") if f not in unknown]
        own.conly = [shell_escape(f) for f in properties.strings("conlyflags") if f not in unknown]
        own.asm = [shell_escape(f) for f in properties.strings("asflags")]
        exported = 0 if module.type in BINARY_TYPES | OBJECT_TYPES else len(self._own_exports(module, properties, variant))
        own.yasm = includes[:exported] + own.asm + includes[exported:]
        ours.yasm = {"x86_64": ["-f elf64 -m amd64"], "x86": ["-f elf32 -m x86"]}.get(target.arch, [])

        triple = "-target " + self.triple(module, properties, variant)
        ours.c.append(triple)
        ours.asm.append(triple)
        ours.ld.append(triple)
        bpf = properties.bool("bpf_target")
        ours.common += [] if bpf else toolchain["cflags"]
        ours.common += defaults["commonGlobalCflags"] + defaults[f"{hod}GlobalCflags"]
        if is_test:
            ours.common += defaults["extraTestsCflags"]
        if is_third_party(path):
            ours.common += defaults["extraExternalCflags"]
        ours.common += [] if bpf else toolchain["late"]
        ours.conly += defaults["commonGlobalConlyflags"]
        ours.cpp += defaults["commonGlobalCppflags"] + defaults[f"{hod}GlobalCppflags"]
        ours.asm += defaults["commonGlobalAsflags"]
        own.cpp.append("-frtti" if properties.bool("rtti") else "-fno-rtti")

        c_std = properties.string("c_std") or self.defaults.c_std
        cpp_std = properties.string("cpp_std") or self.defaults.cpp_std
        c_std = {"experimental": self.defaults.experimental_c_std}.get(c_std, c_std)
        cpp_std = {"experimental": self.defaults.experimental_cpp_std}.get(cpp_std, cpp_std)
        if not properties.bool("gnu_extensions", True):
            c_std, cpp_std = c_std.replace("gnu", "c"), cpp_std.replace("gnu", "c")
        own.conly.insert(0, f"-std={c_std}")
        own.cpp.insert(0, f"-std={cpp_std}")

        image = {"ota_recovery_ramdisk": ["ota_recovery_ramdisk"]}.get(variant.image, [variant.image])
        if variant.image == "ota_recovery_ramdisk":
            own.c.append("-DOTA_RECOVERY")
            if properties.target("ota_recovery_ramdisk").map.get("cflags") is None:
                image = ["recovery"]
        for name in image:
            own.c += [shell_escape(f) for f in properties.target(name).strings("cflags")] if name else []
        if not use_sdk:
            own.c += [shell_escape(f) for f in properties.target("platform").strings("cflags")]
        if not path.startswith("external/"):
            ours.c.append("-DANDROID_STRICT")

        # Generated files
        if ".proto" in extensions:
            own.c.append("-DGOOGLE_PROTOBUF_NO_RTTI")
            own.common += [f"-I{d}" for d in self._proto_dirs(module, properties, variant)]
        if extensions & {".y", ".yy"}:
            own.common.append(f"-I{self.gen_dir(module, variant, 'yacc', path)}")
        own.common += [f"-I{d}" for d in self._aidl_dirs(module, properties, variant, extensions)]
        if ".sysprop" in extensions:
            own.common.append(f"-I{self.gen_dir(module, variant, 'sysprop', 'include')}")

        both = own.c + own.cpp
        if self._compiles(module, variant) and "-Wno-error" not in both and "-Werror" not in both \
                and not (path + "/").startswith(("device/", "vendor/")):
            own.c.insert(0, "-Werror")
        if properties.bool("openmp"):
            own.c.append("-fopenmp")
        if properties.bool("optimize_for_size"):
            own.c.append("-Oz")
            if target.arch == "arm64":
                own.ld += ["-Wl,-mllvm,-enable-ml-inliner=release", "-Wl,-mllvm,-ml-inliner-model-selector=arm64-mixed"]
        if path.startswith(("vendor/", "hardware/")):
            own.c.append("-DDO_NOT_CHECK_MANUAL_BINDER_INTERFACES")

        flags.no_override += defaults["noOverrideGlobalCflags"]
        if target.is_64_bit:
            flags.no_override += defaults["noOverride64GlobalCflags"]
        if is_test:
            flags.no_override += defaults["noOverrideTestsGlobalCflags"]
        if is_third_party(path):
            flags.no_override += defaults["noOverrideExternalGlobalCflags"]

    def _linker_flags(self, module: TreeModule, properties: Properties, variant: CcVariant, flags: Flags, stubs: bool):
        target, ours, own = variant.target, flags.glob, flags.local
        toolchain = self.defaults.target(target)
        if module.type in OBJECT_TYPES:
            ours.ld += toolchain["late ld"]
            script = properties.string("linker_script")
            if script:
                own.ld += [f"-Wl,-T,{p}" for p in self._expand_name(module, variant, script)]
            return
        ours.ld += self.defaults.flags["deviceGlobalLdflags" if target.is_device else "commonGlobalLdflags"]
        if not properties.bool("allow_undefined_symbols"):
            ours.ld.append("-Wl,--no-undefined")
        ours.ld += toolchain["ldflags"]
        if not target.is_device:
            ours.ld += ["-ldl", "-lpthread", "-lm", "-lrt"]
            if variant.link != "static":
                directory = "lib64" if target.is_64_bit else "lib"
                ours.ld += [f"-Wl,-rpath,\\$ORIGIN/{d}" for d in (
                    "", directory, f"../{directory}", f"../../{directory}", f"../../../{directory}")]
            own.ld += properties.strings("host_ldlibs")
        ours.ld += toolchain["late ld"]
        own.ld += [shell_escape(f) for f in properties.strings("ldflags")]
        if not properties.bool("pack_relocations", True):
            ours.ld.append("-Wl,--pack-dyn-relocs=none")
        elif target.is_device:
            version = self.min_sdk_version(module, properties, variant)
            level = native_api_level(version) if version not in ("", "current") else FUTURE_API_LEVEL
            level = int(level.partition(".")[0]) if level[0].isdigit() else int(FUTURE_API_LEVEL)
            if level >= 30:
                ours.ld.append("-Wl,--pack-dyn-relocs=android+relr")
            elif level >= 28:
                ours.ld += ["-Wl,--pack-dyn-relocs=android+relr", "-Wl,--use-android-relr-tags"]
            elif level >= 23:
                ours.ld.append("-Wl,--pack-dyn-relocs=android")
        if not stubs:
            self._linker_scripts(module, properties, variant, own)

        if module.type in BINARY_TYPES:
            static = properties.bool("static_executable")
            if not target.is_device and not static:
                ours.ld.append("-pie")
            ours.c.append("-fPIE")
            if target.lfi:
                ours.ld += ["-static-pie", "-Wl,--export-dynamic", "-nostdlib",
                            "-Wl,--dynamic-linker=PLACEHOLDER_TO_WORK_AROUND_CLANG_BUG"]
            elif target.is_device:
                ours.ld += (["-static"] if "-shared" not in own.ld else []) + ["-nostdlib", "-Bstatic", "-Wl,--gc-sections"] \
                    if static else ["-pie", "-nostdlib", "-Bdynamic", "-Wl,--gc-sections", "-Wl,-z,nocopyreloc"]
            elif static:
                ours.ld.append("-static")
            if module.type in TEST_TYPES:
                self._test_flags(properties, target, own)
            return
        ours.c.append("-fPIC")
        if variant.link == "shared":
            ours.ld += ["-nostdlib", "-Wl,--gc-sections"] if target.is_device else []
            ours.ld += ["-shared", f"-Wl,-soname,{self.library_name(module, properties, variant)}.so"]
        if variant.link:
            own.c += properties.group(variant.link).strings("cflags")
        if module.type in TEST_LIBRARY_TYPES:
            self._test_flags(properties, target, own)

    @staticmethod
    def _test_flags(properties: Properties, target: Target, own: Group):
        if properties.bool("gtest", True):
            own.c += ["-DGTEST_HAS_STD_STRING"] + (
                ["-DGTEST_OS_LINUX_ANDROID"] if target.is_device else ["-O0", "-g", "-DGTEST_OS_LINUX"])

    def _linker_scripts(self, module: TreeModule, properties: Properties, variant: CcVariant, own: Group):
        script = properties.string("version_script")
        if variant.image in ("vendor", "product"):
            script = properties.target(variant.image).string("version_script") or script
        if script:
            own.ld += [f"-Wl,--version-script,{p}" for p in self._expand_name(module, variant, script)]
            if variant.cfi:
                own.ld.append("-Wl,--version-script,build/soong/cc/config/cfi_exports.map")
        if properties.string("dynamic_list"):
            own.ld += [f"-Wl,--dynamic-list,{p}" for p in self._paths(module, [properties.string("dynamic_list")])]
        own.ld += [f"-Wl,--script,{p}" for name in properties.strings("linker_scripts")
                   for p in self._expand_name(module, variant, name)]

    def library_name(self, module: TreeModule, properties: Properties, variant: CcVariant) -> str:
        """See getLibName()."""
        name = properties.string("stem") or module.name
        if module.type == "ndk_library":
            name = module.name.removesuffix(".ndk")
        suffix = ""
        if variant.image in ("vendor", "product"):
            suffix = properties.target(variant.image).string("suffix")
        name += suffix or properties.string("suffix")
        if not variant.target.is_device and properties.bool("unique_host_soname") and not name.endswith("-host"):
            name += "-host"
        return name

    def _stl_flags(self, module: TreeModule, properties: Properties, variant: CcVariant, flags: Flags, stubs: bool):
        """See cc/stl.go."""
        name = properties.string("stl", "none" if module.type in HEADER_TYPES else "")
        name = {"c++_shared": "libc++", "c++_static": "libc++_static"}.get(name, name)
        if stubs:
            name = "none"
        if name == "none":
            name = ""
        elif self._uses_sdk(properties, variant):
            if name == "libc++_static":
                flags.local.ld += ["-Wl,--exclude-libs,libc++_static.a", "-Wl,--exclude-libs,libc++abi.a"]
            return
        elif name in ("", "system"):
            name = "libc++_static" if variant.link == "static" or properties.bool("static_executable") \
                and module.type in BINARY_TYPES else "libc++"
        if name == "libc++_static":
            flags.local.ld += ["-Wl,--exclude-libs,libc++_static.a", "-Wl,--exclude-libs,libc++demangle.a"]
        if not variant.target.is_bionic:
            flags.local.cpp.append("-nostdinc++")
            flags.extra_libs.append("-nostdlib++")

    def _sanitizer_flags(self, module: TreeModule, properties: Properties, variant: CcVariant, flags: Flags):
        """See cc/sanitize.go. Those that do not work on x86_64, or are for tests only, are left out."""
        sanitize, own, device = properties.group("sanitize"), flags.local, variant.target.is_device
        if sanitize.bool("never") or self._uses_sdk(properties, variant) or variant.target.lfi:
            return
        diag = sanitize.group("diag")
        all_undefined = sanitize.bool("all_undefined")
        undefined = sanitize.bool("undefined") and not all_undefined
        misc, overflow = sanitize.strings("misc_undefined"), sanitize.bool("integer_overflow")
        names = ["undefined"] if all_undefined else (UNDEFINED if undefined else []) + misc
        names = names + ["hwaddress"] * variant.hwasan + ["cfi"] * variant.cfi
        if overflow:
            names += ["unsigned-integer-overflow", "signed-integer-overflow"]
        names += ["shadow-call-stack"] * variant.scs
        blocklist = [f"-fsanitize-ignorelist={p}" for p in self._paths(module, [sanitize.string("blocklist")])] \
            if sanitize.string("blocklist") else []
        memtag = self.resolver.memtag_heap(module, properties, variant) if module.type in BINARY_TYPES else ""
        if memtag:
            names.append("memtag-heap")
        if not names:
            # Soong counts those that only another variant has as well
            if sanitize.bool("cfi") or any(self.resolver._asks_for(n, module, properties, variant) for n in ("scs", "hwasan")) or self.resolver.ubsan_runtimes(
                    module, variant, self.resolver.static_deps(module, variant))[1]:
                own.c += blocklist
            return
        diag_names = (["undefined"] if diag.bool("undefined") else []) + diag.strings("misc_undefined")
        diag_cfi = variant.cfi and diag.bool("cfi")
        diag_names += ["cfi"] if diag_cfi else []
        diag_overflow = diag.bool("integer_overflow")
        diag_names += ["unsigned-integer-overflow", "signed-integer-overflow"] if overflow and diag_overflow else []

        static_binary = module.type in BINARY_TYPES and properties.bool("static_executable")
        if variant.hwasan:
            if module.type in BINARY_TYPES:
                raise NotImplementedError("a program with HWASan")
            own.c += ["-fno-omit-frame-pointer", "-Wno-frame-larger-than=", "-fsanitize-hwaddress-abi=platform"]
            for option in HWASAN_OPTIONS:
                own.c += ["-mllvm", option]
                own.ld.append(f"-Wl,-mllvm,{option}")
        if variant.cfi:
            cross = [] if static_binary else ["-fsanitize-cfi-cross-dso"]
            own.c += ["-flto", *cross, "-fsanitize-ignorelist=external/compiler-rt/lib/cfi/cfi_blocklist.txt"]
            own.asm += ["-flto", "-fvisibility=default"]
            if sanitize.group("config").bool("cfi_assembly_support"):
                own.c.append("-fno-sanitize-cfi-canonical-jump-tables")
            if "-fvisibility=hidden" not in own.c:
                own.c.append("-fvisibility=default")
            own.ld += ["-flto", *cross, "-fsanitize=cfi", "-Wl,-plugin-opt,O1"]
        if memtag:
            own.ld.append(f"-fsanitize-memtag-mode={memtag}")
        if overflow:
            own.c.append("-fsanitize-ignorelist=build/soong/cc/config/integer_overflow_blocklist.txt")
        argument = "-fsanitize=" + ",".join(names)
        for values in (own.c, own.asm, own.ld):
            values.append(argument)
        if device:
            own.ld.append("-fno-sanitize-link-runtime")
        else:
            flags.glob.ld = [f for f in flags.glob.ld if f != "-Wl,--no-undefined"]
            own.c.append("-fno-sanitize=vptr,function")
        own.c.append("-fsanitize-trap=all" if device else "-fno-sanitize-recover=all")
        if not (diag_overflow or diag.bool("undefined") or diag.strings("misc_undefined") or diag_cfi) \
                and not variant.hwasan and (overflow or misc or undefined or all_undefined):
            own.c += ["-fsanitize-minimal-runtime", "-fno-sanitize-trap=integer,undefined",
                      "-fno-sanitize-recover=integer,undefined"]
        disabled = []
        for name in ("implicit-integer-sign-change", "unsigned-shift-base"):
            if not any(f"sanitize={name}" in f for f in own.c) \
                    and (
                        "-fsanitize-minimal-runtime" in own.c  # Soong has it in one string with "=integer,undefined"
                        or any(f.startswith("-fsanitize") and "integer" in f for f in own.c)):
                disabled.append(f"-fno-sanitize={name}")
        own.c += disabled
        if diag_names:
            own.c.append("-fno-sanitize-trap=" + ",".join(diag_names))
        for group, name, option in ((sanitize, "recover", "-fsanitize-recover="),
                                    (diag, "no_recover", "-fno-sanitize-recover=")):
            if group.strings(name):
                own.c.append(option + ",".join(group.strings(name)))
        own.c += blocklist

    def _optimization_flags(self, module: TreeModule, properties: Properties, variant: CcVariant, flags: Flags):
        """See cc/lto.go and cc/afdo.go."""
        own = flags.local
        profiled = variant.target.is_device and (properties.bool("afdo") or bool(variant.afdo))
        profile, incomplete = self._profile(module, variant) if profiled else ("", False)
        if self.resolver._outgoing_lto(module, properties, variant) == "lto-thin" and not variant.cfi:
            lto = ["-flto=thin", "-fsplit-lto-unit"]
            if properties.bool("whole_program_vtables"):
                lto.append("-fwhole-program-vtables")
            own.c += lto
            own.asm += lto
            own.ld += lto + ([] if not properties.bool("lto_O0") else ["-Wl,--lto-O0"])
            own.ld.append(f"-Wl,-plugin-opt,-import-instr-limit={40 if profile else 5}")
            if variant.target.arch == "arm64" and not variant.target.lfi and not properties.bool("optimize_for_size"):
                own.ld.append("-Wl,-mllvm,-regalloc-enable-advisor=release")
        if profiled:
            own.c[:0] = ["-mllvm", "-improved-fs-discriminator=true", "-mllvm", "-enable-fs-discriminator=true",
                         "-funique-internal-linkage-names", "-fdebug-info-for-profiling"]
            own.ld[:0] = ["-Wl,-mllvm,-improved-fs-discriminator=true", "-Wl,-mllvm,-enable-fs-discriminator=true"]
        if profile:
            use = [f"-fprofile-sample-use={profile}", "-fsample-profile-use-profi",
                   "-fno-profile-sample-accurate" if incomplete else "-fprofile-sample-accurate"]
            own.c[:0] = ["-mllvm", "--salvage-stale-profile-max-callsites=2000", "-mllvm",
                         "--salvage-stale-profile=true", *use]
            own.ld[:0] = [*use, "-Wl,-mllvm,-no-warn-sample-unused=true"]

    def _profile(self, module: TreeModule, variant: CcVariant) -> Tuple[str, bool]:
        """The profile to optimize a module with, if there is one for the architecture, and whether it is incomplete."""
        label = self.settings.afdo_profiles.get(variant.afdo or module.name, "")
        found = self.resolver.find(label, module) if label else None
        if found is None or variant.link == "static" and not variant.afdo:
            return "", False
        properties = self.resolver.properties(found, variant.target)
        path = properties.string("profile")
        path = self._paths(found, [path])[0] if path else ""
        root = os.path.realpath(self.settings.root)
        resolved = os.path.relpath(os.path.realpath(os.path.join(root, path)), root)
        return resolved if path else "", properties.bool("incomplete_coverage")


HWASAN_OPTIONS = ["-instcombine-lower-dbg-declare=0", "-dom-tree-reachability-max-bbs-to-explore=128"]
ILLEGAL = {"-w", "-pedantic", "-pedantic-errors", "-Werror=pedantic", "-Wno-all", "-Wno-everything"}


def language(path: str) -> Optional[str]:
    """What a source file is compiled as."""
    extension = os.path.splitext(path)[1]
    return {".c": "c", ".s": "asm", ".S": "asm"}.get(
        extension, "c++" if extension in (".cpp", ".cc", ".cxx", ".mm") else None)
