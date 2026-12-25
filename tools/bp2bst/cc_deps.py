"""What the variants of C and C++ modules depend on, and how they are linked.

This follows DepsMutator() of build/soong/cc: the properties of a module, the
default libraries of the platform, the C++ standard library and the crt*.o
files. Sanitizer runtimes and tools are not covered.
"""

from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Set

from . import ast
from .evaluator import BuildConfig, extract_string_list
from .properties import Properties
from .tree import Tree, TreeModule
from .variants import Target

SYSTEM_LIBRARIES = ["libc", "libm", "libdl"]
BUILTINS = "libclang_rt.builtins"

STATIC_TYPES = {
    "cc_library_static", "cc_library_host_static", "cc_prebuilt_library_static", "cc_atomslog_library_static",
    "art_cc_library_static", "libclang_rt_prebuilt_library_static", "llvm_prebuilt_library_static",
    "ndk_prebuilt_static_stl",
}
SHARED_TYPES = {
    "cc_library_shared", "cc_library_host_shared", "cc_prebuilt_library_shared", "cc_atomslog_library_shared",
    "libclang_rt_prebuilt_library_shared", "llvm_prebuilt_library_shared", "ndk_prebuilt_shared_stl",
    "cc_prebuilt_test_library_shared", "ndk_library", "cc_test_library", "art_cc_test_library",
}
BOTH_TYPES = {"cc_library", "cc_prebuilt_library", "cc_aconfig_library", "cc_atomslog_library", "art_cc_library"}
HEADER_TYPES = {"cc_library_headers", "cc_prebuilt_library_headers", "kernel_headers"}
TEST_TYPES = {"cc_test", "cc_test_host", "art_cc_test"}
BENCHMARK_TYPES = {"cc_benchmark", "cc_benchmark_host"}
BINARY_TYPES = {
    "cc_binary", "cc_binary_host", "cc_prebuilt_binary", "cc_prebuilt_test_binary", "cc_fuzz", "art_cc_binary",
} | TEST_TYPES | BENCHMARK_TYPES
OBJECT_TYPES = {"cc_object"}

STUBLESS_IMAGES = {"ramdisk", "vendor_ramdisk", "ota_recovery_ramdisk"}


@dataclass(frozen=True)
class CcVariant:
    target: Target
    image: str = ""
    link: str = ""  # "static", "shared", or empty for what is not a library
    sdk: bool = False
    version: str = ""  # of the stubs, empty for the implementation

    @property
    def has_versions(self) -> bool:
        """Whether libraries can have stubs here."""
        return self.target.is_device and self.image not in STUBLESS_IMAGES

    @property
    def can_use_sdk(self) -> bool:
        return self.target.is_device and not self.target.native_bridge and not self.image


@dataclass(frozen=True)
class Dep:
    kind: str
    name: str
    link: str = ""
    version: str = ""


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


class CcResolver:
    """The dependencies between the C and C++ modules of a tree."""

    def __init__(self, tree: Tree, config: BuildConfig):
        self.tree = tree
        self.config = config
        self.ndk_libraries: Set[str] = {m.name for m in tree.all_modules() if m.type == "ndk_library"}
        self._configs: Dict[tuple, BuildConfig] = {}
        self._cached = (None, None, None)

    def properties(self, module: TreeModule, target: Target) -> Properties:
        if self._cached[:2] != (id(module), target):
            config = self._configs.get((target.os, target.arch))
            if config is None:
                config = replace(self.config, os=target.os, arch=target.arch)
                self._configs[target.os, target.arch] = config
            self._cached = (id(module), target, Properties(self.tree.evaluate(module, config), target))
        return self._cached[2]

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
            return []
        if module.type == "ndk_library":
            return _unique([Dep("header", n) for n in properties.strings("export_header_libs")]
                           + [Dep("implementation", module.name, "shared")])

        llndk = _is_llndk(properties, variant)
        result: List[Dep] = []
        if module.type in BOTH_TYPES | SHARED_TYPES and variant.link == "shared":
            result += self._own_variants(module, properties, variant)

        if llndk:
            lists = _Lists(headers=properties.group("llndk").strings("export_llndk_headers"))
        elif properties.group("vendor_public_library").string("symbol_file") and variant.image in ("", "product"):
            lists = _Lists(headers=properties.group("vendor_public_library").strings("export_public_headers"))
        else:
            lists = self._lists(module, properties, variant)
            result += [Dep("generated", name) for name in properties.strings("generated_sources")
                       if name not in properties.strings("exclude_generated_sources")]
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
        use_sdk = self._uses_sdk(properties, variant)
        named = {name.partition("#")[0] for name in lists.shared}
        for name in lists.shared + [n for n in lists.late_shared if n not in named]:
            library, _, version = name.partition("#")
            if use_sdk and library in self.ndk_libraries:
                sdk_version = variant.version or properties.string("sdk_version")
                result.append(Dep("shared", f"{library}.ndk", "shared", sdk_version))
            else:
                version = version if variant.has_versions and version != "impl" else ""
                result.append(Dep("shared", library, "shared", version))
        result += [Dep("runtime", name, "shared") for name in lists.runtime]
        result += [Dep("object", name) for name in lists.objects + lists.crt]
        return _unique(result)

    def _uses_sdk(self, properties: Properties, variant: CcVariant) -> bool:
        """The variant for the platform does so as well unless it is split off."""
        return variant.can_use_sdk and (variant.sdk and bool(properties.string("sdk_version")))

    def _own_variants(self, module: TreeModule, properties: Properties, variant: CcVariant) -> List[Dep]:
        """What the shared variant of a library needs of its other variants."""
        result = []
        if "static" in self.links(module, variant) and not module.is_prebuilt:
            result.append(Dep("own static", module.name, "static"))
        if not variant.version and variant.has_versions and not _is_llndk(properties, variant):
            result += [Dep("own stubs", module.name, "shared", version) for version in self.stub_versions(module, variant)]
        return result

    def stub_versions(self, module: TreeModule, variant: CcVariant) -> List[str]:
        properties = self.properties(module, variant.target)
        stubs = properties.group("stubs")
        if not stubs.names() or not variant.has_versions:
            return []
        if variant.image in ("vendor", "product") and properties.group("llndk").string("symbol_file"):
            return []
        versions = stubs.strings("versions")
        return versions if versions and versions[-1] == "current" else versions + ["current"]

    def _lists(self, module: TreeModule, properties: Properties, variant: CcVariant) -> _Lists:
        """The libraries of a module, as in the linkerDeps() functions."""
        lists = _Lists()
        kind = module.type
        is_static_binary = kind in BINARY_TYPES and properties.bool("static_executable") \
            and variant.target.os != "windows"
        bionic = variant.target.is_device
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
            self._add_linker_deps(lists, properties, variant, kind, is_static_binary, use_sdk)
            if kind in BENCHMARK_TYPES:
                lists.static.append("libgoogle-benchmark")

        else:
            return lists

        self._add_stl(lists, module, properties, variant, is_static_binary, use_sdk)
        return lists

    def _add_linker_deps(self, lists: _Lists, properties: Properties, variant: CcVariant, kind: str,
                         is_static_binary: bool, use_sdk: bool):
        bionic = variant.target.is_device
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
        bionic = variant.target.is_device
        if variant.version and not use_sdk:
            name = "none"
        if name == "none":
            if bionic and module.name == "libc++":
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
            lists.static += ["libc++demangle", "libunwind"] + (["libm", "libc"] if is_static_binary else [])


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
