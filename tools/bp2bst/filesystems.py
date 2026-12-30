"""File systems: the partitions of the device, and those of the virtual machines.

This follows filesystem.go, system_image.go, fsverity_metadata.go and aconfig_files.go in build/soong/filesystem.
"""

import fnmatch
import os
import re
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, Iterable, List, Set, Tuple

from .apex import ACONFIG_FILES, Apexes
from .cc_actions import unique
from .cc_deps import CC_TYPES, CcVariant
from .cc_flags import CcFlags, Source, shell_escape
from .generators import HOST_OUT, JDK, OWN_TIME, Recipe, Step, Unsupported
from .installs import Installed, Installs, Node
from .java_deps import DROIDDOC_TYPES, JAVA_TYPES
from .other_deps import FILESYSTEM_TYPES, OtherResolver
from .properties import Properties
from .rust_deps import RUST_TYPES
from .small_files import FINGERPRINT, SYSTEM_FINGERPRINT, SmallFiles
from .tree import TreeModule

BIN = f"{HOST_OUT}/bin"
LOG_TAGS = "out/soong/.intermediates/all-event-log-tags.txt"
CERTIFICATE = "build/make/target/product/security/testkey"
SYSTEM_LINKER_CONFIG = "system/core/rootdir/etc/linker.config.json"
MANIFEST = "system/security/fsverity/AndroidManifest.xml"
AVB_ALGORITHM = "SHA256_RSA4096"
CPIO = {"cpio", "compressed_cpio"}
# What build_image runs, for each kind of file system
IMAGE_TOOLS = {
    "ext4": ["mkuserimg_mke2fs", "mke2fs", "e2fsdroid", "tune2fs", "e2fsck"], "erofs": ["mkfs.erofs", "fsck.erofs"],
    "f2fs": ["mkf2fsuserimg", "make_f2fs", "sload_f2fs", "fsck.f2fs"]}
READ_ONLY = {"odm", "odm_dlkm", "oem", "product", "system", "system_dlkm", "system_ext", "system_other", "vendor", "vendor_dlkm"}
# Partitions that can be directories of another, with feature flags of their own
SUB_PARTITIONS = {"system": ["product", "system_ext", "vendor"]}
WITH_PATCH_LEVEL = {"system", "system_ext", "product"}
PREINSTALLED = re.compile(r"etc/sysconfig/preinstalled-packages-.*\.xml")  # an image has one file with all of these
LONG = 200  # the number of files that Soong copies with one command


def chunks(items: List[str], size: int) -> List[List[str]]:
    return [items[i:i + size] for i in range(0, len(items), size)]


@dataclass
class Contents:
    files: Dict[str, Installed] = field(default_factory=dict)  # by their paths in the partition
    makers: Dict[str, Node] = field(default_factory=dict)  # where each of these is from
    modules: List[Node] = field(default_factory=list)  # all that are on it, and that these need
    owners: Set[str] = field(default_factory=set)  # those that have files on it


class Filesystems:
    def __init__(self, flags: CcFlags, installs: Installs, apexes: Apexes, small_files: SmallFiles,
                 tool: Callable[[str, TreeModule], str]):
        self.flags, self.installs, self.apexes, self.small_files, self._tool = flags, installs, apexes, small_files, tool
        self.resolver: OtherResolver = flags.resolver
        self.variables = self.resolver.settings.variables
        flags.file_types.update(dict.fromkeys(FILESYSTEM_TYPES, self.outputs))
        self._contents: Dict[Tuple[str, bool], Contents] = {}
        self._recipes: Dict[str, Tuple[Recipe, List[str]]] = {}

    def _own(self, module: TreeModule, variant: CcVariant) -> Properties:
        return self.resolver._packaging(module, variant.target)

    def outputs(self, module: TreeModule, variant: CcVariant, tag: str) -> List[Source]:
        name = self._own(module, variant).string("stem") or f"{module.name}.img"
        return [Source(self.flags.out_dir(module, variant, name), name)]

    # ---- What is in one ------------------------------------------------------------

    def _is_wanted(self, module: TreeModule, own: Properties, file: Installed) -> bool:
        """See FilterPackagingSpec()."""
        kind = own.string("partition_type") or "system"
        if module.type == "android_system_image":
            return file.partition in ("system", "root") or file.partition.startswith("system/")
        if not own.bool("is_auto_generated") and not self.resolver._in_product(module):
            return file.partition != "apex"
        if kind == "userdata" and file.partition == "data":
            return True
        return file.partition == kind or file.partition.startswith(f"{kind}/")

    def contents(self, module: TreeModule, variant: CcVariant, other: bool = False) -> Contents:
        """What modules install on a partition, or what they want on system_other instead."""
        key = self.flags.out_dir(module, variant), other
        if key not in self._contents:
            self._contents[key] = self._find_contents(module, variant, other)
        return self._contents[key]

    def _find_contents(self, module: TreeModule, variant: CcVariant, other: bool) -> Contents:
        """See GatherPackagingSpecsWithFilterAndModifier()."""
        own = self._own(module, variant)
        kind = own.string("partition_type") or "system"
        first, regular, overridden = [], [], {False: set(), True: set()}
        high = set(self._high_priority(own, variant))
        arches = {"common", variant.target.arch, *(t.arch for t in self.resolver._multi_targets(own, "common"))}

        def wanted(file: Installed) -> bool:
            return file.arch in arches and (
                file.partition == "system_other" if other else self._is_wanted(module, own, file))

        for dep in self.resolver.deps(module, variant):
            if dep.kind not in ("file", "overlay", "overridden file", "required"):
                continue
            found, theirs = self.resolver.resolve(module, variant, dep)
            if found is None:
                continue
            bridge = theirs.target.native_bridge
            if dep.kind == "overridden file":
                overridden[bridge].add(found.name)
                continue
            (first if dep.name in high else regular).append((found, theirs))
            for file in self.installs.collect([(found, theirs)]):
                if wanted(file):
                    overridden[bridge].update(file.overrides)
        result = Contents()
        for nodes in (regular, first):
            found: Dict[str, Installed] = {}
            for bridge in (False, True):
                start = [n for n in nodes if n[1].target.native_bridge == bridge]
                for node in self.installs.walk(start, overridden[bridge]):
                    result.modules.append(node)
                    for file in self.installs.of(*node):
                        if not wanted(file):
                            continue
                        below = file.partition.removeprefix(kind).lstrip("/") if file.partition.startswith(f"{kind}/") else ""
                        path = os.path.join(below, file.path)
                        result.owners.add(file.owner)
                        file = replace(file, path=path)
                        if path not in found:
                            result.makers[path] = node
                        before = found.setdefault(path, file)
                        if (before.source, before.link) != (file.source, file.link):
                            raise Unsupported(f"{module.name}: {path} of {before.owner} and {file.owner}")
            result.files.update(found)
        return result

    def _high_priority(self, own: Properties, variant: CcVariant) -> Set[str]:
        multilib = own.group("multilib")
        groups = [own, own.group("arch").group(variant.target.arch), *(multilib.group(n) for n in multilib.names())]
        return {n for g in groups for n in g.strings("high_priority_deps")}

    # ---- How to make one -----------------------------------------------------------

    def recipe(self, module: TreeModule, variant: CcVariant) -> Recipe:
        return self._made(module, variant)[0]

    def generated(self, module: TreeModule, variant: CcVariant) -> List[str]:
        """The files that are only made for the image, with their partition."""
        return self._made(module, variant)[1]

    def _made(self, module: TreeModule, variant: CcVariant) -> Tuple[Recipe, List[str]]:
        key = self.flags.out_dir(module, variant)
        if key not in self._recipes:
            self._recipes[key] = self._make(module, variant)
        return self._recipes[key]

    def _make(self, module: TreeModule, variant: CcVariant) -> Tuple[Recipe, List[str]]:
        """See GenerateAndroidBuildActions()."""
        own, steps = self._own(module, variant), []
        name, kind = own.string("partition_name") or module.name, own.string("type") or "ext4"

        def out(*path: str) -> str:
            return self.flags.out_dir(module, variant, os.path.join(*path))

        contents = self.contents(module, variant)
        staging = Staging(out(name), os.path.normpath(os.path.join(out(name), own.string("base_dir"))))
        files = dict(contents.files)
        settings = [p for p in files if PREINSTALLED.fullmatch(p)]
        merged = [files.pop(p).source for p in sorted(settings)]
        staging.copy(files)
        self._directories(own, name, staging)
        self._fsverity(module, variant, own, name, files, staging, steps, out)
        partition = own.string("partition_type") or "system"
        if own.bool("build_logtags"):
            staging.add(LOG_TAGS, "etc/event-log-tags")
        if merged:
            path = out("sysconfig", f"preinstalled-packages-merged-{partition}.xml")
            steps.append(Step(f"{BIN}/merge_sysconfig {path} {' '.join(merged)}", [path],
                              [*merged, self._tool("merge_sysconfig", module)]))
            staging.add(path, f"etc/sysconfig/{os.path.basename(path)}")
        if own.bool("gen_aconfig_flags_pb"):
            self._feature_flags(module, partition, contents, files, staging, steps, out)
        self._linker_config(module, variant, own, partition, contents, staging, steps, out)
        self._manifests(module, variant, partition, contents, staging, steps, out)

        stamp = out("staging_dir.timestamp")
        steps.append(self.staging_step(staging, stamp))
        root, base = staging.root, staging.base
        if name == "recovery":
            root = base = f"{root}/root"
        modes = self._modes(module, name, kind, root, base, stamp, out)
        steps.append(modes)
        if kind in CPIO:
            steps.append(self._archive(module, variant, own, kind, root, modes.outs[0], stamp))
        else:
            steps += self._image(module, variant, own, name, partition, kind, root, stamp, out)
        if own.string("avb_private_key"):
            steps.append(self.public_key(module, variant, own.string("avb_private_key"), out(f"{name}.avbpubkey")))
        inside = f"{staging.base}/"
        generated = [f"{partition}/{p.removeprefix(inside)}" if p.startswith(inside) else f"root/{os.path.relpath(p, staging.root)}"
                     for p in staging.added]
        return Recipe(steps), generated

    @staticmethod
    def staging_step(staging: "Staging", stamp: str) -> Step:
        # The commands are too long for one line
        return Step(f". {stamp}.commands && touch {stamp}", [stamp],
                    [*unique(staging.sources), *[f"{BIN}/zipsync"] * staging.unpacks],
                    response=" && ".join(staging.commands), suffix=".commands")

    def log_tags(self) -> Recipe:
        """The tags of all modules, on the device or not: see logtagsSingleton in build/soong/android/logtags.go."""
        tree, target = self.resolver.tree, self.resolver.common_target(True)

        def has_tags(name: str) -> bool:
            if not name.startswith(":"):
                return name.endswith(".logtags")
            group = tree.find(name[1:])
            return group is not None and group.type == "filegroup" and any(
                map(has_tags, self.resolver.properties(group, target).strings("srcs")))

        found: Set[str] = set()
        for module in tree.all_modules():
            if module.type not in JAVA_TYPES | CC_TYPES or module.type in DROIDDOC_TYPES:
                continue
            own = self.resolver.properties(module, target)
            names = [n for n in own.strings("srcs" if module.type in JAVA_TYPES else "logtags") if has_tags(n)]
            if names and own.bool("enabled", True):
                files = self.flags.expand(module, CcVariant(target), names, own.strings("exclude_srcs"))
                found.update(f for f in files if f.endswith(".logtags"))
        sources = sorted(f for f in found if not f.startswith(("vendor/", "device/", "out/")))
        return Recipe([Step(f"{BIN}/merge-event-log-tags -o {LOG_TAGS} {' '.join(sources)}", [LOG_TAGS],
                            [*sources, self._tool("merge-event-log-tags", tree.find("merge-event-log-tags"))])])

    def public_key(self, module: TreeModule, variant: CcVariant, key: str, path: str) -> Step:
        source = self._file(module, variant, key)
        return Step(f"{BIN}/avbtool extract_public_key --key {source} --output {path}", [path],
                    [source, self._tool("avbtool", module)])

    def _file(self, module: TreeModule, variant: CcVariant, name: str) -> str:
        found = self.flags.expand(module, variant, [name], [])
        if len(found) != 1:
            raise Unsupported(f"{len(found)} files for {name}")
        return found[0]

    @staticmethod
    def _directories(own: Properties, name: str, staging: "Staging"):
        """See buildNonDepsFiles()."""
        staging.commands += [f"mkdir -p {staging.root}/{d}" for d in own.strings("dirs")]
        for link in own.maps("symlinks"):
            path = f"{staging.root}/{link.string('name').strip()}"
            staging.added.append(path)
            staging.commands += [
                f'(! [ -e {path} -o -L {path} ] || (echo "{path} already exists from an earlier stage of the build" && exit 1))',
                f"mkdir -p {os.path.dirname(path)}", f"ln -sf {shell_escape(link.string('target').strip())} {path}"]
        if name == "recovery":
            staging.commands += [f"mkdir -p {staging.root}/root/linkerconfig",
                                 f"touch {staging.root}/root/linkerconfig/ld.config.txt"]

    def _fsverity(self, module: TreeModule, variant: CcVariant, own: Properties, name: str, files: Dict[str, Installed],
                  staging: "Staging", steps: List[Step], out: Callable[..., str]):
        """Checksums for some of the files, and a package that has those of all."""
        # As in Go, * does not match a slash
        patterns = [re.compile(fnmatch.translate(p).replace(".*", "[^/]*")) for p in own.group("fsverity").strings("inputs")]
        partition = own.string("partition_type") or "system"
        prefix = "system_ext" if partition == "system_ext" else own.string("base_dir")
        listed, needed = [], []
        for path in sorted(p for p in files if any(x.match(p) for x in patterns)):
            file, meta = files[path], out("fsverity/meta_files", f"{path}.fsv_meta")
            if file.link:
                source = out("fsverity/realized_symlinks", path)
                steps += [Step(f"rm -f {p} && ln -f -s {target} {p}", [p], [])
                          for p, target in ((meta, f"{file.link}.fsv_meta"), (source, file.link))]
            else:
                source = file.source
                steps.append(Step(f"{BIN}/fsverity_metadata_generator --fsverity-path {BIN}/fsverity --signature none "
                                  f"--hash-alg sha256 --output {meta} {source}", [meta],
                                  [source, *(self._tool(t, module) for t in ("fsverity_metadata_generator", "fsverity"))]))
            staging.add(meta, f"{path}.fsv_meta", "cp -d" if file.link else "cp")
            listed.append(f"{source},{os.path.join(prefix, path)}")
            needed.append(source)
        if not listed:
            return
        names, manifest = out("fsverity/fsverity_manifest.list"), out("fsverity/build_manifest.pb")
        steps.append(Step(f"{BIN}/fsverity_manifest_generator --fsverity-path {BIN}/fsverity --output {manifest} @{names}",
                          [manifest], [*needed, *(self._tool(t, module) for t in ("fsverity_manifest_generator", "fsverity"))],
                          response="\n".join(listed) + "\n", response_file=names))
        package = out("fsverity", "BuildManifest" + "SystemExt" * (partition == "system_ext") + ".apk")
        assets, version = out("fsverity/tmp_asset_dir"), self.variables["Platform_sdk_version"]
        codename = self.variables["Platform_sdk_codename"]
        libraries = self.flags.expand(module, variant, own.group("fsverity").strings("libs"), [])
        steps.append(Step(
            f"rm -rf {assets} && mkdir -p {assets} && cp {manifest} {assets}/build_manifest.pb && {BIN}/aapt2 link -o {package} "
            f"-A {assets} {''.join(f'-I {p} ' for p in libraries)}--min-sdk-version {version if codename == 'REL' else codename} "
            f"--version-code {version} --version-name {self.variables.get('AppsDefaultVersionName') or self.variables['Platform_version_name']} --manifest {MANIFEST} "
            f"--rename-manifest-package com.android.security.fsverity_metadata.{name} && export PATH={JDK}/bin:$PATH && "
            f"{BIN}/apksigner sign --in {package} --cert {CERTIFICATE}.x509.pem --key {CERTIFICATE}.pk8",
            [package, f"{package}.idsig"],
            [manifest, *libraries, MANIFEST, f"{CERTIFICATE}.x509.pem", f"{CERTIFICATE}.pk8", f"{JDK}/bin/java",
             self._tool("aapt2", module), self._tool("apksigner", module)]))
        for path in steps[-1].outs:
            staging.add(path, f"etc/security/fsverity/{os.path.basename(path)}")

    def _feature_flags(self, module: TreeModule, partition: str, contents: Contents, files: Dict[str, Installed],
                       staging: "Staging", steps: List[Step], out: Callable[..., str]):
        """See buildAconfigFlagsFiles()."""
        below = [p for p in SUB_PARTITIONS.get(partition, []) if any(f.startswith(f"{p}/") for f in files)]
        groups = self.apexes.aconfig_caches(contents.modules, {partition, *below})
        caches, tool = sorted({path for group in groups for path in group}), self._tool("aconfig", module)
        version = self.apexes.java.release_flag("RELEASE_ACONFIG_STORAGE_VERSION")
        for container in [partition, *below]:
            place, path = "" if container == partition else container, out("aconfig", container, "aconfig_flags.pb")
            steps.append(Step(
                f"{BIN}/aconfig dump-cache --dedup --format protobuf --out {path} --filter container:{container}+state:ENABLED "
                f"--filter container:{container}+permission:READ_WRITE {' '.join(f'--cache {c}' for c in caches)}",
                [path], [*caches, tool]))
            staging.add(path, os.path.join(place, "etc/aconfig_flags.pb"))
            for name, kind in ACONFIG_FILES.items():
                file = out("aconfig", container, name)
                steps.append(Step(f"{BIN}/aconfig create-storage --container {container} --file {kind} --out {file} "
                                  f"--cache {path} --version {version}", [file], [path, tool]))
                staging.add(file, os.path.join(place, "etc/aconfig", name))

    def _linker_config(self, module: TreeModule, variant: CcVariant, own: Properties, partition: str, contents: Contents,
                       staging: "Staging", steps: List[Step], out: Callable[..., str]):
        config = own.group("linker_config")
        if not config.bool("gen_linker_config"):
            return
        sources = self.flags.expand(module, variant, config.strings("linker_config_srcs"), [])
        provided, required = self._interfaces(partition, contents)
        system = not sources and module.type == "android_system_image"
        if system:
            sources, required = [SYSTEM_LINKER_CONFIG], self._moved_to_apex()
            provided = [n for n in provided if any(f"{d}/{n}" in contents.files for d in ("lib", "lib64"))]
        elif module.type != "android_system_image":
            required = []
        path = out("linker.config.pb")
        steps.append(self.small_files.linker_config(module, sources, path, tuple(provided), tuple(required), system))
        staging.add(path, "etc/linker.config.pb")

    def _moved_to_apex(self) -> List[str]:
        """The libraries for vendors that are in an APEX: see movedToApexLlndkLibraries in cc/llndk_library.go."""
        found = set()
        for module in self.resolver.tree.all_modules():
            if module.type in CC_TYPES:
                for target in (t for t in self.resolver.targets if t.is_device):
                    own = self.resolver.properties(module, target)
                    llndk = own.group("llndk")
                    if own.bool("enabled", True) and llndk.bool("moved_to_apex") and llndk.string("symbol_file"):
                        found.add(f"{module.name.removeprefix('prebuilt_')}.so")
        return sorted(found)

    def _interfaces(self, partition: str, contents: Contents) -> Tuple[List[str], List[str]]:
        """The libraries with a stable interface that are on an image, and those it needs: see getLibsForLinkerConfig()."""
        there = [n for n in contents.modules if any(
            f.partition == partition and (contents.files.get(f.path) == f) for f in self.installs.of(*n))]
        provided, required = [], []
        for module, variant in there:
            own = self.resolver.properties(module, variant.target)
            if module.type in CC_TYPES | RUST_TYPES and (self.apexes.has_stubs(module, variant) or own.group("llndk").string("symbol_file")):
                provided += [os.path.basename(f.path) for f in self.installs.of(module, variant)]
            for dep in self.resolver.deps(module, variant) if module.type != "sanitizer_libraries_txt" else []:
                other, theirs = self.resolver.resolve(module, variant, dep)
                if (other is not None and other.name not in contents.owners and theirs.target.is_device
                        and other.type in CC_TYPES | RUST_TYPES and self.apexes.has_stubs(other, theirs)):
                    required.append(f"{other.name}.so")
        return provided, required

    def _manifests(self, module: TreeModule, variant: CcVariant, partition: str, contents: Contents, staging: "Staging",
                   steps: List[Step], out: Callable[..., str]):
        """The interfaces that programs on this image provide: see assembleVintfs()."""
        sources = {source for source, _ in self._fragments(contents)}
        place = {"recovery": "root/system/", "ota_recovery_ramdisk": "system/"}.get(partition, "") + "etc/vintf/manifest"
        for source in sorted(sources):
            path = out("assemble_vintf", os.path.basename(source))
            steps.append(Step(f"rm -f {path} && VINTF_IGNORE_TARGET_FCM_VERSION=true {BIN}/assemble_vintf -i {source} -o {path}",
                              [path], [source, self._tool("assemble_vintf", module)]))
            staging.add(path, f"{place}/{os.path.basename(source)}")

    def _fragments(self, contents: Contents) -> Iterable[Tuple[str, Node]]:
        for other, theirs in contents.modules:
            if self.installs.owner(other, theirs) in contents.owners:
                own = self.resolver.properties(other, theirs.target)
                for source in self.flags.expand(other, theirs, own.strings("vintf_fragments"), []):
                    yield source, (other, theirs)

    def manifests(self, contents: Contents) -> Dict[str, Node]:
        """The manifests of interfaces that modules bring themselves, by their paths."""
        return {f"etc/vintf/manifest/{os.path.basename(source)}": node for source, node in self._fragments(contents)}

    def _modes(self, module: TreeModule, name: str, kind: str, root: str, base: str, stamp: str,
               out: Callable[..., str]) -> Step:
        """The owners and modes of all files: see generateFilesystemConfig()."""
        prefix = "" if kind in CPIO else f"{name}/"
        directory, product = (base, base) if name == "system" else (root, os.path.dirname(base))
        path = out("filesystem_config.txt")
        return Step(f"CUR_DIR=$(pwd); (cd {directory}; find . -type d | sed 's,$,/,'; find . \\! -type d) | cut -c 3- | sort | "
                    f"sed 's,^,{prefix},' | {BIN}/fs_config -C -D {product} -R \"{prefix}\" > {path}", [path],
                    [stamp, self._tool("fs_config", module)])

    def _archive(self, module: TreeModule, variant: CcVariant, own: Properties, kind: str, root: str, modes: str,
                 stamp: str) -> Step:
        """See buildCpioImage()."""
        output = self.outputs(module, variant, "")[0]
        roots, needed = [root], [modes, stamp, self._tool("mkbootfs", module)]
        for name in own.strings("include_files_of"):
            other = self.resolver.find(name, module)
            theirs = self._own(other, variant)
            partition = theirs.string("partition_name") or other.name
            roots.append(self.flags.out_dir(other, variant, partition) + "/root" * (partition == "recovery"))
            needed.append(self.flags.out_dir(other, variant, "staging_dir.timestamp"))
        command = f"{BIN}/mkbootfs -f {modes} {' '.join(roots)}"
        if own.string("dev_nodes_description_file"):
            nodes = self._file(module, variant, own.string("dev_nodes_description_file"))
            command, needed = f"{command} -n {nodes}", [*needed, nodes]
        if kind == "compressed_cpio":
            command, needed = f"{command} | {BIN}/lz4 --favor-decSpeed -12 -l", [*needed, self._tool("lz4", module)]
        return Step(f"{command} > {output}", [output], needed)

    def _image(self, module: TreeModule, variant: CcVariant, own: Properties, name: str, partition: str, kind: str,
               root: str, stamp: str, out: Callable[..., str]) -> List[Step]:
        """See buildPropFile() and buildImageUsingBuildImage()."""
        if kind not in IMAGE_TOOLS:
            raise Unsupported(f"file system {kind}")
        steps, output = [], self.outputs(module, variant, "")[0]
        tools = [self._tool(t, module) for t in ("build_image", *IMAGE_TOOLS[kind])]
        lines = [f"fs_type={kind}", f"mount_point={own.string('mount_point') or '/'}", "use_dynamic_partition_size=true"]
        needed: List[str] = []
        if kind == "ext4":
            lines.append(f"ext_mkuserimg={BIN}/mkuserimg_mke2fs")
            if partition in READ_ONLY:
                lines += ["extfs_rsv_pct=0", "journal_size=0", "ro_mount_point=1"]
        texts: List[str] = []
        if own.bool("use_avb"):
            tools += [self._tool(t, module) for t in ("avbtool", "fec")]
            footer, texts = self._footer(module, variant, own, name)
            lines += ["avb_hashtree_enable=true", f"avb_avbtool={BIN}/avbtool",
                      f"avb_algorithm={own.string('avb_algorithm') or AVB_ALGORITHM}", f"partition_name={name}",
                      f"avb_add_hashtree_footer_args={footer}"]
            if own.string("avb_private_key"):
                needed.append(self._file(module, variant, own.string("avb_private_key")))
                lines.append(f"avb_key_path={needed[-1]}")
        contexts = own.string("precompiled_file_contexts")
        if own.string("file_contexts"):
            source, contexts = self._file(module, variant, own.string("file_contexts")), out("file_contexts.bin")
            steps.append(Step(f"{BIN}/sefcontext_compile -o {contexts} {source}", [contexts],
                              [source, self._tool("sefcontext_compile", module)]))
        elif contexts:
            contexts = self._file(module, variant, contexts)
        if contexts:
            needed.append(contexts)
            lines.append(f"selinux_fc={contexts}")
        if own.string("fake_timestamp"):
            lines.append(f"timestamp={own.string('fake_timestamp')}")
        else:
            # Soong has the time of the build in images with no_use_fixed_timestamp, so that they differ every time
            lines.append("use_fixed_timestamp=true")
        if own.string("uuid"):
            lines += [f"uuid={own.string('uuid')}", f"hash_seed={own.string('uuid')}"]
        size = own.number("partition_size")
        lines.append(f"partition_size={size}" if size else "disable_sparse=true")
        if kind == "erofs":
            erofs = own.group("erofs")
            lines.append(f"erofs_default_compressor={erofs.string('compressor') or 'lz4hc,9'}")
            if erofs.string("compress_hints"):
                needed.append(self._file(module, variant, erofs.string("compress_hints")))
                lines.append(f"erofs_default_compress_hints={needed[-1]}")
            lines += ["erofs_sparse_flag=-s"] * erofs.bool("sparse", True)
            lines += [f"{line}={erofs.number(p)}" for line, p in (
                ("erofs_pcluster_size", "pcluster_size"), ("erofs_blocksize", "block_size")) if erofs.number(p)]
            lines += [f"erofs_{p}=true" for p in ("enable_dedupe", "enable_fragments") if erofs.bool(p)]
        elif kind == "f2fs":
            lines += ["f2fs_sparse_flag=-S"] * own.group("f2fs").bool("sparse", True)
            lines += [f"f2fs_blocksize={own.number('f2fs_blocksize')}"] * bool(own.number("f2fs_blocksize"))
            lines += ["f2fs_packed_ssa=1"] * own.bool("support_f2fs_packedssa")
        lines += [f"{line}=1" for line, p in (
            ("needs_casefold", "support_casefolding"), ("needs_projid", "support_project_quota"),
            ("needs_compress", "enable_compression")) if own.bool(p)]
        lines += [f"{kind}_share_dup_blocks=true"] * own.bool("share_dup_blocks")

        first, properties = out("prop_pre_processing"), out("prop")
        steps.append(Step(f"{BIN}/soong_text_file_processor {first} {properties}", [properties],
                          [*texts, self._tool("soong_text_file_processor", module)],
                          response="\n".join(sorted(lines)) + "\n", response_file=first))
        command = f"{OWN_TIME}PATH={BIN}:$PATH {BIN}/build_image {root} {properties} {output} {root}"
        if own.bool("enable_host_init_verifier_check"):
            command = f"{BIN}/host_init_verifier --out_system={root} && {command}"
            tools.append(self._tool("host_init_verifier", module))
        if size:
            command += f" && [ $(stat -c %s {output}) -le {size} ]"
        steps.append(Step(command, [output], [properties, stamp, *needed, *tools]))
        return steps

    def _footer(self, module: TreeModule, variant: CcVariant, own: Properties, name: str) -> Tuple[str, List[str]]:
        """See getAvbAddHashtreeFooterArgs()."""
        build = f"com.android.build.{name}"
        fingerprint = SYSTEM_FINGERPRINT if name == "system" else FINGERPRINT
        if name != "system" and own.bool("use_generic_config"):
            raise Unsupported("a generic image other than that of the system")
        options = " --do_not_generate_fec" * (not own.bool("use_fec", True))
        options += f" --hash_algorithm {own.string('avb_hash_algorithm') or 'sha256'}"
        if own.number("rollback_index"):
            options += f" --rollback_index {own.number('rollback_index')}"
        options += f" --prop {build}.os_version:{self.variables['Platform_version_last_stable']}"
        options += f" --prop {build}.fingerprint:{{CONTENTS_OF:{fingerprint}}}"
        patch = own.string("security_patch") or (self.variables["Platform_security_patch"] if name in WITH_PATCH_LEVEL else "")
        options += f" --prop {build}.security_patch:{patch}" * bool(patch)
        needed = [fingerprint]
        if own.string("microdroid_vendor_root_digest"):
            needed.append(self._file(module, variant, own.string("microdroid_vendor_root_digest")))
            options += f" --prop_from_file com.android.build.microdroid-vendor.root_digest:{needed[-1]}"
        return options, needed


class Staging:
    """The commands that put all files into one directory, as they will be on the device: see CopySpecsToDirs()."""

    def __init__(self, root: str, base: str):
        self.root, self.base = root, base  # the files of the partition go below base, which can be root itself
        self.commands: List[str] = [f"rm -rf {root}", f"mkdir -p {root}"]
        self.sources: List[str] = []
        self.added: List[str] = []  # the files that are only made for the image
        self.unpacks = False

    def copy(self, files: Dict[str, Installed]):
        directories: Dict[str, List[Tuple[str, Installed]]] = {}
        for path, file in sorted(files.items()):
            place = os.path.join(self.root if file.partition == "root" else self.base, path)
            directories.setdefault(os.path.dirname(place), []).append((os.path.basename(path), file))
        self.commands += [f"mkdir -p {' '.join(c)}" for c in chunks(sorted(directories), 100)]
        for directory, inside in sorted(directories.items()):
            same = [f.source for n, f in inside if not f.link and os.path.basename(f.source) == n]
            self.commands += [f"cp -d -p -t {directory} {' '.join(c)}" for c in chunks(same, LONG)]
            self.commands += [f"cp -d -p {f.source} {directory}/{n}" for n, f in inside
                              if not f.link and os.path.basename(f.source) != n]
            self.commands += [f"ln -sf {f.link} {directory}/{n}" for n, f in inside if f.link]
            executable = [f"{directory}/{n}" for n, f in inside if f.executable]
            self.commands += [f"chmod a+x {' '.join(c)}" for c in chunks(executable, LONG)]
            for file in (f for _, f in inside if f.archive):
                self.commands.append(f"{BIN}/zipsync --keep-existing-files -d '{directory}' {file.archive}")
                self.sources.append(file.archive)
                self.unpacks = True
            self.sources += [f.source for _, f in inside if not f.link]

    def add(self, source: str, path: str, command: str = "cp"):
        """Add a file that is made for the image."""
        place = os.path.join(self.base, path)
        self.commands += [f"mkdir -p {os.path.dirname(place)}", f"{command} {source} {place}"]
        self.sources.append(source)
        self.added.append(place)
