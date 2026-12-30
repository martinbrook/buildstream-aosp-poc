"""What the variants of Rust modules depend on, and how they are linked.

This follows build/soong/rust. A library can be an rlib, a dylib or a C library
("shared"). An rlib is also built once for each way to link the standard
library: rlib-std, dylib-std and, without it, rlib-core.
"""

from dataclasses import replace
from typing import List, Optional, Tuple

from . import ast
from .cc_deps import (
    BUILTINS, SHARED_TYPES, STATIC_TYPES, BOTH_TYPES, CcResolver, CcVariant, Dep, _is_llndk, _sources,
    _unique, native_api_level,
)
from .properties import Properties
from .tree import TreeModule

# The kinds of libraries that a type can be built as
LIBRARY_TYPES = {
    "rust_library": ("rlib", "dylib"), "rust_library_host": ("rlib", "dylib"),
    "rust_library_rlib": ("rlib",), "rust_library_host_rlib": ("rlib",),
    "rust_library_dylib": ("dylib",), "rust_library_host_dylib": ("dylib",),
    "rust_ffi": ("rlib", "shared"), "rust_ffi_host": ("rlib", "shared"),
    "rust_ffi_shared": ("shared",), "rust_ffi_host_shared": ("shared",),
    "rust_ffi_static": ("rlib",), "rust_ffi_host_static": ("rlib",),
    "rust_prebuilt_library": ("rlib", "dylib"), "rust_stdlib_prebuilt_host": ("rlib", "dylib"),
    "rust_prebuilt_rlib": ("rlib",), "rust_prebuilt_dylib": ("dylib",),
    "rust_toolchain_library": ("rlib", "dylib"),
    "rust_toolchain_library_rlib": ("rlib",), "rust_toolchain_library_dylib": ("dylib",),
}
# These have a "source" variant with the generated code, which the others use
SOURCE_TYPES = {
    "rust_bindgen", "rust_bindgen_host", "rust_protobuf", "rust_protobuf_host", "rust_aconfig_library",
    "aidl_rust_library", "sysprop_rust_library",
}
LIBRARY_TYPES.update({name: ("rlib", "dylib") for name in SOURCE_TYPES})
SYSROOT_TYPES = {"rust_prebuilt_library", "rust_prebuilt_rlib", "rust_prebuilt_dylib", "rust_stdlib_prebuilt_host"}
TEST_TYPES = {"rust_test", "rust_test_host", "rust_fuzz", "rust_fuzz_host", "rust_benchmark", "rust_benchmark_host"}
BINARY_TYPES = {"rust_binary", "rust_binary_host"} | TEST_TYPES
RUST_TYPES = set(LIBRARY_TYPES) | BINARY_TYPES | {
    "rust_proc_macro", "rust_prebuilt_proc_macro", "rust_object", "rust_object_host", "rust_toolchain_object",
    "rust_toolchain_object_host",
}

BIONIC = ["liblog", "libc", "libm", "libdl"]
STD = "libstd"
CORE = ["libcore.rust_sysroot", "libcompiler_builtins.rust_sysroot", "liballoc.rust_sysroot"]

# What a module accepts from its dependencies, the best first
COMPATIBLE = {"dylib-std": ["dylib-std", "rlib-core"], "rlib-std": ["rlib-std", "rlib-core"],
              "rlib-core": ["rlib-core", "rlib-std"]}


class Resolver(CcResolver):
    """The dependencies between the C, C++ and Rust modules of a tree."""

    def deps(self, module: TreeModule, variant: CcVariant) -> List[Dep]:
        if module.type not in RUST_TYPES:
            return super().deps(module, variant)
        properties = self.properties(module, variant.target)
        if not properties.bool("enabled", True):
            return []
        own = self._for_variant(module, properties, variant)
        kind, target, device = module.type, variant.target, variant.target.is_device
        is_library = kind in LIBRARY_TYPES
        linked_by_us = is_library and (variant.rust == "dylib" or variant.link == "shared")
        static = kind in BINARY_TYPES and device and properties.bool("static_executable")
        std = self.std_linkage(module, properties, variant)

        rlibs, rustlibs, macros = own.strings("rlibs"), own.strings("rustlibs"), own.strings("proc_macros")
        static_libs, shared_libs = own.strings("static_libs"), own.strings("shared_libs")
        whole_static, headers = own.strings("whole_static_libs"), []
        std_libraries = own.strings("stdlibs")
        crt: List[str] = []
        if is_library and std == "rlib-core" and own.map.get("stdlibs") is None:
            std_libraries = list(CORE)
        if not self._no_std(module, properties, variant):
            std_libraries.append(f"{STD}.linux-x86" if target.os == "linux_glibc" else STD)
        if target.os == "windows" and module.name != "libwinpthread":
            static_libs.append("libwinpthread")
        if kind == "rust_fuzz" or kind == "rust_fuzz_host":
            static_libs.append("libclang_rt.fuzzer")
            shared_libs.append("libc++")
            rlibs.append("liblibfuzzer_sys")
        elif kind in TEST_TYPES:
            rustlibs.append("libtest")
            if "benchmark" in kind:
                rustlibs.append("libcriterion")

        def add_bionic():
            (static_libs if static else shared_libs).extend(BIONIC)
            static_libs.extend((["libunwind"] if static else []) + [BUILTINS])

        if device and kind in BINARY_TYPES:
            add_bionic()
            memtag = self.memtag_heap(module, properties, variant)
            if memtag:
                whole_static.append(f"note_memtag_heap_{memtag}")
            crt = ["crtbegin_static" if static else "crtbegin_dynamic", "crtend_android"]
        elif device and linked_by_us and kind not in SYSROOT_TYPES:
            add_bionic()
            crt = ["crtbegin_so", "crtend_so"]
        elif target.os == "windows" and kind in BINARY_TYPES:
            crt = ["rsbegin.rust_sysroot", "rsend.rust_sysroot"]

        result: List[Dep] = []
        if kind in ("rust_bindgen", "rust_bindgen_host"):
            if device and not self._no_std(module, properties, variant):
                add_bionic()
            shared_libs += own.strings("shared_libs")
            static_libs += own.strings("static_libs")
            if variant.rust != "source":
                whole_static.append(own.string("static_inline_library"))
            headers += own.strings("header_libs")
            result.append(Dep("tool", own.string("custom_bindgen")))
        elif kind in ("rust_protobuf", "rust_protobuf_host"):
            rustlibs.append("libprotobuf")
            headers += shared_libs + own.strings("header_libs")
            if own.strings("grpc_protos"):
                rustlibs += ["libgrpcio", "libfutures"]
                headers.append("libprotobuf-cpp-full")
        elif kind == "rust_aconfig_library":
            rustlibs += ["libaconfig_storage_read_api", "liblazy_static", "liblogger", "liblog_rust"]
            result.append(Dep("aconfig", own.string("aconfig_declarations")))
        elif kind == "aidl_rust_library":
            rustlibs += ["libbinder_rs", *self._imported(module, properties), "libstatic_assertions", "libzerocopy"]
            macros.append("libasync_trait")
            result.append(Dep("aidl source", own.string("source_gen")))
        headers += own.strings("export_header_lib_headers")
        llndk = properties.group("llndk").strings("export_llndk_headers")
        if _is_llndk(properties, variant) and variant.link == "shared":
            headers += llndk
        elif device and not variant.image and not target.native_bridge:
            result += [Dep("llndk headers", name) for name in llndk]

        # As in deps() in rust.go: of a name that is there twice, the last one counts
        rlibs, rustlibs, macros, headers, shared_libs, static_libs, std_libraries, whole_static = (
            list(dict.fromkeys(reversed(names)))[::-1] for names in (
                rlibs, rustlibs, macros, headers, shared_libs, static_libs, std_libraries, whole_static))
        if variant.rust in ("rlib", "dylib") and kind in SOURCE_TYPES:
            result.append(Dep("rust source", module.name, rust="source"))
        if variant.link == "shared" and not variant.version and not _is_llndk(properties, variant):
            result += [Dep("own stubs", module.name, "shared", v) for v in self.stub_versions(module, variant)]
        result += [self._rust_dep(module, variant, name, ["rlib"], std) for name in rlibs]
        if variant.rust != "source":
            prefer_rlib = self._prefers_rlib(module, properties, variant)
            wanted = ["rlib"] if prefer_rlib else ["dylib", "rlib"]
            result += [self._rust_dep(module, variant, name, wanted, std) for name in rustlibs]
        elif kind.startswith("rust_protobuf"):
            result += [Dep("rust source", name, rust="source") for name in rustlibs if self._has_source(module, name)]
        result += [self._rust_dep(module, variant, name, ["rlib"], "rlib-core") for name in own.strings("no_std_rlibs")]
        result += [Dep("std", name, rust="dylib" if std == "dylib-std" else "rlib") for name in std_libraries]
        use_sdk = self._uses_sdk(properties, variant)
        from_ndk = []
        for name in shared_libs:
            library, _, version = name.partition("#")
            if use_sdk and library in self.ndk_libraries:
                level = native_api_level(properties.string("sdk_version"))
                from_ndk.append(Dep("shared", f"{library}.ndk", "shared", level))
            elif version == "impl":
                result.append(Dep("shared", library, "shared", "", True))
            else:
                version = native_api_level(version, 0) if variant.has_versions and version else ""
                result.append(Dep("shared", library, "shared", version))
        result += [Dep("whole static", name, "static") for name in whole_static]
        result += [Dep("static", name, "static") for name in static_libs]
        result += [Dep("header", name) for name in headers]
        level = ""
        if use_sdk:
            minimum = properties.string("min_sdk_version")
            level = native_api_level(properties.string("sdk_version") if minimum in ("", "apex_inherit") else minimum)
        result += [Dep("crt", name, "", level) for name in crt]
        result += [Dep("data", name, "shared") for name in own.strings("data_libs")]
        result += from_ndk
        result += [Dep("data", name) for name in own.strings("data_bins")]
        result += [Dep("proc macro", name) for name in macros]
        result += [Dep("source", name) for name in _sources(own, kind in TEST_TYPES)]
        result += [Dep("required", name) for name in
                   properties.strings("required") + properties.strings("vintf_fragment_modules")]
        if variant.hwasan:
            result.append(Dep("shared", "libclang_rt.hwasan", "shared"))
        if device:
            result.append(Dep("profile", self.settings.afdo_profiles.get(module.name, "")))
        return _unique(result)

    def resolve(self, module: TreeModule, variant: CcVariant, dep: Dep) -> Tuple[Optional[TreeModule], CcVariant]:
        if dep.kind in ("proc macro", "tool"):
            hosts = [t for t in self.targets if not t.is_device and t.is_64_bit and not t.host_cross]
            host = hosts[0] if hosts else variant.target
            return self.find(dep.name, module), CcVariant(host)
        found, result = super().resolve(module, variant, dep)
        if found is None or found.type not in RUST_TYPES:
            return found, result
        properties = self.properties(found, result.target)
        if found.type not in LIBRARY_TYPES or dep.link == "shared" and "shared" in LIBRARY_TYPES[found.type]:
            return found, result
        result = replace(result, link="")
        rust = dep.rust
        if not rust:
            kinds = self.library_kinds(found, properties, result)
            if kinds == ["shared"]:
                return found, replace(result, link="shared")
            rust = "source" if found.type in SOURCE_TYPES else next((k for k in kinds if k != "shared"), "")
        result = replace(result, rust=rust, std="", hwasan=self._has_hwasan(properties, variant, dep, rust))
        if rust == "rlib" and found.type not in SYSROOT_TYPES and not properties.bool("sysroot"):
            result = replace(result, std=dep.std or self.std_variants(found, properties, result)[0])
        return found, result

    @staticmethod
    def _has_hwasan(theirs: Properties, variant: CcVariant, dep: Dep, rust: str) -> bool:
        """See IncomingTransition() in cc/sanitize.go. The other sanitizers with variants do not exist for Rust."""
        sanitize = theirs.group("sanitize")
        return (variant.hwasan and rust == "rlib" and dep.kind in ("rustlib", "std", "static", "whole static", "header")
                and not sanitize.bool("never") and sanitize.bool("hwaddress", True))

    def _is_abi_library(self, module: TreeModule, variant: CcVariant) -> bool:
        return module.type in LIBRARY_TYPES or super()._is_abi_library(module, variant)

    def _transitions_apex(self, own: Properties, theirs: Properties, dep: Dep) -> bool:
        return not own.bool("apex_exclude") and not theirs.bool("apex_exclude")

    @staticmethod
    def library_kinds(module: TreeModule, properties: Properties, variant: CcVariant) -> List[str]:
        """See libraryTransitionMutator. The first is the default."""
        kinds = [k for k in LIBRARY_TYPES.get(module.type, ()) if properties.group(k).bool("enabled", True)]
        no_std = properties.bool("no_stdlibs") or module.type in SYSROOT_TYPES
        sysroot = properties.bool("sysroot") or module.type in SYSROOT_TYPES
        if not variant.target.is_device or no_std and not sysroot:
            kinds = [k for k in kinds if k != "dylib"]
        return kinds

    @staticmethod
    def std_variants(module: TreeModule, properties: Properties, variant: CcVariant) -> List[str]:
        """How an rlib can link the standard library. The first is the default."""
        if module.type in SYSROOT_TYPES or properties.bool("sysroot"):
            return [""]
        if not variant.target.is_device:
            return ["rlib-std"]
        if properties.bool("no_stdlibs"):
            return ["rlib-core"]
        core = ["rlib-core"] if properties.group("no_std").bool("enabled") else []
        return core + ["rlib-std", "dylib-std"]

    def std_linkage(self, module: TreeModule, properties: Properties, variant: CcVariant) -> str:
        """How a module links the standard library itself, empty for its own parts."""
        device = variant.target.is_device
        if module.type in LIBRARY_TYPES:
            if module.type in SYSROOT_TYPES or properties.bool("sysroot"):
                return ""
            if variant.std:
                return variant.std
            if self._no_std(module, properties, variant):
                return "rlib-core"
            if not device and variant.rust != "source":
                return "rlib-std"
        if module.type in TEST_TYPES or properties.bool("prefer_rlib") or not device \
                or module.type in BINARY_TYPES and properties.bool("static_executable"):
            return "rlib-std"
        return "dylib-std"

    @staticmethod
    def _no_std(module: TreeModule, properties: Properties, variant: CcVariant) -> bool:
        if module.type not in LIBRARY_TYPES:
            return properties.bool("no_stdlibs")
        if module.type in SYSROOT_TYPES or properties.bool("sysroot") or variant.std == "rlib-core":
            return True
        if variant.std or not variant.target.is_device and variant.rust != "source":
            return False
        return properties.bool("no_stdlibs")

    @staticmethod
    def _prefers_rlib(module: TreeModule, properties: Properties, variant: CcVariant) -> bool:
        if properties.bool("prefer_rlib") or module.type in TEST_TYPES or module.type.endswith("proc_macro"):
            return True
        if module.type in LIBRARY_TYPES:
            return variant.rust == "rlib"
        return not variant.target.is_device or properties.bool("static_executable")

    @staticmethod
    def _for_variant(module: TreeModule, properties: Properties, variant: CcVariant) -> Properties:
        """With the properties for one kind of library, which replace those of the module. See variantProperties()."""
        if module.type not in LIBRARY_TYPES:
            return properties
        no_std = properties.group("no_std")
        name = variant.rust or variant.link
        own = no_std if variant.std == "rlib-core" and no_std.names() else properties.group(name) if name else None
        if own is None or not own.map.properties:
            return properties
        names = {p.name for p in own.map.properties}
        others = [p for p in properties.map.properties if p.name not in names]
        return Properties.of(ast.MapExpr(others + own.map.properties))

    def _rust_dep(self, module: TreeModule, variant: CcVariant, name: str, kinds: List[str], std: str) -> Dep:
        """Choose the first kind of library that exists. See addVariantDep()."""
        found = self.find(name, module)
        if found is None and name.endswith("_nostd"):
            name = name[:-len("_nostd")]
            found = self.find(name, module)
        if found is not None:
            properties = self.properties(found, variant.target)
            available = self.library_kinds(found, properties, variant)
            standard = self.std_variants(found, properties, variant)
            for kind in kinds:
                if kind == "dylib" and kind in available:
                    return Dep("rustlib", name, rust=kind)
                if kind == "rlib" and kind in available:
                    for choice in COMPATIBLE.get(std, [""]):
                        if choice in standard:
                            return Dep("rustlib", name, rust=kind, std=choice)
        return Dep("rustlib", name, rust=kinds[-1], std=std)

    def _has_source(self, module: TreeModule, name: str) -> bool:
        found = self.find(name, module)
        return found is not None and found.type in SOURCE_TYPES

    def variants(self, module: TreeModule, variant: CcVariant) -> List[CcVariant]:
        """The variants of a library for one target and partition, without those for APEXes."""
        properties = self.properties(module, variant.target)
        if module.type not in LIBRARY_TYPES:
            links = self.links(module, variant) if module.type in STATIC_TYPES | SHARED_TYPES | BOTH_TYPES else [""]
            return [replace(variant, link=link) for link in links]
        result = [replace(variant, rust="source")] if module.type in SOURCE_TYPES else []
        for kind in self.library_kinds(module, properties, variant):
            if kind == "shared":
                result.append(replace(variant, link="shared"))
            elif kind == "rlib":
                choices = self.std_variants(module, properties, variant)
                result += [replace(variant, rust=kind, std=std) for std in choices]
            else:
                result.append(replace(variant, rust=kind))
        return result
