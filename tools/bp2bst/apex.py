"""APEX packages: a file system with programs, libraries and configuration, that is updated as one.

This follows apex.go and builder.go in build/soong/apex.
"""

import os
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, FrozenSet, Iterable, List, Optional, Set, Tuple

from .cc_actions import Action, unique
from .cc_deps import CC_TYPES, CcVariant, _is_llndk
from .cc_flags import CcFlags, Source, shell_escape
from .generators import HOST_OUT, OWN_TIME, Recipe, Step, Unsupported
from .java_actions import JavaActions
from .java_deps import JAVA_TYPES
from .licenses import Licenses
from .other_deps import FILESYSTEM_TYPES
from .properties import Properties
from .rust_deps import RUST_TYPES
from .small_files import PREBUILT_TYPES
from .tree import TreeModule

BIN = f"{HOST_OUT}/bin"
BIONIC = {"libc", "libm", "libdl", "libdl_android", "linker", "libclang_rt.hwasan", "libc_hwasan"}
IMAGE_TYPES = {"vbmeta", "bootimg", "avb_add_hash_footer", "avb_gen_vbmeta_image"}
BPF_TYPES = {"bpf", "libbpf_prog"}
# What apexer runs by its full path for EROFS
EROFS_COMMANDS = ["/bin/cp", "/bin/ls"]
# What apexer runs
APEXER_TOOLS = ["apexer", "avbtool", "e2fsdroid", "mke2fs", "resize2fs", "sefcontext_compile", "make_f2fs", "sload_f2fs",
                "mkfs.erofs", "zipalign"]
SDK_TOOLS = "prebuilts/sdk/tools/linux/bin"
SYSTEM_FILE = "u:object_r:system_file:s0"
VENDOR_FILE, VENDOR_METADATA = "u:object_r:vendor_file:s0", "u:object_r:vendor_apex_metadata_file:s0"
ACONFIG_FILES = {"package.map": "package_map", "flag.map": "flag_map", "flag.val": "flag_val", "flag.info": "flag_info"}
ANDROID_10 = 29
# Links to files in a package: see makeCompatSymlinks()
LINKS_IN_SYSTEM = {"com.android.i18n": ["system/usr/icu"]}


@dataclass
class ApexFile:
    """A file in the package."""

    source: str
    directory: str
    name: str = ""  # where it is not that of the source
    module: Optional[TreeModule] = None
    variant: Optional[CcVariant] = None
    symlinks: List[str] = field(default_factory=list)
    is_transitive: bool = False  # only there as others need it
    is_jni: bool = False
    is_fragment: bool = False  # of the list of interfaces, and complete
    link: str = ""  # to the same file elsewhere, which is used instead

    def __post_init__(self):
        self.directory = os.path.normpath(self.directory).removeprefix(".")

    @property
    def stem(self) -> str:
        return self.name or os.path.basename(self.source)

    @property
    def path(self) -> str:
        return os.path.normpath(os.path.join(self.directory, self.stem))


@dataclass
class Contents:
    files: List[ApexFile] = field(default_factory=list)
    provided: List[str] = field(default_factory=list)  # libraries for others
    required: List[str] = field(default_factory=list)  # libraries of others
    # Code compiled for the system server, which is installed in the system: files with their paths on the device
    precompiled: List[Tuple[str, str]] = field(default_factory=list)


class Apexes:
    def __init__(self, flags: CcFlags, java: JavaActions, build: Callable, tool: Callable[[str, TreeModule], str],
                 licenses: Licenses, java_step: Callable[[Action, TreeModule], Step]):
        self.flags, self.java, self._build, self._tool, self._java_step = flags, java, build, tool, java_step
        self.licenses = licenses
        self.resolver, self.settings = flags.resolver, flags.resolver.settings
        self._contents: Dict[str, Contents] = {}
        self._aconfig: Dict[Tuple[int, CcVariant], FrozenSet[Tuple[str, str, str]]] = {}
        flags.file_types.update(dict.fromkeys(("apex", "apex_vndk"), self.outputs))

    def outputs(self, module: TreeModule, variant: CcVariant, tag: str) -> List[Source]:
        if tag:
            raise Unsupported(f"apex with tag {tag}")
        name = f"{module.name}.apex"
        return [Source(self.flags.out_dir(module, variant, name), name)]

    # ---- What is in one ------------------------------------------------------------

    def contents(self, module: TreeModule, variant: CcVariant) -> Contents:
        key = self.flags.out_dir(module, variant)
        if key not in self._contents:
            self._contents[key] = self._find_contents(module, variant)
        return self._contents[key]

    def _find_contents(self, apex: TreeModule, variant: CcVariant) -> Contents:
        """See depVisitor()."""
        own, result = self.resolver._packaging(apex, variant.target), Contents()
        special = not own.bool("ignore_system_library_special_case")
        jni = {n for g in [own, *(own.group("multilib").group(m) for m in ("both", "first", "lib32", "lib64", "prefer32")),
                           own.group("arch").group(variant.target.arch)] for n in g.strings("jni_libs")}
        seen: Set[Tuple[int, CcVariant]] = set()

        def visit(module: TreeModule, variant: CcVariant):
            """Add what a module in the package needs."""
            if (id(module), variant) in seen:
                return
            seen.add((id(module), variant))
            for dep in self.resolver.deps(module, variant):
                native = dep.kind in ("shared", "sanitizer", "runtime")
                dylib = dep.kind in ("rustlib", "std") and dep.rust == "dylib"
                rlib = dep.kind in ("rustlib", "std") and not dylib
                fragment = dep.kind == "required" and dep.name in self.resolver.properties(
                    module, variant.target).strings("vintf_fragment_modules")
                if not (native or dylib or rlib or fragment or dep.kind == "permissions"):
                    continue
                found, theirs = self.resolver.resolve(module, variant, dep)
                if found is None or not self.resolver.properties(found, theirs.target).bool("enabled", True):
                    continue
                if native:
                    file = self._library(found, theirs, special)
                    if self._is_elsewhere(found, theirs):
                        result.required.append(file.stem)
                        continue
                if (native or dylib) and theirs.apex:
                    if dylib:
                        file = self._library(found, theirs, special)
                    result.files.append(replace(file, is_transitive=True))
                    visit(found, theirs)
                elif rlib:
                    visit(found, theirs)
                elif dep.kind == "permissions":
                    result.files.append(ApexFile(self.java.info(found, theirs).output, "etc/permissions",
                                                 module=found, variant=theirs))
                elif fragment and found.type == "vintf_fragment":
                    result.files += [ApexFile(p, "etc/vintf", module=found, variant=theirs, is_fragment=True)
                                     for p in self.files_of(found, theirs)]

        for dep in self.resolver.deps(apex, variant):
            if dep.kind in ("list", "vndk"):
                result.files.append(self._vndk_file(*self.resolver.resolve(apex, variant, dep)))
            if dep.kind != "content":
                continue
            found, theirs = self.resolver.resolve(apex, variant, dep)
            if found is None or not self.resolver.properties(found, theirs.target).bool("enabled", True):
                continue
            files = self._direct(apex, found, theirs, special)
            result.files += files
            if theirs.link == "shared":
                files[0].is_jni = dep.name in jni
                if self.has_stubs(found, theirs) and found.name not in BIONIC:
                    result.provided.append(files[0].stem)
            if found.type in CC_TYPES | RUST_TYPES:
                visit(found, theirs)
            elif found.type in ("bootclasspath_fragment", "systemserverclasspath_fragment"):
                for library in self._libraries(apex, found, theirs, result):
                    visit(*library)
            elif found.type in JAVA_TYPES:
                visit(found, theirs)
        self._tidy(own, result)
        self._link_to_system(own, result)
        return result

    def _vndk_file(self, module: TreeModule, variant: CcVariant) -> ApexFile:
        """A library for vendors with an older version of the system, or a list of those. They are used as they are."""
        if module.type != "vndk_prebuilt_shared":
            source, = self.files_of(module, variant)
            return ApexFile(source, "etc", module=module, variant=variant)
        own = self.resolver.properties(module, variant.target)
        source, = self.flags.expand(module, variant, own.strings("srcs"), [])
        directory = os.path.join("lib64" if variant.target.is_64_bit else "lib", own.string("relative_install_path"))
        return ApexFile(source, directory, module=module, variant=variant)

    def has_stubs(self, module: TreeModule, variant: CcVariant) -> bool:
        """See HasStubsVariants(). This is also true for variants that only use the library itself."""
        own = self.resolver.properties(module, variant.target)
        if variant.image in ("vendor", "product") and own.target(variant.image).bool("no_stubs"):
            return False
        stubs = own.group("stubs")
        return bool(stubs.string("symbol_file") or stubs.strings("versions"))

    def _is_elsewhere(self, module: TreeModule, variant: CcVariant) -> bool:
        """If only the interface of a library is used, or could be: see IsStubs()."""
        own = self.resolver.properties(module, variant.target)
        return bool(variant.version) or _is_llndk(own, variant) or self.has_stubs(module, variant)

    def _tidy(self, own: Properties, result: Contents):
        """See normalizeFileInfo()."""
        unwanted, found = own.strings("unwanted_transitive_deps"), {}
        for file in result.files:
            if file.is_transitive and file.module.name in unwanted:
                continue
            place = os.path.join(file.directory, os.path.basename(file.source))
            first = found.setdefault(place, file)
            if first is not file:
                if first.source != file.source:
                    raise Unsupported(f"two files for {place}")
                first.is_transitive = first.is_transitive and file.is_transitive
                first.is_jni = first.is_jni or file.is_jni
        result.files = sorted(found.values(), key=lambda f: f.path)

    def _link_to_system(self, own: Properties, result: Contents):
        """Libraries that the system has as well are links to those: see setSystemLibLink()."""
        partition = self.java.partition(own)
        if (partition in ("vendor", "odm", "product") or not own.bool("installable", True)
                or self.java.release_flag("RELEASE_ZYGOTE_AWARE_PAGE_TABLE_SHARING")
                or own.bool("updatable", True) or own.bool("future_updatable")):
            return
        for file in result.files:
            if not file.is_transitive:
                continue
            theirs = self.resolver.properties(file.module, file.variant.target)
            available = theirs.strings("apex_available") or ["//apex_available:platform"]
            if "//apex_available:platform" in available:
                # Soong has the name of the image here, also if the library is in a directory of it
                file.link = f"/{self.java.place(theirs).partition('/')[0]}/{file.path}"

    def _native_place(self, variant: CcVariant, base: str) -> str:
        return os.path.join(base, variant.target.arch) if variant.target.native_bridge else base

    def _library(self, module: TreeModule, variant: CcVariant, special: bool) -> ApexFile:
        own = self.resolver.properties(module, variant.target)
        directory = self._native_place(variant, "lib64" if variant.target.is_64_bit else "lib")
        if special and module.name in BIONIC:
            directory = f"{directory}/bionic"
        return ApexFile(self.output(module, variant), os.path.join(directory, own.string("relative_install_path")),
                        module=module, variant=variant)

    def output(self, module: TreeModule, variant: CcVariant) -> str:
        build = self._build(module, variant)
        return build.final or build.output

    def files_of(self, module: TreeModule, variant: CcVariant) -> List[Source]:
        find = self.flags.file_types.get(module.type)
        return find(module, variant, "") if find else self.flags.outputs(module, variant)

    def _direct(self, apex: TreeModule, module: TreeModule, variant: CcVariant, special: bool) -> List[ApexFile]:
        """What a module that the package names is in it."""
        own, kind = self.resolver.properties(module, variant.target), module.type

        def files(paths: Iterable[str], directory: str, **values) -> List[ApexFile]:
            return [ApexFile(p, directory, module=module, variant=variant, **values) for p in paths]

        if kind in CC_TYPES | RUST_TYPES:
            if variant.link == "shared" or variant.rust == "dylib":
                return [self._library(module, variant, special)]
            return files([self.output(module, variant)], os.path.join(
                self._native_place(variant, "bin"), own.string("relative_install_path")), symlinks=self.symlinks(module, own, variant))
        if kind == "sh_binary":
            return files(self.files_of(module, variant), os.path.join("bin", own.string("sub_dir")),
                         symlinks=own.strings("symlinks"))
        if kind in PREBUILT_TYPES or kind == "linker_config":
            base = PREBUILT_TYPES.get(kind, "etc")
            return files(self.files_of(module, variant), os.path.join(
                base, own.string("sub_dir") or own.string("relative_install_path")))
        if kind in BPF_TYPES:
            return files(self.files_of(module, variant), os.path.join(
                "etc/bpf", own.string("sub_dir") or own.string("relative_install_path")))
        if kind == "platform_compat_config":
            return files([self.java.info(module, variant).output], "etc/compatconfig")
        if kind in ("bootclasspath_fragment", "systemserverclasspath_fragment"):
            info = self.java.info(module, variant)
            result = [ApexFile(info.output, "etc/classpaths")] if info.output else []
            if info.boot_profile:
                # The name of the file in the package is that of the copy
                copy = self.flags.out_dir(apex, self.resolver.apex_variant(apex, self.resolver.common_target(device=True)),
                                          "boot_image_profile/etc/boot-image.prof")
                result.append(ApexFile(copy, "etc"))
            return result
        if kind == "android_app":
            return self._app(module, own, variant)
        if kind in JAVA_TYPES:
            return self._java_library(module, own, variant)
        if kind in FILESYSTEM_TYPES | IMAGE_TYPES:
            return files(self.files_of(module, variant), "etc/fs")
        raise Unsupported(f"{kind} in an APEX")

    def symlinks(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[str]:
        """See setSymlinkList()."""
        names = [name + own.string("suffix") for name in own.strings("symlinks")]
        if own.bool("symlink_preferred_arch") and variant.target.is_64_bit:
            names.append(own.string("stem") or module.name)
        return names

    def _app(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[ApexFile]:
        package = self.java.info(module, variant).output
        place = "priv-app" if own.bool("privileged") else "app"
        name = os.path.splitext(os.path.basename(package))[0]
        if variant.override and (own.string("privapp_allowlist") or own.string("preinstall_allowlist")):
            raise Unsupported("an allowlist of an app under another name")
        result = []
        for key, directory in (("privapp_allowlist", "etc/permissions"), ("preinstall_allowlist", "etc/sysconfig")):
            result += [ApexFile(p, directory, module=module, variant=variant)
                       for p in self.flags.expand(module, variant, [own.string(key)] if own.string(key) else [], [])]
        build = self.settings.variables["BuildId"]
        return [*result, ApexFile(package, f"{place}/{name}@{build}", module=module, variant=variant)]

    def _java_library(self, module: TreeModule, own: Properties, variant: CcVariant, jar: str = "") -> List[ApexFile]:
        jar = jar or self.java.info(module, variant).dex_jar
        if not jar:
            raise Unsupported(f"library {module.name} without code")
        return [ApexFile(jar, "javalib", f"{own.string('stem') or module.name}.jar", module, variant)]

    def _libraries(self, apex: TreeModule, fragment: TreeModule, variant: CcVariant, result: Contents
                   ) -> List[Tuple[TreeModule, CcVariant]]:
        """The libraries of a part of the class path."""
        info, found = self.java.info(fragment, variant), []
        for dep in self.resolver.deps(fragment, variant):
            if dep.kind != "content":
                continue
            module, theirs = self.resolver.resolve(fragment, variant, dep)
            own = self.resolver.properties(module, theirs.target)
            jar = info.hidden_api.encoded[module.name] if info.hidden_api else ""
            result.files += self._java_library(module, own, theirs, jar)
            if not info.hidden_api:
                name, installs = f"{own.string('stem') or module.name}.jar.prof", self._installs(module, theirs)
                result.files += [ApexFile(source, "javalib", name) for source, place in installs if place.endswith(".prof")]
                result.precompiled += [(source, place) for source, place in installs if not place.endswith(".prof")]
            found.append((module, theirs))
        return found

    def _installs(self, module: TreeModule, variant: CcVariant) -> List[Tuple[str, str]]:
        """What compiling a library makes. For an API with a library, that is done for the library."""
        for dep in self.resolver.deps(module, variant) if module.type == "java_sdk_library" else []:
            if dep.kind == "implementation":
                module, variant = self.resolver.resolve(module, variant, dep)
                break
        return self.java.info(module, variant).installs

    # ---- Feature flags -------------------------------------------------------------

    def aconfig_caches(self, start: Iterable[Tuple[TreeModule, CcVariant]], containers: Set[str]) -> List[Tuple[str, ...]]:
        """The flags of a container that anything in it depends on: see aconfigUpdateAndroidBuildActions().

        Soong merges those of each module into one file, and then goes from module to module. Merging puts the flags in
        order, which is also the one in the files for the device. So this has the files that are merged with each other.
        """
        groups = (tuple(path for container, _, path in sorted(self._flags_of(*node)) if container in containers)
                  for node in start)
        return unique(g for g in groups if g)

    def _flags_of(self, module: TreeModule, variant: CcVariant) -> FrozenSet[Tuple[str, str, str]]:
        """The declarations that a module depends on in any way, each with its container and package."""
        stack: List[Tuple[Tuple[int, CcVariant], List, Set]] = []
        done, active = self._aconfig, set()

        def enter(module: TreeModule, variant: CcVariant):
            key, needed = (id(module), variant), []
            found: Set[Tuple[str, str, str]] = set()
            for dep in self.resolver.deps(module, variant):
                other, theirs = self.resolver.resolve(module, variant, dep)
                if other is None:
                    continue
                if other.type == "aconfig_declarations":
                    own = self.resolver.properties(other, theirs.target)
                    found.add((own.string("container"), own.string("package"), self.java.aconfig_cache(other)))
                else:
                    needed.append((other, theirs))
            active.add(key)
            stack.append((key, needed, found))

        start = (id(module), variant)
        if start not in done:
            enter(module, variant)
        while stack:
            key, needed, found = stack[-1]
            if needed:
                other, theirs = needed.pop()
                inner = (id(other), theirs)
                if inner in done:
                    found |= done[inner]
                elif inner not in active:
                    needed.append((other, theirs))
                    enter(other, theirs)
                continue
            stack.pop()
            active.discard(key)
            done[key] = frozenset(found)
        return done[start]

    def aconfig_steps(self, out: Callable[[str], str], container: str, groups: List[Tuple[str, ...]],
                      module: TreeModule) -> List[Step]:
        """The flags as files that the device reads."""
        tool, merged, caches = self._tool("aconfig", module), [], []
        for number, group in enumerate(groups):
            if len(group) > 1:
                # Soong has one file for each module with several, sorted by flag, and the order of the packages depends on it
                path = out(f"merged_aconfig/{number}.pb")
                merged.append(Step(f"{BIN}/aconfig dump-cache --dedup --format protobuf --out {path} "
                                   f"{' '.join(f'--cache {c}' for c in group)}", [path], [*group, tool]))
            caches.append(group[0] if len(group) == 1 else merged[-1].outs[0])
        options = " ".join(f"--cache {c}" for c in caches)
        version = self.java.release_flag("RELEASE_ACONFIG_STORAGE_VERSION")
        path = out("aconfig_flags.pb")
        return merged + [Step(f"{BIN}/aconfig dump-cache --dedup --verify-groups --format protobuf --out {path} {options}", [path],
                     [*caches, tool])] + [
            Step(f"{BIN}/aconfig create-storage --container {container} --file {kind} --out {out(name)} {options} "
                 f"--version {version}", [out(name)], [*caches, tool]) for name, kind in ACONFIG_FILES.items()]

    # ---- How to make one -----------------------------------------------------------

    def recipe(self, module: TreeModule, variant: CcVariant) -> Recipe:
        own = self.resolver._packaging(module, variant.target)
        contents, steps = self.contents(module, variant), []

        def out(*parts: str) -> str:
            return self.flags.out_dir(module, variant, *parts)

        def add(command: str, output: str, needed: Iterable[str], *tools: str) -> str:
            steps.append(Step(command, [output], [*needed, *(self._tool(t, module) for t in tools)]))
            return output

        for dep in self.resolver.deps(module, variant):
            fragment, theirs = self.resolver.resolve(module, variant, dep)
            if dep.kind == "content" and fragment is not None and fragment.type == "bootclasspath_fragment":
                profile = self.java.info(fragment, theirs).boot_profile
                if profile:
                    copy = out("boot_image_profile/etc/boot-image.prof")
                    add(f"cp {profile} {copy}", copy, [profile])
        files = list(contents.files)
        caches = self.aconfig_caches([(f.module, f.variant) for f in files if f.module], {module.name})
        if caches:
            steps += self.aconfig_steps(out, module.name, caches, module)
            files += [ApexFile(out(n), "etc") for n in ("aconfig_flags.pb", *ACONFIG_FILES)]

        level = self.java.codename_level(own.string("min_sdk_version"))
        manifest = self._manifest(module, own, contents, out, add)
        directory, package = out("image.apex"), out(f"{module.name}.apex")
        commands, needed = [], [manifest]
        for file in files:
            place = f"{directory}/{file.path}"
            commands.append(f"mkdir -p {os.path.dirname(place)}")
            if file.link:
                commands.append(f"ln -sfn {file.link} {place}")
                continue
            source = file.source
            if os.path.dirname(file.path) == "etc/vintf" and not file.is_fragment:
                source = add(f"VINTF_IGNORE_TARGET_FCM_VERSION=true {BIN}/assemble_vintf -i {file.source} "
                             f"-o {out('vintf', os.path.basename(file.source))}",
                             out("vintf", os.path.basename(file.source)), [file.source], "assemble_vintf")
            commands.append(f"cp -f {source} {place}")
            needed.append(source)
            commands += [f"ln -sfn {os.path.basename(place)} {directory}/{file.directory}/{link}" for link in file.symlinks]
        modes = self._modes(module, own, variant, files, out, add)
        contexts = self._file_contexts(module, own, variant, out, add)
        key, public = self._key(module, own, variant)
        options = [f"--pubkey {public}"]
        name = own.string("package_name") or self.java.override(self.settings.manifest_package_names, module.name)
        if name:
            options.append(f"--override_apk_package_name {name}")
        android_manifest = self.flags.expand(module, variant, [n for n in [own.string("androidManifest")] if n], [])
        options += [f"--android_manifest {p}" for p in android_manifest]
        sdk = self.settings.variables["Platform_sdk_version"]
        options += [f"--target_sdk_version {sdk}", f"--min_sdk_version {level if level not in ('', 'current') else sdk}"]
        notice = out("NOTICE/NOTICE.html.gz")
        steps.append(self._notice(module, own, variant, files, contents))
        page, = steps[-1].outs
        add(f"cp {page} {notice}", notice, [page])
        options.append(f"--assets_dir {os.path.dirname(notice)}")
        if level == str(ANDROID_10):
            plain = out("apex_manifest.json")
            needed.append(add(f"rm -f {plain} && {BIN}/conv_apex_manifest strip {out('apex_manifest_full.json')} -o {plain}",
                              plain, [out("apex_manifest_full.json")], "conv_apex_manifest"))
            options.append(f"--manifest_json {plain}")
        kind = own.string("payload_fs_type") or self.settings.variables.get("DefaultApexPayloadType") or "ext4"
        options.append(f"--payload_fs_type {kind}")
        if kind == "erofs":
            erofs = own.group("erofs")
            hints = self.flags.expand(module, variant, [n for n in [erofs.string("compress_hints")] if n], [])
            if erofs.string("compressor"):
                options.append(f"--erofs_compressor {erofs.string('compressor')}")
            options += [f"--erofs_compress_hints {p}" for p in hints]
            if erofs.number("pcluster_size"):
                options.append(f"--erofs_pcluster_size {erofs.number('pcluster_size')}")
            needed += [*hints, *EROFS_COMMANDS]

        tools = f"{BIN}:{SDK_TOOLS}"
        needed += [modes, contexts, key, public, notice, *android_manifest, f"{SDK_TOOLS}/aapt2",
                   "prebuilts/sdk/current/public/android.jar", f"{BIN}/soong_zip"]
        needed += [self._tool(t, module) for t in APEXER_TOOLS]
        unsigned, archive = f"{package}.unsigned", out("image.zip")
        steps.append(Step(
            f"{OWN_TIME}rm -rf {directory} && mkdir -p {directory} && (. {unsigned}.copy_commands) && APEXER_TOOL_PATH={tools} "
            f"{BIN}/apexer --force --manifest {manifest} --file_contexts {contexts} --canned_fs_config {modes} "
            f"--include_build_info --payload_type image --key {key} {' '.join(options)} {directory} {unsigned} && "
            f"{BIN}/soong_zip -d -C {directory} -D {directory} -o {archive}",
            [unsigned, archive], needed, response=" && ".join(commands), suffix=".copy_commands"))
        steps.append(self._sign(module, own, variant, unsigned, package))
        return Recipe(steps)

    def _notice(self, module: TreeModule, own: Properties, variant: CcVariant, files: List[ApexFile], contents: Contents
                ) -> Step:
        """The licences of everything in it, with where all of its files would be."""
        product = f"out/target/product/{self.settings.variables['DeviceName']}"
        partition, prefix = self.java.place(own), f"{product}/apex"
        installed = []
        if own.bool("installable", True):
            for file in files:
                if not file.link:
                    installed += [f"{prefix}/{module.name}/{file.path}"]
                    installed += [f"{prefix}/{module.name}/{file.directory}/{link}" for link in file.symlinks]
            installed += [f"{product}{place}" for _, place in contents.precompiled]
            installed += [f"{product}/{path}" for path in LINKS_IN_SYSTEM.get(module.name, [])]
            installed.append(f"{product}/{partition}/apex/{module.name}.apex")
        places = unique([partition, *(place.split("/")[1] for _, place in contents.precompiled)])
        return self.licenses.notice(module, variant, installed, [*(f"{product}/{p}/" for p in places), f"{prefix}/"])

    def _manifest(self, module, own: Properties, contents: Contents, out, add) -> str:
        source, = self.flags.expand(module, self.flags.device_common, [own.string("manifest") or "apex_manifest.json"], [])
        provided = sorted(set(contents.provided))
        required = sorted(set(contents.required) - set(provided))
        jni = unique(f.stem for f in contents.files if f.is_jni)
        version = self.java.release_flag("RELEASE_DEFAULT_UPDATABLE_MODULE_VERSION")
        if own.string("variant_version"):
            version = version[:-1] + own.string("variant_version")
        name = f"-v name com.android.vndk.v{own.string('vndk_version')} " * (module.type == "apex_vndk")
        full, output = out("apex_manifest_full.json"), out("apex_manifest.pb")
        add(f"rm -f {full} && {BIN}/jsonmodify {source} -a provideNativeLibs {' '.join(provided)} -a requireNativeLibs "
            f"{' '.join(required)} -se version 0 {version} {name}{'-a jniLibs ' + ' '.join(jni) if jni else ''} -o {full}",
            full, [source], "jsonmodify")
        return add(f"rm -f {output} && {BIN}/conv_apex_manifest proto {full} -o {output}", output, [full],
                   "conv_apex_manifest")

    def _modes(self, module, own: Properties, variant: CcVariant, files: List[ApexFile], out, add) -> str:
        """See buildCannedFsConfig()."""
        readable, executable = ["apex_manifest.json", "apex_manifest.pb"], []
        for file in files:
            if file.directory.partition("/")[0] == "bin":
                executable += [file.path, *(f"{file.directory}/{link}" for link in file.symlinks)]
            else:
                readable.append(file.path)
            directory = file.directory or "."
            while directory and directory not in executable:
                executable.append(directory)
                directory = directory.rpartition("/")[0]
        lines = ["/ 1000 1000 0755"] + [f"/{p} 1000 1000 0644" for p in sorted(readable)]
        lines += [f"/{p} 0 2000 0755" for p in sorted(executable)]
        more = self.flags.expand(module, variant, [n for n in [own.string("canned_fs_config")] if n], [])
        output = out("canned_fs_config")
        return add(f"({' '.join(f'echo {shell_escape(line)};' for line in lines)} {' '.join(f'cat {p}' for p in more)} ) "
                   f"> {output}", output, more)

    def _file_contexts(self, module, own: Properties, variant: CcVariant, out, add) -> str:
        name = own.string("file_contexts")
        source = f"system/sepolicy/apex/{module.name}-file_contexts"
        if name:
            source, = self.flags.expand(module, variant, [name], [])
        vendor = self.java.partition(own) in ("vendor", "odm")
        output = out("file_contexts")
        return add(f"cat {source} > {output} && echo >> {output} && echo /apex_manifest\\\\.pb "
                   f"{VENDOR_METADATA if vendor else SYSTEM_FILE} >> {output} && "
                   f"echo / {VENDOR_FILE if vendor else SYSTEM_FILE} >> {output}", output, [source])

    def _key(self, module: TreeModule, own: Properties, variant: CcVariant) -> Tuple[str, str]:
        found = self.resolver.find(own.string("key"), module)
        if found is None:
            raise Unsupported("no key")
        theirs = self.resolver.properties(found, variant.target)
        private, public = (self.flags.expand(found, variant, [theirs.string(k)], [])[0] for k in ("private_key", "public_key"))
        return private, public

    def _sign(self, module: TreeModule, own: Properties, variant: CcVariant, unsigned: str, package: str) -> Step:
        name = own.string("certificate")
        default = self.settings.app_certificate or "build/make/target/product/security/testkey"
        if name.startswith((":", "//")):
            found = self.resolver.find(name.removeprefix(":"), module)
            base = os.path.join(found.path, self.resolver.properties(found, variant.target).string("certificate"))
        else:
            base = os.path.join(os.path.dirname(default), name) if name else default
        certificates = [f"{base}.x509.pem", f"{base}.pk8"]
        return self._java_step(Action("signapk", [package], [unsigned], {
            "flags": "--disable-v1 --align-file-size", "certificates": " ".join(certificates)}, certificates), module)
