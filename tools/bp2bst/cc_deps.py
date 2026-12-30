"""What the variants of C and C++ modules depend on, and how they are linked.

This follows DepsMutator() of build/soong/cc: the properties of a module, the
default libraries of the platform, the C++ standard library and the crt*.o
files. resolve() then tells which variant of a dependency is meant, as the
transition mutators do. Tools that run during the build are not covered, and
of the sanitizers only CFI, the shadow call stack, HWASan and what UBSan needs.
"""

import re
from dataclasses import dataclass, field, replace
from typing import Dict, Iterable, List, Optional, Set, Tuple

from . import ast
from .clang_prebuilts import load_hook
from .evaluator import BuildConfig, extract_string_list, merge
from .generate import SDK_CODENAMES, Parent, Settings, aidl_versions, sdk_version, to_ast
from .properties import Properties
from .tree import Tree, TreeModule, clang_version
from .variants import Target, linkable_images

SYSTEM_LIBRARIES = ["libc", "libm", "libdl"]
BUILTINS = "libclang_rt.builtins"
GROUPED = {"libc", "libc_nomalloc", "libcompiler_rt"}  # that static programs link in a group with BUILTINS

STATIC_TYPES = {
    "cc_library_static", "cc_library_host_static", "cc_prebuilt_library_static", "cc_atomslog_library_static",
    "art_cc_library_static", "libclang_rt_prebuilt_library_static", "llvm_prebuilt_library_static",
    "ndk_prebuilt_static_stl", "artless_denylist",
}
SHARED_TYPES = {
    "cc_library_shared", "cc_library_host_shared", "cc_prebuilt_library_shared", "cc_atomslog_library_shared",
    "libclang_rt_prebuilt_library_shared", "llvm_prebuilt_library_shared", "ndk_prebuilt_shared_stl",
    "cc_prebuilt_test_library_shared", "ndk_library", "cc_test_library", "art_cc_test_library", "all_artless_denylists",
}
BOTH_TYPES = {"cc_library", "cc_prebuilt_library", "cc_aconfig_library", "cc_atomslog_library", "art_cc_library"}
HEADER_TYPES = {"cc_library_headers", "cc_prebuilt_library_headers", "kernel_headers"}
TEST_TYPES = {"cc_test", "cc_test_host", "art_cc_test"}
BENCHMARK_TYPES = {"cc_benchmark", "cc_benchmark_host"}
BINARY_TYPES = {
    "cc_binary", "cc_binary_host", "cc_prebuilt_binary", "cc_prebuilt_test_binary", "cc_fuzz", "art_cc_binary",
} | TEST_TYPES | BENCHMARK_TYPES
OBJECT_TYPES = {"cc_object"}
# Libraries that stop apps without ART from calling functions that need it
DENYLIST_TYPES = {"artless_denylist", "all_artless_denylists"}

TEST_LIBRARY_TYPES = {"cc_test_library", "art_cc_test_library", "cc_prebuilt_test_library_shared"}
CC_TYPES = (STATIC_TYPES | SHARED_TYPES | BOTH_TYPES | HEADER_TYPES | BINARY_TYPES | OBJECT_TYPES
            | {"cc_prebuilt_object", "libclang_rt_prebuilt_object"})

# Oldest API level that the NDK supports
MIN_SDK_VERSION = 23

# What there is a copy of for before APEX packages are there: see InstallToBootstrap()
BIONIC = {"libc", "libm", "libdl", "libdl_android", "linker", "libclang_rt.hwasan", "libc_hwasan"}

# Those that clang_prebuilts.py adds properties to
CLANG_TYPES = {
    "llvm_prebuilt_library_shared", "llvm_prebuilt_library_static", "ndk_prebuilt_shared_stl", "ndk_prebuilt_static_stl",
    "libclang_rt_prebuilt_library_shared", "libclang_rt_prebuilt_library_static", "libclang_rt_prebuilt_object",
}

# The architectures that the compiler of ART can produce code for, by that of the device. On the host it is all of them

# The sanitizers with variants of their own, in the order of their names
SANITIZERS = ["hwasan", "scs", "cfi"]

STUBLESS_IMAGES = {"ramdisk", "vendor_ramdisk", "ota_recovery_ramdisk"}


@dataclass(frozen=True)
class CcVariant:
    target: Target
    image: str = ""
    link: str = ""  # "static", "shared", or empty for what is not a library
    sdk: bool = False
    version: str = ""  # of the stubs, empty for the implementation
    rust: str = ""  # "rlib", "dylib" or "source"
    std: str = ""  # how an rlib links the Rust standard library, such as "rlib-std"
    # Set for libraries by those that link them
    cfi: bool = False
    afdo: str = ""  # the module that a profile is for
    lto: str = ""  # "lto-thin" or "lto-none" where it is not the default
    apex: str = ""  # what kind of APEX this is for, such as apex31
    sabi: bool = False  # also describes the ABI
    override: str = ""  # for an app, the module that replaces it by one with other properties
    # As cfi, for the shadow call stack and HWASan of arm64
    scs: bool = False
    hwasan: bool = False

    @property
    def name(self) -> str:
        """The name in Soong."""
        return "_".join(part for part in (
            self.target.os, self.image, self.target.variation, "sdk" if self.sdk else "", self.link, self.version,
            self.rust, self.std, *(s for s in SANITIZERS if getattr(self, s)), f"afdo-{self.afdo}" if self.afdo else "", self.lto,
            "lfi_stores_and_loads" if self.target.lfi else "",
            self.override, self.apex, "sabi" if self.sabi else "") if part)

    @property
    def unsanitized(self) -> "CcVariant":
        return replace(self, **dict.fromkeys(SANITIZERS, False))

    @property
    def has_versions(self) -> bool:
        """Whether libraries can have stubs here."""
        return self.target.is_device and not self.target.lfi and self.image not in STUBLESS_IMAGES

    @property
    def can_use_sdk(self) -> bool:
        return self.target.is_device and not self.target.native_bridge and not self.target.lfi and not self.image


@dataclass(frozen=True)
class Dep:
    kind: str
    name: str
    link: str = ""
    version: str = ""
    # For lib#impl: do not use the stubs even from another APEX
    implementation: bool = False
    # As in CcVariant, for Rust
    rust: str = ""
    std: str = ""
    # Where it is not what the module itself is built for
    target: Optional[Target] = None
    sdk: bool = False


@dataclass
class _Lists:
    whole_static: List[str] = field(default_factory=list)
    static: List[str] = field(default_factory=list)
    shared: List[str] = field(default_factory=list)
    headers: List[str] = field(default_factory=list)
    runtime: List[str] = field(default_factory=list)
    late_static: List[str] = field(default_factory=list)
    late_shared: List[str] = field(default_factory=list)
    objects: List[str] = field(default_factory=list)
    crt: List[str] = field(default_factory=list)

    def exclude(self, properties: Properties):
        """Leave out what the exclude_* properties name."""
        for own, name in (("shared", "shared"), ("static", "static"), ("whole_static", "static"),
                          ("headers", "header"), ("runtime", "runtime")):
            excluded = set(properties.strings(f"exclude_{name}_libs"))
            if excluded:
                setattr(self, own, [lib for lib in getattr(self, own) if lib not in excluded])

    def add(self, properties: Properties, *names: str):
        for name in names:
            getattr(self, name).extend(
                properties.strings({"headers": "header_libs"}.get(name, f"{name}_libs")))


def _fill_in(expression: ast.Expression, value: str) -> ast.Expression:
    """Replace the "%d" or "%s" in properties that depend on a variable of the product."""
    if isinstance(expression, ast.MapExpr):
        return ast.MapExpr([ast.Property(p.name, _fill_in(p.value, value)) for p in expression.properties])
    if isinstance(expression, ast.ListExpr):
        return ast.ListExpr([_fill_in(v, value) for v in expression.values])
    if isinstance(expression, ast.StringExpr):
        return ast.StringExpr(expression.value.replace("%d", value).replace("%s", value))
    return expression


class CcResolver:
    """The dependencies between the C and C++ modules of a tree."""

    def __init__(self, tree: Tree, config: BuildConfig, settings: Optional[Settings] = None,
                 targets: Iterable[Target] = ()):
        self.targets = list(targets)
        self.settings = settings or Settings()
        self.tree = tree
        self.config = config
        tree.set_device_arches({t.arch for t in self.targets if t.is_device} or {config.arch})
        self.ndk_libraries: Set[str] = {m.name for m in tree.all_modules() if m.type == "ndk_library"}
        self._configs: Dict[tuple, BuildConfig] = {}
        self._properties: Dict[tuple, Properties] = {}
        self._interfaces: Dict[tuple, Tuple[bool, List[str]]] = {}
        self._runtimes: Dict[tuple, Tuple[bool, bool]] = {}

    def properties(self, module: TreeModule, target: Target) -> Properties:
        key = (id(module), target)
        if key not in self._properties:
            config = self._configs.get((target.os, target.arch))
            if config is None:
                config = replace(self.config, os=target.os, arch=target.arch)
                self._configs[target.os, target.arch] = config
            evaluated = self.tree.evaluate(module, config)
            if module.type in CLANG_TYPES:
                own = Properties(evaluated, target)
                hook = load_hook(module.type, module.name, {n: own.string(n) for n in ("lib_name", "suffix")},
                                 own.bool("is_llndk"), own.bool("llndk_moved_to_apex"), target, clang_version(config))
                merged = merge(ast.MapExpr(evaluated.properties), to_ast(hook))
                evaluated = ast.Module(evaluated.type, merged.properties)
            elif module.type in DENYLIST_TYPES:
                merged = merge(ast.MapExpr(evaluated.properties), to_ast(self._denylist(module, evaluated)))
                evaluated = ast.Module(evaluated.type, merged.properties)
            result = Properties(evaluated, target)
            conditional = [
                result.group("product_variables").group(name).map
                for name, value in self.config.product_variables.items() if value is True]
            conditional += [
                _fill_in(result.group("product_variables").group(name).map, str(value))
                for name, value in self.config.product_variables.items() if type(value) in (int, str)]
            for properties in conditional:
                result.map = merge(result.map, properties)
            self._properties[key] = result
        return self._properties[key]

    def _denylist(self, module: TreeModule, evaluated: ast.Module) -> Dict:
        """What Soong sets for these in its code: see build/soong/cc/artless_denylist.go."""
        result = {"stl": "none", "sanitize": {"never": True}}
        if module.type == "artless_denylist":
            has_symbols = any(p.name == "symbol_file" for p in evaluated.properties)
            return {**result, **({"header_libs": ["liblog_headers"]} if has_symbols else {})}
        libraries = sorted({m.name for m in self.tree.all_modules() if m.type == "artless_denylist"},
                           key=lambda n: n.removesuffix("_denylist") + ".ndk")
        return {**result, "whole_static_libs": libraries, "shared_libs": ["liblog"], "ldflags": ["-Wl,-z,global"]}

    def find(self, name: str, module: TreeModule) -> Optional[TreeModule]:
        """The module that a dependency of another one refers to."""
        return self.tree.find(name, module.namespace)

    def links(self, module: TreeModule, variant: CcVariant) -> List[str]:
        """How a module can be linked: see linkageTransitionMutator."""
        properties = self.properties(module, variant.target)
        static = module.type in STATIC_TYPES | BOTH_TYPES and properties.group("static").bool("enabled", True)
        shared = module.type in SHARED_TYPES | BOTH_TYPES and properties.group("shared").bool("enabled", True)
        if module.is_prebuilt or not _is_llndk(properties, variant):
            return ["static"] * static + ["shared"] * shared or [""]
        return ["shared"] if shared else [""]

    def deps(self, module: TreeModule, variant: CcVariant) -> List[Dep]:
        properties = self.properties(module, variant.target)
        if not properties.bool("enabled", True):
            stubs = module.type in BOTH_TYPES | SHARED_TYPES and variant.link == "shared" and not variant.version
            return [Dep("own stubs", module.name, "shared", version)
                    for version in (self.stub_versions(module, variant) if stubs else [])]
        if module.type == "ndk_library":
            return _unique([Dep("header", n) for n in properties.strings("export_header_libs")]
                           + [Dep("source", n) for n in _sources(properties)]
                           + [Dep("implementation", module.name, "shared")])

        llndk = _is_llndk(properties, variant)
        result: List[Dep] = []
        profiled = module.name if properties.bool("afdo") and variant.link != "static" else ""
        if variant.target.is_device and _has_optimizations(module):
            result.append(Dep("profile", self.settings.afdo_profiles.get(variant.afdo or profiled, "")))
        if module.type in BOTH_TYPES | SHARED_TYPES and variant.link == "shared":
            result += self._own_variants(module, properties, variant)

        if llndk:
            lists = _Lists(headers=properties.group("llndk").strings("export_llndk_headers"))
        elif properties.group("vendor_public_library").string("symbol_file") and variant.image in ("", "product"):
            lists = _Lists(headers=properties.group("vendor_public_library").strings("export_public_headers"))
        else:
            lists = self._lists(module, properties, variant)
            excluded = properties.strings("exclude_generated_sources")
            image = self._image_properties(properties, variant)
            if image is not None and module.type in BOTH_TYPES | STATIC_TYPES | SHARED_TYPES:
                excluded += image.strings("exclude_generated_sources")
            result += [Dep("generated", name) for name in properties.strings("generated_sources")
                       if name not in excluded]
            result += [Dep("generated", name) for name in properties.strings("generated_headers")
                       + properties.strings("device_first_generated_headers")]
            result += [Dep("aidl", name) for name in properties.group("aidl").strings("libs")]
            if module.type == "cc_aconfig_library":
                result.append(Dep("aconfig", properties.string("aconfig_declarations")))
            if not variant.image and variant.target.is_device and not variant.target.native_bridge \
                    and variant.link == "shared":
                result += [Dep("llndk headers", name)
                           for name in properties.group("llndk").strings("export_llndk_headers")]
            result += [Dep("lfi", name) for name in properties.strings("lfi_libs")]
            result += [Dep("data", name, "shared") for name in properties.strings("data_libs")]
            result += [Dep("data", name) for name in properties.strings("data_bins")]

        result += [Dep("header", name) for name in lists.headers]
        result += [Dep("whole static", name, "static") for name in lists.whole_static]
        result += [Dep("static", name, "static") for name in lists.static + lists.late_static]
        result += [Dep("source", name) for name in _sources(properties, module.type in TEST_TYPES | BENCHMARK_TYPES)]
        result += [Dep("required", name) for name in
                   self._required(properties, variant) + properties.strings("vintf_fragment_modules")]
        minimal, full = self.ubsan_runtimes(module, variant, _unique(
            [Dep("whole static", n, "static") for n in lists.whole_static]
            + [Dep("static", n, "static") for n in lists.static + lists.late_static]))
        if minimal:
            result.append(Dep("runtime static", "libclang_rt.ubsan_minimal", "static"))
        sanitize = properties.group("sanitize")
        full = full or not _is_public_stub(properties, variant) and not variant.version and not variant.target.lfi and (
            sanitize.bool("undefined") or sanitize.bool("all_undefined"))
        if variant.hwasan:
            full = False
            if variant.link != "static" and module.type not in HEADER_TYPES | OBJECT_TYPES:
                result.append(Dep("sanitizer", "libclang_rt.hwasan", "shared"))
        if full and variant.target.is_device and variant.link != "static" and module.type not in HEADER_TYPES:
            if module.type in BINARY_TYPES and properties.bool("static_executable"):
                result.append(Dep("runtime static", "libclang_rt.ubsan_standalone.static", "static"))
            else:
                result.append(Dep("sanitizer", "libclang_rt.ubsan_standalone", "shared"))
        use_sdk = self._uses_sdk(properties, variant)
        named = {name.partition("#")[0] for name in lists.shared}
        for name in lists.shared + [n for n in lists.late_shared if n not in named]:
            library, _, version = name.partition("#")
            if use_sdk and library in self.ndk_libraries:
                level = variant.version or native_api_level(properties.string("sdk_version"))
                result.append(Dep("shared", f"{library}.ndk", "shared", level))
            elif version == "impl":
                result.append(Dep("shared", library, "shared", "", True))
            else:
                version = native_api_level(version, 0) if variant.has_versions and version else ""
                result.append(Dep("shared", library, "shared", version))
        result += [Dep("runtime", name, "shared") for name in lists.runtime]
        level = ""
        if module.type in OBJECT_TYPES and variant.version:
            level = variant.version
        elif use_sdk:
            minimum = properties.string("min_sdk_version")
            if minimum in ("", "apex_inherit"):
                minimum = properties.string("sdk_version")
            level = native_api_level(minimum)
        result += [Dep("object", name, "", level) for name in lists.objects]
        result += [Dep("crt", name, "", level) for name in lists.crt]
        return _unique(result)

    # ---- Transitions ---------------------------------------------------------

    def resolve(self, module: TreeModule, variant: CcVariant, dep: Dep) -> Tuple[Optional[TreeModule], CcVariant]:
        """The variant of a C or C++ module that a dependency refers to."""
        if dep.kind == "lfi":
            # A program that a library contains and runs in a sandbox
            variant = replace(variant.unsanitized, target=replace(variant.target, lfi=True))
        found = self.find(dep.name, module)
        if found is None:
            return None, variant
        own = self.properties(module, variant.target)
        theirs = self.properties(found, variant.target)
        if not found.is_prebuilt and not theirs.bool("enabled", True):
            # A prebuilt takes its place where the one from source is off
            prebuilt = self.find(f"prebuilt_{dep.name}", module)
            if prebuilt is not None:
                found, theirs = prebuilt, self.properties(prebuilt, variant.target)
        result = CcVariant(variant.target, variant.image, dep.link, variant.sdk)
        if dep.kind == "llndk headers":
            result = replace(result, image="vendor")
        if result.target.is_device:
            images = linkable_images(theirs.map)
            if len(images) == 1 and result.image != "vendor":
                result = replace(result, image=images[0])
            elif dep.kind == "required" and images and result.image not in images:
                result = replace(result, image=images[0])

        is_crt = found.type == "cc_object" and theirs.bool("crt")
        always_sdk = found.type.startswith("ndk_") or theirs.bool("sdk_variant_only")
        has_sdk = result.can_use_sdk and (is_crt or bool(theirs.string("sdk_version")))
        result = replace(result, sdk=always_sdk or has_sdk and (variant.sdk or dep.kind == "crt" and bool(dep.version)))
        if found.type in HEADER_TYPES:
            result = replace(result, link="")
        elif found.type in STATIC_TYPES | SHARED_TYPES | BOTH_TYPES and not result.link:
            result = replace(result, link=self.links(found, result)[-1])
        if is_crt and result.sdk:
            result = replace(result, version=dep.version or "current")
        elif found.type == "ndk_library" or result.link == "shared" and self.stub_versions(found, result):
            result = replace(result, version=dep.version)

        # As IsSanitizableDependencyTag(), and those that apply to static dependencies
        library = dep.kind in ("header", "whole static", "static", "shared", "sanitizer")
        static = dep.kind in ("whole static", "static", "runtime static")
        merged = static or dep.kind in ("object", "reuse", "own static")
        if found.type in CC_TYPES:
            for name in SANITIZERS:
                requested = getattr(variant, name) and (library or dep.kind in ("object", "reuse"))
                if name == "cfi" and result.hwasan:
                    continue
                result = replace(result, **{name: self._incoming_sanitizer(name, found, theirs, result, requested)})
        if merged and _has_optimizations(module) and _has_optimizations(found):
            result = replace(result, afdo=self._outgoing_afdo(module, own, variant),
                             lto=self._incoming_lto(found, theirs, result, self._outgoing_lto(module, own, variant)))
        if self._transitions_apex(own, theirs, dep):
            result = replace(result, apex=self._apex(variant, own, found, theirs, result, dep))
        if static or dep.kind == "reuse":
            sabi = self.describes_abi(module, own, variant) or variant.sabi and dep.kind in ("whole static", "reuse")
            result = replace(result, sabi=sabi and (_has_optimizations(found) or "rust_" in found.type))
        return found, result

    def _asks_for(self, name: str, module: TreeModule, properties: Properties, variant: CcVariant) -> Optional[bool]:
        """Whether a module asks for a sanitizer, None if it says nothing. See begin() in cc/sanitize.go."""
        if name == "cfi":
            return self._cfi(module, properties, variant)
        if self._never_sanitized(module, properties, variant):
            return False
        value = properties.group("sanitize").optional_bool({"hwasan": "hwaddress"}.get(name, name))
        return value if variant.target.is_device and variant.target.arch == "arm64" and not variant.target.lfi else None

    def _cfi(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Optional[bool]:
        """Whether a module asks for control flow integrity, None if it says nothing. See begin() in cc/sanitize.go."""
        settings = self.settings
        sanitize = properties.group("sanitize")
        if self._never_sanitized(module, properties, variant):
            return False
        value = sanitize.optional_bool("cfi")
        if value is None and not module.path.startswith(tuple(settings.cfi_exclude_paths)):
            if "cfi" in settings.sanitize_device and variant.target.is_device:
                value = True
            elif variant.target.is_device and module.path.startswith(tuple(settings.cfi_include_paths)):
                value = True
        if not settings.enable_cfi or variant.target.os == "windows" or variant.target.lfi or sanitize.bool("address") \
                or sanitize.bool("fuzzer") or self._asks_for("hwasan", module, properties, variant):
            return None
        return value

    def _never_sanitized(self, module: TreeModule, properties: Properties, variant: CcVariant) -> bool:
        return (properties.group("sanitize").bool("never") or bool(variant.version)
                or self._uses_sdk(properties, variant) or _is_public_stub(properties, variant))

    def _incoming_sanitizer(self, name: str, module: TreeModule, properties: Properties, variant: CcVariant,
                            requested: bool) -> bool:
        enabled = self._asks_for(name, module, properties, variant)
        if enabled is False:
            return False
        if module.type in BINARY_TYPES or variant.link == "shared":
            return bool(enabled)
        return requested

    def _outgoing_afdo(self, module: TreeModule, properties: Properties, variant: CcVariant) -> str:
        if not variant.target.is_device:
            return ""
        static = variant.link == "static" or properties.bool("static_executable")
        return variant.afdo or (module.name if properties.bool("afdo") and not static else "")

    @staticmethod
    def _default_lto(properties: Properties, variant: CcVariant) -> bool:
        return variant.target.is_device and variant.target.is_64_bit and not properties.group("lto").bool("never")

    def _outgoing_lto(self, module: TreeModule, properties: Properties, variant: CcVariant) -> str:
        if variant.lto:
            return variant.lto
        enabled = self._default_lto(properties, variant)
        if properties.group("lto").bool("never"):
            enabled = False
        elif properties.group("lto").bool("thin"):
            enabled = True
        elif module.type in TEST_TYPES | BENCHMARK_TYPES | TEST_LIBRARY_TYPES:
            enabled = False
        return "lto-thin" if enabled else "lto-none"

    def _incoming_lto(self, module: TreeModule, properties: Properties, variant: CcVariant, requested: str) -> str:
        default = "lto-thin" if self._default_lto(properties, variant) else "lto-none"
        if properties.group("lto").bool("never") or requested == default or variant.target.lfi and variant.link == "static":
            return ""
        return requested

    def _transitions_apex(self, own: Properties, theirs: Properties, dep: Dep) -> bool:
        return True

    @staticmethod
    def _apex(variant: CcVariant, own: Properties, found: TreeModule, theirs: Properties, result: CcVariant,
              dep: Dep) -> str:
        """See CcDepInSameApexChecker."""
        shared = dep.kind in ("shared", "sanitizer")
        if not variant.apex or not result.target.is_device or dep.kind in ("own static", "own stubs", "required"):
            return ""
        if shared and variant.link == "static":
            return ""
        if found.type == "ndk_library":
            return ""
        excluded = own.target("apex").strings("exclude_shared_libs") + own.target("apex").strings("exclude_static_libs")
        if dep.name in excluded and dep.kind in ("shared", "static"):
            return ""
        if _has_stubs(theirs, result):
            if shared and not dep.implementation or dep.kind in ("runtime", "header"):
                return ""
        return "" if _is_llndk(theirs, result) and found.type in CC_TYPES else variant.apex

    def describes_abi(self, module: TreeModule, properties: Properties, variant: CcVariant) -> bool:
        """See shouldCreateSourceAbiDumpForLibrary()."""
        if not self._is_abi_library(module, variant) or module.is_prebuilt or not variant.target.is_device:
            return False
        if variant.version or variant.afdo or variant.lto or variant.hwasan or variant.image not in ("", "vendor", "product"):
            return False
        if _is_llndk(properties, variant):
            return False
        has_stubs = _has_stubs(properties, variant)
        available = properties.strings("apex_available")
        if not variant.apex and available and "//apex_available:platform" not in [
                *available, *properties.group("shared").strings("apex_available")]:
            return False  # as it is not installed
        if variant.apex and not has_stubs:
            return False
        if not variant.apex and module.name in BIONIC \
                and not self.config.release_flags.get("RELEASE_DEPRECATE_RUNTIME_APEX"):
            return False
        checker = properties.group("header_abi_checker").optional_bool("enabled")
        if checker is not None or variant.image:
            return bool(checker)
        llndk = properties.group("llndk")
        return has_stubs or bool(llndk.string("symbol_file")) and not llndk.bool("private")

    def _is_abi_library(self, module: TreeModule, variant: CcVariant) -> bool:
        return module.type in BOTH_TYPES | SHARED_TYPES and module.type != "ndk_library" and variant.link == "shared"

    def memtag_heap(self, module: TreeModule, properties: Properties, variant: CcVariant) -> str:
        """How a program uses memory tagging: "sync", "async" or not at all. See begin() in cc/sanitize.go."""
        sanitize, settings = properties.group("sanitize"), self.settings
        if variant.target.arch != "arm64" or not variant.target.is_device or variant.target.lfi or variant.hwasan \
                or sanitize.bool("never"):
            return ""
        allowed = not module.path.startswith(tuple(settings.memtag_heap_exclude_paths))
        sync = allowed and module.path.startswith(tuple(settings.memtag_heap_sync_paths))
        default = sync or allowed and module.path.startswith(tuple(settings.memtag_heap_async_paths))
        if not sanitize.bool("memtag_heap", default):
            return ""
        return "sync" if sanitize.group("diag").bool("memtag_heap", sync) else "async"

    def ubsan_runtimes(self, module: TreeModule, variant: CcVariant, static: List[Dep]) -> Tuple[bool, bool]:
        """Whether the minimal and the full runtime are needed, also by static libraries."""
        properties = self.properties(module, variant.target)
        if bool(variant.version) or variant.target.lfi or _is_public_stub(properties, variant) or module.type in CLANG_TYPES - {
                "llvm_prebuilt_library_static", "ndk_prebuilt_static_stl"}:
            return False, False
        key = (id(module), variant)
        if key in self._runtimes:
            return self._runtimes[key]
        self._runtimes[key] = (False, False)  # for those that depend on themselves
        sanitize = properties.group("sanitize")
        minimal = full = False
        if variant.target.os != "windows":
            diag = sanitize.group("diag")
            full = diag.bool("integer_overflow") or diag.bool("undefined") or bool(diag.strings("misc_undefined"))
            minimal = not full and not variant.hwasan and not sanitize.bool("address") and not sanitize.bool("fuzzer") and (
                sanitize.bool("integer_overflow") or sanitize.bool("undefined") or sanitize.bool("all_undefined")
                or bool(sanitize.strings("misc_undefined")))
        for dep in static:
            found, resolved = self.resolve(module, variant, dep)
            if found is not None and found.type in CC_TYPES:
                theirs = self.static_deps(found, resolved)
                needs = self.ubsan_runtimes(found, resolved, theirs)
                minimal, full = minimal or needs[0], full or needs[1]
        self._runtimes[key] = (minimal, full)
        return minimal, full

    def static_deps(self, module: TreeModule, variant: CcVariant) -> List[Dep]:
        lists = self._lists(module, self.properties(module, variant.target), variant)
        return _unique([Dep("whole static", n, "static") for n in lists.whole_static]
                       + [Dep("static", n, "static") for n in lists.static + lists.late_static])

    # ---- Dependencies --------------------------------------------------------

    def _imported(self, module: TreeModule, properties: Properties) -> List[str]:
        """The libraries of the interfaces that an AIDL interface imports."""
        own = properties.group("aidl_interface")
        if not own.names():
            return []
        unstable, versions = self._interface(own.string("name"), module)
        current = own.string("version") == next_version(unstable, versions)
        result = []
        for name in own.strings("imports"):
            if not VERSION_SUFFIX.search(name):
                unstable, versions = self._interface(name, module)
                if not unstable:
                    version = next_version(unstable, versions) if current or not versions else versions[-1]
                    name = f"{name}-V{version}"
            result.append(f"{name}-{own.string('lang')}")
        return result

    def _interface(self, name: str, user: TreeModule) -> Tuple[bool, List[str]]:
        key = (name, user.namespace)
        if key not in self._interfaces:
            found = self.find(f"{name}_interface", user)
            parent = Parent(found.path, self.tree.evaluate(found, self.config), self.settings) if found else None
            self._interfaces[key] = (parent.flag("unstable"), list(aidl_versions(parent))) if parent else (False, [])
        return self._interfaces[key]

    def _uses_sdk(self, properties: Properties, variant: CcVariant) -> bool:
        """The variant for the platform does so as well unless it is split off."""
        return variant.can_use_sdk and variant.sdk and (
            properties.bool("crt") or bool(properties.string("sdk_version")))

    @staticmethod
    def _required(properties: Properties, variant: CcVariant) -> List[str]:
        """See RequiredModuleNames()."""
        group = properties.target({"": "platform"}.get(variant.image, variant.image))
        if variant.image == "ota_recovery_ramdisk" and not {"required", "exclude_required"} & set(group.names()):
            group = properties.target("recovery")
        if variant.image not in ("", "recovery", "ota_recovery_ramdisk"):
            group = Properties.empty()
        excluded = group.strings("exclude_required")
        return [name for name in properties.strings("required") + group.strings("required") if name not in excluded]

    def _own_variants(self, module: TreeModule, properties: Properties, variant: CcVariant) -> List[Dep]:
        """What the shared variant of a library needs of its other variants."""
        result = []
        if "static" in self.links(module, variant) and not module.is_prebuilt:
            result.append(Dep("own static", module.name, "static"))
            if self._reuses_objects(properties):
                result.append(Dep("reuse", module.name, "static"))
        if not variant.version and variant.has_versions and not _is_llndk(properties, variant):
            result += [Dep("own stubs", module.name, "shared", version) for version in self.stub_versions(module, variant)]
        return result

    @staticmethod
    def _reuses_objects(properties: Properties) -> bool:
        """Whether both variants are compiled alike: see reuseStaticLibrary()."""
        return not any(
            group.strings(name) for group in (properties.group("static"), properties.group("shared"))
            for name in ("cflags", "whole_static_libs", "static_libs", "shared_libs")
        ) and not any(properties.group(g).map.get("system_shared_libs") for g in ("static", "shared"))

    def stub_versions(self, module: TreeModule, variant: CcVariant) -> List[str]:
        properties = self.properties(module, variant.target)
        stubs = properties.group("stubs")
        if not _has_stubs(properties, variant) or not variant.has_versions:
            return []
        if variant.image in ("vendor", "product") and properties.group("llndk").string("symbol_file"):
            return []
        versions = [native_api_level(v, 0) for v in stubs.strings("versions")]
        return versions if versions and versions[-1] in ("current", "10000") else versions + ["current"]

    def _lists(self, module: TreeModule, properties: Properties, variant: CcVariant) -> _Lists:
        """The libraries of a module, as in the linkerDeps() functions."""
        lists = _Lists()
        kind = module.type
        imported = self._imported(module, properties)
        is_static_binary = kind in BINARY_TYPES and properties.bool("static_executable") \
            and variant.target.os != "windows"
        bionic = variant.target.is_bionic
        use_sdk = self._uses_sdk(properties, variant)

        if kind == "cc_aconfig_library" and properties.string("mode", "production") != "force-read-only":
            lists.shared += ["libaconfig_storage_read_api_cc", "libbase", "liblog"]
        if kind.startswith("cc_atomslog_library"):
            self._add_atomslog(lists, properties)
        self._add_proto(lists, properties, use_sdk)
        if properties.bool("openmp"):
            lists.static.append("libomp")

        if kind in OBJECT_TYPES:
            lists.add(properties, "headers", "shared", "static")
            lists.objects = properties.strings("objs")
            lists.late_shared = _system_libraries(properties, [], bionic)
        elif kind in BINARY_TYPES | BOTH_TYPES | STATIC_TYPES | SHARED_TYPES | HEADER_TYPES:
            if kind in TEST_TYPES or kind in ("cc_test_library", "art_cc_test_library"):
                self._add_gtest(lists, properties, variant, use_sdk)
            if kind == "cc_fuzz":
                lists.static.append("libclang_rt.fuzzer")
                if bionic:
                    lists.whole_static.append("libFuzzer_mte_crash_handler")
            if imported:
                properties = properties.with_strings("shared_libs", properties.strings("shared_libs") + imported)
            self._add_linker_deps(lists, properties, variant, kind, is_static_binary, use_sdk)
            if kind in BENCHMARK_TYPES:
                lists.static.append("libgoogle-benchmark")

        else:
            return lists

        self._add_stl(lists, module, properties, variant, is_static_binary, use_sdk)
        return lists

    def _add_linker_deps(self, lists: _Lists, properties: Properties, variant: CcVariant, kind: str,
                         is_static_binary: bool, use_sdk: bool):
        bionic = variant.target.is_bionic
        lists.add(properties, "whole_static", "headers", "static", "shared", "runtime")
        # These leave out no header libraries
        excluded = _Lists(lists.whole_static, lists.static, lists.shared, [], lists.runtime)
        excluded.exclude(properties)
        lists.whole_static, lists.static = excluded.whole_static, excluded.static
        lists.shared, lists.runtime = excluded.shared, excluded.runtime
        if properties.bool("use_version_lib"):
            lists.whole_static.append("libbuildversion")

        image = self._image_properties(properties, variant)
        if image is not None:
            lists.add(image, *{
                "vendor": ("shared", "static", "headers"),
                "product": ("shared", "static"),
                "recovery": ("shared", "static"),
                "ota_recovery_ramdisk": ("shared", "static", "headers"),
                "ramdisk": ("static",),
            }.get(variant.image, ()))
            lists.exclude(image)
        if not use_sdk:
            platform = properties.target("platform")
            lists.add(platform, "shared", "headers")
            excluded = set(platform.strings("exclude_shared_libs"))
            lists.shared = [n for n in lists.shared if n not in excluded]

        link = properties.group(variant.link) if variant.link and kind not in BINARY_TYPES else Properties.empty()
        system = _system_libraries(properties, [link], bionic)
        if bionic:
            if not properties.bool("no_libcrt") and kind not in HEADER_TYPES:
                lists.late_static.append(BUILTINS)
            if "libc" in system:
                lists.shared = [n for n in lists.shared if n != "libdl"]
        if variant.target.os == "windows":
            lists.late_static.append("libwinpthread")

        crt = bionic and not properties.bool("nocrt")
        if kind in BINARY_TYPES:
            if crt:
                lists.crt += ["crtbegin_static" if is_static_binary else "crtbegin_dynamic", "crtend_android"]
            if is_static_binary:
                lists.static += properties.group("static").strings("static_libs") + system
                lists.late_shared += system  # for their headers and macros only
                if bionic:
                    if not use_sdk and properties.string("stl") in ("", "system", "libc++_static", "c++_static"):
                        lists.static += ["libm", "libc"]
                    grouped = [n for n in lists.static if n in GROUPED]
                    lists.static = [n for n in lists.static if n not in GROUPED]
                    lists.late_static = grouped + lists.late_static
            else:
                lists.late_shared += system
                shared = properties.group("shared")
                lists.static += shared.strings("static_libs")
                lists.shared += shared.strings("shared_libs")
            return
        lists.late_shared += system
        if variant.link == "shared":
            if crt:
                lists.crt += ["crtbegin_so", "crtend_so"]
            if bionic and not properties.bool("no_crt_pad_segment"):
                lists.crt.append("crt_pad_segment")
        lists.add(link, "whole_static", "static", "shared")
        if image is not None:
            headers = lists.headers
            lists.exclude(image)
            lists.headers = headers

    @staticmethod
    def _image_properties(properties: Properties, variant: CcVariant) -> Optional[Properties]:
        if not variant.image:
            return None
        image = properties.target(variant.image)
        if variant.image == "ota_recovery_ramdisk" and not any(n.endswith("_libs") for n in image.names()):
            return properties.target("recovery")
        return image

    @staticmethod
    def _add_gtest(lists: _Lists, properties: Properties, variant: CcVariant, use_sdk: bool):
        if not properties.bool("gtest", True):
            return
        if use_sdk:
            lists.static += ["libgtest_main_ndk_c++", "libgtest_ndk_c++"]
        elif properties.bool("isolated") and variant.target.os != "windows":
            lists.static.append("libgtest_isolated_main")
            lists.shared.append("liblog")
        else:
            lists.static += ["libgtest_main", "libgtest"]

    @staticmethod
    def _add_atomslog(lists: _Lists, properties: Properties):
        """See atomsapigen/cc_atomslog_library.go."""
        lists.whole_static.append("stats-log-api-gen-cc-lib")
        if properties.string("interface") == "vendor":
            lists.shared.append(f"android.frameworks.stats-V{properties.integer('aidl_version', 2)}-ndk")
        elif properties.string("include_default_libs") in ("", "full"):
            lists.shared += ["libstatssocket", "libstatspull"]
        elif properties.string("include_default_libs") == "headers_only":
            lists.headers += ["libstatssocket_headers", "libstatspull_headers"]

    @staticmethod
    def _add_proto(lists: _Lists, properties: Properties, use_sdk: bool):
        proto = properties.group("proto")
        if proto.string("plugin") or not any(s.endswith(".proto") for s in properties.strings("srcs")):
            return
        kind = proto.string("type", "lite")
        static = proto.bool("static") or use_sdk
        if kind.startswith("nanopb-c"):
            library, static = "libprotobuf-c-nano" + kind[len("nanopb-c"):], True
        else:
            library = f"libprotobuf-cpp-{kind}" + ("-ndk" if use_sdk else "")
        (lists.static if static else lists.shared).append(library)

    @staticmethod
    def _add_stl(lists: _Lists, module: TreeModule, properties: Properties, variant: CcVariant,
                 is_static_binary: bool, use_sdk: bool):
        """See cc/stl.go."""
        name = properties.string("stl", "none" if module.type in HEADER_TYPES else "")
        name = {"c++_shared": "libc++", "c++_static": "libc++_static"}.get(name, name)
        bionic = variant.target.is_bionic
        if variant.version and not use_sdk:
            name = "none"
        if name == "none":
            if bionic and module.name == "libc++" and not module.type.startswith("llvm_prebuilt_"):
                lists.static.append("libunwind")
            return
        if use_sdk:
            if name in ("", "system"):
                lists.shared.insert(0, "libstdc++")
                lists.headers.insert(0, "ndk_system")
            elif name == "libc++":
                lists.shared.append("ndk_libc++_shared")
                lists.static.append("libunwind")
            else:
                lists.static += ["ndk_libc++_static", "ndk_libc++abi", "libunwind"]
            return
        if variant.target.os == "windows":
            name = "libc++_static"
        elif name in ("", "system"):
            static = variant.link == "static" or is_static_binary
            name = "libc++_static" if static else "libc++"
        (lists.shared if name == "libc++" else lists.static).append(name)
        if bionic:
            lists.static += ["libc++demangle"] + (["libm", "libc"] if is_static_binary else []) + ["libunwind"]


def native_api_level(version: str, minimum: int = MIN_SDK_VERSION) -> str:
    """See NativeApiLevelFromUser()."""
    if version == "minimum":
        return str(minimum)
    version = str(SDK_CODENAMES.get(version, version))
    major = version.partition(".")[0]
    if not major.isdigit():
        return version
    return str(minimum) if int(major) < minimum else sdk_version(version)


def next_version(unstable: bool, versions: List[str]) -> str:
    return "" if unstable else str(int(versions[-1]) + 1) if versions else "1"


VERSION_SUFFIX = re.compile(r"-V\d+$")


def _has_optimizations(module: TreeModule) -> bool:
    """Whether the variants for profiles, LTO and ABI descriptions exist."""
    return module.type in CC_TYPES and module.type not in OBJECT_TYPES and not module.type.endswith("_object")


def _is_public_stub(properties: Properties, variant: CcVariant) -> bool:
    return _is_llndk(properties, variant) or variant.image in ("", "product") \
        and bool(properties.group("vendor_public_library").string("symbol_file"))


def _has_stubs(properties: Properties, variant: CcVariant) -> bool:
    if variant.image in ("vendor", "product") and properties.target(variant.image).bool("no_stubs"):
        return False
    stubs = properties.group("stubs")
    return bool(stubs.string("symbol_file") or stubs.strings("versions"))


def _sources(properties: Properties, is_test: bool = False) -> List[str]:
    """The modules in the properties that take files, as in ":name" and ":name{.tag}"."""
    result = []

    def visit(value):
        if isinstance(value, ast.StringExpr):
            match = SOURCE.match(value.value)
            if match:
                result.append(f"{match.group(1)}:{match.group(2)}" if match.group(1) else match.group(2))
        elif isinstance(value, ast.ListExpr):
            for item in value.values:
                visit(item)
        elif isinstance(value, ast.MapExpr):
            for item in value.properties:
                if "visibility" not in item.name and item.name not in ("apex_available", "libs") \
                        and not item.name.endswith("_libs") and (is_test or not item.name.startswith("test_config")):
                    visit(item.value)

    visit(properties.map)
    return result


SOURCE = re.compile(r"(//[^:]*)?:([^:{}]+)(?:\{.*\})?$")


def _is_llndk(properties: Properties, variant: CcVariant) -> bool:
    """Whether this is the variant that vendor code links against instead of the library."""
    return variant.image in ("vendor", "product") and not variant.target.native_bridge \
        and bool(properties.group("llndk").string("symbol_file"))


def _system_libraries(properties: Properties, groups: List[Properties], bionic: bool) -> List[str]:
    """An empty list is not the same as none."""
    for source in [*groups, properties]:
        value = source.map.get("system_shared_libs")
        if isinstance(value, ast.ListExpr):
            return extract_string_list(value)
    return list(SYSTEM_LIBRARIES) if bionic else []


def _unique(deps: List[Dep]) -> List[Dep]:
    return list(dict.fromkeys(d for d in deps if d.name))
