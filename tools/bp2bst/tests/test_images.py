import csv
import io
import unittest
from types import SimpleNamespace

from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.cc_flags import CcFlags
from tools.bp2bst.elements import Elements
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.java_actions import JavaActions
from tools.bp2bst.other_deps import OtherResolver
from tools.bp2bst.parser import parse_string
from tools.bp2bst.rust_actions import Actions
from tools.bp2bst.tests.test_cc_flags import DEVICE, HOST, NoDefaults
from tools.bp2bst.tree import Tree

VARIABLES = {"DeviceName": "phone", "Platform_version_last_stable": "17", "Platform_security_patch": "2026-12-05"}
FILES = '''
package { default_applicable_licenses: ["own"] }
license { name: "own", license_text: ["NOTICE"] }
license { name: "other", license_text: ["OTHER"] }
prebuilt_etc { name: "a.conf", src: "a", vendor: true, required: ["b.txt"], licenses: ["other"] }
prebuilt_etc { name: "b.txt", src: "b", sub_dir: "sub", vendor: true, symlinks: ["c"] }
prebuilt_etc { name: "late", src: "x", filename: "b.txt", sub_dir: "sub", vendor: true, overrides: ["b.txt"] }
prebuilt_etc { name: "elsewhere", src: "e" }
'''
IMAGE = 'partition_name: "vendor", partition_type: "vendor", native_bridge_supported: true'


class Projects:
    @staticmethod
    def project_of(path):
        return path.split("/")[0]

    @staticmethod
    def is_file(path):
        return path == "d/METADATA"


class ElementsWithTools(Elements):
    def _tool(self, name, module):
        return f"out/host/linux-x86/bin/{name}"


class ImagesTest(unittest.TestCase):

    def _make(self, text):
        self.tree = Tree()
        self.tree.add_files({"d": parse_string(FILES), "": parse_string(text)})
        settings = Settings(find=lambda p: [p], variables=VARIABLES)
        self.flags = CcFlags(OtherResolver(self.tree, BuildConfig(), settings, [HOST, DEVICE]), NoDefaults())
        return ElementsWithTools(Actions(self.flags, ""), JavaActions(self.flags, ""), Projects(), "clang")

    def _steps(self, text, name="x"):
        elements = self._make(text)
        recipe = elements._recipe(self.tree.find(name), CcVariant(DEVICE))
        directory = self.flags.out_dir(self.tree.find(name), CcVariant(DEVICE))
        return [SimpleNamespace(command=s.command.replace(directory, "@"), response=(s.response or "").replace(directory, "@"),
                                outs=[o.replace(directory, "@") for o in s.outs]) for s in recipe.steps]

    def _contents(self, properties):
        elements = self._make(f'android_filesystem {{ name: "x", {IMAGE}, {properties} }}')
        contents = elements.filesystems.contents(self.tree.find("x"), CcVariant(DEVICE))
        return {p: f.link or f.owner for p, f in contents.files.items()}

    def test_files_and_what_these_need(self):
        self.assertEqual(self._contents('multilib: { common: { deps: ["a.conf", "elsewhere"] } }'),
                         {"etc/a.conf": "a.conf", "etc/sub/b.txt": "b.txt", "etc/sub/c": "b.txt"})

    def test_linker_configuration_of_the_system(self):
        steps = self._steps('''
            android_system_image { name: "x", linker_config: { gen_linker_config: true }, multilib: { lib64: {
                deps: ["liba", "libb"] } } }
            cc_library { name: "liba", stubs: { symbol_file: "a.map.txt" }, stl: "none", system_shared_libs: [] }
            cc_library { name: "libb", stl: "none", system_shared_libs: [] }
            cc_library { name: "libm1", llndk: { symbol_file: "m.map.txt", moved_to_apex: true } }''')
        command, = (s.command for s in steps if s.outs == ["@/linker.config.pb"])
        self.assertIn("proto --force -s system/core/rootdir/etc/linker.config.json", command)
        self.assertIn("--value 'liba.so' --system", command)
        self.assertIn("--key requireLibs --value 'libm1.so'", command)

    def test_first_stage_ramdisk(self):
        elements = self._make('''
            android_filesystem { name: "x", type: "cpio", partition_type: "vendor_ramdisk", multilib: { common: { deps: ["f"] } } }
            prebuilt_first_stage_ramdisk { name: "f", srcs: ["fstab.x"], vendor_ramdisk: true, install_in_root: true }''')
        contents = elements.filesystems.contents(self.tree.find("x"), CcVariant(DEVICE))
        self.assertEqual(list(contents.files), ["first_stage_ramdisk/fstab.x"])

    def test_modules_that_replace_others(self):
        self.assertEqual(self._contents('multilib: { common: { deps: ["a.conf", "late"] } }'),
                         {"etc/a.conf": "a.conf", "etc/sub/b.txt": "late"})

    def test_no_programs_for_the_build_machine(self):
        text = f'''
            android_filesystem {{ name: "x", {IMAGE}, multilib: {{ common: {{ deps: ["s", "inner"] }} }} }}
            android_filesystem {{ name: "inner", type: "cpio", vendor: true }}
            sh_binary {{ name: "s", src: "s.sh", vendor: true, required: ["h"] }}
            sh_binary_host {{ name: "h", src: "h.sh" }}'''
        elements = self._make(text)
        contents = elements.filesystems.contents(self.tree.find("x"), CcVariant(DEVICE))
        self.assertEqual(sorted(contents.files), ["bin/s", "etc/inner.img"])
        recipe = elements._recipe(self.tree.find("h"), CcVariant(HOST))
        self.assertEqual(list(recipe.installs), ["out/host/linux-x86/bin/h"])

    def test_ramdisk_with_that_of_recovery(self):
        steps = self._steps('''
            android_filesystem { name: "x", type: "cpio", include_files_of: ["r"] }
            android_filesystem { name: "r", type: "cpio", partition_name: "recovery", partition_type: "recovery" }''')
        self.assertRegex(steps[2].command, r"mkbootfs -f \S+ @/x \S+/recovery/root > @/x.img")

    def test_archive(self):
        steps = self._steps(f'android_filesystem {{ name: "x", {IMAGE}, type: "compressed_cpio", dirs: ["d"], '
                            'symlinks: [{ target: "t", name: "l" }], multilib: { common: { deps: ["b.txt"] } } }')
        self.assertEqual([s.outs for s in steps], [["@/staging_dir.timestamp"], ["@/filesystem_config.txt"], ["@/x.img"]])
        for command in ("mkdir -p @/vendor/d", "ln -sf t @/vendor/l", "ln -sf b.txt @/vendor/etc/sub/c"):
            self.assertIn(command, steps[0].response)
        self.assertIn("mkbootfs -f @/filesystem_config.txt @/vendor | out/host/linux-x86/bin/lz4", steps[2].command)

    def test_signed_image(self):
        steps = self._steps(f'android_filesystem {{ name: "x", {IMAGE}, type: "erofs", use_avb: true, stem: "v.img", '
                            'avb_private_key: "key", rollback_index: 0, partition_size: 8192, erofs: { pcluster_size: 4096 } }')
        lines = steps[2].response.split("\n")
        for line in ("fs_type=erofs", "avb_key_path=key", "partition_size=8192", "erofs_pcluster_size=4096",
                     "use_fixed_timestamp=true"):
            self.assertIn(line, lines)
        self.assertIn(" --rollback_index 0 ", steps[2].response)
        self.assertTrue(steps[3].command.endswith("build_image @/vendor @/prop @/v.img @/vendor && [ $(stat -c %s @/v.img) -le 8192 ]"))

    def test_vbmeta(self):
        steps = self._steps('''
            vbmeta { name: "x", partition_name: "vbmeta", private_key: "key", rollback_index: 5, partitions: ["v", "i", "p"],
                     chained_partitions: ["b"] }
            android_filesystem { name: "v", partition_name: "vendor", type: "erofs", use_avb: true }
            bootimg { name: "i", boot_image_type: "init_boot", use_avb: true }
            bootimg { name: "p", partition_name: "pvmfw", use_avb: true }
            bootimg { name: "b", partition_name: "boot", avb_rollback_index_location: 2 }''')
        command = steps[0].command
        self.assertIn("--rollback_index 5 --include_descriptors_from_image", command)
        self.assertLess(command.index("/p.img"), command.index("/i.img"))
        self.assertLess(command.index("/i.img"), command.index("/v.img"))
        self.assertRegex(command, r" --chain_partition boot:2:\S+/boot.avbpubkey --output @/x.img && truncate -s 65536 @/x.img$")

    def test_boot_image(self):
        steps = self._steps('bootimg { name: "x", kernel_prebuilt: "k", header_version: "4", use_avb: true, partition_size: 80000, '
                            'avb_mode: "make_legacy", avb_private_key: "key", cmdline: ["a=b", "c"] }')
        self.assertEqual(steps[0].command, "out/host/linux-x86/bin/mkbootimg --kernel k --os_version 17 --os_patch_level 2026-12-05 "
                         "--cmdline 'a=b c' --header_version 4 --output @/unsigned/x.img && "
                         "[ $(stat -c %s @/unsigned/x.img) -le 10368 ]")
        self.assertIn('--partition_size 80000 --salt $(sha256sum "k" | cut -d " " -f 1) --partition_name boot', steps[1].command)

    def test_super_image(self):
        steps = self._steps('''
            super_image { name: "x", size: 100, sparse: true, vendor_partition: "v", virtual_ab: { enable: true, cow_version: 3 },
                          partition_groups: [{ name: "g", groupSize: "50", partitionList: ["vendor"] }] }
            android_filesystem { name: "v", partition_type: "vendor" }''')
        lines = steps[0].response.split("\n")
        for line in ("super_partition_size=100", "super_g_partition_list=vendor", "virtual_ab_cow_version=3"):
            self.assertIn(line, lines)
        self.assertRegex(steps[0].response, r"\nvendor_image=\S+/v.img\n")

    def test_notices(self):
        elements = self._make(f'''
            android_filesystem {{ name: "phone_vendor_image", {IMAGE}, symlinks: [{{ target: "t", name: "l" }}],
                                  multilib: {{ common: {{ deps: ["a.conf"] }} }} }}
            notice_xml {{ name: "x", partition_name: "vendor" }}''')
        recipe = elements._recipe(self.tree.find("x"), CcVariant(DEVICE))
        tables = {p.rpartition("/")[2]: list(csv.DictReader(io.StringIO(t))) for p, t in recipe.texts.items()}
        top = "out/target/product/phone/"
        self.assertEqual({r["installed_file"].removeprefix(top): r["is_platform_generated"] for r in tables["make_metadata.csv"]}, {
            "vendor/etc/a.conf": "", "vendor/etc/sub/b.txt": "", "vendor/etc/sub/c": "", "vendor/l": "Y"})
        modules = {r["name"]: r for r in tables["modules.csv"]}
        self.assertEqual(modules["a.conf"]["licenses"], "other")
        self.assertEqual(modules["b.txt"]["installed_files"], f"{top}vendor/etc/sub/b.txt {top}vendor/etc/sub/c")
        self.assertEqual(modules["//d"]["pkg_default_applicable_licenses"], "own")
        self.assertEqual(modules["own"]["lic_license_text"], "d/NOTICE")
        for path in ("d/METADATA", "d/NOTICE", "d/OTHER", "build/soong/licenses/LICENSE"):
            self.assertIn(path, recipe.steps[0].ins)
        self.assertLessEqual(set(recipe.texts), set(recipe.steps[0].ins))  # so that they are there before it runs

    def test_notices_of_the_own_system_image(self):
        """Not those of the image that products can share."""
        elements = self._make('android_system_image { name: "phone_system_image" }')
        self.tree.add_files({"e": parse_string('android_system_image { name: "aosp_shared_system_image" }')})
        self.assertEqual(elements.notices._image("system").name, "phone_system_image")

    def test_notices_of_generated_files(self):
        """The manifest of a program is made for the image but keeps its module, merged settings aren't listed."""
        elements = self._make(f'''
            android_filesystem {{ name: "phone_vendor_image", {IMAGE}, multilib: {{ common: {{
                deps: ["s", "preinstalled-packages-x.xml"] }} }} }}
            prebuilt_etc {{ name: "s", src: "a.conf", vintf_fragments: ["m.xml"], vendor: true }}
            prebuilt_etc {{ name: "preinstalled-packages-x.xml", src: "a.conf", sub_dir: "sysconfig", vendor: true,
                            filename_from_src: false }}
            notice_xml {{ name: "x", partition_name: "vendor" }}''')
        recipe = elements._recipe(self.tree.find("x"), CcVariant(DEVICE))
        tables = {p.rpartition("/")[2]: list(csv.DictReader(io.StringIO(t))) for p, t in recipe.texts.items()}
        top = "out/target/product/phone/vendor/etc/"
        self.assertEqual({r["installed_file"].removeprefix(top): r["is_platform_generated"] for r in tables["make_metadata.csv"]}, {
            "s": "", "sysconfig/preinstalled-packages-merged-vendor.xml": "Y", "vintf/manifest/m.xml": "Y"})
        self.assertIn(f"{top}vintf/manifest/m.xml", {r["name"]: r for r in tables["modules.csv"]}["s"]["installed_files"])


if __name__ == "__main__":
    unittest.main()
