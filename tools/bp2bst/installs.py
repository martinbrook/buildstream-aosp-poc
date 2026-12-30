"""Where the files of each module go on the device.

In Soong every module says that itself, with InstallFile() and the like, and the images collect it: see PackagingSpec in
android/packaging.go, and modulePartition() in android/paths.go.
"""

import os
from dataclasses import dataclass, replace
from typing import Dict, Iterable, List, Set, Tuple

from .apex import BIONIC, BPF_TYPES, LINKS_IN_SYSTEM, Apexes
from .cc_deps import CC_TYPES, CcVariant
from .cc_flags import CcFlags
from .generators import Unsupported
from .java_actions import JavaActions
from .java_deps import BINARY_TYPES, JAVA_TYPES
from .licenses import Licenses
from .other_deps import FILESYSTEM_TYPES
from .properties import Properties
from .rust_deps import RUST_TYPES
from .sepolicy import CONTEXTS_TYPES, POLICY_TYPES, TEST_TYPES
from .small_files import PREBUILT_TYPES, SmallFiles
from .tree import TreeModule
from .variants import MODULE_TYPES, supports_device

Node = Tuple[TreeModule, CcVariant]

# Libraries that are never on a device themselves
NOT_INSTALLED = {"vndk_prebuilt_shared", "ndk_prebuilt_shared_stl", "ndk_library", "cc_object", "rust_toolchain_library_rlib"}
APEX_TYPES = {"apex", "apex_vndk", "prebuilt_apex"}
CLASSPATHS = {"platform_bootclasspath", "platform_systemserverclasspath"}
KERNEL_MODULES = ("vendor_ramdisk", "vendor_kernel_ramdisk")
# Where the vendor keeps some files that others have elsewhere: see socInstallDirBase
VENDOR_PLACES = {"prebuilt_firmware": "firmware", "prebuilt_dsp": "dsp"}
# In etc, by type, and under which name if that is not the name of the file
CONFIGURATION = {
    "avbpubkey": "etc/security/avb", "adb_keys": "etc/security", "linker_config": "etc", "llndk_libraries_txt": "etc",
    "sanitizer_libraries_txt": "etc", "build_flags_json": "etc", "vintf_fragment": "etc/vintf/manifest",
    "vintf_compatibility_matrix": "etc/vintf", "recovery_build_prop": ".", "notice_xml": "etc", "vintf_data": "etc/vintf",
    "otacerts_zip": "etc", "build_prop": "."}
# Not part of the policy itself, or without files on the device
NO_POLICY = {"se_build_files", "se_neverallow_test", "se_compat_test", *TEST_TYPES}


@dataclass(frozen=True)
class Installed:
    """A file, or a link, on the device."""

    partition: str  # which can be a directory in one, such as recovery/root
    path: str
    source: str = ""
    link: str = ""  # what it links to, if it is a link
    executable: bool = False  # made so when it is copied
    arch: str = ""
    owner: str = ""
    overrides: Tuple[str, ...] = ()  # the modules that are not installed if this one is
    archive: str = ""  # with more files for the same directory

    @property
    def place(self) -> str:
        return f"{self.partition}/{self.path}"


class Installs:
    def __init__(self, flags: CcFlags, java: JavaActions, small_files: SmallFiles, apexes: Apexes, licenses: Licenses):
        self.flags, self.java, self.small_files, self.apexes = flags, java, small_files, apexes
        self.resolver, self._licenses = flags.resolver, licenses
        self.variables = flags.resolver.settings.variables
        self._namespaces = {"", *(self.variables.get("NamespacesToExport") or [])}
        self._found: Dict[Tuple[int, CcVariant], List[Installed]] = {}

    def of(self, module: TreeModule, variant: CcVariant) -> List[Installed]:
        """The files of one module, without what it needs."""
        key = (id(module), variant)
        if key not in self._found:
            found = self._find(module, variant) if self._is_installed(module, variant) else []
            places = self.flags.resolver.settings.partition_paths
            self._found[key] = [replace(f, partition=places.get(f.partition, f.partition)) for f in found]
        return self._found[key]

    def needed(self, module: TreeModule, variant: CcVariant) -> List[Node]:
        """What is installed along with a module: see IsInstallDepNeeded()."""
        result = [] if module.type in ("apex", "apex_vndk") else list(self._licenses.installed_along(module, variant))
        for dep in self.resolver.deps(module, variant):
            if dep.kind == "required":
                found, theirs = self.resolver.resolve(module, variant, dep)
                if found is not None and theirs.target.is_device:
                    result.append((found, theirs))
        return result

    def collect(self, start: Iterable[Node], overridden: Set[str] = frozenset()) -> List[Installed]:
        """The files of modules and of all that is installed along with them, but not those of the overridden ones."""
        return [file for node in self.walk(start, overridden) for file in self.of(*node)]

    def walk(self, start: Iterable[Node], overridden: Set[str] = frozenset()) -> List[Node]:
        """Modules, and all that is installed along with them."""
        seen: Set[Tuple[int, CcVariant]] = set()
        result, todo = [], list(start)[::-1]
        while todo:
            module, variant = todo.pop()
            key = (id(module), variant)
            if key in seen or self.owner(module, variant) in overridden:
                continue
            seen.add(key)
            result.append((module, variant))
            todo += self.needed(module, variant)[::-1]
        return result

    @staticmethod
    def owner(module: TreeModule, variant: CcVariant) -> str:
        return variant.override or module.name

    # ---- Partitions ----------------------------------------------------------------

    def _is_installed(self, module: TreeModule, variant: CcVariant) -> bool:
        own = self.resolver.properties(module, variant.target)
        return (variant.target.is_device and supports_device(module.type) and (not variant.apex or module.type in APEX_TYPES) and own.bool("enabled", True)
                and module.namespace in self._namespaces and not self._licenses.only_in_packages(module, variant))

    def partition(self, module: TreeModule, own: Properties, variant: CcVariant) -> str:
        """See modulePartition()."""
        native = module.type in CC_TYPES | RUST_TYPES
        root = own.bool("install_in_root") or module.type in ("recovery_background_pictures", "recovery_build_prop")
        in_recovery = variant.image == "recovery" or own.bool("recovery")
        if module.type in POLICY_TYPES or module.type == "build_prop":
            root = root or bool(variant.image == "ota_recovery_ramdisk" or in_recovery and module.type != "build_prop")
        below = "" if root else "/system"
        if variant.image == "ramdisk" or own.bool("ramdisk"):
            return f"ramdisk{below}"
        if variant.image == "vendor_ramdisk" or own.bool("vendor_ramdisk"):
            first = "/first_stage_ramdisk" if self.variables.get("BoardMoveRecoveryResourcesToVendorBoot") else ""
            return f"vendor_ramdisk{first}{below}"
        if variant.image == "debug_ramdisk" or own.bool("debug_ramdisk"):
            return "debug_ramdisk"
        if in_recovery:
            return f"recovery/root{below}"
        if variant.image == "ota_recovery_ramdisk" or own.bool("ota_recovery_ramdisk"):
            return f"ota_recovery_ramdisk{below}"
        general = JavaActions.partition(own)
        if native and general == "system" and variant.image in ("vendor", "product"):
            return "odm" if variant.image == "vendor" and own.bool("odm_available") else variant.image
        if general != "system":
            return general
        if root:
            return "root"
        for name in ("system_dlkm", "vendor_dlkm", "odm_dlkm"):
            if own.bool(f"{name}_specific"):
                return name
        if own.bool("system_other_specific"):
            return "system_other"
        return "test_harness_ramdisk" if own.bool("test_harness_ramdisk") else "system"

    def _find(self, module: TreeModule, variant: CcVariant) -> List[Installed]:
        own = self.resolver.properties(module, variant.target)
        base = Installed(
            self.partition(module, own, variant), "", arch=variant.target.arch, owner=self.owner(module, variant),
            overrides=(*own.strings("overrides"), *([module.name] if variant.override else [])))
        result = self._files(module, own, variant, base)
        if variant.image != "vendor_ramdisk":
            scripts = self.flags.expand(module, variant, own.strings("init_rc"), [])
            result += [replace(base, path=f"etc/init/{os.path.basename(p)}", source=p) for p in scripts]
        return result

    def _files(self, module: TreeModule, own: Properties, variant: CcVariant, base: Installed) -> List[Installed]:
        kind = module.type
        if kind in NOT_INSTALLED:
            return []
        if kind in CC_TYPES | RUST_TYPES:
            return self._native(module, own, variant, base) if own.bool("installable", True) else []
        if kind in JAVA_TYPES:
            return self._java(module, own, variant, base)
        if kind in POLICY_TYPES:
            return self._policy(module, own, variant, base)
        if kind in PREBUILT_TYPES:
            return self._prebuilt(module, own, variant, base) if own.bool("installable", True) else []
        if kind in APEX_TYPES:
            return self._apex(module, own, variant, base)
        if kind in BPF_TYPES:
            place = os.path.join("etc/bpf", own.string("sub_dir") or own.string("relative_install_path"))
            return self._all(module, variant, base, place)
        if kind == "sh_binary":
            place = os.path.normpath(os.path.join("bin", own.string("sub_dir")))
            files = [replace(f, executable=True) for f in self._all(module, variant, base, place)]
            return files + self._links(files[0], own.strings("symlinks")) if own.bool("installable", True) else []
        if kind in FILESYSTEM_TYPES:
            return self._all(module, variant, base, "etc")
        if kind == "install_symlink":
            return [replace(base, path=own.string("installed_location"), link=own.string("symlink_target"))]
        if kind == "prebuilt_kernel_modules":
            return self._kernel_modules(module, own, variant, base)
        if kind in CONFIGURATION and own.bool("installable", True):
            place = os.path.join(CONFIGURATION[kind], own.string("relative_install_path"))
            if kind == "notice_xml":
                base = replace(base, partition=own.string("partition_name"))
            files = self._all(module, variant, base, place)
            name = {"vintf_data": own.string("filename"), "build_prop": own.string("stem")}.get(kind)
            return [replace(f, path=os.path.join(os.path.dirname(f.path), name)) if name else f for f in files]
        if kind.startswith("prebuilt_") and kind not in MODULE_TYPES:
            raise Unsupported(f"a file of type {kind}")
        return []

    def _all(self, module: TreeModule, variant: CcVariant, base: Installed, directory: str) -> List[Installed]:
        """All files that a module makes, in one directory."""
        return [replace(base, path=os.path.normpath(os.path.join(directory, os.path.basename(p))), source=p)
                for p in self.apexes.files_of(module, variant)]

    @staticmethod
    def _links(file: Installed, names: Iterable[str]) -> List[Installed]:
        """Links to a file, with paths relative to its directory."""
        directory = os.path.dirname(file.path)
        result = []
        for name in names:
            path = os.path.normpath(os.path.join(directory, name))
            result.append(replace(file, path=path, source="", executable=False, link=os.path.relpath(
                file.path, os.path.dirname(path) or ".")))
        return result

    # ---- Native code ---------------------------------------------------------------

    def _native(self, module: TreeModule, own: Properties, variant: CcVariant, base: Installed) -> List[Installed]:
        """See baseInstaller in cc/installer.go, and baseCompiler in rust/compiler.go."""
        library = variant.link == "shared" or variant.rust == "dylib"
        if (variant.sdk or variant.version or variant.lto or variant.afdo or variant.sabi
                or (variant.link or variant.rust) and not library or self._is_llndk(own, variant)):
            return []
        output = self.apexes.output(module, variant)
        if not output:
            return []
        directory = ("lib64" if variant.target.is_64_bit else "lib") if library else "bin"
        if own.bool("install_in_root"):
            directory = ""
        elif own.bool("install_in_xbin"):
            directory = "xbin"
        if variant.target.native_bridge:
            directory = os.path.join(directory, variant.target.arch)
        name, place = os.path.basename(output), os.path.join(directory, own.string("relative_install_path"))
        links = [] if library else self.apexes.symlinks(module, own, variant)
        result = []
        if self._is_bootstrap(module, own, variant, library):
            result = self._links_to_runtime(module, base, place, [name, *links], library)
            place = os.path.join(directory, "bootstrap", own.string("relative_install_path"))
        file = replace(base, path=os.path.normpath(os.path.join(place, name)), source=output)
        return [*result, file, *self._links(file, links)]

    @staticmethod
    def _is_llndk(own: Properties, variant: CcVariant) -> bool:
        return variant.image in ("vendor", "product") and bool(own.group("llndk").string("symbol_file"))

    def _is_bootstrap(self, module: TreeModule, own: Properties, variant: CcVariant, library: bool) -> bool:
        """Whether the system only has a copy for before APEX packages are there: see InstallToBootstrap()."""
        return (module.name in BIONIC and not variant.target.native_bridge
                and variant.image not in ("ramdisk", "recovery", "vendor_ramdisk", "ota_recovery_ramdisk")
                and (not library or self.apexes.has_stubs(module, variant))
                and not self.resolver.config.release_flags.get("RELEASE_DEPRECATE_RUNTIME_APEX"))

    @staticmethod
    def _links_to_runtime(module: TreeModule, base: Installed, place: str, names: List[str], library: bool
                          ) -> List[Installed]:
        """See installSymlinkToRuntimeApex()."""
        directory = f"/apex/com.android.runtime/{'lib64' if module.name == 'libc_hwasan' else os.path.basename(os.path.normpath(place))}"
        if library:
            directory += "/bionic/hwasan" if module.name == "libc_hwasan" else "/bionic"
        return [replace(base, path=os.path.join(place, n), link=f"{directory}/{names[0]}") for n in names]

    # ---- Java ----------------------------------------------------------------------

    def _java(self, module: TreeModule, own: Properties, variant: CcVariant, base: Installed) -> List[Installed]:
        kind = module.type
        if kind == "sdk_library_xml":
            return self._java_output(module, variant, base, "etc/permissions")
        if kind == "platform_compat_config":
            return self._java_output(module, variant, base, "etc/compatconfig")
        if kind in CLASSPATHS:
            return self._java_output(module, variant, base, "etc/classpaths")
        if kind == "runtime_resource_overlay":
            partition = base.partition if base.partition != "system" else "product"
            return self._java_output(module, variant, replace(base, partition=partition),
                                     os.path.join("overlay", own.string("theme")))
        if kind == "autogen_runtime_resource_overlay":
            return self._java_output(module, variant, base, "overlay")
        if kind == "dex_bootjars":
            return self._boot_images(module, variant, base)
        if kind in ("android_app", "android_app_import"):
            return self._app(module, own, variant, base) if own.bool("installable", True) else []
        if kind in ("java_sdk_library", "java_sdk_library_import", "droidstubs") or not own.bool(
                "installable", kind in BINARY_TYPES):
            return []
        info = self.java.info(module, variant)
        name = own.string("stem") or module.name
        if own.string("sdk_library") and not own.string("stem"):
            name = name.removesuffix(".impl")
        result = [replace(base, path=f"framework/{name}.jar", source=info.output)]
        if kind in BINARY_TYPES:
            wrapper = self.flags.expand(module, variant, [own.string("wrapper")], [])[0] if own.string("wrapper") \
                else self.flags.out_dir(module, variant, f"{module.name}.sh")
            result.append(replace(base, path=f"bin/{module.name}", source=wrapper, executable=True))
        return result + self._precompiled(info.installs, base)

    def _java_output(self, module: TreeModule, variant: CcVariant, base: Installed, place: str) -> List[Installed]:
        output = self.java.info(module, variant).output
        return [replace(base, path=os.path.normpath(f"{place}/{os.path.basename(output)}"), source=output)] if output else []

    @staticmethod
    def _precompiled(installs: List[Tuple[str, str]], base: Installed) -> List[Installed]:
        """Files with their whole path, of which the partition is the first part."""
        return [replace(base, partition=place[1:].partition("/")[0], path=place[1:].partition("/")[2], source=source)
                for source, place in installs]

    def _boot_images(self, module: TreeModule, variant: CcVariant, base: Installed) -> List[Installed]:
        """See packageFileForTargetImage()."""
        info, result = self.java.info(module, variant), []
        for file in self._precompiled(info.installs, base):
            result.append(file)
            if file.path.endswith(".vdex"):
                # All architectures share it
                arch = self.java.preopt.boot.arch
                result.append(replace(file, path=f"framework/{arch}/{os.path.basename(file.path)}", source="",
                                      link=f"../{os.path.basename(file.path)}"))
        return result

    def _app(self, module: TreeModule, own: Properties, variant: CcVariant, base: Installed) -> List[Installed]:
        info = self.java.info(module, variant)
        name = os.path.splitext(os.path.basename(info.output))[0]
        directory = f"{'priv-app' if own.bool('privileged') else 'app'}/{name}"
        if module.name == "framework-res":
            directory = "framework"
        result = []
        for key, path in (("privapp_allowlist", f"etc/permissions/{name}.xml"),
                          ("preinstall_allowlist", f"etc/sysconfig/preinstalled-packages-{name}.xml")):
            for source in self.flags.expand(module, variant, [own.string(key)] if own.string(key) else [], []):
                if variant.override:
                    raise Unsupported("an allowlist of an app under another name")
                result.append(replace(base, path=path, source=source))
        if not self.resolver.embeds_libraries(module, own):
            for dep in self.resolver.deps(module, variant):
                if dep.kind != "jni":
                    continue
                library, theirs = self.resolver.resolve(module, variant, dep)
                if library is None or theirs.version:
                    continue
                result += [replace(base, path=f"{directory}/lib/{theirs.target.arch}/{os.path.basename(f.path)}",
                                   link=f"/{f.partition}/{f.path}") for f in self.of(library, theirs)
                           if f.source and f.path.endswith(".so")]
        result.append(replace(base, path=f"{directory}/{os.path.basename(info.output)}", source=info.output))
        return result + self._precompiled(info.installs, base)

    # ---- Others --------------------------------------------------------------------

    def _policy(self, module: TreeModule, own: Properties, variant: CcVariant, base: Installed) -> List[Installed]:
        kind = module.type
        if kind in NO_POLICY or not own.bool("installable", True):
            return []
        place = "etc" if kind == "se_policy_conf" else "etc/selinux"
        if kind in ("se_compat_cil", "se_cil_compat_map"):
            place = "etc/selinux/mapping"
        elif kind == "se_versioned_policy":
            place = os.path.join(place, own.string("relative_install_path"))
        elif kind in (*CONTEXTS_TYPES, "se_policy_conf", "se_policy_cil", "se_policy_binary") and (
                base.partition in ("debug_ramdisk", "recovery/root", "ota_recovery_ramdisk")):
            place = "."
        files = self._all(module, variant, base, place)
        name = own.string("stem") or module.name
        if kind in ("se_compat_cil", "se_cil_compat_map", "se_bug_map"):
            files = [replace(f, path=f"{place}/{name}") for f in files]
        return files

    def _prebuilt(self, module: TreeModule, own: Properties, variant: CcVariant, base: Installed) -> List[Installed]:
        kind = module.type
        directory = PREBUILT_TYPES[kind]
        if kind == "prebuilt_renderscript_bitcode" and variant.target.is_64_bit:
            directory = "lib64"
        if kind in VENDOR_PLACES and base.partition == "vendor":
            directory = VENDOR_PLACES[kind]
        place = os.path.join(directory, own.string("sub_dir") or own.string("relative_install_path"))
        names = own.strings("dsts")
        result = []
        for index, (_, output) in enumerate(self.small_files.copies(module, own, variant)):
            name = names[index] if names else os.path.basename(output)
            result.append(replace(base, path=os.path.normpath(os.path.join(place, name)), source=output))
        if own.string("src_zip"):
            archive, = self.flags.expand(module, variant, [own.string("src_zip")], [])
            result[0] = replace(result[0], archive=archive)
        return result + (self._links(result[0], own.strings("symlinks")) if result else [])

    def _apex(self, module: TreeModule, own: Properties, variant: CcVariant, base: Installed) -> List[Installed]:
        result = []
        if module.type != "prebuilt_apex":
            contents = self.apexes.contents(module, variant)
            result += self._precompiled(contents.precompiled, base)
        result += [replace(base, partition="system", path=path.removeprefix("system/"), link=f"/apex/{module.name}/etc/icu")
                   for path in LINKS_IN_SYSTEM.get(module.name, [])]
        if own.bool("installable", True):
            source = self.apexes.files_of(module, variant)[0]
            name = own.string("filename") or f"{self.owner(module, variant)}.apex"
            result.append(replace(base, path=f"apex/{name}", source=source))
        return result

    def _kernel_modules(self, module: TreeModule, own: Properties, variant: CcVariant, base: Installed
                        ) -> List[Installed]:
        partition = next((p for p in KERNEL_MODULES if own.bool(p)), base.partition)
        load, = self.small_files.outputs(module, variant, "")
        archive, = self.small_files.outputs(module, variant, ".modules.zip")
        place = os.path.normpath(os.path.join("lib/modules", own.string("kernel_version")))
        return [replace(base, partition=partition, path=f"{place}/modules.load", source=load, archive=archive)]
