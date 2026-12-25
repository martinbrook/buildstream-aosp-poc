"""The settings of a product, as Soong gets them from the product makefiles.

These are read from the soong.variables files of a Soong build, to check the
converter against it. Builds are meant to use a file of our own instead.
"""

import json
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional

from .evaluator import BuildConfig
from .generate import Settings
from .tree import SoongConfig
from .variants import Target

ARCHES_64_BIT = {"arm64", "riscv64", "x86_64"}


@dataclass
class Product:
    targets: List[Target]
    config: BuildConfig
    soong_config: SoongConfig = field(default_factory=dict)
    settings: Settings = field(default_factory=Settings)


def load_soong_variables(paths: List[str]) -> Product:
    variables: Dict[str, Any] = {}
    for path in paths:
        with open(path, encoding="utf-8") as f:
            variables.update(json.load(f))
    return from_soong_variables(variables)


def from_soong_variables(variables: Dict[str, Any]) -> Product:
    soong_config = {
        namespace: {
            name: _typed(value, variables.get("VendorVarTypes", {}).get(namespace, {}).get(name))
            for name, value in values.items()
        }
        for namespace, values in variables.get("VendorVars", {}).items()
    }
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
        always_use_prebuilt_sdks=bool(variables.get("Always_use_prebuilt_sdks")),
    )
    settings = Settings(
        aapt_characteristics=variables.get("AAPTCharacteristics") or "",
        build_from_text_stub=not variables.get("BuildFromSourceStub"),
        release_flags=flags,
        enable_cfi=variables.get("EnableCFI") is not False,
        cfi_include_paths=variables.get("CFIIncludePaths") or [],
        cfi_exclude_paths=variables.get("CFIExcludePaths") or [],
        sanitize_device=variables.get("SanitizeDevice") or [],
        afdo_profiles=dict(p.split(":", 1) for p in variables.get("AfdoProfiles") or []),
        aconfig_value_sets=(variables.get("ReleaseAconfigValueSets") or []) + [
            name for release in flags.get("RELEASE_ACONFIG_EXTRA_RELEASE_CONFIGS", "").split()
            for name in flags.get(f"RELEASE_ACONFIG_VALUE_SETS_{release}", "").split()],
        boot_jars=variables.get("BootJars") or [],
        apex_boot_jars=variables.get("ApexBootJars") or [],
        nonpublic_framework_api=bool(soong_config.get("ANDROID", {}).get("include_nonpublic_framework_api")),
        sepolicy_compat_versions=variables.get("PlatformSepolicyCompatVersions") or [],
        board_sepolicy_version=variables.get("BoardSepolicyVers") or "",
        platform_sdk_version_full=str(variables.get("Platform_sdk_version_full") or ""),
        platform_sdk_extension_version=int(variables.get("Platform_sdk_extension_version") or 0),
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
