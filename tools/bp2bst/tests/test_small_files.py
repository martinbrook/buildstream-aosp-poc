import json
import unittest

from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.cc_flags import NO_VARIANT, CcFlags
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.generators import Generators, Unsupported
from tools.bp2bst.java_deps import common
from tools.bp2bst.other_deps import OtherResolver
from tools.bp2bst.parser import parse_string
from tools.bp2bst.small_files import SmallFiles
from tools.bp2bst.tests.test_cc_flags import DEVICE, HOST, NoDefaults
from tools.bp2bst.tree import Tree

OUT = "out/soong/.intermediates/d"


class SmallFilesTest(unittest.TestCase):

    def setUp(self):
        self.variables = {"DeviceName": "phone", "Platform_sdk_version": 37}

    def _flags(self, text):
        self.tree = Tree()
        self.tree.add_files({"d": parse_string(text)})
        settings = Settings(find=lambda p: [p], variables=self.variables, partition_flags={"vendor": "{}"})
        return CcFlags(OtherResolver(self.tree, BuildConfig(), settings, [HOST, DEVICE]), NoDefaults())

    def _recipe(self, text, name="x", variant=CcVariant(DEVICE)):
        self.files = SmallFiles(self._flags(text), lambda tool, module: f"tool/{tool}")
        return self.files.recipe(self.tree.find(name), variant)

    def _outputs(self, text, tag="", variant=CcVariant(DEVICE)):
        self._recipe(text, variant=variant)
        return self.files.outputs(self.tree.find("x"), variant, tag)

    def test_names_of_copies(self):
        for text, name in (
                ('src: "a/b.conf"', "x"), ('src: "a/b.conf", filename: "c"', "c"),
                ('src: "a/b.conf", filename_from_src: true', "b.conf"), ('srcs: ["a/b.conf"]', "b.conf"),
                ('srcs: ["a/b.conf"], dsts: ["e/f"]', "f")):
            step, = self._recipe('prebuilt_etc { name: "x", %s }' % text).steps
            self.assertEqual((step.outs[0].rpartition("/")[2], step.ins), (name, ["d/a/b.conf"]))

    def test_script(self):
        step, = self._recipe('sh_binary { name: "x", src: "x.sh" }').steps
        self.assertTrue(step.command.endswith(f"&& chmod +x {step.outs[0]}"))

    def test_file_that_nothing_has(self):
        with self.assertRaises(Unsupported):
            self._recipe('filegroup { name: "e" } prebuilt_etc { name: "x", src: ":e" }')

    def test_links_have_no_files(self):
        text = 'install_symlink { name: "x", symlink_target: "/a", installed_location: "b" }'
        self.assertEqual(self._outputs(text), [])
        self.assertEqual(self._recipe(text).steps, [])

    def test_manifest_without_files(self):
        text = 'vintf_data { name: "x", type: "product_manifest" }'
        self.assertEqual(self._outputs(text), [])
        self.variables["ProductManifestFiles"] = ["m.xml"]
        self.assertEqual(self._outputs(text), [f"{OUT}/x/android_x86_64/manifest.xml"])

    def test_android_info(self):
        text = 'android_info { name: "x", board_info_files: ["b.txt"], stem: "i.txt" }'
        self.assertEqual([p.rpartition("/")[2] for tag in ("", ".txt") for p in self._outputs(text, tag)],
                         ["i.prop", "i.txt"])
        self.assertIn("grep -v '#'", self._recipe(text).steps[1].command)

    def test_linker_config(self):
        self._recipe('linker_config { name: "x", src: "l.json" }')
        step = self.files.linker_config(self.tree.find("x"), ["l.json"], "o", ("b.so", "a.so", "b.so"))
        self.assertIn("append -s o.0 -o o.1 --key provideLibs --value 'a.so b.so'", step.command)
        self.assertTrue(step.command.endswith("&& cp o.1 o && rm o.0 o.1"))
        step = self.files.linker_config(self.tree.find("x"), ["l.json"], "o", ("b.so", "a.so"), ("c.so",), system=True)
        self.assertIn("systemprovide --source o.0 --output o.0 --value 'a.so b.so' --system o.d", step.command)
        self.assertIn("append -s o.0 -o o.1 --key requireLibs --value 'c.so'", step.command)

    def test_build_flags_of_a_directory(self):
        """One in the system has those of the system, as in Soong."""
        self._recipe('linker_config { name: "x", src: "l.json" }')
        self.files.settings.partition_flags["system"] = "system flags"
        self.files.settings.partition_paths["product"] = "system/product"
        self.tree.add_files({"p": parse_string('build_flags_json { name: "p", product_specific: true }')})
        self.assertEqual(list(self.files.recipe(self.tree.find("p"), CcVariant(DEVICE)).texts.values()), ["system flags"])

    def test_product_config_has_what_scripts_read(self):
        text, = self._recipe('product_config { name: "x" }').texts.values()
        config = json.loads(text)
        self.assertEqual((config["Platform_sdk_version"], config["ProductLocales"], config["Eng"]), ("37", [], False))
        self.assertEqual(config["PRODUCT_PROPERTY_OVERRIDES"], [])

    def test_names_of_sanitizers(self):
        text, = self._recipe("""
            llndk_libraries_txt { name: "x", deps: ["libclang_rt.asan", "libclang_rt.scudo", "libc", "other"] }
            cc_prebuilt_library_shared { name: "libclang_rt.scudo", stem: "own-name", llndk: { symbol_file: "a" } }
            cc_prebuilt_library_shared { name: "libclang_rt.asan", llndk: { symbol_file: "a" } }
            cc_library { name: "libc", llndk: { symbol_file: "a" } }
            cc_library { name: "other" }""").texts.values()
        self.assertEqual(text, "libc.so\nlibclang_rt.asan-x86_64-android.so\nown-name.so\n")

    def test_metadata_of_interfaces(self):
        flags = self._flags("""
            aidl_interfaces_metadata { name: "x" }
            aidl_interface { name: "b", srcs: ["p/B.aidl"], versions: ["1", "2"], frozen: true, stability: "vintf" }
            aidl_interface { name: "a", srcs: ["p/A.aidl"], unstable: true }
            aidl_interface { name: "c", srcs: ["p/C.aidl"], enabled: false }""")
        recipe = Generators(flags, lambda *_: "").aidl_metadata(self.tree.find("x"))
        script, = recipe.texts.values()
        self.assertEqual(recipe.steps[0].ins[1:], ["d/aidl_api/b/1/.hash", "d/aidl_api/b/2/.hash"])
        self.assertLess(script.index("p.A"), script.index("p.B"))
        self.assertNotIn("p.C", script)
        self.assertEqual([line for line in script.split("\n") if "has_dev" in line],
                         ["echo '\"has_development\": true,'", "echo '\"has_development\": false,'"])
        self.assertEqual(flags.outputs(self.tree.find("x"), NO_VARIANT), [f"{OUT}/x/aidl_metadata.json"])

    def test_sources_of_the_first_architecture(self):
        flags = self._flags("""
            filegroup { name: "x", srcs: ["a"], device_first_srcs: [":t"], device_common_srcs: ["c"] }
            prebuilt_etc { name: "t", src: "b" }""")
        SmallFiles(flags, lambda *_: "")
        self.assertEqual(flags.outputs(self.tree.find("x"), CcVariant(common(DEVICE))),
                         ["d/a", f"{OUT}/t/android_x86_64/t", "d/c"])


if __name__ == "__main__":
    unittest.main()
