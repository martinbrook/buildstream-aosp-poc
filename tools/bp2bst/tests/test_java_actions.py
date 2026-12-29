import unittest

from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.cc_flags import CcFlags
from tools.bp2bst.class_loader import Context
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.java_actions import JavaActions
from tools.bp2bst.java_apps import AndroidLibrary
from tools.bp2bst.java_deps import common
from tools.bp2bst.java_preopt import device_path
from tools.bp2bst.java_steps import step_of
from tools.bp2bst.other_deps import OtherResolver
from tools.bp2bst.parser import parse_string
from tools.bp2bst.tests.test_cc_flags import DEVICE, HOST, NoDefaults
from tools.bp2bst.tree import Tree

PLATFORM, APEX = CcVariant(common(DEVICE)), CcVariant(common(DEVICE), apex="apex31")
PLAIN = 'sdk_version: "none", system_modules: "none", patch_module: "java.base"'


class Java(JavaActions):
    unrepackaged = frozenset()
    error_prone = {}


class JavaActionsTest(unittest.TestCase):

    @staticmethod
    def _java(text, **settings):
        tree = Tree()
        tree.add_files({"d": parse_string(text.replace("PLAIN", PLAIN))})
        settings = Settings(platform_sdk_version_full="37.2", **settings)
        resolver = OtherResolver(tree, BuildConfig(), settings, [HOST, DEVICE])
        return Java(CcFlags(resolver, NoDefaults()), ""), tree

    def _info(self, text, variant=PLATFORM, name="x", **settings):
        java, tree = self._java(text, **settings)
        return java.info(tree.find(name), variant)

    def _actions(self, *arguments, **named):
        def short(path):
            return path.replace("out/soong/.intermediates/d/", "")

        return {short(a.outs[0]): (a.rule, [short(p) for p in a.ins], {k: short(v) for k, v in a.vars.items()})
                for a in self._info(*arguments, **named).actions}

    def test_library(self):
        actions = self._actions("""java_library { name: "x", srcs: ["A.java"], static_libs: ["y"], PLAIN }
            java_library { name: "y", srcs: ["B.java"], PLAIN }""")
        rules = [rule for rule, _, _ in actions.values()]
        self.assertIn("javac", rules)
        self.assertIn("turbine", rules)
        sources = next(ins for rule, ins, _ in actions.values() if rule == "javac")
        self.assertEqual(["d/A.java"], sources)
        self.assertTrue(any(ins[1:] and "y/android_common" in ins[-1] for rule, ins, _ in actions.values()
                            if rule.startswith("combineJar")))

    def _encoded(self, text, variant, boot_jars, name="x"):
        actions = self._actions(text, variant, name=name, boot_jars=["platform:first"] + boot_jars,
                                apex_boot_jars=["com.android.media:other"])
        return any(rule == "hiddenAPIEncodeDex" for rule, _, _ in actions.values())

    def test_hidden_api_only_in_variant_of_boot_class_path(self):
        text = 'java_library { name: "x", srcs: ["A.java"], installable: true, PLAIN }'
        for boot_jars, variant, expected in (
                (["platform:x"], PLATFORM, True), (["platform:x"], APEX, False),
                (["com.android.art:x"], PLATFORM, False), (["com.android.art:x"], APEX, True), ([], PLATFORM, False)):
            with self.subTest(boot_jars=boot_jars, variant=variant.name):
                self.assertEqual(expected, self._encoded(text, variant, boot_jars))

    def test_hidden_api_of_implementation(self):
        text = 'java_library { name: "x.impl", srcs: ["A.java"], installable: true, PLAIN }'
        self.assertTrue(self._encoded(text, PLATFORM, ["platform:x"], "x.impl"))

    def test_libraries_are_not_part_of_others(self):
        text = """java_library { name: "x", srcs: ["A.java"], libs: ["y"], PLAIN }
            java_library { name: "y", srcs: ["B.java"], PLAIN }"""
        actions = self._actions(text)
        variables = next(values for rule, _, values in actions.values() if rule == "javac")
        self.assertIn("y/android_common", " ".join(variables.values()))
        self.assertFalse([out for out, (rule, ins, _) in actions.items() if rule.startswith("combineJar")
                          and any("y/android_common" in p for p in ins)])

    def test_response_file_of_stubs(self):
        text = """droidstubs { name: "x", srcs: ["A.java", "B.java"], sdk_version: "none", system_modules: "none" }
            filegroup { name: "metalava-config-files" }"""
        actions = [a for a in self._info(text).actions if "metalava" in a.rule and "command" in a.vars]
        self.assertTrue(actions)
        for action in actions:
            self.assertEqual(["d/A.java", "d/B.java"], action.ins)
            self.assertIn(f"@{action.vars['response_file']} ", action.vars["command"])
            self.assertIn(action.vars["response_file"], step_of(action).response_file)

    def test_resources_in_links(self):
        """What a link to a directory leads to comes at the place of the link, a link to a file is left out."""
        found = {"d/res/**/*": ["d/res/values-b", "d/res/values/file.xml", "d/res/values/x.xml"],
                 "d/other/**/*": ["d/other/y.xml"], "d/z.xml/**/*": []}
        java, tree = self._java(
            'android_library { name: "x", sdk_version: "none", system_modules: "none" }',
            find=lambda pattern: found.get(pattern, []),
            links=lambda directory: {"d/res/values-b": "d/other", "d/res/values/file.xml": "d/z.xml"}
            if directory == "d/res" else {})
        module = tree.find("x")
        library = AndroidLibrary(java, module, java.resolver.properties(module, PLATFORM.target), PLATFORM)
        self.assertEqual(["d/res/values-b/y.xml", "d/res/values/x.xml"], library._below("d/res"))

    def test_device_path(self):
        """A name can end as those of the implementations of SDK libraries do."""
        java, tree = self._java("""java_library { name: "x.impl", vendor: true, PLAIN }
            java_library { name: "y.impl", stem: "y", sdk_library: "y", PLAIN }""")
        module = tree.find("x.impl")
        library = AndroidLibrary(java, module, java.resolver.properties(module, PLATFORM.target), PLATFORM)
        for name, expected in (("x.impl", "/vendor/framework/x.impl.jar"), ("y.impl", "/system/framework/y.jar")):
            with self.subTest(name=name):
                context = Context(name, False, tree.find(name), PLATFORM, [])
                self.assertEqual(expected, device_path(library, context))

    def test_test_libraries_are_plain(self):
        """They are not compiled ahead of time, so that their code can be compressed."""
        for kind, expected in (("java_library", True), ("java_test_helper_library", False)):
            actions = self._actions(kind + ' { name: "x", srcs: ["A.java"], installable: true, PLAIN }',
                                    boot_jars=["platform:first"], apex_boot_jars=["com.android.media:other"])
            with self.subTest(kind=kind):
                values = next(values for rule, _, values in actions.values() if rule == "d8")
                self.assertEqual(expected, "-L 0" in values["zipFlags"])

    def test_imported_app(self):
        text = """android_app_import { name: "x", default_dev_cert: true, enforce_uses_libs: false,
            dex_preopt: { enabled: false }, uncompress_dex: true, target: { android: { apk: "x.apk" } } }"""
        actions = self._actions(text)
        self.assertEqual(["uncompress-embedded-jni-libs", "uncompress-dex", "signapk"],
                         [rule for rule, _, _ in actions.values()])
        self.assertEqual(["d/x.apk"], actions["x/android_common/jnis-uncompressed/x.apk"][1])
        self.assertIn("--disable-v1", actions["x/android_common/signed/x.apk"][2]["flags"])

    def test_imported_app_with_a_signature(self):
        actions = self._actions("""android_app_import { name: "x", presigned: true, enforce_uses_libs: false,
            dex_preopt: { enabled: false }, apk: "x.apk" }""")
        self.assertEqual(["uncompress-embedded-jni-libs", "zipalign"], [rule for rule, _, _ in actions.values()])
        self.assertIn("x/android_common/zip-aligned/x.apk", actions)

    def test_missing_libraries(self):
        """Also those of libraries that a library uses."""
        text = """java_library { name: "x", srcs: ["A.java"], static_libs: ["y"], PLAIN }
            java_library { name: "y", static_libs: ["z"], PLAIN }
            java_library { name: "z", optional_uses_libs: ["wear-sdk"], PLAIN }"""
        java, tree = self._java(text)
        self.assertEqual(["wear-sdk"], java.contexts.missing(tree.find("x"), PLATFORM))


if __name__ == "__main__":
    unittest.main()
