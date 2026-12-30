"""Files that are installed as they are, or that a short command makes: configuration, scripts, properties, manifests.

This follows, in build/soong: etc, sh, linkerconfig, kernel, and android/build_prop.go, vintf_data.go and the like.
"""

import base64
import hashlib
import json
import os
from typing import Any, Dict, List, Tuple

from .cc_actions import unique
from .cc_deps import CcVariant
from .cc_flags import NO_VARIANT, CcFlags, Source
from .generators import HOST_OUT, Recipe, Step, Unsupported
from .java_actions import JavaActions
from .java_preopt import KERNEL
from .properties import Properties
from .sepolicy import POLICY_VERSION
from .tree import TreeModule

BIN = f"{HOST_OUT}/bin"
BUILD_NUMBER = "out/soong/build_number.txt"  # goes into some of the programs
BUILD_INFO = "out/soong/build_info"  # what the build knows of itself, an element of its own
# Soong takes the name of the user, that of the machine, and the time when it runs. The date is that of the security
# updates here.
BUILD_USER, BUILD_HOST, BUILD_TAGS = "android-build", "buildstream", "test-keys"
FINGERPRINT, SYSTEM_FINGERPRINT = f"{BUILD_INFO}/build_fingerprint.txt", f"{BUILD_INFO}/build_system_fingerprint.txt"
CERTIFICATE = "build/make/target/product/security/testkey"
VINTF_DATA = "system/libhidl/vintfdata"
MATRICES = "hardware/interfaces/compatibility_matrices"

SCRIPT_TYPES = {"sh_binary", "sh_binary_host"}
# Where these are installed: see the factories in etc/prebuilt_etc.go
PREBUILT_TYPES = {
    "prebuilt_etc": "etc", "prebuilt_etc_xml": "etc", "prebuilt_any": ".", "prebuilt_etc_cacerts": "cacerts",
    "prebuilt_avb": "avb", "prebuilt_root": ".", "prebuilt_esp_file": ".", "prebuilt_usr_share": "usr/share",
    "prebuilt_usr_hyphendata": "usr/hyphen-data", "prebuilt_usr_keylayout": "usr/keylayout",
    "prebuilt_usr_keychars": "usr/keychars", "prebuilt_usr_idc": "usr/idc", "prebuilt_usr_srec": "usr/srec",
    "prebuilt_usr_odml": "usr/odml", "prebuilt_font": "fonts", "prebuilt_overlay": "overlay",
    "prebuilt_firmware": "etc/firmware", "prebuilt_lib": "lib", "prebuilt_gpu": "gpu", "prebuilt_dsp": "etc/dsp",
    "prebuilt_renderscript_bitcode": "lib", "prebuilt_rfsa": "lib/rfsa", "prebuilt_tee": "tee",
    "prebuilt_media": "media", "prebuilt_voicepack": "tts", "prebuilt_bin": "bin", "prebuilt_wallpaper": "wallpaper",
    "prebuilt_priv_app": "priv-app", "prebuilt_radio": "radio", "prebuilt_rfs": "rfs", "prebuilt_framework": "framework",
    "prebuilt_res": "res", "prebuilt_wlc_upt": "wlc_upt", "prebuilt_first_stage_ramdisk": "first_stage_ramdisk"}
PARTITION_FILES = {
    "system": "SystemPropFiles", "system_ext": "SystemExtPropFiles", "product": "ProductPropFiles",
    "odm": "OdmPropFiles", "vendor": "VendorPropFiles"}
# The parts of the kernel modules that go to a partition of their own, by the property that says so
MODULE_PARTITIONS = [
    ("ota_recovery_dlkm_specific", "ota_recovery_dlkm"), ("system_dlkm_specific", "system_dlkm"),
    ("vendor_dlkm_specific", "vendor_dlkm"), ("odm_dlkm_specific", "odm_dlkm"), ("vendor_ramdisk", "vendor_ramdisk"),
    ("vendor_kernel_ramdisk", "vendor_kernel_ramdisk")]
SANITIZERS = ["asan", "hwasan", "ubsan_standalone", "tsan", "scudo"]
CLANG_ARCHES = {"arm64": "aarch64", "x86": "i686"}
# What gen_build_prop.py expects of the settings of the product, and reads whether it is there or not
PRODUCT_LISTS = ["BuildVersionTags", "DeviceAbi", "OemProperties", "ProductDefaultWifiChannels", "ProductLocales",
                 "SanitizeDevice", "Platform_version_active_codenames", "PRODUCT_ODM_PROPERTIES",
                 "PRODUCT_PROPERTY_OVERRIDES", "PRODUCT_SYSTEM_DEFAULT_PROPERTIES"]
PRODUCT_TEXTS = [
    "AAPTCharacteristics", "AbOtaPartitions", "BoardPlatform", "BoardShippingApiLevel", "BootloaderBoardName",
    "BuildId", "BuildType", "DefaultAppCertificate", "DeviceAbiList", "DeviceAbiList32", "DeviceAbiList64",
    "DeviceArch", "DeviceCpuVariantRuntime", "DeviceMaxPageSizeSupported", "DeviceName", "DeviceProduct",
    "DeviceSecondaryArch", "DeviceSecondaryCpuVariantRuntime", "Dex2oatTargetCpuVariantRuntime",
    "Dex2oatTargetInstructionSetFeatures", "EnableUffdGc", "Platform_base_os", "Platform_display_version_name",
    "Platform_preview_sdk_version", "Platform_sdk_codename", "Platform_sdk_version", "Platform_sdk_version_full",
    "Platform_security_patch", "Platform_version_known_codenames", "Platform_version_last_stable",
    "Platform_version_name", "ProductBrand", "ProductBrandForAttestation", "ProductDeviceForAttestation",
    "ProductManufacturer", "ProductManufacturerForAttestation", "ProductModel", "ProductModelForAttestation",
    "ProductNameForAttestation", "RecoveryDefaultRotation", "RecoveryOverscanPercent", "RecoveryPixelFormat",
    "ScreenDensity", "SecondaryDex2oatCpuVariantRuntime", "SecondaryDex2oatInstructionSetFeatures",
    "ShippingApiLevel", "Shipping_api_level", "SystemBrand", "SystemDevice", "SystemManufacturer", "SystemModel",
    "SystemName", "SystemServerCompilerFilter", "UsesVulkan", "VendorApiLevel", "VendorApiLevelPropOverride",
    "VendorImageFileSystemType", "VendorSecurityPatch"]
PRODUCT_FLAGS = [
    "Debuggable", "DisplayBuildNumber", "DontUseVabcOta", "Eng", "NoBionicPageSizeMacro", "Product16KDeveloperOption",
    "ProductNotDebuggableInUserdebug", "SdkBuild", "TargetBoots16K", "UsesProductImage", "ZygoteForce64"]


class SmallFiles:
    def __init__(self, flags: CcFlags, tool):
        self.flags, self.resolver, self._tool = flags, flags.resolver, tool
        self.settings = flags.resolver.settings
        self.variables = self.settings.variables
        self.makers = {
            **dict.fromkeys(PREBUILT_TYPES, self._copy), **dict.fromkeys(SCRIPT_TYPES, self._copy), "adb_keys": self._copy,
            "android_info": self._android_info, "avbpubkey": self._public_key, "bootconfig": self._bootconfig,
            "build_flags_json": self._build_flags, "build_prop": self._build_prop, "install_symlink": self._nothing,
            "kernel_config": self._kernel_config, "linker_config": self._linker_config,
            "llndk_libraries_txt": self._llndk_libraries, "otacerts_zip": self._ota_certificates,
            "prebuilt_apex": self._copy, "prebuilt_kernel_modules": self._kernel_modules, "product_config": self._product_config,
            "raw_binary": self._raw_binary, "recovery_build_prop": self._recovery_prop,
            "sanitizer_libraries_txt": self._sanitizer_libraries, "vintf_compatibility_matrix": self._matrix,
            "vintf_data": self._vintf_data, "vintf_fragment": self._vintf_fragment}
        flags.file_types.update(dict.fromkeys(self.makers, self.outputs))

    def recipe(self, module: TreeModule, variant: CcVariant) -> Recipe:
        made = self.makers[module.type](module, self._properties(module, variant), variant)
        return made if isinstance(made, Recipe) else Recipe(made)

    def _properties(self, module: TreeModule, variant: CcVariant) -> Properties:
        first = module.type == "prebuilt_apex"  # these are for all architectures, but name a file for each
        return self.resolver.properties(module, self.resolver.first_target(device=True) if first else variant.target)

    def _files(self, module: TreeModule, variant: CcVariant, names: List[str]) -> List[Source]:
        return self.flags.expand(module, variant, [n for n in names if n], [])

    def _file(self, module: TreeModule, variant: CcVariant, name: str) -> Source:
        found = self._files(module, variant, [name])
        if len(found) != 1:
            raise Unsupported(f"{len(found)} files for one name")
        return found[0]

    # ---- Names -------------------------------------------------------------------

    def outputs(self, module: TreeModule, variant: CcVariant, tag: str) -> List[Source]:
        own, kind = self._properties(module, variant), module.type
        if kind in PREBUILT_TYPES or kind in SCRIPT_TYPES or kind in ("adb_keys", "prebuilt_apex"):
            return [Source(out, os.path.basename(out)) for _, out in self.copies(module, own, variant)]
        if kind == "install_symlink":
            return []
        if kind == "vintf_compatibility_matrix":
            if not self._matrices(own, module, variant):
                return []
            name = own.string("stem") or module.name
            return [Source(self.flags.gen_dir(module, variant, name), name)]
        if kind == "vintf_data" and not self._manifest(own)[1]:
            return []
        if kind == "kernel_config":
            variant = NO_VARIANT
        name = {
            "android_info": lambda: self._info_name(module, own, "txt" if tag == ".txt" else "prop"),
            "avbpubkey": lambda: f"{module.name}/system_other.avbpubkey",
            "bootconfig": lambda: f"{module.name}/vendor-bootconfig.img",
            "build_flags_json": lambda: "build_flags.json", "build_prop": lambda: "build.prop",
            "kernel_config": lambda: f"matrix_{module.name}.xml", "linker_config": lambda: "linker.config.pb",
            "otacerts_zip": lambda: own.string("filename") or "otacerts.zip",
            "prebuilt_kernel_modules": lambda: "installs.zip" if tag == ".modules.zip" else "modules.load",
            "product_config": lambda: f"{module.name}.json",
            "raw_binary": lambda: own.string("stem") or f"{module.name}.bin",
            "recovery_build_prop": lambda: f"{module.name}/prop.default", "vintf_data": lambda: "manifest.xml",
            "vintf_fragment": lambda: os.path.basename(self._file(module, variant, own.string("src"))),
        }.get(kind, lambda: module.name)()
        return [Source(self.flags.out_dir(module, variant, name), name)]

    def _output(self, module: TreeModule, variant: CcVariant, tag: str = "") -> str:
        return self.outputs(module, variant, tag)[0]

    @staticmethod
    def _info_name(module: TreeModule, own: Properties, extension: str) -> str:
        return f"{os.path.splitext(own.string('stem') or f'{module.name}.txt')[0]}.{extension}"

    # ---- Copies --------------------------------------------------------------------

    def copies(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Tuple[str, str]]:
        """The sources of a module, and where each is copied to."""
        if module.type == "adb_keys":
            keys = self.variables.get("AdbKeys")
            return [(keys, self.flags.out_dir(module, variant, "adb_keys"))] if keys else []
        if own.string("src"):
            source, = self._files(module, variant, [own.string("src")])[:1] or [None]
            if source is None:
                raise Unsupported("a file that nothing makes")
            default = os.path.basename(source) if own.bool("filename_from_src") else module.name
            return [(source, self.flags.out_dir(module, variant, own.string("filename") or default))]
        sources = self._files(module, variant, own.strings("srcs"))
        names = own.strings("dsts") or sources
        return [(s, self.flags.out_dir(module, variant, os.path.basename(n))) for s, n in zip(sources, names)]

    def _copy(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        executable = module.type in SCRIPT_TYPES
        return [Step(f"cp {source} {out}" + f" && chmod +x {out}" * executable, [out], [source])
                for source, out in self.copies(module, own, variant)]

    @staticmethod
    def _nothing(*_) -> List[Step]:
        return []

    def _raw_binary(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        source, out = self._file(module, variant, own.string("src")), self._output(module, variant)
        return [Step(f"{self._llvm('objcopy')} --output-target=binary {source} {out} && chmod -x {out}", [out],
                     [source])]

    def _llvm(self, name: str) -> str:
        return f"{self.flags.defaults.clang_dir}/bin/llvm-{name}"

    # ---- Properties ------------------------------------------------------------------

    def build_info(self) -> Recipe:
        """Who made the build, and when. Soong reads files that the build has written before."""
        variables = self.variables
        kind = "eng" if variables.get("Eng") else "userdebug" if variables.get("Debuggable") else "user"
        steps = []
        for path, brand, name, device in (
                (FINGERPRINT, "ProductBrand", "DeviceProduct", "DeviceName"),
                (SYSTEM_FINGERPRINT, "SystemBrand", "SystemName", "SystemDevice")):
            start = (f"{variables[brand]}/{variables[name]}/{variables[device]}:"
                     f"{variables['Platform_version_name']}/{variables['BuildId']}/")
            steps.append(Step(f"echo {start}$(cat {BUILD_NUMBER}):{kind}/{BUILD_TAGS} > {path}", [path], [BUILD_NUMBER]))
        date = f"{BUILD_INFO}/build_date.txt"
        steps.append(Step(f"date -u -d {variables['Platform_security_patch']} +%s > {date}", [date], []))
        return Recipe(steps, texts={
            f"{BUILD_INFO}/build_hostname.txt": BUILD_HOST + "\n", f"{BUILD_INFO}/build_uuid.txt": self._uuid() + "\n",
            f"{BUILD_INFO}/api_fingerprint.txt": variables["Platform_sdk_codename"] + "\n"})

    def _uuid(self) -> str:
        """Soong has another one for every build. This one only depends on what is built."""
        name = "/".join(self.variables[n] for n in ("DeviceProduct", "Platform_version_name", "BuildId"))
        return base64.urlsafe_b64encode(hashlib.sha256(name.encode()).digest()).decode().rstrip("=")

    def _product_config(self, module: TreeModule, own: Properties, variant: CcVariant) -> Recipe:
        """The settings of the product that go into the properties. Soong writes all that it has."""
        config: Dict[str, Any] = {n: v for n, v in sorted(self.variables.items()) if n.startswith("PRODUCT_")}
        config.update({n: self.variables.get(n) or [] for n in PRODUCT_LISTS})
        config.update({n: str(self.variables.get(n) or "") for n in PRODUCT_TEXTS})
        config.update({n: bool(self.variables.get(n)) for n in PRODUCT_FLAGS})
        for name in ("AbOtaUpdater", "BuildDebugfsRestrictionsEnabled", "RecoveryNoInitialModsetFlush",
                     "RetrofitDynamicPartitions", "UseDynamicPartitions"):
            if name in self.variables:
                config[name] = self.variables[name]
        flags = self.resolver.config.release_flags
        config["BuildFlags"] = {n: "true" if v is True else v or "" for n, v in sorted(flags.items())}
        return Recipe(texts={self._output(module, variant): json.dumps(config, indent=1) + "\n"})

    def _partition(self, own: Properties, variant: CcVariant) -> str:
        for name in ("system_dlkm", "vendor_dlkm", "odm_dlkm"):
            if own.bool(f"{name}_specific"):
                return name
        if variant.image == "ramdisk" or own.bool("ramdisk"):
            return "bootimage"
        if variant.image == "ota_recovery_ramdisk" or own.bool("ota_recovery_ramdisk"):
            return "ota_recovery_ramdisk"
        return JavaActions.partition(own)

    def _build_prop(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        out, partition = self._output(module, variant), self._partition(own, variant)
        info = {f"--build-{name.replace('_', '-')}-file": f"{BUILD_INFO}/build_{name}.txt"
                for name in ("hostname", "uuid", "fingerprint", "system_fingerprint")}
        info = {**info, "--build-number-file": BUILD_NUMBER, "--date-file": f"{BUILD_INFO}/build_date.txt",
                "--platform-preview-sdk-fingerprint-file": f"{BUILD_INFO}/api_fingerprint.txt",
                "--product-config": self._file(module, variant, own.string("product_config"))}
        files = list(self.variables.get(PARTITION_FILES.get(partition, "")) or [])
        files += self._files(module, variant, [own.string("android_info")])
        footers = own.strings("footer_files")
        options = [f"{k}={v}" for k, v in info.items()] + [f"--prop-files={p}" for p in files]
        kernel = KERNEL if self.variables.get("EnableUffdGc") == "default" else ""
        commands = [
            f"OUT_DIR=out {BIN}/gen_build_prop --build-username={BUILD_USER} --partition={partition} {' '.join(options)} --out={out}",
            f"{BIN}/post_process_props --sdk-version {self.variables['Platform_sdk_version']} "
            f"--kernel-version-file-for-uffd-gc {kernel or repr('')} {' '.join([out, *own.strings('block_list')])}"]
        sources = []
        for footer in footers:
            path, = self._files(module, variant, [footer])
            sources.append(path)
            line = "#" * 36
            commands += [f"echo '{t}' >> {out}" for t in (
                line, f"# Adding footer from {footer}", f"# with path {path}", line)] + [f"cat {path} >> {out}"]
        end = ["# end of file"]
        if partition == "ota_recovery_ramdisk":
            end += ["", "#", "# OTA RECOVERY BUILD PROPERTIES", "#", "ro.ota_recovery=1"]
        commands += [f"echo '{t}' >> {out}" for t in end]
        tools = [self._tool(t, module) for t in ("gen_build_prop", "post_process_props")]
        return [Step(" && ".join(commands), [out],
                     [*info.values(), *files, *([kernel] if kernel else []), *sources, *tools])]

    def _recovery_prop(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        out = self._output(module, variant)
        sources = self._files(module, variant, [
            own.string(f"{p}_build_prop") for p in ("system", "vendor", "odm", "product", "system_ext")])
        lines = ["#", "# RECOVERY UI BUILD PROPERTIES", "#"]
        lines += [f"ro.recovery.ui.{k}={v}" for k, v in sorted(
            (self.variables.get("PrivateRecoveryUiProperties") or {}).items()) if v]
        return [Step(" && ".join([f"cat {' '.join(sources)} > {out}", *(f"echo '{t}' >> {out}" for t in lines)]),
                     [out], sources)]

    def _android_info(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        text, properties = (self._output(module, variant, t) for t in (".txt", ""))
        sources = self._files(module, variant, own.strings("board_info_files"))
        steps = []
        if sources:
            joined = self.flags.out_dir(module, variant, "board-info.txt")
            steps = [Step(f"cat {' '.join(sources)} > {joined}", [joined], sources),
                     Step(f"grep -v '#' {joined} > {text}", [text], [joined])]
        else:
            name = own.string("bootloader_board_name")
            steps = [Step(f"echo '{f'board={name}' if name else ''}' > {text}", [text], [])]
        return steps + [Step(f"grep 'require version-' {text} | sed -e 's/require version-/ro.build.expect./g' > "
                             f"{properties}", [properties], [text])]

    # ---- Lists of the interfaces -----------------------------------------------------

    def _assemble(self, module: TreeModule, inputs: List[str], out: str, before: str = "", after: str = "",
                  others: Tuple[str, ...] = ()) -> Step:
        return Step(f"{before}{BIN}/assemble_vintf -i {':'.join(inputs)} -o {out}{after}", [out],
                    [*inputs, *others, self._tool("assemble_vintf", module)])

    def _vintf_fragment(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        return [self._assemble(module, [self._file(module, variant, own.string("src"))], self._output(module, variant),
                               "VINTF_IGNORE_TARGET_FCM_VERSION=true ")]

    def _manifest(self, own: Properties) -> Tuple[str, List[str]]:
        """What a vintf_data is made from. Without files, there is no manifest."""
        def files(name: str) -> List[str]:
            return self.variables.get(name) or []

        def versions(name: str) -> str:
            return f'"{" ".join(files(name))}"'

        kind = own.string("type")
        return {
            "device_cm": lambda: (f"BOARD_SYSTEMSDK_VERSIONS={versions('DeviceSystemSdkVersions')}", files(
                "DeviceMatrixFile") or [f"{VINTF_DATA}/device_compatibility_matrix.default.xml"]),
            "system_manifest": lambda: (f"PLATFORM_SYSTEMSDK_VERSIONS={versions('Platform_systemsdk_versions')}",
                                        [f"{VINTF_DATA}/manifest.xml", *files("SystemManifestFile")]),
            "product_manifest": lambda: ("", files("ProductManifestFiles")),
            "system_ext_manifest": lambda: (
                f"PROVIDED_VNDK_VERSIONS={versions('ExtraVndkVersions')}",
                [f"{VINTF_DATA}/system_ext_manifest.default.xml", *files("SystemExtManifestFiles")]),
            "vendor_manifest": lambda: (
                f'BOARD_SEPOLICY_VERS="{self.settings.board_sepolicy_version}"', files("DeviceManifestFiles")),
            "odm_manifest": lambda: ("VINTF_IGNORE_TARGET_FCM_VERSION=true", files("OdmManifestFiles")),
        }[kind]()

    def _vintf_data(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        variable, inputs = self._manifest(own)
        if not inputs:
            return []
        return [self._assemble(module, inputs, self._output(module, variant), f"{variable} " if variable else "")]

    def _matrices(self, own: Properties, module: TreeModule, variant: CcVariant) -> List[str]:
        kind = own.string("type")
        if kind == "product_fcm":
            return self.variables.get("DeviceProductCompatibilityMatrixFile") or []
        found = self._files(module, variant, own.strings("srcs"))
        for name in own.strings("kernel_configs"):
            config = self.resolver.find(name, module)
            if config is None:
                raise Unsupported(f"kernel_config {name}")
            found = [*found, self._output(config, NO_VARIANT)]
        if kind == "device_fcm":
            found = [*found, *(self.variables.get("DeviceFrameworkCompatibilityMatrixFile") or [
                f"{MATRICES}/compatibility_matrix.empty.xml"])]
        return found

    def _matrix(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        """See vintf_compatibility_matrix.go in hardware/interfaces. The check with the schema is left out."""
        inputs = self._matrices(own, module, variant)
        if not inputs:
            return []
        out, steps = self._output(module, variant), []
        if own.string("type") != "device_fcm":
            return [self._assemble(module, inputs, out)]
        check, after, others = "", "", ()
        if self.variables.get("DeviceFrameworkCompatibilityMatrixFile"):
            check = self.flags.gen_dir(module, variant, "manifest.check.xml")
            steps.append(self._assemble(
                module, [f"{MATRICES}/manifest.empty.xml"], check, f"BOARD_SEPOLICY_VERS="
                f"{self.settings.board_sepolicy_version} VINTF_IGNORE_TARGET_FCM_VERSION=true "))
            after, others = f" -c {check}", (check,)
        version = '"0.0"'
        if self.variables.get("BoardAvbEnable"):
            options = " ".join(self.variables.get("BoardAvbSystemAddHashtreeFooterArgs") or [])
            version = f'"$({BIN}/avbtool add_hashtree_footer --print_required_libavb_version {options})"'
            others = (*others, self._tool("avbtool", module))
        before = (f"POLICYVERS={POLICY_VERSION} PLATFORM_SEPOLICY_VERSION={self.variables['PlatformSepolicyVersion']} "
                  f'PLATFORM_SEPOLICY_COMPAT_VERSIONS="{" ".join(self.settings.sepolicy_compat_versions)}" '
                  f"FRAMEWORK_VBMETA_VERSION={version} ")
        return [*steps, self._assemble(module, inputs, out, before, after, others)]

    def _kernel_config(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        """See kernel/configs/build/kernel_config.go."""
        version, conditions = (self.flags.gen_dir(module, NO_VARIANT, n) for n in ("version.txt", "conditional.xml"))
        debuggable = own.strings("debuggable_srcs") if self.variables.get("Debuggable") else []
        configs = self._files(module, variant, debuggable or own.strings("srcs"))
        meta = self._file(module, variant, own.string("meta"))
        kernel = f"--kernel=$(cat {version}):{':'.join(configs)} " if configs else ""
        out = self._output(module, NO_VARIANT)
        return [Step(f"{BIN}/kconfig_xml_fixup --input {meta} --output-version {version} --output-matrix {conditions}",
                     [conditions, version], [meta, self._tool("kconfig_xml_fixup", module)]),
                Step(f"{BIN}/assemble_vintf {kernel}-i {conditions} -o {out}", [out],
                     [conditions, version, *configs, self._tool("assemble_vintf", module)])]

    # ---- Keys ------------------------------------------------------------------------

    def _public_key(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        key, out = self._file(module, variant, own.string("private_key")), self._output(module, variant)
        return [Step(f"{BIN}/avbtool extract_public_key --key {key} --output {out}", [out],
                     [key, self._tool("avbtool", module)])]

    def _ota_certificates(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        recovery = variant.image in ("recovery", "ota_recovery_ramdisk") or own.bool("recovery")
        more = self.variables.get("ExtraOtaRecoveryKeys" if recovery else "ExtraOtaKeys") or []
        paths = [f"{p}.x509.pem" for p in [self.settings.app_certificate or CERTIFICATE, *more]]
        out = self._output(module, variant)
        return [Step(f"{BIN}/soong_zip -o {out} -j -symlinks=false {' '.join(f'-f {p}' for p in paths)}", [out],
                     [*paths, f"{BIN}/soong_zip"])]

    # ---- Libraries and kernel modules ------------------------------------------------

    def _linker_config(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        return [self.linker_config(module, [self._file(module, variant, own.string("src"))],
                                   self._output(module, variant))]

    def linker_config(self, module: TreeModule, sources: List[str], out: str, provided: Tuple[str, ...] = (),
                      required: Tuple[str, ...] = (), system: bool = False) -> Step:
        """See BuildLinkerConfig(), and for the system BuildLinkerConfigFile() in filesystem/system_image.go."""
        option = f"-s {':'.join(sources)} " if sources else ""
        commands = [f"{BIN}/conv_linker_config proto --force {option}-o {out}.0"]
        if system and provided:
            # This leaves out what the sources have already. It wants to see the libraries in a directory.
            names, provided = " ".join(sorted(set(provided))), ()
            commands = [f"{commands[0]} && mkdir -p {out}.d/lib64 && (cd {out}.d/lib64 && touch {names}) && "
                        f"{BIN}/conv_linker_config systemprovide --source {out}.0 --output {out}.0 --value '{names}' "
                        f"--system {out}.d && rm -r {out}.d"]
        for key, names in (("provideLibs", provided), ("requireLibs", required)):
            if names:
                last = len(commands) - 1
                commands.append(f"{BIN}/conv_linker_config append -s {out}.{last} -o {out}.{last + 1} --key {key} "
                                f"--value '{' '.join(sorted(set(names)))}'")
        parts = [f"{out}.{i}" for i in range(len(commands))]
        return Step(" && ".join([*commands, f"cp {parts[-1]} {out}", f"rm {' '.join(parts)}"]), [out],
                    [*sources, self._tool("conv_linker_config", module)])

    def _llndk_libraries(self, module: TreeModule, own: Properties, variant: CcVariant) -> Recipe:
        names = []
        for name in own.strings("deps"):
            found = self.resolver.find(name, module)
            theirs = found and self._properties(found, variant)
            if theirs and (theirs.group("llndk").string("symbol_file") or theirs.bool("is_llndk")):
                suffix = f"-{CLANG_ARCHES.get(variant.target.arch, variant.target.arch)}-android"
                names.append((theirs.string("stem") or name + suffix * name.startswith("libclang_rt.")) + ".so")
        return Recipe(texts={self._output(module, variant): "\n".join(sorted(set(names))) + "\n"})

    def _sanitizer_libraries(self, module: TreeModule, own: Properties, variant: CcVariant) -> Recipe:
        """The names of those that exist, for each architecture of the device."""
        names = set()
        for target in self.resolver.targets:
            for sanitizer in SANITIZERS if target.is_device else ():
                found = self.resolver.find(f"libclang_rt.{sanitizer}", module)
                theirs = found and self.resolver.properties(found, target)
                if (theirs and theirs.bool("enabled", True) and theirs.bool("device_supported", True)
                        and (theirs.bool("native_bridge_supported") or not target.native_bridge)):
                    names.add(f"libclang_rt.{sanitizer}-{CLANG_ARCHES.get(target.arch, target.arch)}-android.so")
        return Recipe(texts={self._output(module, variant): "\n".join(sorted(names)) + "\n"})

    def _kernel_modules(self, module: TreeModule, own: Properties, variant: CcVariant) -> Recipe:
        """See prebuilt_kernel_modules.go."""
        if own.group("zip").string("src"):
            raise Unsupported("kernel modules from an archive")
        settings: Dict[str, Any] = {}
        sources: List[str] = []
        for name in ("srcs", "src_filenames_to_load", "srcs_16k"):
            paths = own.strings(name) if name == "src_filenames_to_load" else self._files(module, variant, own.strings(name))
            settings[name] = [str(p) for p in paths]
            sources += [] if name == "src_filenames_to_load" else paths
        for name in ("system_dep", "blocklist_file", "options_file"):
            if own.string(name):
                settings[name] = str(self._file(module, variant, own.string(name)))
                sources.append(settings[name])
        settings["kernel_version"] = own.string("kernel_version")
        settings = {n: v for n, v in settings.items() if v}
        for name in ("load_by_default", "strip_debug_symbols"):
            if own.optional_bool(name) is not None:
                settings[name] = own.bool(name)
        place = self.flags.out_dir(module, variant)
        file, load, archive = f"{place}/props.json", f"{place}/modules.load", f"{place}/installs.zip"
        partition = next((p for n, p in MODULE_PARTITIONS if own.bool(n)), "other")
        tools = ("soong_zip", "zipsync", "merge_zips")
        command = (f"{BIN}/kernel_modules_builder {' '.join(f'--{t} {BIN}/{t}' for t in tools)} "
                   f"--depmod {BIN}/depmod --llvm-strip {self._llvm('strip')} {file} {partition} {place}/temp "
                   f"{load} {archive} && rm -r {place}/temp")
        content = json.dumps({n.capitalize(): v for n, v in settings.items()}, separators=(",", ":"))
        return Recipe([Step(command, [load, archive], unique(sources) + [
            file, *(f"{BIN}/{t}" for t in (*tools, "kernel_modules_builder")), self._tool("depmod", module)])],
            texts={file: content + "\n"})

    def _bootconfig(self, module: TreeModule, own: Properties, variant: CcVariant) -> Recipe:
        lines = own.strings("boot_config")
        files = self._files(module, variant, [own.string("boot_config_file")])
        if not lines and not files:
            return Recipe()
        out = self._output(module, variant)
        text = f"{os.path.dirname(out)}/bootconfig.txt"
        return Recipe([Step(f"cat {' '.join([text, *files])} > {out}", [out], [text, *files])],
                      texts={text: "\n".join(lines) + "\n"})

    # ---- Flags of the release ----------------------------------------------------------

    def _build_flags(self, module: TreeModule, own: Properties, variant: CcVariant) -> Recipe:
        partition = JavaActions.partition(own)
        # One that is a directory of the system has the flags of the system
        partition = self.settings.partition_paths.get(partition, partition).partition("/")[0]
        content = self.settings.partition_flags.get(partition)
        if content is None:
            raise Unsupported("flags of the release without their declarations")
        return Recipe(texts={self._output(module, variant): content})
