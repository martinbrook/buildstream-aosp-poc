"""The operating systems and architectures that modules are built for.

This follows osTransitionMutator and archTransitionMutator in
build/soong/android/arch.go. Other variants, such as those for partitions,
APEXes or linking, are not covered yet.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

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

    @property
    def is_device(self) -> bool:
        return self.os == "android"

    @property
    def variation(self) -> str:
        return ("native_bridge_" if self.native_bridge else "") + (self.arch_variation or self.arch)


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


def _types(names: str, hod: str, multilib: str, multi_targets: bool = False) -> Dict[str, ModuleType]:
    device, host, host_default, host_cross = {
        "device": (True, False, False, False),
        "device+host": (True, True, False, True),
        "host": (False, True, True, True),
        "host-nocross": (False, True, True, False),
    }[hod]
    return {
        name: ModuleType(device, host, host_default, multilib, host_cross, multi_targets) for name in names.split()
    }


# Types that are not in here have a single variant, whatever they are used for
MODULE_TYPES: Dict[str, ModuleType] = {
    # C and C++
    **_types(
        "cc_library cc_library_static cc_library_shared cc_library_headers cc_object cc_test cc_test_library "
        "cc_aconfig_library cc_genrule cc_prebuilt_library cc_prebuilt_library_shared "
        "cc_prebuilt_library_static cc_prebuilt_library_headers cc_prebuilt_object "
        "cc_prebuilt_test_library_shared cc_atomslog_library cc_atomslog_library_static "
        "cc_atomslog_library_shared kernel_headers cc_rustlibs_for_make", "device+host", "both"),
    **_types("cc_binary cc_prebuilt_binary cc_benchmark cc_fuzz cc_prebuilt_test_binary", "device+host", "first"),
    **_types("cc_library_host_static cc_library_host_shared cc_test_host cc_device_for_host", "host", "both"),
    **_types("cc_binary_host cc_benchmark_host cc_cmake_snapshot", "host", "first"),
    **_types("ndk_library", "device", "both"),
    # Rust
    **_types(
        "rust_library rust_library_rlib rust_library_dylib rust_ffi rust_ffi_static rust_ffi_shared rust_test "
        "rust_benchmark rust_protobuf rust_bindgen rust_toolchain_library rust_toolchain_library_rlib "
        "rust_toolchain_library_dylib rust_prebuilt_library rust_prebuilt_dylib rust_prebuilt_rlib",
        "device+host", "both"),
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
        "java_library_host java_binary_host java_test_host java_import_host java_plugin kotlin_plugin "
        "java_genrule_host java_device_for_host tradefed_java_library_host tradefed_binary_host "
        "droidstubs_host droiddoc_host javadoc_host", "host", "common"),
    **_types(
        "android_app android_app_import android_test android_test_import android_test_helper_app "
        "override_android_app override_android_test runtime_resource_overlay override_runtime_resource_overlay",
        "device", "common", multi_targets=True),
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
        "llndk_libraries_txt", "device", "first"),
    **_types(
        "prebuilt_font prebuilt_media prebuilt_res bpf apex_key vintf_fragment build_prop vbmeta super_image",
        "device", "common"),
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
    **_types("prebuilt_build_tool", "host-nocross", "first"),
    **_types("python_library python_test", "device+host", "both"),
}


@dataclass(frozen=True)
class Variant:
    """The empty strings are for modules that are not specific to an OS or architecture."""

    os: str = ""
    arch: str = ""


COMMON = "common"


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
        multilib = _multilib(module_type, properties, os_targets[0].is_device)
        result += [
            Variant(os, COMMON if multilib == COMMON else t.variation)
            for t in _choose(multilib, os_targets, prefer_32=os == "windows")
        ]
    return result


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


def _multilib(module_type: ModuleType, properties: ast.Module, is_device: bool) -> str:
    if module_type.multi_targets:
        return module_type.multilib
    return (
        _in_target(properties, "android" if is_device else "host", "compile_multilib")
        or extract_string(properties.get("compile_multilib"))
        or module_type.multilib
    )


def _choose(multilib: str, targets: List[Target], prefer_32: bool) -> List[Target]:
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
