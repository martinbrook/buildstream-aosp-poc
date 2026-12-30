"""The operating systems and architectures that modules are built for.

This follows osTransitionMutator and archTransitionMutator in
build/soong/android/arch.go, and between them imageTransitionMutator in
image.go, for the partitions. Other variants, such as those for APEXes or
linking, are not covered yet.
"""

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from . import ast
from .evaluator import BuildConfig, extract_bool, extract_string
from .tree import Tree, TreeModule


@dataclass(frozen=True)
class Target:
    """Something to build for: a device, or the machine that runs the build."""

    os: str
    arch: str
    is_64_bit: bool = True
    # With the CPU variant, such as x86_64_silvermont
    arch_variation: str = ""
    host_cross: bool = False
    native_bridge: bool = False
    # For the sandbox of LFI (Lightweight Fault Isolation) in a process of the device
    lfi: bool = False
    # Whether an x86 device can also run ARM code
    runs_arm: bool = False

    @property
    def is_device(self) -> bool:
        return self.os == "android"

    @property
    def is_bionic(self) -> bool:
        """Whether it has the C library of Android, which the sandbox of LFI doesn't."""
        return self.is_device and not self.lfi

    @property
    def variants(self) -> List[str]:
        """The variant of the architecture, and that of the processor, as far as they are given."""
        return [v for v in self.arch_variation.removeprefix(self.arch).split("_") if v]

    @property
    def variation(self) -> str:
        prefix = "native_bridge_" if self.native_bridge else "lfi_" if self.lfi else ""
        return prefix + (self.arch_variation or self.arch)


@dataclass(frozen=True)
class ModuleType:
    """What the factory of a module type passes to InitAndroidArchModule()."""

    device: bool  # can be built for devices
    host: bool  # can be built for the build machine
    host_default: bool  # is built for the build machine unless told otherwise
    multilib: str  # "both", "first" or "common"
    host_cross: bool = True
    # compile_multilib selects what a single variant contains, as for apps
    multi_targets: bool = False
    # Has another variant for what the operating systems have in common
    common_os: bool = False
    # When it is different for the build machine
    host_multilib: Optional[str] = None


def _types(names: str, hod: str, multilib: str, **kwargs) -> Dict[str, ModuleType]:
    device, host, host_default, host_cross = {
        "device": (True, False, False, False),
        "device+host": (True, True, False, True),
        "host": (False, True, True, True),
        "host-nocross": (False, True, True, False),
    }[hod]
    return {
        name: ModuleType(device, host, host_default, multilib, host_cross, **kwargs) for name in names.split()
    }


# Types that are not in here have a single variant, whatever they are used for
MODULE_TYPES: Dict[str, ModuleType] = {
    # C and C++
    **_types(
        "cc_library cc_library_static cc_library_shared cc_library_headers cc_object cc_test cc_test_library "
        "cc_aconfig_library cc_genrule cc_prebuilt_library cc_prebuilt_library_shared "
        "cc_prebuilt_library_static cc_prebuilt_library_headers cc_prebuilt_object "
        "cc_prebuilt_test_library_shared cc_atomslog_library cc_atomslog_library_static "
        "cc_atomslog_library_shared kernel_headers cc_rustlibs_for_make cc_benchmark libclang_rt_prebuilt_library_static "
        "libclang_rt_prebuilt_library_shared llvm_prebuilt_library_static llvm_prebuilt_library_shared art_cc_library "
        "art_cc_library_static art_cc_test art_cc_test_library", "device+host", "both"),
    **_types("cc_binary cc_prebuilt_binary cc_fuzz cc_prebuilt_test_binary art_cc_binary", "device+host", "first"),
    **_types("cc_library_host_static cc_library_host_shared cc_test_host cc_benchmark_host cc_device_for_host", "host", "both"),
    **_types("cc_binary_host cc_cmake_snapshot", "host", "first"),
    **_types("ndk_library vndk_prebuilt_shared", "device", "both"),
    **_types("fdo_profile", "device", "both"),
    # Rust
    **_types(
        "rust_library rust_library_rlib rust_library_dylib rust_ffi rust_ffi_static rust_ffi_shared "
        "rust_benchmark aidl_rust_library rust_aconfig_library rust_protobuf rust_bindgen rust_toolchain_library rust_toolchain_library_rlib "
        "rust_toolchain_library_dylib rust_prebuilt_library rust_prebuilt_dylib rust_prebuilt_rlib",
        "device+host", "both"),
    **_types("rust_test", "device+host", "both", host_multilib="first"),
    **_types("rust_binary rust_fuzz rust_object rust_toolchain_object", "device+host", "first"),
    **_types(
        "rust_library_host rust_library_host_rlib rust_library_host_dylib rust_ffi_host rust_ffi_host_shared "
        "rust_ffi_host_static rust_protobuf_host rust_bindgen_host rust_stdlib_prebuilt_host", "host", "both"),
    **_types("rust_binary_host rust_test_host rust_benchmark_host rust_fuzz_host rust_object_host "
             "rust_toolchain_object_host", "host", "first"),
    **_types("rust_proc_macro rust_prebuilt_proc_macro", "host-nocross", "first"),
    # Java
    **_types(
        "java_library java_library_static java_import java_sdk_library java_sdk_library_import java_test "
        "java_test_import java_test_helper_library java_fuzz java_binary java_genrule java_genrule_combiner "
        "java_aconfig_library java_atomslog_library java_system_modules java_system_modules_import droidstubs "
        "droiddoc javadoc prebuilt_stubs_sources phony prebuilt_bootclasspath_fragment", "device+host", "common"),
    **_types(
        "java_library_host java_binary_host java_import_host java_plugin kotlin_plugin "
        "java_genrule_host java_device_for_host tradefed_java_library_host tradefed_binary_host "
        "droidstubs_host droiddoc_host javadoc_host csuite_test", "host", "common"),
    **_types(
        "android_app android_app_import android_test android_test_import android_test_helper_app "
        "override_android_app override_android_test runtime_resource_overlay override_runtime_resource_overlay",
        "device", "common", multi_targets=True),
    **_types("java_test_host", "host", "common", multi_targets=True),
    **_types("ndk_translation_package", "device", "common", multi_targets=True),
    **_types("sdk module_exports", "device+host", "common", multi_targets=True, common_os=True),
    **_types("android_sdk_repo_host", "host", "common", multi_targets=True),
    **_types(
        "android_library android_library_import java_host_for_device dex_import "
        "java_api_library android_robolectric_test android_ravenwood_test bootclasspath_fragment "
        "systemserverclasspath_fragment prebuilt_systemserverclasspath_fragment platform_compat_config "
        "prebuilt_platform_compat_config platform_bootclasspath platform_systemserverclasspath dex_bootjars",
        "device", "common"),
    # Files, scripts and tools
    **_types(
        "prebuilt_etc prebuilt_etc_xml prebuilt_etc_cacerts prebuilt_usr_share prebuilt_usr_hyphendata "
        "prebuilt_usr_srec prebuilt_firmware prebuilt_root prebuilt_dsp prebuilt_rfsa prebuilt_overlay prebuilt_gpu "
        "prebuilt_bin prebuilt_lib prebuilt_kernel_modules raw_binary vintf_data adb_keys notice_xml libbpf_prog "
        "avbpubkey bootimg avb_add_hash_footer avb_gen_vbmeta_image logical_partition test_module_config "
        "llndk_libraries_txt prebuilt_renderscript_bitcode", "device", "first"),
    **_types(
        "prebuilt_font prebuilt_media prebuilt_res bpf apex_key vintf_fragment build_prop vbmeta super_image "
        "vintf_compatibility_matrix test_package android_ravenwood_libgroup",
        "device", "common"),
    **_types(
        "se_policy_cil se_policy_binary se_cil_compat_map se_compat_cil se_versioned_policy file_contexts "
        "property_contexts service_contexts hwservice_contexts file_contexts_test property_contexts_test "
        "service_contexts_test hwservice_contexts_test seapp_contexts mac_permissions keystore2_key_contexts "
        "tee_service_contexts se_bug_map sepolicy_vers se_neverallow_test se_freeze_test se_compat_test "
        "vndservice_contexts vndservice_contexts_test fuzzer_bindings_test se_policy_conf build_flags_json "
        "aconfig_declarations_group otacerts_zip gen_notice global_compat_config "
        "bootclasspath_fragment_test dexpreopt_systemserver_check all_apex_certs all_aconfig_declarations "
        "release_config soong_filesystem_creator combined_apis sanitizer_libraries_txt sdk_library_xml "
        "android_system_other_image android_info bootconfig recovery_build_prop prebuilt_any "
        "prebuilt_first_stage_ramdisk",
        "device", "common"),
    **_types("autogen_runtime_resource_overlay prebuilt_avb prebuilt_esp_file all_artless_blocked_symbol_files", "device", "first"),
    **_types("ndk_prebuilt_static_stl ndk_prebuilt_shared_stl cc_library_bundle artless_denylist all_artless_denylists",
             "device", "both"),
    **_types("libclang_rt_prebuilt_object sysprop_rust_library", "device+host", "both"),
    **_types("art_host_install_file art_host_unzip_file art_boot_images", "host", "common"),
    **_types("cvd_host_package cidata_iso_package", "host", "first"),
    **_types("dexpreopt_tools_zip", "host-nocross", "first"),
    **_types("android_robolectric_runtimes", "host-nocross", "common"),
    **_types(
        "apex apex_test override_apex prebuilt_apex apex_set apex_vndk install_symlink android_filesystem "
        "android_system_image", "device", "common", multi_targets=True),
    **_types("android_device", "device", "first", multi_targets=True),
    **_types("prebuilt_etc_host prebuilt_usr_share_host prebuilt_root_host install_symlink_host "
             "test_module_config_host", "host", "common"),
    **_types("sh_binary sh_test linker_config prebuilt_usr_keylayout prebuilt_usr_keychars prebuilt_usr_idc",
             "device+host", "first"),
    **_types("sh_binary_host sh_test_host bootstrap_go_package blueprint_go_binary python_binary_host "
             "python_library_host python_test_host", "host", "first"),
    **_types("prebuilt_build_tool llvm_prebuilt_build_tool", "host-nocross", "first"),
    **_types("python_library python_test", "device+host", "both"),
}


@dataclass(frozen=True)
class Variant:
    """The empty strings are for modules that are not specific to an OS or architecture."""

    os: str = ""
    arch: str = ""
    image: str = ""  # the partition, empty for /system and for all others without a variant of their own


COMMON = "common"
COMMON_OS = "common_os"


def supports_device(module_type: str) -> bool:
    return module_type not in MODULE_TYPES or MODULE_TYPES[module_type].device


def base_variants(tree: Tree, module: TreeModule, targets: List[Target], config: BuildConfig) -> List[Variant]:
    """What a module is built for. The result is empty if there is nothing it supports."""
    module_type = MODULE_TYPES.get(module.type)
    if module_type is None:
        return [Variant()]

    # These properties cannot depend on the architecture
    properties = tree.evaluate(module, config)
    result = []
    for os in dict.fromkeys(t.os for t in targets):
        os_targets = [t for t in targets if t.os == os and _is_supported(module_type, properties, t)]
        if not os_targets:
            continue
        multilib = _multilib(module_type, properties, os_targets[0])
        images = images_of(module.type, properties) if os_targets[0].is_device else [""]
        chosen = choose_targets(multilib, os_targets, prefer_32=os == "windows")
        if not chosen:
            # Soong keeps a disabled module
            result += [Variant(os, image=image) for image in images]
            continue
        for image in images:
            if os_targets[0].is_device and _bool(properties, "lfi_supported", False):
                result.append(Variant(os, "lfi_" + os_targets[0].variation, image))
            result += [
                Variant(os, COMMON if multilib == COMMON else t.variation, image)
                for t in chosen
                if not image or not t.native_bridge and (image not in PRIMARY_ONLY or t.arch == os_targets[0].arch)
            ]
    if result and module_type.common_os:
        result.append(Variant(COMMON_OS))
    return result


# Partitions that have files for the primary architecture only
PRIMARY_ONLY = {"recovery"}


def _is_vendor(properties: ast.Module) -> bool:
    return any(_bool(properties, name, False) for name in ("vendor", "proprietary", "soc_specific"))


def _available(properties: ast.Module, *images: str) -> List[str]:
    """The partitions that a module is either for or also available for."""
    return [i for i in images if _bool(properties, i, False) or _bool(properties, f"{i}_available", False)]


def linkable_images(properties: ast.Module) -> List[str]:
    """C, C++ and Rust: see MutateImage() in cc/image.go."""
    def group(name: str, key: str) -> Optional[ast.Expression]:
        value = properties.get(name)
        return value.get(key) if isinstance(value, ast.MapExpr) else None

    def is_true(name: str) -> bool:
        return _bool(properties, name, False)

    needed = set()
    stubs = (extract_string(group("llndk", "symbol_file")) or extract_bool(group("llndk", "llndk_headers"))
             or extract_string(group("vendor_public_library", "symbol_file")) or is_true("is_llndk"))
    for_vendor = is_true("vendor_available") or is_true("odm_available")
    if stubs:
        needed |= {"", "vendor", "product"}
    elif for_vendor or is_true("product_available"):
        needed |= {""} | ({"vendor"} if for_vendor else set())
        needed |= {"product"} if is_true("product_available") else set()
    elif _is_vendor(properties) or is_true("device_specific"):
        needed.add("vendor")
    else:
        needed.add("")
    if "" in needed and is_true("product_specific"):
        needed = needed - {""} | {"product"}
    for image in ("ramdisk", "vendor_ramdisk", "recovery"):
        if is_true(f"{image}_available"):
            needed.add(image)
    ota = extract_bool(properties.get("ota_recovery_ramdisk_available"))
    if ota or ota is None and is_true("recovery_available") and not is_true("recovery"):
        needed.add("ota_recovery_ramdisk")
    for image in ("ramdisk", "vendor_ramdisk", "recovery", "ota_recovery_ramdisk"):
        if is_true(image):
            needed = needed - {""} | {image}
    return [i for i in IMAGES if i in needed]


# In the order of getImageVariations()
IMAGES = ["", "ramdisk", "vendor_ramdisk", "debug_ramdisk", "product", "vendor", "recovery", "ota_recovery_ramdisk"]


def _etc_images(properties: ast.Module) -> List[str]:
    """See etc/prebuilt_etc.go."""
    found = _available(properties, "ramdisk", "vendor_ramdisk", "debug_ramdisk", "recovery", "ota_recovery_ramdisk")
    only = [i for i in found if _bool(properties, i, False)]
    if _is_vendor(properties) or _bool(properties, "device_specific", False):
        found.append("vendor")
    elif not only:
        found.append("")
    return [i for i in IMAGES if i in found]


def _sh_images(properties: ast.Module) -> List[str]:
    """See sh/sh_binary.go."""
    found = _available(properties, "ramdisk", "vendor_ramdisk", "recovery", "ota_recovery_ramdisk")
    if _is_vendor(properties):
        found.append("vendor")
    elif not any(_bool(properties, i, False) for i in found):
        found.append("")
    return [i for i in IMAGES if i in found]


def _genrule_images(properties: ast.Module) -> List[str]:
    """See cc/genrule.go."""
    vendor = _is_vendor(properties) or _bool(properties, "device_specific", False)
    product = _bool(properties, "product_specific", False)
    found = [i for i in ("ramdisk", "vendor_ramdisk", "recovery") if _bool(properties, f"{i}_available", False)]
    if not vendor and not product:
        found.append("")
    if vendor or _bool(properties, "vendor_available", False) or _bool(properties, "odm_available", False):
        found.append("vendor")
    if product or _bool(properties, "product_available", False):
        found.append("product")
    if _bool(properties, "ota_recovery_ramdisk_available", "recovery" in found):
        found.append("ota_recovery_ramdisk")
    return [i for i in IMAGES if i in found]


def _bpf_images(properties: ast.Module) -> List[str]:
    return ["vendor" if _bool(properties, "vendor", False) else ""]


def _contexts_images(properties: ast.Module) -> List[str]:
    """See selinux_contexts.go in system/sepolicy."""
    recovery, ota = (_bool(properties, name, False) for name in ("recovery", "ota_recovery_ramdisk"))
    found = [] if recovery or ota else [""]
    if recovery or _bool(properties, "recovery_available", False):
        found.append("recovery")
    return found + (["ota_recovery_ramdisk"] if ota else [])


def _otacerts_images(properties: ast.Module) -> List[str]:
    recovery, ota = (_bool(properties, name, False) for name in ("recovery", "ota_recovery_ramdisk"))
    available = _bool(properties, "recovery_available", False)
    return ([] if recovery or ota else [""]) + (["recovery"] if recovery or available else []) + (
        ["ota_recovery_ramdisk"] if ota or available else [])


def _vndk_prebuilt_images(properties: ast.Module) -> List[str]:
    return [f"vendor.{extract_string(properties.get('version')) or ''}"]


IMAGE_RULES: Dict[str, Callable[[ast.Module], List[str]]] = {
    "vndk_prebuilt_shared": _vndk_prebuilt_images,
    "otacerts_zip": _otacerts_images,
    "bpf": _bpf_images,
    "libbpf_prog": _bpf_images,
    "cc_genrule": _genrule_images,
    "sh_binary": _sh_images,
    "sh_test": _sh_images,
    **dict.fromkeys(
        "file_contexts property_contexts service_contexts hwservice_contexts seapp_contexts "
        "keystore2_key_contexts tee_service_contexts vndservice_contexts".split(), _contexts_images),
    **dict.fromkeys(
        "prebuilt_etc prebuilt_etc_xml prebuilt_etc_cacerts prebuilt_usr_share prebuilt_usr_hyphendata "
        "prebuilt_usr_srec prebuilt_usr_keylayout prebuilt_usr_keychars prebuilt_usr_idc prebuilt_firmware "
        "prebuilt_root prebuilt_dsp prebuilt_rfsa prebuilt_overlay prebuilt_gpu prebuilt_bin prebuilt_lib "
        "prebuilt_font prebuilt_media prebuilt_res prebuilt_renderscript_bitcode prebuilt_avb prebuilt_any "
        "prebuilt_first_stage_ramdisk".split(), _etc_images),
}


def images_of(module_type: str, properties: ast.Module) -> List[str]:
    """The partitions that a module has variants for."""
    if module_type in IMAGE_RULES:
        return IMAGE_RULES[module_type](properties) or [""]
    if module_type.startswith(LINKABLE):
        return linkable_images(properties) or [""]
    return [""]


# How the names of C, C++ and Rust types start
LINKABLE = ("cc_", "art_cc_", "rust_", "aidl_rust_", "sysprop_rust_", "ndk_library", "llvm_prebuilt_library", "libclang_rt_prebuilt_",
            "ndk_prebuilt_", "kernel_headers")


def _is_supported(module_type: ModuleType, properties: ast.Module, target: Target) -> bool:
    if target.is_device:
        if target.native_bridge and not _bool(properties, "native_bridge_supported", False):
            return False
        return module_type.device and _bool(properties, "device_supported", True)
    if not module_type.host or not _bool(properties, "host_supported", module_type.host_default):
        return False
    if target.host_cross:
        return module_type.host_cross and _bool(properties, "host_cross_supported", True)
    return True


def _multilib(module_type: ModuleType, properties: ast.Module, target: Target) -> str:
    if module_type.multi_targets:
        return module_type.multilib
    if module_type.host_multilib and not target.is_device:
        return module_type.host_multilib
    # The last one that Soong merges wins
    groups = ["android" if target.is_device else "host"]
    if target.os != "windows":
        groups.append("not_windows")
    groups.append(target.os)
    if target.os not in ("windows", "darwin"):
        groups.append("linux")
    for group in groups:
        multilib = _in_target(properties, group, "compile_multilib")
        if multilib:
            return multilib
    return extract_string(properties.get("compile_multilib")) or module_type.multilib


def choose_targets(multilib: str, targets: List[Target], prefer_32: bool) -> List[Target]:
    """See decodeMultilibTargets()."""
    lib32 = [t for t in targets if not t.is_64_bit]
    lib64 = [t for t in targets if t.is_64_bit]
    if multilib == COMMON:
        return targets[:1]
    if multilib == "both":
        return lib32 + lib64 if prefer_32 else lib64 + lib32
    if multilib == "32":
        return lib32
    if multilib == "64":
        return lib64
    if multilib == "prefer32":
        return lib32 or lib64
    if multilib in ("first", "first_prefer32"):
        by_preference = lib32 + lib64 if prefer_32 or multilib == "first_prefer32" else lib64 + lib32
        return by_preference[:1]
    raise ValueError(f"Unknown compile_multilib: {multilib}")


def _bool(properties: ast.Module, name: str, default: bool) -> bool:
    value = extract_bool(properties.get(name))
    return default if value is None else value


def _in_target(properties: ast.Module, os: str, name: str) -> Optional[str]:
    target = properties.get("target")
    group = target.get(os) if isinstance(target, ast.MapExpr) else None
    return extract_string(group.get(name)) if isinstance(group, ast.MapExpr) else None
