"""The settings of a product, as Soong gets them from the product makefiles.

A product of ours is a directory under products/ with two files:
    settings.yaml  what we need of these settings, by the names they have in Soong, and "release_config"
    images.bp      the images of the product: see import_product.py
settings.yaml can also have "local", directories of ours that are added to the Android tree, and "patches", files with
changes to its sources, by git project. The paths of both start at the top of this repository.

To check the converter against Soong, the settings can also come from the soong.variables files
of a Soong build. "python3 -m tools.bp2bst.product RELEASE_CONFIG VARIABLES..." prints the settings.yaml for these.
"""

import json
import os
import sys
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Set

import yaml

from . import release_config
from .evaluator import BuildConfig
from .generate import Settings
from .tree import SoongConfig
from .variants import Target

# The variables that from_soong_variables() uses, without the build flags, which come from the release configuration
VARIABLES = [
    "AAPTCharacteristics", "AAPTConfig", "AAPTPreferredConfig", "AfdoProfiles", "Always_use_prebuilt_sdks",
    "ApexBootJars", "ApexStandaloneSystemServerJars", "ApexSystemServerJars", "AppsDefaultVersionName", "BoardSepolicyVers", "BootJars", "BuildFromSourceStub",
    "CertificateOverrides", "CFIExcludePaths", "CFIIncludePaths", "ConfiguredJarLocationOverrides", "CrossHost", "CrossHostArch",
    "CrossHostSecondaryArch", "Debuggable", "DefaultAppCertificate", "DeviceArch", "DeviceArchVariant",
    "DeviceCpuVariant", "DeviceKernelHeaders", "DeviceMaxPageSizeSupported", "DeviceNoBionicPageSizeMacro",
    "DeviceResourceOverlays", "DeviceSecondaryArch", "DeviceSecondaryArchVariant", "DeviceSecondaryCpuVariant",
    "EnableCFI", "EnforceRROExcludedOverlays", "EnforceRROTargets", "Eng", "HostArch", "HostSecondaryArch",
    "ManifestPackageNameOverrides", "MemtagHeapAsyncIncludePaths", "MemtagHeapExcludePaths",
    "MemtagHeapSyncIncludePaths", "NativeBridgeArch", "NativeBridgeArchVariant", "NativeBridgeCpuVariant",
    "NativeBridgeSecondaryArch", "NativeBridgeSecondaryArchVariant", "NativeBridgeSecondaryCpuVariant",
    "PackageNameOverrides", "Platform_sdk_extension_version", "Platform_sdk_version_full", "Platform_version_name",
    "PlatformSepolicyCompatVersions", "ProductCopyFiles", "ProductResourceOverlays", "ReleaseAconfigValueSets",
    "SanitizeDevice", "SelinuxIgnoreNeverallows", "Shipping_api_level", "StandaloneSystemServerJars", "SystemServerApps", "SystemServerJars", "Unbundled_build", "UncompressPrivAppDex", "VendorApiLevel",
    "VendorVars", "VendorVarTypes",
    # Where product, system_ext and odm are, if they are directories of another partition
    "ProductPath", "SystemExtPath", "OdmPath", "SystemDlkmPath", "VendorDlkmPath", "OdmDlkmPath",
    # From Soong's dexpreopt.config
    "DefaultCompilerFilter", "SystemServerCompilerFilter", "HasSystemOther",
    # For the policy, the packages and the images, by these names in Settings.variables
    "BuildId", "Platform_display_version_name", "Platform_sdk_version", "Platform_sdk_codename",
    "Platform_sdk_final", "Platform_base_sdk_extension_version", "Platform_version_active_codenames",
    "Platform_version_all_preview_codenames", "Platform_security_patch", "Platform_preview_sdk_version",
    "Platform_version_last_stable", "Platform_version_known_codenames", "BuildType", "DeviceName",
    "DeviceProduct", "DeviceAbi", "NativeBridgeAbi", "DefaultSystemDevCertificate",
    "MainlineSepolicyDevCertificates", "MainlineBluetoothSepolicyDevCertificates",
    "MainlineNfcSepolicyDevCertificates", "ExtraVndkVersions", "DeviceSystemSdkVersions",
    "Platform_systemsdk_versions", "DeviceCheckPrebuiltMaxPageSize", "BuildingVendorImage", "BuildingOdmImage",
    "BuildingRecoveryImage", "BoardVendorSepolicyDirs", "SystemExtPublicSepolicyDirs",
    "SystemExtPrivateSepolicyDirs", "BoardPlatform", "PlatformSepolicyVersion", "WithDexpreopt",
    "ProductPrivateSepolicyDirs", "ProductSoongDefinedSystemImage", "DefaultApexPayloadType",
    "BoardMoveRecoveryResourcesToVendorBoot", "BuildDebugfsRestrictionsEnabled",
    "RequiresInsecureExecmemForSwiftshader", "ProductLocales", "ProductManufacturer", "ProductBrand", "ProductDevice",
    "ProductModel", "CheckVendorSeappViolations", "ProductPropFiles", "VendorPropFiles", "EnableUffdGc",
    "BoardAvbSystemAddHashtreeFooterArgs", "BoardAvbEnable", "ProductManifestFiles", "SystemExtManifestFiles",
    "DeviceManifestFiles", "EnforceSELinuxTrebleLabeling", "BuildOTAPackage", "InternalBootconfig",
    "DeviceAbiList", "DeviceAbiList64", "DeviceCpuVariantRuntime", "Dex2oatTargetCpuVariantRuntime", "Dex2oatTargetInstructionSetFeatures",
    "ShippingApiLevel", "SystemBrand", "SystemDevice", "SystemManufacturer", "SystemModel", "SystemName",
    "PRODUCT_SYSTEM_PROPERTIES", "PRODUCT_SYSTEM_EXT_PROPERTIES", "PRODUCT_VENDOR_PROPERTIES",
    "PRODUCT_PRODUCT_PROPERTIES", "PRODUCT_DEFAULT_PROPERTY_OVERRIDES", "BootloaderBoardName",
    "RecoveryPixelFormat", "AbOtaUpdater", "AbOtaPartitions", "UseDynamicPartitions", "VendorSecurityPatch",
    "VendorImageFileSystemType", "UsesProductImage", "BoardSepolicyM4Defs", "BoardOdmSepolicyDirs",
    "ProductPublicSepolicyDirs", "SystemExtSepolicyPrebuiltApiDirs", "ProductSepolicyPrebuiltApiDirs",
    "BuildBrokenTrebleSyspropNeverallow", "BuildBrokenEnforceSyspropOwner", "BuildBrokenVendorPropertyNamespace",
    "TargetFSConfigGen", "NamespacesToExport", "ClangCoverage", "GcovCoverage", "RestrictsAshmemUsage",
]

ARCHES_64_BIT = {"arm64", "riscv64", "x86_64"}


@dataclass
class Product:
    targets: List[Target]
    config: BuildConfig
    soong_config: SoongConfig = field(default_factory=dict)
    settings: Settings = field(default_factory=Settings)
    local: Dict[str, str] = field(default_factory=dict)  # directories of ours that are added to the tree, by path in it
    patches: Dict[str, List[str]] = field(default_factory=dict)  # changes to the sources, by git project


def load_product(directory: str, aosp: str) -> Product:
    """A product of ours, for a checkout of AOSP."""
    with open(os.path.join(directory, "settings.yaml"), encoding="utf-8") as f:
        settings = yaml.safe_load(f)
    changed: Set[str] = set()
    flags = release_config.load(os.path.join(aosp, "build", "release"), settings.pop("release_config"),
                                settings.pop("build_variant", ""), changed)
    local, patches = settings.pop("local", {}), settings.pop("patches", {})
    unknown = settings.keys() - set(VARIABLES)
    if unknown:
        raise ValueError(f"settings that nothing uses: {', '.join(sorted(unknown))}")
    product = from_soong_variables(settings, flags)
    product.local, product.patches = local, patches
    product.settings.partition_flags = release_config.partition_flags(
        os.path.join(aosp, "build", "release"), flags, changed, product.settings.variables.get("ReleaseAconfigValueSets") or [])
    return product


def load_soong_variables(paths: List[str]) -> Product:
    return from_soong_variables(_read_variables(paths))


def _read_variables(paths: List[str]) -> Dict[str, Any]:
    variables: Dict[str, Any] = {}
    for path in paths:
        with open(path, encoding="utf-8") as f:
            variables.update(json.load(f))
    # Soong has these apart, with what else it needs to know of the partitions
    partitions = variables.get("PartitionVarsForSoongMigrationOnlyDoNotUse") or {}
    variables.setdefault("ProductCopyFiles", partitions.get("ProductCopyFiles") or [])
    return variables


def from_soong_variables(variables: Dict[str, Any], flags: Optional[Dict[str, Any]] = None) -> Product:
    soong_config = {
        namespace: {
            name: _typed(value, variables.get("VendorVarTypes", {}).get(namespace, {}).get(name))
            for name, value in values.items()
        }
        for namespace, values in variables.get("VendorVars", {}).items()
    }
    if flags is None:
        types = variables.get("BuildFlagTypes", {})
        flags = {
            name: value == "true" if types.get(name) == "bool" else value
            for name, value in variables.get("BuildFlags", {}).items()
            if types.get(name) in ("bool", "string")
        }
    config = BuildConfig(
        arch=variables.get("DeviceArch", "x86_64"), release_flags=flags, soong_config=soong_config
    )
    config.product_variables.update(
        device_primary_arch=config.arch,
        debuggable=bool(variables.get("Debuggable")),
        eng=bool(variables.get("Eng")),
        build_from_text_stub=not variables.get("BuildFromSourceStub"),
        selinux_ignore_neverallows=bool(variables.get("SelinuxIgnoreNeverallows")),
        unbundled_build=bool(variables.get("Unbundled_build")),
        override_rs_driver=variables.get("Override_rs_driver") or "",
        malloc_zero_contents=bool(variables.get("Malloc_zero_contents", True)),
        platform_sdk_version=int(str(variables.get("Platform_sdk_version_full") or "0").partition(".")[0]),
        always_use_prebuilt_sdks=bool(variables.get("Always_use_prebuilt_sdks")),
    )
    if variables.get("Platform_sdk_extension_version"):
        config.product_variables["platform_sdk_extension_version"] = int(variables["Platform_sdk_extension_version"])
    if variables.get("Shipping_api_level"):
        config.product_variables["shipping_api_level"] = str(variables["Shipping_api_level"])
    settings = Settings(
        variables=variables,
        aapt_characteristics=variables.get("AAPTCharacteristics") or "",
        build_from_text_stub=not variables.get("BuildFromSourceStub"),
        release_flags=flags,
        enable_cfi=variables.get("EnableCFI") is not False,
        cfi_include_paths=variables.get("CFIIncludePaths") or [],
        cfi_exclude_paths=variables.get("CFIExcludePaths") or [],
        memtag_heap_sync_paths=variables.get("MemtagHeapSyncIncludePaths") or [],
        memtag_heap_async_paths=variables.get("MemtagHeapAsyncIncludePaths") or [],
        memtag_heap_exclude_paths=variables.get("MemtagHeapExcludePaths") or [],
        sanitize_device=variables.get("SanitizeDevice") or [],
        afdo_profiles=dict(p.split(":", 1) for p in variables.get("AfdoProfiles") or []),
        aconfig_value_sets=(variables.get("ReleaseAconfigValueSets") or []) + [
            name for release in flags.get("RELEASE_ACONFIG_EXTRA_RELEASE_CONFIGS", "").split()
            for name in flags.get(f"RELEASE_ACONFIG_VALUE_SETS_{release}", "").split()],
        minimize_java_debug_info=bool(variables.get("MinimizeJavaDebugInfo")),
        boot_jars=variables.get("BootJars") or [],
        apex_boot_jars=variables.get("ApexBootJars") or [],
        nonpublic_framework_api=bool(soong_config.get("ANDROID", {}).get("include_nonpublic_framework_api")),
        sepolicy_compat_versions=variables.get("PlatformSepolicyCompatVersions") or [],
        board_sepolicy_version=variables.get("BoardSepolicyVers") or "",
        vendor_api_level=str(variables.get("VendorApiLevel") or ""),
        page_size=str(variables.get("DeviceMaxPageSizeSupported") or "4096"),
        page_size_macro=not variables.get("DeviceNoBionicPageSizeMacro"),
        kernel_headers=variables.get("DeviceKernelHeaders") or [],
        platform_sdk_version_full=str(variables.get("Platform_sdk_version_full") or ""),
        aapt_config=variables.get("AAPTConfig") or [],
        aapt_preferred_config=variables.get("AAPTPreferredConfig") or "",
        apps_version_name=variables.get("AppsDefaultVersionName") or "",
        platform_version_name=variables.get("Platform_version_name") or "",
        device_overlays=variables.get("DeviceResourceOverlays") or [],
        system_server_jars=variables.get("SystemServerJars") or [],
        apex_system_server_jars=variables.get("ApexSystemServerJars") or [],
        standalone_system_server_jars=variables.get("StandaloneSystemServerJars") or [],
        apex_standalone_system_server_jars=variables.get("ApexStandaloneSystemServerJars") or [],
        system_server_apps=variables.get("SystemServerApps") or [],
        jar_locations={(a, b): (c, d) for a, b, c, d in (
            entry.split(":") for entry in variables.get("ConfiguredJarLocationOverrides") or [])},
        copied_files=[tuple(entry.split(":")[:2]) for entry in variables.get("ProductCopyFiles") or []],
        product_overlays=variables.get("ProductResourceOverlays") or [],
        enforce_rro_targets=variables.get("EnforceRROTargets") or [],
        enforce_rro_excluded=variables.get("EnforceRROExcludedOverlays") or [],
        app_certificate=variables.get("DefaultAppCertificate") or "",
        uncompress_privileged_dex=bool(variables.get("UncompressPrivAppDex")),
        manifest_package_names=variables.get("ManifestPackageNameOverrides") or [],
        certificate_overrides=variables.get("CertificateOverrides") or [],
        package_name_overrides=variables.get("PackageNameOverrides") or [],
        platform_sdk_extension_version=int(variables.get("Platform_sdk_extension_version") or 0),
        compiler_filter=variables.get("DefaultCompilerFilter") or "",
        server_compiler_filter=variables.get("SystemServerCompilerFilter") or "",
        has_system_other=variables.get("HasSystemOther") is not False,
        partition_paths={name: variables[key] for name, key in (
            ("product", "ProductPath"), ("system_ext", "SystemExtPath"), ("odm", "OdmPath"),
            ("system_dlkm", "SystemDlkmPath"), ("vendor_dlkm", "VendorDlkmPath"), ("odm_dlkm", "OdmDlkmPath")) if variables.get(key)},
    )
    return Product(_targets(variables), config, soong_config, settings)


def _typed(value: str, type_name: Optional[str]):
    if type_name == "bool":
        return value == "true"
    if type_name == "int":
        return int(value, 0)
    if type_name == "string_list":
        return value.split(" ")
    return value


def _targets(variables: Dict[str, Any]) -> List[Target]:
    """See decodeTargetProductVariables() in build/soong/android/arch.go."""
    result = []

    def add(os, prefix, middle="", **kwargs):
        arch = variables.get(f"{prefix}{middle}Arch")
        if arch:
            result.append(Target(
                os, arch, arch in ARCHES_64_BIT,
                arch_variation(arch, variables.get(f"{prefix}{middle}ArchVariant"),
                               variables.get(f"{prefix}{middle}CpuVariant")), **kwargs))

    for middle in ("", "Secondary"):
        add("linux_glibc", "Host", middle)
    if variables.get("CrossHost"):
        for middle in ("", "Secondary"):
            add(variables["CrossHost"], "CrossHost", middle, host_cross=True)
    for middle in ("", "Secondary"):
        add("android", "Device", middle)
    for middle in ("", "Secondary"):
        add("android", "NativeBridge", middle, native_bridge=True)
    if any(t.is_device and t.arch.startswith("arm") for t in result):
        result = [replace(t, runs_arm=t.is_device and t.arch.startswith("x86")) for t in result]
    return result


def arch_variation(arch: str, arch_variant: Optional[str], cpu_variant: Optional[str]) -> str:
    return "_".join([arch] + [v for v in (arch_variant, cpu_variant) if v and v not in (arch, "generic")])


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    variables = _read_variables(sys.argv[2:])
    settings: Dict[str, Any] = {"release_config": sys.argv[1]}
    settings.update((n, variables[n]) for n in VARIABLES if variables.get(n) not in (None, "", [], {}))
    print("# The settings of a product: see tools/bp2bst/product.py")
    print(yaml.safe_dump(settings, sort_keys=False, width=1000), end="")


if __name__ == "__main__":
    main()
