"""Images made from others: signed ones, boot images, vbmeta, system_other and super.

This follows avb_add_hash_footer.go, avb_gen_vbmeta_image.go, vbmeta.go, bootimg.go, system_other.go and super_image.go in
build/soong/filesystem.
"""

import os
import shlex
from typing import Callable, Dict, List, Optional, Tuple

from .cc_actions import unique
from .cc_deps import CcVariant, Dep
from .cc_flags import CcFlags, Source, shell_escape
from .filesystems import AVB_ALGORITHM, BIN, Filesystems, Staging
from .generators import OWN_TIME, Recipe, Step, Unsupported
from .other_deps import FILESYSTEM_TYPES, OtherResolver
from .properties import Properties
from .small_files import FINGERPRINT, SmallFiles
from .tree import TreeModule

# The order in which vbmeta has the partitions; others come after these
DESCRIPTORS = ["boot", "init_boot", "vendor_boot", "vendor_kernel_boot", "system", "vendor", "product", "system_ext", "odm",
               "vendor_dlkm", "odm_dlkm", "system_dlkm", "dtbo", "pvmfw", "recovery", "vbmeta_system", "vbmeta_vendor"]
VBMETA_SIZE = 65536
ODEX_MARKER = "system-other-odex-marker"
AVB_RESERVED = 69632  # what avbtool adds to an image at most


class Images:
    def __init__(self, flags: CcFlags, filesystems: Filesystems, small_files: SmallFiles,
                 tool: Callable[[str, TreeModule], str]):
        self.flags, self.filesystems, self._tool = flags, filesystems, tool
        self.resolver: OtherResolver = flags.resolver
        self.variables = small_files.variables
        self.makers = {
            "avb_add_hash_footer": self._signed, "avb_gen_vbmeta_image": self._descriptor, "vbmeta": self._vbmeta,
            "bootimg": self._boot, "android_system_other_image": self._system_other, "super_image": self._super}
        flags.file_types.update(dict.fromkeys(self.makers, self.outputs))

    def outputs(self, module: TreeModule, variant: CcVariant, tag: str) -> List[Source]:
        own = self._own(module, variant)
        name = {"super_image": "super.img", "android_system_other_image": "system_other.img",
                "avb_add_hash_footer": own.string("filename")}.get(module.type) or own.string("stem") or f"{module.name}.img"
        return [Source(self.flags.out_dir(module, variant, name), name)]

    def recipe(self, module: TreeModule, variant: CcVariant) -> Recipe:
        own = self._own(module, variant)
        return Recipe(self.makers[module.type](module, own, variant, self.outputs(module, variant, "")[0]))

    def _own(self, module: TreeModule, variant: CcVariant) -> Properties:
        return self.resolver.properties(module, variant.target)

    def _file(self, module: TreeModule, variant: CcVariant, name: str) -> str:
        return self.filesystems._file(module, variant, name)

    def _other(self, module: TreeModule, variant: CcVariant, name: str, kind: str = "name") -> Tuple[TreeModule, CcVariant]:
        found, theirs = self.resolver.resolve(module, variant, Dep(kind, name.lstrip(":")))
        if found is None:
            raise Unsupported(f"no module {name}")
        return found, theirs

    def _image_of(self, module: TreeModule, variant: CcVariant) -> str:
        if module.type in FILESYSTEM_TYPES:
            return self.filesystems.outputs(module, variant, "")[0]
        if module.type in self.makers:
            return self.outputs(module, variant, "")[0]
        raise Unsupported(f"the image of a {module.type}")

    # ---- Signed images -------------------------------------------------------------

    def _signed(self, module: TreeModule, own: Properties, variant: CcVariant, output: str) -> List[Step]:
        source, key = (self._file(module, variant, own.string(p)) for p in ("src", "private_key"))
        size = own.number("partition_size")
        needed = [source, key, self._tool("avbtool", module)]
        command = (f"cp {source} {output} && {BIN}/avbtool add_hash_footer --partition_name "
                   f"{own.string('partition_name') or module.name} "
                   f"{f'--partition_size {size}' if size else '--dynamic_partition_size'} --key {key} "
                   f"--algorithm {own.string('algorithm') or AVB_ALGORITHM} --salt {own.string('salt')}")
        for image in self.flags.expand(module, variant, own.strings("include_descriptors_from_images"), []):
            command += f" --include_descriptors_from_image {image}"
            needed.append(image)
        for prop in own.maps("props"):
            if prop.string("value"):
                command += " --prop " + shell_escape(f"{prop.string('name')}:{prop.string('value')}")
            else:
                needed.append(self._file(module, variant, prop.string("file")))
                command += " --prop_from_file " + shell_escape(f"{prop.string('name')}:{needed[-1]}")
        if own.number("rollback_index"):
            command += f" --rollback_index {own.number('rollback_index')}"
        return [Step(f"{command} --image {output}", [output], needed)]

    def _descriptor(self, module: TreeModule, own: Properties, variant: CcVariant, output: str) -> List[Step]:
        source = self._file(module, variant, own.string("src"))
        return [Step(f"{BIN}/avbtool add_hash_footer --dynamic_partition_size --do_not_append_vbmeta_image --partition_name "
                     f"{own.string('partition_name') or module.name} --image {source} --salt {own.string('salt')} "
                     f"--output_vbmeta_image {output}", [output], [source, self._tool("avbtool", module)])]

    def _vbmeta(self, module: TreeModule, own: Properties, variant: CcVariant, output: str) -> List[Step]:
        name, key = own.string("partition_name") or module.name, self._file(module, variant, own.string("private_key"))
        needed, steps = [key, self._tool("avbtool", module)], []
        index = own.number("rollback_index") or f"$(date -u -d {self.variables['Platform_security_patch']} +%s)"
        command = (f"{BIN}/avbtool make_vbmeta_image --key {key} --algorithm {own.string('algorithm') or AVB_ALGORITHM} "
                   f"--padding_size 4096 --rollback_index {index}")
        if name == "vbmeta" and self.variables.get("Eng"):
            command += " --set_hashtree_disabled_flag"
        for prop in own.maps("avb_properties"):
            command += f" --prop {prop.string('key')}:{prop.string('value')}"
        images = []
        for other in own.strings("partitions"):
            found, theirs = self._other(module, variant, other)
            images.append((self._partition(found, theirs), self._image_of(found, theirs)))
        if name == "vbmeta":
            images.sort(key=lambda i: (DESCRIPTORS.index(i[0]), "") if i[0] in DESCRIPTORS else (len(DESCRIPTORS), i[0]))
        command += "".join(f" --include_descriptors_from_image {path}" for _, path in images)
        needed += [path for _, path in images]

        chained = []
        for other in own.strings("chained_partitions"):
            found, theirs = self._other(module, variant, other)
            properties = self._own(found, theirs)
            partition = properties.string("partition_name") or found.name
            location = properties.number(f"{'avb_' * (found.type == 'bootimg')}rollback_index_location")
            chained.append((partition, location,
                            self.flags.out_dir(found, theirs, f"{partition}.avbpubkey")))
        for other in own.maps("chained_partition_metadata"):
            partition = other.string("name")
            if other.string("public_key"):
                public = self._file(module, variant, other.string("public_key"))
            else:
                public = self.flags.out_dir(module, variant, "chained_metadata", f"{partition}.avbpubkey")
                steps.append(self.filesystems.public_key(module, variant, other.string("private_key"), public))
            chained.append((partition, other.number("rollback_index_location"), public))
        if any(not location for _, location, _ in chained):
            raise Unsupported("chained partition without rollback_index_location")
        command += "".join(f" --chain_partition {partition}:{location}:{public}" for partition, location, public in chained)
        needed += [public for *_, public in chained]
        public = self.flags.out_dir(module, variant, f"{name}.avbpubkey")
        return [*steps, Step(f"{command} --output {output} && truncate -s {VBMETA_SIZE} {output}", [output], needed),
                self.filesystems.public_key(module, variant, own.string("private_key"), public)]

    def _partition(self, module: TreeModule, variant: CcVariant) -> str:
        own = self._own(module, variant)
        if module.type == "bootimg":
            return own.string("boot_image_type") or "boot"  # also for pvmfw, whose name Soong does not look at
        return own.string("partition_name") or module.name

    # ---- Boot images -----------------------------------------------------------------

    def _boot(self, module: TreeModule, own: Properties, variant: CcVariant, output: str) -> List[Step]:
        kind = own.string("boot_image_type") or "boot"
        is_vendor = kind in ("vendor_boot", "vendor_kernel_boot")
        unsigned = self.flags.out_dir(module, variant, "unsigned", os.path.basename(output))
        command, needed = f"{BIN}/mkbootimg", [self._tool("mkbootimg", module)]

        def add(option: str, name: Optional[str]) -> str:
            nonlocal command
            if not name:
                return ""
            needed.append(self._file(module, variant, name))
            command += f" --{option} {needed[-1]}"
            return needed[-1]

        kernel = add("kernel", own.string("kernel_prebuilt"))
        if kind in ("boot", "init_boot"):
            command += (f" --os_version {self.variables['Platform_version_last_stable']}"
                        f" --os_patch_level {self.variables['Platform_security_patch']}")
        add("dtb", own.string("dtb_prebuilt"))
        if own.strings("cmdline"):
            command += f" --{'vendor_' * (kind == 'vendor_boot')}cmdline {shlex.quote(' '.join(own.strings('cmdline')))}"
        command += f" --header_version {own.string('header_version')}"
        if own.string("ramdisk_module"):
            ramdisk = self._image_of(*self._other(module, variant, own.string("ramdisk_module")))
            command += f" --{'vendor_' * is_vendor}ramdisk {ramdisk}"
            needed.append(ramdisk)
        add("vendor_bootconfig", own.string("bootconfig"))
        for name in own.strings("ramdisk_fragment_modules"):
            fragment, theirs = self._other(module, variant, name)
            properties = self._own(fragment, theirs)
            if properties.string("ramdisk_type"):
                command += f" --ramdisk_type {properties.string('ramdisk_type')}"
            needed.append(self._image_of(fragment, theirs))
            command += f" --ramdisk_name {properties.string('ramdisk_name')} --vendor_ramdisk_fragment {needed[-1]}"
        command += f" --{'vendor_boot' if is_vendor else 'output'} {unsigned}"
        signed, size = own.bool("use_avb"), own.number("partition_size")
        if size:
            command += f" && [ $(stat -c %s {unsigned}) -le {int(size) - AVB_RESERVED * signed} ]"
        steps = [Step(command, [unsigned], needed)]
        if not signed:
            steps.append(Step(f"cp {unsigned} {output}", [output], [unsigned]))
        elif own.string("avb_mode") == "make_legacy":
            steps.append(self._boot_footer(module, own, variant, kind, kernel, unsigned, output))
        else:
            steps += self._boot_signed(module, own, variant, unsigned, output)
        if own.string("avb_private_key"):
            public = self.flags.out_dir(module, variant, f"{own.string('partition_name') or module.name}.avbpubkey")
            steps.append(self.filesystems.public_key(module, variant, own.string("avb_private_key"), public))
        return steps

    def _boot_footer(self, module: TreeModule, own: Properties, variant: CcVariant, kind: str, kernel: str, unsigned: str,
                     output: str) -> Step:
        """See addAvbFooter()."""
        size, build = own.number("partition_size"), f"com.android.build.{kind}"
        salt = f'sha256sum "{kernel}"' if kernel else f"tr -d '\\n' < \"{FINGERPRINT}\" | sha256sum"
        needed = [unsigned, FINGERPRINT, self._tool("avbtool", module)] + [kernel] * bool(kernel)
        command = (f"cp {unsigned} {output} && {BIN}/avbtool add_hash_footer --image {output} "
                   f"{f'--partition_size {size}' if size else '--dynamic_partition_size'} "
                   f"--salt $({salt} | cut -d \" \" -f 1) --partition_name {kind}")
        if own.string("avb_algorithm"):
            command += f" --algorithm {own.string('avb_algorithm')}"
        if own.string("avb_private_key"):
            needed.append(self._file(module, variant, own.string("avb_private_key")))
            command += f" --key {needed[-1]}"
        if kind not in ("vendor_boot", "vendor_kernel_boot"):
            command += f" --prop {build}.os_version:{self.variables['Platform_version_last_stable']}"
        command += f" --prop {build}.fingerprint:$(cat {FINGERPRINT})"
        if own.string("security_patch"):
            command += f" --prop {build}.security_patch:{own.string('security_patch')}"
        if own.number("avb_rollback_index"):
            command += f" --rollback_index {own.number('avb_rollback_index')}"
        return Step(command, [output], needed)

    def _boot_signed(self, module: TreeModule, own: Properties, variant: CcVariant, unsigned: str, output: str) -> List[Step]:
        """See signImage()."""
        key, prop = self._file(module, variant, own.string("avb_private_key")), self.flags.out_dir(module, variant, "prop")
        lines = ["avb_hash_enable=true", f"avb_avbtool={BIN}/avbtool",
                 f"avb_algorithm={own.string('avb_algorithm') or AVB_ALGORITHM}", f"avb_key_path={key}",
                 "avb_add_hash_footer_args=", f"partition_name={own.string('partition_name') or module.name}"]
        return [Step(f"cp {unsigned} {output} && {BIN}/verity_utils {prop} {output}", [output],
                     [unsigned, key, self._tool("verity_utils", module), self._tool("avbtool", module)],
                     response="\n".join(lines) + "\n", response_file=prop)]

    # ---- Images of a whole device ------------------------------------------------------

    def _system_other(self, module: TreeModule, own: Properties, variant: CcVariant, output: str) -> List[Step]:
        """Code of apps that is only needed until the first update."""
        def out(name: str) -> str:
            return self.flags.out_dir(module, variant, name)

        system = self._other(module, variant, own.string("system_image"))
        files = {}
        for name in own.strings("preinstall_dexpreopt_files_from"):
            for path, file in self.filesystems.contents(*self._other(module, variant, name), other=True).files.items():
                if files.setdefault(path, file) is not file:
                    raise Unsupported(f"{path} from two partitions")
        staging, prop, theirs = Staging(out("system_other"), out("system_other")), out("prop"), self.flags.out_dir(*system, "prop")
        staging.copy(files)
        staging.commands += [f"touch {out(ODEX_MARKER)}", f"cp {out(ODEX_MARKER)} {staging.root}/{ODEX_MARKER}"]
        steps = [self.filesystems.staging_step(staging, out("staging_dir.timestamp")), Step(
            f"sed -e 's@^mount_point=/$@mount_point=system_other@g' -e "
            f"'s@^partition_name=system$@partition_name=system_other@g' {theirs} > {prop}", [prop], [theirs])]
        needed = next(s for s in self.filesystems.recipe(*system).steps if s.outs == [self._image_of(*system)]).ins
        needed = [p for p in needed if not p.startswith(self.flags.out_dir(*system) + "/") or p.endswith("/file_contexts.bin")]
        steps.append(Step(f"{OWN_TIME}PATH={BIN}:$PATH {BIN}/build_image {staging.root} {prop} {output} {staging.root}", [output],
                          [prop, steps[0].outs[0], *needed]))
        return steps

    def _super(self, module: TreeModule, own: Properties, variant: CcVariant, output: str) -> List[Step]:
        information, partitions = self._partitions(own)
        images: Dict[str, str] = {}
        for partition in [*partitions, "system_other"]:
            name = own.string(f"{partition}_partition")
            if name:
                images[partition] = self._image_of(*self._other(module, variant, name))
            elif partition != "system_other":
                raise Unsupported(f"no image for {partition}")
        steps = []

        def make(path: str, listing: str, lines: List[str], needed: List[str]):
            listing = self.flags.out_dir(module, variant, listing)
            steps.append(Step(f"PATH={BIN}:$PATH {BIN}/build_super_image -v {listing} {path}", [path],
                              [*needed, *(self._tool(t, module) for t in ("build_super_image", "lpmake"))],
                              response="\n".join(lines) + "\n", response_file=listing))

        make(output, "misc_info.txt", information + [f"{p}_image={path}" for p, path in images.items()], unique(images.values()))
        if own.bool("create_super_empty"):
            make(self.flags.out_dir(module, variant, "super_empty.img"), "misc_info_super_empty.txt", information, [])
        return steps

    def _partitions(self, own: Properties) -> Tuple[List[str], List[str]]:
        """What build_super_image reads, and the partitions: see dumpDynamicPartitionInfo()."""
        def flag(value: bool) -> str:
            return "true" if value else "false"

        devices, groups, size = own.maps("block_device_sizes"), own.maps("partition_groups"), own.number("size")
        if len(devices) > 1:
            raise Unsupported("super image on several devices")
        partitions = sorted({p for g in groups for p in g.strings("partitionList")})
        lines = [f"use_dynamic_partitions={flag(own.bool('use_dynamic_partitions'))}"]
        lines += ["dynamic_partition_retrofit=true"] * own.bool("retrofit") + ["lpmake=lpmake"]
        lines += ["build_super_partition=true"] * own.bool("build_super_partition", True)
        lines += ["build_super_empty_partition=true"] * own.bool("create_super_empty")
        lines += [f"super_metadata_device={own.string('metadata_device')}"]
        lines += [f"super_block_devices={' '.join(d.string('name') for d in devices) or 'super'}"]
        lines += [f"super_{d.string('name')}_device_size={d.string('size')}" for d in devices] or [f"super_super_device_size={size}"]
        lines += [f"dynamic_partition_list={' '.join(partitions)}",
                  f"super_partition_groups={' '.join(g.string('name') for g in groups)}"]
        for group in groups:
            start = f"super_{group.string('name')}"
            lines += [f"{start}_group_size={group.string('groupSize')}",
                      f"{start}_partition_list={' '.join(group.strings('partitionList'))}"]
        migration = self.variables.get("PartitionVarsForSoongMigrationOnlyDoNotUse") or {}
        if migration.get("TargetUserimagesSparseExtDisabled") or migration.get("TargetUserimagesSparseF2fsDisabled"):
            lines.append("build_non_sparse_super_partition=true")
        lines += ["super_image_in_update_package=true"] * own.bool("super_image_in_update_package")
        lines.append(f"super_partition_size={size}")
        lines += [f"super_partition_{kind}_limit={own.number(f'size_{kind}_limit')}" for kind in ("warn", "error")
                  if own.number(f"size_{kind}_limit")]
        virtual = own.group("virtual_ab")
        if virtual.bool("enable"):
            lines += ["virtual_ab=true"] + ["virtual_ab_retrofit=true"] * virtual.bool("retrofit")
            lines.append(f"virtual_ab_compression={flag(virtual.bool('compression'))}")
            lines += [f"virtual_ab_{p}={virtual.string(p) or virtual.number(p)}"
                      for p in ("compression_method", "cow_version", "compression_factor") if virtual.string(p) or virtual.number(p)]
        return [*lines, f"ab_update={flag(own.bool('ab_update'))}"], partitions
