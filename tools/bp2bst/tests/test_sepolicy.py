import unittest

from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.cc_flags import CcFlags
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.java_deps import common
from tools.bp2bst.other_deps import OtherResolver
from tools.bp2bst.parser import parse_string
from tools.bp2bst.sepolicy import SePolicy, conf_order
from tools.bp2bst.tests.test_cc_flags import DEVICE, HOST, NoDefaults
from tools.bp2bst.tree import Tree

COMMON = CcVariant(common(DEVICE))
FILES = {
    "system/sepolicy/public/te_macros": ["system/sepolicy/public/te_macros"],
    "system/sepolicy/public/*.te": ["system/sepolicy/public/a.te"],
    "device/x/private/*.te": ["device/x/private/b.te"],
}


class SePolicyTest(unittest.TestCase):

    def _recipe(self, text, name="x", image="", **variables):
        tree = Tree()
        tree.add_files({"d": parse_string(text)})
        variables = {"DeviceName": "phone", "PlatformSepolicyVersion": "202604", **variables}
        settings = Settings(find=lambda p: FILES.get(p, []), variables=variables, vendor_api_level="202604")
        config = BuildConfig(release_flags={"RELEASE_ON": True, "RELEASE_OFF": False})
        config.product_variables["debuggable"] = True
        resolver = OtherResolver(tree, config, settings, [HOST, DEVICE])
        self.policy = SePolicy(CcFlags(resolver, NoDefaults()), lambda tool, module: f"tool/{tool}")
        return self.policy.recipe(tree.find(name), CcVariant(COMMON.target, image=image))

    def test_order(self):
        names = ["roles", "b.te", "attributes", "a.te", "te_macros", "other", "security_classes"]
        self.assertEqual(["security_classes", "te_macros", "b.te", "attributes", "a.te", "roles", "other"],
                         sorted(names, key=conf_order))

    def test_build_files(self):
        text = """se_build_files { name: "f", srcs: ["*.te", "te_macros"] }
            se_policy_conf { name: "x", srcs: [":f{.plat_public}", ":f{.product_private}"], build_flags: ["all"] }
            se_flags { name: "y", flags: ["RELEASE_ON", "RELEASE_OFF"], export_to: ["all"] }
            se_flags_collector { name: "all" }"""
        step, = self._recipe(text, ProductPrivateSepolicyDirs=["device/x/private"]).steps
        self.assertEqual(["system/sepolicy/public/te_macros", "system/sepolicy/public/a.te", "device/x/private/b.te"],
                         step.ins)
        self.assertIn("-D target_flag_RELEASE_OFF= -D target_flag_RELEASE_ON=true ", step.command)
        self.assertIn("-D target_build_variant=userdebug ", step.command)

    def test_place(self):
        for properties, image, expected in (
                ("", "", "android_common/x"), ("vendor: true,", "", "android_common/phone/x"),
                ("recovery: true,", "recovery", "android_recovery_common/phone/x")):
            with self.subTest(properties=properties):
                recipe = self._recipe(f'file_contexts {{ name: "x", srcs: ["a"], {properties} }}', image=image)
                self.assertEqual([f"out/soong/.intermediates/d/x/{expected}"], recipe.steps[-1].outs)

    def test_recovery_uses_that_of_the_system(self):
        recipe = self._recipe('file_contexts { name: "x", srcs: ["a"], recovery_available: true }', image="recovery")
        self.assertEqual([], recipe.steps)

    def test_compat_map(self):
        text = """se_cil_compat_map { name: "x", bottom_half: ["a.cil"], top_half: "y", version: "33" }
            se_cil_compat_map { name: "y", bottom_half: ["b.cil"], version: "%s" }"""
        for version, outs in (("34", ["bottom_half", "x"]), ("202604", ["bottom_half"])):
            with self.subTest(version=version):
                steps = self._recipe(text % version).steps
                self.assertEqual([f"out/soong/.intermediates/d/x/android_common/gen/{o}" for o in outs],
                                 [s.outs[0] for s in steps])


if __name__ == "__main__":
    unittest.main()
