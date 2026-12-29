"""Modules that Soong creates from other modules.

An aidl_interface becomes a library for each language and version, for
example, and a java_sdk_library gets stubs for each API. This follows the
load hooks of Soong, and the names have to be the same, since other modules
use them. What images are made of (fsgen) is not covered: that is for the
description of the product.
"""

import glob
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import ast
from .evaluator import extract_bool, extract_string, extract_string_list, merge

# Properties that modules pass on: see commonProperties in android/module.go
INHERITED = (
    "enabled visibility licenses compile_multilib proprietary owner vendor soc_specific device_specific "
    "product_specific system_ext_specific system_other_specific recovery ramdisk vendor_ramdisk "
    "native_bridge_supported lfi_supported team use_generic_config"
).split()


@dataclass
class Settings:
    """What the names or the number of modules depend on."""

    # The AOSP tree, to find files that are not named in Android.bp
    root: str = ""
    product: str = "aosp_cf_x86_64_only_phone"
    aapt_characteristics: str = ""
    build_from_text_stub: bool = True
    platform_sdk_version_full: str = ""
    platform_sdk_extension_version: int = 0
    # Settings of the product by their names in Soong, for what is not used elsewhere
    variables: Dict[str, Any] = field(default_factory=dict)
    # Build flags, and the Soong config variable ANDROID:include_nonpublic_framework_api
    release_flags: Dict[str, Any] = field(default_factory=dict)
    partition_flags: Dict[str, str] = field(default_factory=dict)  # the lists of them that are installed
    nonpublic_framework_api: bool = False
    # Earlier versions of the policy that a vendor image may have, and that of ours
    sepolicy_compat_versions: List[str] = field(default_factory=list)
    board_sepolicy_version: str = ""
    vendor_api_level: str = ""
    page_size: str = "4096"
    page_size_macro: bool = True
    kernel_headers: List[str] = field(default_factory=list)
    # Control flow integrity: whether it is allowed, and where it is on by default
    enable_cfi: bool = True
    cfi_include_paths: List[str] = field(default_factory=list)
    cfi_exclude_paths: List[str] = field(default_factory=list)
    # Memory tagging of the heap, for programs on arm64: where it is on by default
    memtag_heap_sync_paths: List[str] = field(default_factory=list)
    memtag_heap_async_paths: List[str] = field(default_factory=list)
    memtag_heap_exclude_paths: List[str] = field(default_factory=list)
    sanitize_device: List[str] = field(default_factory=list)
    # The modules with a profile for optimization, and the label of its fdo_profile
    afdo_profiles: Dict[str, str] = field(default_factory=dict)
    # Whether the stubs of the APIs are made from the sources for droidstubs
    droidstubs_from_source: bool = False
    incremental_kotlin: bool = False
    minimize_java_debug_info: bool = False
    # The aconfig_value_sets with the flags of the release
    aconfig_value_sets: List[str] = field(default_factory=list)
    # The boot class path, as in "platform:framework" or "com.android.art:core-oj"
    boot_jars: List[str] = field(default_factory=list)
    apex_boot_jars: List[str] = field(default_factory=list)
    # What the boot image to test ART with has besides the boot class path: see art/build/boot
    art_test_jars: List[str] = field(
        default_factory=lambda: ["platform:core-icu4j-host", "platform:conscrypt-host"])
    # Resources of apps: which of them to keep, and the directories with changes to them
    aapt_config: List[str] = field(default_factory=list)
    aapt_preferred_config: str = ""
    apps_version_name: str = ""
    platform_version_name: str = ""
    device_overlays: List[str] = field(default_factory=list)
    product_overlays: List[str] = field(default_factory=list)
    enforce_rro_targets: List[str] = field(default_factory=list)
    enforce_rro_excluded: List[str] = field(default_factory=list)
    app_certificate: str = ""
    uncompress_privileged_dex: bool = True
    # From patterns for names of modules, as in "SystemUI:com.example.systemui"
    manifest_package_names: List[str] = field(default_factory=list)
    certificate_overrides: List[str] = field(default_factory=list)
    package_name_overrides: List[str] = field(default_factory=list)
    # Jars that the system server loads, with the APEX or "platform" before each
    system_server_jars: List[str] = field(default_factory=list)
    apex_system_server_jars: List[str] = field(default_factory=list)
    standalone_system_server_jars: List[str] = field(default_factory=list)
    apex_standalone_system_server_jars: List[str] = field(default_factory=list)
    # Ahead-of-time compilation: apps to compile in full, and which filter dex2oat has for others and for the system server
    system_server_apps: List[str] = field(default_factory=list)
    compiler_filter: str = ""
    server_compiler_filter: str = ""
    boot_image_flags: str = "--generate-mini-debug-info"
    boot_image_profiles: List[str] = field(default_factory=lambda: ["frameworks/base/boot/boot-image-profile.txt"])
    has_system_other: bool = True  # whether the compiled code of most apps goes to system_other
    # Where a partition is, if it is a directory of another, such as "system/product"
    partition_paths: Dict[str, str] = field(default_factory=dict)
    # Those jars, and others, that are called differently on the device
    jar_locations: Dict[Tuple[str, str], Tuple[str, str]] = field(default_factory=dict)
    # Files of the source that are in an image as they are, by their path in it
    copied_files: List[Tuple[str, str]] = field(default_factory=list)
    # Glob patterns relative to root, can be replaced for tests
    find: Optional[Callable[[str], List[str]]] = None
    # The symbolic links below a directory, with what they lead to
    links: Optional[Callable[[str], Dict[str, str]]] = None

    def files(self, pattern: str) -> List[str]:
        if self.find:
            return self.find(pattern)
        found = glob.glob(os.path.join(self.root, pattern), recursive=True)
        # Like Soong, this does not follow links to directories, but lists them as files
        links = self.links_below(re.split(r"[*?\[]", pattern)[0].rpartition("/")[0]) if "**" in pattern else {}
        paths = {os.path.relpath(p, self.root) for p in found if os.path.islink(p) or not os.path.isdir(p)}
        return sorted((p for p in paths if not any(p.startswith(f"{d}/") for d in links)), key=glob_order)

    def links_below(self, directory: str) -> Dict[str, str]:
        """The symbolic links below a directory, with the paths that they lead to."""
        if self.links or self.find:
            return self.links(directory) if self.links else {}
        result = {}
        for parent, directories, files in os.walk(os.path.join(self.root, directory)):
            for path in (os.path.join(parent, name) for name in directories + files):
                if os.path.islink(path):
                    target = os.path.normpath(os.path.join(parent, os.readlink(path)))
                    result[os.path.relpath(path, self.root)] = os.path.relpath(target, self.root)
        return result


def glob_order(path: str) -> Tuple[List[str], str]:
    directory, _, name = path.rpartition("/")
    return directory.split("/"), name


class Parent:
    """The properties of the module that creates others."""

    def __init__(self, path: str, module: ast.Module, settings: Settings):
        self.path = path
        self.module = module
        self.name = module.name
        self.settings = settings
        self.created: List[ast.Module] = []

    def raw(self, *names: str) -> Optional[ast.Expression]:
        value: Any = self.module
        for name in names:
            value = value.get(name) if isinstance(value, (ast.MapExpr, ast.Module)) else None
        return value

    def text(self, *names: str) -> Optional[str]:
        return extract_string(self.raw(*names))

    def list(self, *names: str) -> List[str]:
        return extract_string_list(self.raw(*names))

    def flag(self, *names: str, default: Optional[bool] = False) -> Optional[bool]:
        value = extract_bool(self.raw(*names))
        return default if value is None else value

    def create(self, module_type: str, name: str, **properties):
        """Add a module. Properties that are None are left out."""
        inherited = [p for p in self.module.properties if p.name in INHERITED]
        own = to_ast({k: v for k, v in properties.items() if v is not None})
        merged = merge(ast.MapExpr(inherited), own)
        self.created.append(ast.Module(module_type, [ast.Property("name", ast.StringExpr(name))] + merged.properties))


def to_ast(value) -> ast.Expression:
    if isinstance(value, bool):
        return ast.BoolExpr(value)
    if isinstance(value, int):
        return ast.IntExpr(value)
    if isinstance(value, str):
        return ast.StringExpr(value)
    if isinstance(value, (list, tuple)):
        return ast.ListExpr([to_ast(v) for v in value])
    if isinstance(value, dict):
        return ast.MapExpr([ast.Property(k, to_ast(v)) for k, v in value.items() if v is not None])
    return value


# ---- AIDL: system/tools/aidl/build ---------------------------------------------


# Names that android/api_levels.go knows
SDK_CODENAMES = {
    "G": 9, "I": 14, "J": 16, "J-MR1": 17, "J-MR2": 18, "K": 19, "L": 21, "L-MR1": 22, "M": 23, "N": 24, "N-MR1": 25,
    "O": 26, "O-MR1": 27, "P": 28, "Q": 29, "R": 30, "S": 31, "S-V2": 32, "Tiramisu": 33, "UpsideDownCake": 34,
    "VanillaIceCream": 35, "Baklava": 36, "CinnamonBun": 37,
}


def aidl_versions(parent: Parent) -> Dict[str, List[str]]:
    """The frozen versions, and what each of them imports."""
    imports = parent.list("imports")
    versions = {v: imports for v in parent.list("versions")}
    with_info = parent.raw("versions_with_info")
    if not versions and isinstance(with_info, ast.ListExpr):
        versions = {extract_string(v.get("version")): extract_string_list(v.get("imports")) for v in with_info.values}
    return versions


def _aidl_interface(parent: Parent):
    name = parent.name
    versions = aidl_versions(parent)
    unstable = parent.flag("unstable")
    next_version = "" if unstable else str(int(list(versions)[-1]) + 1) if versions else "1"

    def backend(lang, *names, default=None):
        value = parent.raw("backend", lang, *names)
        return default if value is None else value

    def sources(version):
        if version == next_version:
            return parent.list("srcs"), parent.text("local_include_dir")
        root = f"aidl_api/{name}/{version}"
        prefix = parent.path + "/" if parent.path else ""
        return [p[len(prefix):] for p in parent.settings.files(f"{prefix}{root}/**/*.aidl")], root

    common = {
        p: parent.raw(p)
        for p in ("host_supported", "vendor_available", "odm_available", "product_available", "recovery_available",
                  "double_loadable")
    }

    def add(lang, version, source_name, module_name):
        srcs, aidl_root = sources(version)
        if not srcs:
            return
        kind = "cpp" if lang == "cpp-analyzer" else lang
        imports = parent.list("imports") if version == next_version else versions[version]
        min_sdk_version = backend(kind, "min_sdk_version", default=parent.raw("min_sdk_version"))
        frozen = parent.flag("frozen")
        gen_trace = kind in ("ndk", "rust") or kind == "java" and bool(
            extract_bool(backend(kind, "platform_apis")) or parent.flag("gen_trace"))
        own_trace = extract_bool(backend(kind, "gen_trace"))
        gen_trace = lang != "cpp-analyzer" and (gen_trace if own_trace is None else own_trace)
        sdk_version, level = None, min_sdk_version
        if lang == "java":
            sdk_version = backend("java", "sdk_version")
            if sdk_version is None and not extract_bool(backend("java", "platform_apis")):
                sdk_version = "system_current"
            if level is None and sdk_version is not None:
                level = (sdk_version if isinstance(sdk_version, str) else extract_string(sdk_version)).rpartition("_")[2]
        parent.create(
            "aidl_gen_rule", source_name,
            srcs=srcs, aidl_root=aidl_root, imports=imports, headers=parent.raw("headers"),
            stability=parent.raw("stability"), min_sdk_version=level, lang=lang, base_name=name,
            version=version if versions or lang == "java" else "", unstable=unstable, gen_trace=gen_trace,
            gen_log=backend(kind, "gen_log"), gen_rpc=backend(kind, "gen_rpc"),
            gen_mockall=backend(kind, "gen_mockall"), platform_apis=backend(kind, "platform_apis"),
            flags=["-Weverything -Wno-missing-permission-annotation"] + parent.list("flags")
            if version == next_version and not frozen else [],
        )
        # How to find the libraries of the interfaces that this one imports
        interface = {"name": name, "lang": lang, "version": version, "imports": imports}
        if lang in ("cpp", "ndk", "cpp-analyzer"):
            _aidl_cc(parent, lang, module_name, source_name, common, backend, min_sdk_version, gen_trace, interface)
        elif lang == "java":
            parent.create(
                # The version of Java in aidl-java-module-defaults has no effect in Soong
                "java_library", module_name, installable=True,
                sdk_version=sdk_version, srcs=[":" + source_name], apex_available=backend("java", "apex_available"),
                min_sdk_version=min_sdk_version, libs=["framework-annotations-lib"],
                static_libs=backend("java", "additional_libs"), is_stubs_module=True, lint=backend("java", "lint"),
                aidl_interface=interface)
        else:
            versioned = f"{name}-V{version}" if version else name
            parent.create(
                "aidl_rust_library", module_name, source_gen=source_name, crate_name=_rust_name(name),
                stem="lib" + _rust_name(versioned), source_stem=_rust_name(versioned), defaults=["aidl-rust-module-defaults"],
                host_supported=common["host_supported"], vendor_available=common["vendor_available"],
                product_available=common["product_available"], recovery_available=common["recovery_available"],
                apex_available=backend("rust", "apex_available"), min_sdk_version=min_sdk_version,
                rustlibs=backend("rust", "additional_rustlibs"), features=["std"],
                no_std={"enabled": bool(extract_bool(backend("rust", "enable_no_std")))}, aidl_interface=interface)

    for lang in ("cpp", "ndk", "java", "rust"):
        if extract_bool(backend(lang, "enabled")) is False:
            continue
        for version in [next_version, *versions]:
            base = f"{name}-V{version}" if version else name
            add(lang, version, f"{base}-{lang}-source", f"{base}-{lang}")
    if extract_bool(backend("cpp", "enabled")) is not False and not parent.list("imports"):
        add("cpp-analyzer", next_version, f"{name}-cpp-analyzer-source", f"{name}-cpp-analyzer")

    parent.create("phony_aidl_interface", name)


def _aidl_cc(parent, lang, module_name, source_name, common, backend, min_sdk_version, gen_trace, interface):
    exported = ["libbinder_ndk"] if lang == "ndk" else ["libbinder", "libutils"]
    kind = "ndk" if lang == "ndk" else "cpp"
    shared = exported + extract_string_list(backend(kind, "additional_shared_libraries"))
    if lang == "cpp" and gen_trace:
        shared.append("libcutils")
    properties = dict(common)
    if kind == "cpp":
        # libbinder is not available there
        properties["product_available"] = None
    warnings = ["-Wextra", "-Wall", "-Werror", "-Wextra-semi"]
    if lang == "cpp-analyzer":
        version = interface["version"]
        base = f"{interface['name']}-V{version}" if version else interface["name"]
        parent.create(
            "cc_binary", module_name, **properties, defaults=["aidl-cpp-module-defaults"], installable=True,
            generated_sources=[source_name], generated_headers=[source_name], export_generated_headers=[source_name],
            shared_libs=exported + [f"{base}-cpp"] + shared[len(exported):], static_libs=["aidl-analyzer-main"],
            header_libs=backend("cpp", "additional_header_libraries"), export_shared_lib_headers=exported,
            cflags=warnings, ldflags=backend("cpp", "ldflags"), min_sdk_version=min_sdk_version)
        return
    if lang == "ndk":
        stability = {"cflags": ["-DBINDER_STABILITY_SUPPORT"]}
        properties["target"] = {"platform": stability, "vendor": stability, "product": stability}
        is_vendor = any(parent.flag(p) for p in ("vendor", "soc_specific", "proprietary"))
        if extract_bool(backend("ndk", "apps_enabled")) is not False and not is_vendor:
            properties["sdk_version"] = backend("ndk", "sdk_version", default="current")
            properties["stl"] = "c++_shared"
    parent.create(
        "cc_library", module_name, **properties, defaults=["aidl-cpp-module-defaults"],
        cmake_snapshot_supported=parent.raw("cmake_snapshot_supported"),
        generated_sources=[source_name], generated_headers=[source_name], export_generated_headers=[source_name],
        shared_libs=shared, header_libs=backend(kind, "additional_header_libraries"),
        export_shared_lib_headers=exported, cflags=extract_string_list(backend(kind, "cflags")) + warnings,
        ldflags=backend(kind, "ldflags"), apex_available=backend(kind, "apex_available"),
        min_sdk_version=min_sdk_version, include_build_directory=False, aidl_interface=interface)


def _rust_name(name: str) -> str:
    return re.sub("[-.]", "_", name)


# ---- HIDL: system/tools/hidl/build ---------------------------------------------

HIDL_CORE = ("android.hidl.base@", "android.hidl.manager@")

HIDL_MIN_SDK_VERSION = {
    "android.hardware.audio.common@6.0": "31",
    "android.hardware.automotive.audiocontrol@1.0": "31",
    "android.hardware.automotive.audiocontrol@2.0": "31",
    "android.hardware.automotive.vehicle@2.0": "31",
    "android.hardware.health@1.0": "31",
    "android.hardware.health@2.0": "31",
    "android.hardware.audio.common@5.0": "30",
    "android.hardware.tetheroffload.config@1.0": None,
    "android.hardware.tetheroffload.control@1.0": None,
    "android.hardware.tetheroffload.control@1.1": None,
    "android.hardware.radio@1.0": None,
    "android.hidl.base@1.0": None,
}
HIDL_MIN_SDK_VERSION_30 = re.compile(
    r"android\.hardware\.(bluetooth(\.a2dp)?@1\.|bluetooth\.audio@2\.[0-2]$|neuralnetworks@1\.[0-3]$|"
    r"wifi@1\.[0-6]$|wifi\.hostapd@1\.[0-3]$|wifi\.supplicant@1\.[0-4]$)|android\.hidl\.manager@1\.[0-2]$")

HIDL_DOUBLE_LOADABLE = (
    "android.frameworks.bufferhub@1.0", "android.hardware.camera.common@", "android.hardware.camera.device@",
    "android.hardware.cas@1.0", "android.hardware.cas.native@1.0", "android.hardware.configstore@",
    "android.hardware.drm@", "android.hardware.graphics.allocator@", "android.hardware.graphics.bufferqueue@",
    "android.hardware.graphics.common@", "android.hardware.graphics.mapper@", "android.hardware.media@",
    "android.hardware.media.bufferpool@", "android.hardware.media.c2@", "android.hardware.media.omx@",
    "android.hardware.memtrack@1.0", "android.hardware.neuralnetworks@", "android.hardware.power@",
    "android.hidl.allocator@", "android.hidl.memory@", "android.hidl.memory.token@", "android.hidl.safe_union@",
    "android.hidl.token@", "android.hardware.renderscript@", "android.system.suspend@1.0",
)


def _hidl_min_sdk_version(name: str) -> Optional[str]:
    if name in HIDL_MIN_SDK_VERSION:
        return HIDL_MIN_SDK_VERSION[name]
    return "30" if HIDL_MIN_SDK_VERSION_30.match(name) else "29"


def _hidl_interface(parent: Parent):
    name = parent.name
    package, _, version = name.partition("@")
    java = f"{package}-V{version}"
    directory = f"{package.replace('.', '/')}/{version}/"
    srcs = parent.list("srcs")
    interfaces = [s[1:-len(".hal")] for s in srcs if s.startswith("I")]
    types = [s[:-len(".hal")] for s in srcs if not s.startswith("I")]
    dependencies = parent.list("interfaces")
    min_sdk_version = _hidl_min_sdk_version(name)
    apex_available = parent.raw("apex_available")

    def generate(suffix, language, outputs=(), base=name):
        parent.create("hidl_gen_rule", base + suffix, language=language, fq_name=name, root=parent.raw("root"),
                      interfaces=dependencies, inputs=srcs, outputs=list(outputs))

    parent.create("filegroup", f"{name}_hal", srcs=srcs)
    generate("_genc++", "c++-sources",
             [f"{directory}{i}All.cpp" for i in interfaces] + [f"{directory}{t}.cpp" for t in types])
    generate("_genc++_headers", "c++-headers",
             [f"{directory}{prefix}{i}.h" for prefix in ("I", "Bs", "BnHw", "BpHw", "IHw") for i in interfaces]
             + [f"{directory}{prefix}{t}.h" for prefix in ("", "hw") for t in types])

    if not name.startswith(HIDL_CORE):
        libraries = [d for d in dependencies if not d.startswith(HIDL_CORE)]
        parent.create(
            "cc_library", name, host_supported=True, recovery_available=True,
            vendor_available=None if parent.flag("odm_available") else True,
            odm_available=parent.raw("odm_available"),
            product_available=None if parent.flag("product_specific") else True,
            double_loadable=name.startswith(HIDL_DOUBLE_LOADABLE), defaults=["hidl-module-defaults"],
            generated_sources=[f"{name}_genc++"], generated_headers=[f"{name}_genc++_headers"],
            export_generated_headers=[f"{name}_genc++_headers"],
            shared_libs=libraries + ["libhidlbase", "liblog", "libutils", "libcutils"],
            export_shared_lib_headers=libraries + ["libhidlbase", "libutils"],
            apex_available=apex_available, min_sdk_version=min_sdk_version)

    java_common = dict(defaults=["hidl-java-module-defaults"], sdk_version="core_current",
                       apex_available=apex_available, min_sdk_version=min_sdk_version, is_stubs_module=True)
    if parent.flag("gen_java", default=True):
        generate("-java_gen_java", "java", ["srcs.srcjar"], java)
        java_common.update(installable=True)
        java_dependencies = [f"{d.replace('@', '-V')}-java" for d in dependencies]
        source = [f":{java}-java_gen_java"]
        parent.create("java_library", f"{java}-java", srcs=source, libs=["hwbinder.stubs"],
                      static_libs=java_dependencies, **java_common)
        parent.create("java_library", f"{java}-java-shallow", srcs=source,
                      libs=java_dependencies + ["hwbinder.stubs"], **java_common)
        del java_common["installable"]
    if parent.flag("gen_java_constants"):
        generate("-java-constants_gen_java", "java-constants",
                 [f"{package.replace('.', '/')}/V{version.replace('.', '_')}/Constants.java"], java)
        parent.create("java_library", f"{java}-java-constants", srcs=[f":{java}-java-constants_gen_java"],
                      **java_common)

    generate("-hidl-lint", "lint")
    generate("-inheritance-hierarchy", "inheritance-hierarchy")


# ---- Other generators of source code -------------------------------------------


def _sysprop_library(parent: Parent):
    name = parent.name
    srcs = parent.list("srcs")
    vendor = any(parent.flag(p) for p in ("vendor", "soc_specific", "proprietary", "device_specific"))
    product = parent.flag("product_specific")
    is_platform = parent.text("property_owner") == "Platform"
    stub = "sysprop-library-stub-" + ("vendor" if vendor else "product" if product else "platform")
    scope = "public" if product or (is_platform and vendor) else "internal"
    cc_name = "lib" + name
    parent.create(
        "cc_library_static" if cc_name == "libPlatformProperties" else "cc_library", cc_name, srcs=srcs,
        sysprop={"platform": is_platform},
        target={"android": {"header_libs": ["libbase_headers"], "shared_libs": ["liblog"]},
                "host": {"static_libs": ["libbase", "liblog"]}},
        **{p: parent.raw(p) for p in (
            "recovery_available", "vendor_available", "product_available", "ramdisk_available",
            "vendor_ramdisk_available", "host_supported", "apex_available")},
        min_sdk_version=parent.raw("cpp", "min_sdk_version"), cflags=parent.raw("cpp", "cflags"),
        ldflags=parent.raw("cpp", "ldflags"))
    parent.create("sysprop_java_gen_rule", f"{name}_java_gen", srcs=srcs, scope=scope)
    public = f"{name}_public" if is_platform and not vendor and not product else None
    parent.create(
        "java_library", name, srcs=[f":{name}_java_gen"], installable=parent.raw("installable"),
        sdk_version="core_current", libs=[stub], sysprop_public_stub=public,
        apex_available=parent.raw("apex_available"), min_sdk_version=parent.raw("java", "min_sdk_version"))
    if public:
        parent.create("sysprop_java_gen_rule", f"{name}_java_gen_public", srcs=srcs, scope="public")
        parent.create("java_library", public, srcs=[f":{name}_java_gen_public"], installable=False,
                      sdk_version="core_current", libs=[stub], stem=name)
    crate = _rust_name(name.lower())
    parent.create("sysprop_rust_library", f"lib{crate}_rust", sysprop_srcs=srcs, scope=scope, crate_name=crate,
                  installable=parent.raw("installable"), rustlibs=["liblog_rust", "librustutils"],
                  vendor_available=parent.raw("vendor_available"), min_sdk_version="29",
                  product_available=parent.raw("product_available"), apex_available=parent.raw("apex_available"))


def _java_stats_log_library(parent: Parent):
    package, class_name = parent.text("package_name"), parent.text("class_name")
    command = ("$(location stats-log-api-gen) --java $(out) --module " + (parent.text("module_name") or "")
               + f" --javaPackage {package} --javaClass {class_name}")
    min_sdk_version = parent.text("min_sdk_version") or ""
    if min_sdk_version.isdigit():
        command += f" --minApiLevel {min_sdk_version}"
    if parent.flag("non_static"):
        command += " --nonStatic"
    if parent.flag("worksource_support"):
        command += " --worksource"
    libs = ["androidx.annotation_annotation", "hide-annotation-lib"] + parent.list("libs")
    if parent.text("vendor_proto"):
        command += f" --vendor-proto {parent.text('vendor_proto')}"
        if "android.frameworks.stats-V2-java" not in libs:
            libs.append("android.frameworks.stats-V2-java")
    parent.create("genrule", f"{parent.name}-java-gen", tools=["stats-log-api-gen"], cmd=command,
                  out=[f"{package.replace('.', '/')}/{class_name}.java"], srcs=parent.raw("srcs"))
    parent.create("java_library", parent.name, srcs=[f":{parent.name}-java-gen"], libs=libs,
                  **{p: parent.raw(p) for p in ("sdk_version", "platform_apis", "min_sdk_version", "apex_available",
                                                "system_modules", "host_supported")})


def _tradefed_binary(parent: Parent):
    parent.create("tradefed_binary_gen", f"{parent.name}-gen",
                  **{p: parent.raw(p) for p in ("short_name", "full_name", "suite_arch", "version")})


# ---- Java APIs: java/sdk_library*.go, java/droidstubs.go, java/prebuilt_apis.go --


@dataclass(frozen=True)
class ApiScope:
    name: str
    extends: Optional[str]
    file_prefix: str = ""
    suffix: str = ""
    by_default: str = ""  # what enables it unless other scopes are enabled explicitly
    droidstubs_args: tuple = field(default=())
    stable: bool = True  # whether it has to stay compatible

    @property
    def property(self):
        return self.name.replace("-", "_")


API_SCOPES = {
    s.name: s for s in (
        ApiScope("public", None, "", "", "always"),
        ApiScope("system", "public", "system-", ".system", "standard_libs"),
        ApiScope("test", "system", "test-", ".test", "standard_libs", stable=False),
        ApiScope("module-lib", "system", "module-lib-", ".module_lib"),
        ApiScope("system-server", "public", "system-server-", ".system_server",
                 droidstubs_args=("--hide", "InternalClasses")),
    )
}


def _sdk_library_scopes(parent: Parent) -> List[ApiScope]:
    explicit = any(parent.raw(s.property, "enabled") is not None for s in API_SCOPES.values())
    sdk_version = parent.text("sdk_version") or ""
    standard_libs = not (sdk_version == "none" or sdk_version.startswith("core_"))
    result = []
    for scope in API_SCOPES.values():
        if explicit:
            default = scope.name == "public"
        else:
            default = scope.by_default == "always" or (scope.by_default == "standard_libs" and standard_libs)
        if parent.flag(scope.property, "enabled", default=default):
            result.append(scope)
    return result


def _java_sdk_library(parent: Parent):
    name = parent.name
    settings = parent.settings
    libs, static_libs = parent.list("libs"), parent.list("static_libs")
    system_modules = parent.raw("system_modules")
    common = dict(sdk_library=name, system_modules=system_modules)
    from_text = settings.build_from_text_stub and parent.flag("build_from_text_stub", default=True)

    for scope in _sdk_library_scopes(parent):
        scope_libs = parent.list("stub_only_libs") + parent.list(scope.property, "libs")
        stubs = f"{name}.stubs{scope.suffix}"
        exportable = f"{name}.stubs.exportable{scope.suffix}"
        source = f"{name}.stubs.source{scope.suffix}"
        api_dir = parent.text("api_dir") or "api"
        compared = scope.stable and not parent.flag("unsafe_ignore_missing_latest_api")
        parent.create(
            "droidstubs", source, srcs=parent.list("srcs") + parent.list("api_srcs"), installable=False,
            exclude_srcs=parent.raw("exclude_srcs"), sdk_version=parent.raw("sdk_version"),
            api_surface=parent.text(scope.property, "api_surface") or scope.name,
            libs=libs + static_libs + scope_libs, aidl=parent.raw("aidl"), java_version=parent.raw("java_version"),
            annotations_enabled=parent.raw("annotations_enabled"),
            merge_annotations_dirs=parent.raw("merge_annotations_dirs"),
            merge_inclusion_annotations_dirs=parent.raw("merge_inclusion_annotations_dirs"),
            aconfig_declarations=parent.raw("aconfig_declarations"), arg_files=parent.raw("droiddoc_option_files"),
            args=" ".join(_droidstubs_args(parent, scope)), output_javadoc_comments=scope.name == "public" or None,
            previous_api=f":{_latest_api(parent, scope)}",
            check_api={"current": {"api_file": f"{api_dir}/{scope.file_prefix}current.txt",
                                   "removed_api_file": f"{api_dir}/{scope.file_prefix}removed.txt"},
                       "api_lint": {
                           "enabled": True, "new_since": f":{_latest_api(parent, scope)}",
                           "baseline_file": f"{api_dir}/{scope.file_prefix}lint-baseline.txt",
                       } if compared and parent.flag("api_lint", "enabled") else {},
                       "last_released": {
                           "enabled": compared,
                           "api_file": f":{_latest_api(parent, scope)}",
                           "removed_api_file": f":{_latest_api(parent, scope, removed=True)}",
                           "baseline_file": f":{_latest_incompatibilities(parent, scope)}"}}, **common)

        annotations = parent.flag("annotations_enabled") and extract_string(system_modules) != "none"
        no_system_modules = extract_string(system_modules) == "none"
        compiled = dict(
            sdk_version=_stubs_sdk_version(parent, scope), patch_module=parent.raw("patch_module"),
            installable=False, libs=scope_libs + (["stub-annotations"] if annotations else []),
            static_libs=parent.raw("stub_only_static_libs"), openjdk9=parent.raw("openjdk9"),
            jarjar_rules=":stub-annotations-jarjar-rules" if no_system_modules else None, is_stubs_module=True,
            java_version=settings.release_flags.get("RELEASE_SDK_JAVA_VERSION") or "1.8",
            stub_contributing_api=scope.name, **common)
        extra = [":stub-annotations-sources"] if no_system_modules else []
        parent.create("java_library", f"{stubs}.from-source", srcs=extra + [f":{source}"], **compiled)
        parent.create("java_library", f"{exportable}.from-source", srcs=extra + [f":{source}{{.exportable}}"],
                      **compiled)
        if from_text:
            contributions = []
            current: Optional[ApiScope] = scope
            while current:
                contributions.append(f"{name}.stubs.source{current.suffix}.api.contribution")
                current = API_SCOPES.get(current.extends or "")
            if scope.name == "public" and name in ADDITIONAL_CONTRIBUTIONS:
                contributions.append(ADDITIONAL_CONTRIBUTIONS[name])
            parent.create(
                "java_api_library", f"{stubs}.from-text", api_contributions=contributions,
                libs=libs + static_libs + scope_libs, static_libs=parent.raw("stub_only_static_libs"),
                enable_validation=True, stubs_type="everything", sdk_version=parent.raw("sdk_version"),
                previous_api=f":{_latest_api(parent, scope)}", **common)

        shared = parent.flag("shared_library", default=True) and not parent.flag("api_only")
        top_level = dict(
            sdk_version=_stubs_sdk_version(parent, scope), is_stubs_module=True, stub_contributing_api=scope.name,
            compile_dex=parent.raw("compile_dex") if shared else True, **common)
        parent.create("java_library", stubs,
                      static_libs=[f"{stubs}.from-{'text' if from_text else 'source'}"],
                      exported_static_libs=[f"{stubs}.from-{'text' if from_text else 'source'}"], **top_level)
        parent.create("java_library", exportable, static_libs=[f"{exportable}.from-source"], **top_level)

    if not parent.flag("api_only"):
        _sdk_library_implementation(parent, libs, static_libs)


ADDITIONAL_CONTRIBUTIONS = {
    "legacy.i18n.module.platform.api": "i18n.module.public.api.stubs.source.api.contribution",
    "stable.i18n.module.platform.api": "i18n.module.public.api.stubs.source.api.contribution",
    "conscrypt.module.platform.api": "conscrypt.module.public.api.stubs.source.api.contribution",
}

# Properties of java_sdk_library that say nothing about the implementation
SDK_LIBRARY_ONLY = {
    "name", "defaults", "libs", "static_libs", "impl_only_libs", "impl_only_static_libs", "impl_library_visibility",
    "stubs_library_visibility", "stubs_source_visibility", "stub_only_libs", "stub_only_static_libs", "api_packages",
    "api_only", "api_lint", "api_srcs", "api_dir", "droiddoc_options", "droiddoc_option_files", "shared_library",
    "dist_group", "dist_stem", "no_dist", "unsafe_ignore_missing_latest_api", "build_from_text_stub",
    "annotations_enabled", "merge_annotations_dirs", "merge_inclusion_annotations_dirs", "aconfig_declarations",
    "doctag_files", *(s.property for s in API_SCOPES.values()),
}


def _sdk_library_implementation(parent: Parent, libs: List[str], static_libs: List[str]):
    own = {
        p.name: p.value for p in parent.module.properties if p.name not in SDK_LIBRARY_ONLY and p.name not in INHERITED
    }
    own.setdefault("installable", True)
    own.update(libs=libs + parent.list("impl_only_libs"), stem=parent.name, sdk_library=parent.name,
               static_libs=static_libs + parent.list("impl_only_static_libs"))
    parent.create("java_library", f"{parent.name}.impl", **own)
    if parent.flag("shared_library", default=True):
        parent.create(
            "sdk_library_xml", f"{parent.name}.xml", lib_name=parent.name,
            sdk_library_min_api_level=parent.text("min_sdk_version") or "current",
            impl_only_libs=parent.raw("impl_only_libs"), libs=[n for n in libs if n not in ("ext", "framework")],
            **{p: parent.raw(p) for p in ("apex_available", "on_bootclasspath_since", "on_bootclasspath_before",
                                          "min_device_sdk", "max_device_sdk", "uses_libs")})


def _droidstubs_args(parent: Parent, scope: ApiScope) -> List[str]:
    packages = parent.list("api_packages")
    args = [f"--stub-packages {':'.join(packages)}"] if packages else []
    args += parent.list("droiddoc_options")
    hidden = ["HiddenSuperclass"]
    if parent.flag("api_lint", "legacy_errors_allowed", default=True):
        hidden += ["BroadcastBehavior", "DeprecationMismatch", "MissingPermission", "SdkConstant", "Todo"]
    args.append(" ".join(f"--hide {h}" for h in hidden))
    return args + list(scope.droidstubs_args)


def latest_api(name: str, stem: str, scope: str, removed: bool = False, may_be_missing: bool = False) -> str:
    """The module with the last API of a java_sdk_library that was released."""
    if may_be_missing:
        return "default-unsafe-ignore-missing-latest-api"
    return f"{stem or name}{'-removed' if removed else ''}.api.combined.{scope}.latest"


def _latest_api(parent: Parent, scope: ApiScope, removed: bool = False) -> str:
    return latest_api(parent.name, parent.text("dist_stem") or "", scope.name, removed,
                      bool(parent.flag("unsafe_ignore_missing_latest_api")))


def _latest_incompatibilities(parent: Parent, scope: ApiScope) -> str:
    if parent.flag("unsafe_ignore_missing_latest_api"):
        return _latest_api(parent, scope)
    return f"{parent.text('dist_stem') or parent.name}-incompatibilities.api.{scope.name}.latest"


def _stubs_sdk_version(parent: Parent, scope: ApiScope) -> str:
    explicit = parent.text(scope.property, "sdk_version")
    if explicit:
        return explicit
    own = parent.text("sdk_version") or ""
    if own == "none" or own.startswith("core_"):
        return own
    return {"public": "current", "module-lib": "module_current"}.get(
        scope.name, scope.name.replace("-", "_") + "_current")


def _java_sdk_library_import(parent: Parent):
    name = parent.name
    preferred = dict(prefer=parent.raw("prefer"), use_source_config_var=parent.raw("use_source_config_var"),
                     sdk_library=name)
    for scope in API_SCOPES.values():
        if not parent.list(scope.property, "jars"):
            continue
        source = f"{name}.stubs.source{scope.suffix}"
        parent.create(
            "java_import", f"{name}.stubs{scope.suffix}", sdk_version=parent.raw(scope.property, "sdk_version"),
            libs=parent.list("libs") + parent.list(scope.property, "libs"), jars=parent.raw(scope.property, "jars"),
            compile_dex=True if not parent.flag("shared_library", default=True) else parent.raw("compile_dex"),
            is_stubs_module=True, **preferred)
        if parent.list(scope.property, "stub_srcs"):
            parent.create("prebuilt_stubs_sources", source, srcs=parent.raw(scope.property, "stub_srcs"), **preferred)
        if parent.text(scope.property, "current_api"):
            parent.create("java_api_contribution_import", f"{source}.api.contribution", api_surface=scope.name,
                          api_file=parent.raw(scope.property, "current_api"), sdk_library=name)


def _droidstubs(parent: Parent):
    parent.create("java_api_contribution", f"{parent.name}.api.contribution", api_surface=parent.raw("api_surface"),
                  api_file=parent.raw("check_api", "current", "api_file"))


def _app(parent: Parent):
    characteristics = parent.settings.aapt_characteristics
    if (parent.module.type == "android_app" and characteristics not in ("", "default")
            and parent.flag("generate_product_characteristics_rro")):
        rro = f"{parent.name}__{characteristics.replace(',', '_')}__auto_generated_characteristics_rro"
        parent.create(
            "java_genrule", f"{rro}_manifest", tools=["characteristics_rro_generator", "aapt2"],
            out=["AndroidManifest.xml"], srcs=[f":{parent.name}{{.apk}}"],
            cmd="$(location characteristics_rro_generator) $$($(location aapt2) dump packagename $(in)) $(out)")
        parent.create("runtime_resource_overlay", rro, filter_product=characteristics,
                      aaptflags=["--auto-add-overlay"], manifest=f":{rro}_manifest",
                      resource_dirs=parent.raw("resource_dirs"), flags_packages=parent.raw("flags_packages"))
    for partition in ("vendor", "product"):
        parent.create(
            "autogen_runtime_resource_overlay", f"{parent.name}__{parent.settings.product}__auto_generated_rro_{partition}",
            base=parent.name, vendor=partition == "vendor", product_specific=partition == "product",
            system_ext_specific=False, manifest=f":{parent.name}{{.manifest.xml}}", sdk_version="current",
            compile_multilib="first")


def _xsd_config(parent: Parent):
    """See system/tools/xsdc/build."""
    directory = parent.text("api_dir") or "api"
    hidden = ["MissingPermission", "BroadcastBehavior", "HiddenSuperclass", "DeprecationMismatch",
              "UnavailableSymbol", "SdkConstant", "HiddenTypeParameter", "Todo"]
    parent.create(
        "droidstubs", f"{parent.name}.docs", srcs=[f":{parent.name}"], installable=False, sdk_version="core_platform",
        args=" ".join([f"--stub-packages {parent.text('package_name')}"] + [f"--hide {h}" for h in hidden]),
        api_filename=f"{directory}/current.txt", removed_api_filename=f"{directory}/removed.txt",
        check_api={
            "current": {"api_file": f"{directory}/current.txt", "removed_api_file": f"{directory}/removed.txt"},
            "last_released": {"api_file": f"{directory}/last_current.txt",
                              "removed_api_file": f"{directory}/last_removed.txt"}})


CORE_API_MODULES = ["art.module.public.api", "conscrypt.module.public.api", "i18n.module.public.api"]


def _combined_apis(parent: Parent):
    """The APIs of all modules together: see frameworks/base/api/api.go."""
    modules = parent.list("bootclasspath")
    if parent.settings.nonpublic_framework_api:
        modules += parent.list("conditional_bootclasspath")
    server = parent.list("system_server_classpath")
    fixed = ["framework-virtualization", "framework-location", "framework-ondeviceintelligence-platform"]
    if not parent.settings.release_flags.get("RELEASE_TELECOM_MAINLINE_MODULE"):
        fixed.append("framework-telecom")
    updatable = [m for m in modules if m not in fixed]
    framework = [m for m in updatable if m not in CORE_API_MODULES]

    def library(name, libs, sdk_version="module_current", stubs=True):
        parent.create("java_library", name, static_libs=libs, exported_static_libs=libs, sdk_version=sdk_version,
                      is_stubs_module=stubs or None)

    def with_suffix(names, suffix):
        return [n + suffix for n in names]

    for base, tag, checked_in in (("non-updatable-", "", ""), ("non-updatable-", "", "checked-in-"),
                                  ("non-updatable-exportable-", ".exportable", "")):
        for file, api in (("current.txt", "api"), ("removed.txt", "removed-api")):
            for scope in ("public", "system", "module-lib", "system-server"):
                prefix = "" if scope == "public" else f"{scope}-"
                output = f"{prefix}{checked_in}{file}"
                name = f"{parent.name}-{'exportable-' if tag else ''}{output}"
                sources = server if scope == "system-server" else modules
                parent.create(
                    "java_genrule", name, tools=["metalava"], out=[output],
                    cmd="$(location metalava) -J--add-opens=java.base/java.util=ALL-UNNAMED  --quiet merge-signatures "
                        "--format=2.0 $(in) --out $(out)",
                    srcs=[f":{base}{prefix}{file}"]
                    + [f":{m}{{{tag}.{scope}.{checked_in}{api}.txt}}" for m in sources])

    # The suffix of the name of the library, and what comes before and after the scope in those of the stubs
    for suffix, before, after in (("", "", ""), (".from-source", "", ".from-source"),
                                  ("-exportable", ".exportable", "")):
        library(f"all-modules-public-stubs{suffix}", with_suffix(modules, f".stubs{before}{after}"))
        library(f"all-updatable-modules-system-stubs{suffix}",
                with_suffix(updatable, f".stubs{before}.system{after}"))
        library(f"all-modules-system-stubs{suffix}", with_suffix(fixed, f".stubs{before}.system{after}")
                + [f"all-updatable-modules-system-stubs{suffix}"])
        library(f"all-non-updatable-modules-test-stubs{suffix}", with_suffix(fixed, f".stubs{before}.test{after}"))
        library(f"framework-updatable-stubs-module_libs_api{suffix}",
                with_suffix(framework, f".stubs{before}.module_lib{after}"))
    library("framework-updatable-stubs-system_server_api-exportable",
            with_suffix(framework, ".stubs.exportable.module_lib")
            + with_suffix(server, ".stubs.exportable.system_server"), "system_server_current")
    library("updatable-framework-module-impl", with_suffix(framework, ".impl"), stubs=False)
    library("all-framework-module-impl", with_suffix(fixed, ".impl") + ["updatable-framework-module-impl"],
            "core_platform", stubs=False)

    for scope, names in (("public", modules), ("system", modules), ("module-lib", modules), ("system-server", server)):
        parent.create("filegroup", f"all-modules-{scope}-annotations",
                      device_common_srcs=[f":{m}{{.{scope}.annotations.zip}}" for m in names])
    parent.create("filegroup", "all-modules-public-stubs-source-exportable",
                  device_common_srcs=[f":{m}.stubs.source{{.exportable}}" for m in modules])


# ---- SELinux policy: system/sepolicy/build/soong --------------------------------


def _se_compat_test(parent: Parent):
    settings = parent.settings
    for version in settings.sepolicy_compat_versions:
        srcs = [":plat_sepolicy.cil", ":system_ext_sepolicy.cil.bundled", ":product_sepolicy.cil.bundled",
                f":plat_{version}.cil", f":{version}.compat.cil", f":system_ext_{version}.cil",
                f":system_ext_{version}.compat.cil", f":product_{version}.cil"]
        if version == settings.board_sepolicy_version:
            srcs += [":plat_pub_versioned.cil", ":vendor_sepolicy.cil", ":odm_sepolicy.cil"]
        else:
            srcs.append(f":{version}_plat_pub_versioned.cil")
        parent.create("se_policy_binary", f"{version}_compat_test", srcs=srcs, ignore_neverallow=True,
                      installable=False)


def _se_neverallow_test(parent: Parent):
    for suffix, exclude in (("checkpolicy", None), ("sepolicy_analyze", True)):
        parent.create("se_policy_conf", f"{parent.name}.{suffix}.conf", srcs=parent.raw("srcs"), build_variant="user",
                      installable=False, exclude_build_test=exclude, build_flags=parent.raw("build_flags"))


def sdk_version(version: str) -> str:
    """How Soong writes an API level: minor versions are in use since 37."""
    major, _, minor = version.partition(".")
    return major if minor == "0" and int(major) < 37 else version


def _api_level(version: str) -> tuple:
    return tuple(int(part) for part in version.split(".")) if version.replace(".", "").isdigit() else (10000,)


def _ndk_library(parent: Parent):
    bypass = parent.flag("bypass_artless_denylist")
    if bypass or parent.text("symbol_file"):
        parent.create("artless_denylist", f"{parent.name}_denylist", native_bridge_supported=True,
                      symbol_file=None if bypass else parent.raw("symbol_file"))


def _prebuilt_apis(parent: Parent):
    """Modules for the API files and stubs of each version, and aliases for the latest."""
    scopes = ["public", "system", "test", "core", "module-lib", "system-server"]
    prefix = parent.path + "/" if parent.path else ""

    def find(directory, pattern):
        return [p[len(prefix):] for scope in scopes for p in parent.settings.files(f"{prefix}{directory}/{scope}/{pattern}")]

    def split(path):
        parts = path.split("/")
        index = -3 if parts[-2] == "api" else -2
        return os.path.splitext(parts[-1])[0], parts[index - 1], parts[index]

    def copy(name, path):
        parent.create("genrule", name, srcs=[path], out=[name], cmd="cp $(in) $(out)")

    def empty(name):
        parent.create("genrule", name, out=[name], cmd=f"touch $(genDir)/{name}")

    directories = parent.list("api_dirs")
    api_files = [p for d in directories for p in find(d, "api/*.txt")]
    latest: Dict[tuple, Optional[tuple]] = {}
    limit = parent.settings.platform_sdk_version_full
    for path in api_files:
        module, version, scope = split(path)
        copy(f"{module}.api.{scope}.{sdk_version(version)}", path)
        if module.endswith("incompatibilities"):
            continue
        known = latest.setdefault((module, scope), None)
        level = _api_level(version)
        if (not limit or level <= _api_level(limit)) and (known is None or level > known[0]):
            latest[module, scope] = (level, path, "-1")
    if parent.text("extensions_dir"):
        newest: Dict[tuple, tuple] = {}
        for path in find(parent.text("extensions_dir") + "/*", "api/*.txt"):
            module, version, scope = split(path)
            if module.endswith("incompatibilities"):
                continue
            latest.setdefault((module, scope), None)
            if int(version) <= parent.settings.platform_sdk_extension_version:
                newest[module, scope] = max(newest.get((module, scope), (0,)), (int(version), path, version))
        latest.update(newest)

    incompatibilities = set()
    for path in find("dev", "api/*incompatibilities.txt"):
        module, _, scope = split(path)
        module = module[:-len("-incompatibilities")]
        incompatibilities.add((module, scope))
        copy(f"{module}-incompatibilities.api.{scope}.latest", path)

    for (module, scope), info in sorted(latest.items()):
        name = f"{module}.api.{scope}.latest"
        if info:
            copy(name, info[1])
        else:
            empty(name)
        parent.create("genrule", f"{name}.extension_version", out=[f"{name}.extension_version"],
                      cmd=f"echo {info[2] if info else 0} > $(out)")
        if (module, scope) not in incompatibilities:
            empty(f"{module}-incompatibilities.api.{scope}.latest")
        srcs = []
        current = API_SCOPES.get(scope)
        while current:
            if (module, current.name) in latest:
                srcs.insert(0, f":{module}.api.{current.name}.latest")
            current = API_SCOPES.get(current.extends or "")
        parent.create("filegroup", f"{module}.api.combined.{scope}.latest", srcs=srcs)

    for path in (p for d in directories for p in find(d, "*.jar")):
        module, version, scope = split(path)
        version = sdk_version(version)
        parent.create("java_import", f"{parent.name}_{scope}_{version}_{module}", jars=[path], installable=False,
                      sdk_version=parent.text("imports_sdk_version") or "current",
                      compile_dex=parent.flag("imports_compile_dex"))
        if module == "core-for-system-modules":
            parent.create("java_system_modules_import", f"{parent.name}_{scope}_{version}_system_modules",
                          libs=[f"{parent.name}_{scope}_{version}_core-for-system-modules"])


GENERATORS: Dict[str, Callable[[Parent], None]] = {
    "aidl_interface": _aidl_interface,
    "hidl_interface": _hidl_interface,
    "sysprop_library": _sysprop_library,
    "java_stats_log_library": _java_stats_log_library,
    "tradefed_binary": _tradefed_binary,
    "tradefed_binary_host": _tradefed_binary,
    "java_sdk_library": _java_sdk_library,
    "java_sdk_library_import": _java_sdk_library_import,
    "droidstubs": _droidstubs,
    "xsd_config": _xsd_config,
    "combined_apis": _combined_apis,
    "se_compat_test": _se_compat_test,
    "se_neverallow_test": _se_neverallow_test,
    "android_app": _app,
    "override_android_app": _app,
    "ndk_library": _ndk_library,
    "prebuilt_apis": _prebuilt_apis,
}


def generate(path: str, module: ast.Module, settings: Settings) -> List[ast.Module]:
    """The modules that an evaluated module creates."""
    generator = GENERATORS.get(module.type)
    if generator is None:
        return []
    parent = Parent(path, module, settings)
    generator(parent)
    return parent.created
