"""Tests for the modules that other modules create."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from bp2bst.evaluator import BuildConfig, extract_string, extract_string_list
from bp2bst.generate import Settings
from bp2bst.parser import parse_string
from bp2bst.tree import Tree


class TestGenerate(unittest.TestCase):

    def _tree(self, text, files=(), **settings):
        """A tree with the module in //a. "files" are the paths that exist."""
        import fnmatch
        tree = Tree()
        tree.add_files({"a": parse_string(text)})
        found = lambda pattern: sorted(f for f in files if fnmatch.fnmatch(f, pattern.replace("**/", "*")))
        tree.generate(BuildConfig(), Settings(find=found, **settings))
        self.assertEqual(tree.problems, [])
        return tree

    def _names(self, tree):
        return {key: m.type for key, m in tree.modules[""].items()}

    def _list(self, tree, name, prop):
        return extract_string_list(tree.find(name).ast.get(prop))

    def test_aidl_versions(self):
        tree = self._tree(
            """aidl_interface { name: "x", srcs: ["I.aidl"], versions: ["1", "2"], host_supported: true,
                                backend: { java: { enabled: false }, rust: { enabled: false } } }""",
            ["a/aidl_api/x/1/I.aidl", "a/aidl_api/x/2/b/I.aidl"])
        expected = {"x_interface": "aidl_interface", "x": "phony_aidl_interface",
                    "x-cpp-analyzer": "cc_binary", "x-cpp-analyzer-source": "aidl_gen_rule"}
        for version in "123":
            for lang in ("cpp", "ndk"):
                expected[f"x-V{version}-{lang}"] = "cc_library"
                expected[f"x-V{version}-{lang}-source"] = "aidl_gen_rule"
        self.assertEqual(self._names(tree), expected)
        self.assertEqual(self._list(tree, "x-V2-cpp-source", "srcs"), ["aidl_api/x/2/b/I.aidl"])
        self.assertEqual(self._list(tree, "x-V3-cpp-source", "srcs"), ["I.aidl"])
        self.assertEqual(extract_string(tree.find("x-V1-ndk").ast.get("sdk_version")), "current")
        self.assertTrue(tree.find("x-V1-cpp").ast.get("host_supported").value)

    def test_aidl_unstable(self):
        tree = self._tree("""aidl_interface { name: "x", srcs: ["I.aidl"], unstable: true, imports: ["y"],
                                              backend: { cpp: { enabled: false }, ndk: { enabled: false } } }""")
        self.assertEqual(set(self._names(tree)),
                         {"x_interface", "x", "x-java", "x-java-source", "x-rust", "x-rust-source"})

    def test_hidl(self):
        tree = self._tree("""hidl_interface { name: "a.b.c@1.0", root: "a.b", srcs: ["types.hal", "IFoo.hal"],
                                              interfaces: ["android.hidl.base@1.0", "a.d@2.1"] }""")
        self.assertEqual(self._names(tree), {
            "a.b.c@1.0_interface": "hidl_interface", "a.b.c@1.0_hal": "filegroup",
            "a.b.c@1.0_genc++": "hidl_gen_rule", "a.b.c@1.0_genc++_headers": "hidl_gen_rule",
            "a.b.c@1.0": "cc_library", "a.b.c-V1.0-java_gen_java": "hidl_gen_rule",
            "a.b.c-V1.0-java": "java_library", "a.b.c-V1.0-java-shallow": "java_library",
            "a.b.c@1.0-hidl-lint": "hidl_gen_rule", "a.b.c@1.0-inheritance-hierarchy": "hidl_gen_rule",
        })
        self.assertEqual(self._list(tree, "a.b.c@1.0", "shared_libs"),
                         ["a.d@2.1", "libhidlbase", "liblog", "libutils", "libcutils"])
        self.assertEqual(self._list(tree, "a.b.c@1.0_genc++", "outputs"), ["a/b/c/1.0/FooAll.cpp", "a/b/c/1.0/types.cpp"])

    def test_sdk_library(self):
        tree = self._tree("""java_sdk_library { name: "x", srcs: ["A.java"], libs: ["l"], impl_only_libs: ["i"],
                                                test: { enabled: false }, system: { enabled: true } }""")
        names = self._names(tree)
        for suffix in ("", ".system"):
            for name in (f"x.stubs{suffix}", f"x.stubs{suffix}.from-source", f"x.stubs.exportable{suffix}",
                         f"x.stubs.exportable{suffix}.from-source"):
                self.assertEqual(names.pop(name), "java_library")
            self.assertEqual(names.pop(f"x.stubs{suffix}.from-text"), "java_api_library")
            self.assertEqual(names.pop(f"x.stubs.source{suffix}"), "droidstubs")
            self.assertEqual(names.pop(f"x.stubs.source{suffix}.api.contribution"), "java_api_contribution")
        self.assertEqual(names, {"x": "java_sdk_library", "x.impl": "java_library", "x.xml": "sdk_library_xml"})
        self.assertEqual(self._list(tree, "x.impl", "libs"), ["l", "i"])
        self.assertEqual(self._list(tree, "x.stubs.system.from-text", "api_contributions"),
                         ["x.stubs.source.system.api.contribution", "x.stubs.source.api.contribution"])

    def test_sysprop(self):
        tree = self._tree('sysprop_library { name: "P", srcs: ["P.sysprop"], property_owner: "Platform" }')
        self.assertEqual(set(self._names(tree)), {
            "P_sysprop_library", "P", "libP", "P_java_gen", "P_public", "P_java_gen_public", "libp_rust"})

    def test_combined_apis(self):
        tree = self._tree("""combined_apis { name: "c", bootclasspath: ["i18n.module.public.api", "a", "framework-location"],
                                             system_server_classpath: ["s"] }""",
                          release_flags={"RELEASE_TELECOM_MAINLINE_MODULE": True})
        self.assertEqual(self._list(tree, "all-updatable-modules-system-stubs.from-source", "static_libs"),
                         ["i18n.module.public.api.stubs.system.from-source", "a.stubs.system.from-source"])
        self.assertEqual(self._list(tree, "framework-updatable-stubs-system_server_api-exportable", "static_libs"),
                         ["a.stubs.exportable.module_lib", "s.stubs.exportable.system_server"])
        self.assertEqual(self._list(tree, "c-system-server-checked-in-removed.txt", "srcs"),
                         [":non-updatable-system-server-removed.txt", ":s{.system-server.checked-in-removed-api.txt}"])

    def test_sepolicy(self):
        tree = self._tree("""se_compat_test { name: "x" }""", sepolicy_compat_versions=["33.0", "34.0"],
                          board_sepolicy_version="34.0")
        self.assertIn(":vendor_sepolicy.cil", self._list(tree, "34.0_compat_test", "srcs"))
        self.assertIn(":33.0_plat_pub_versioned.cil", self._list(tree, "33.0_compat_test", "srcs"))

    def test_app(self):
        tree = self._tree('android_app { name: "A", vendor: true, generate_product_characteristics_rro: true }',
                          product="phone", aapt_characteristics="nosdcard")
        self.assertEqual(set(self._names(tree)), {
            "A", "A__phone__auto_generated_rro_vendor", "A__phone__auto_generated_rro_product",
            "A__nosdcard__auto_generated_characteristics_rro",
            "A__nosdcard__auto_generated_characteristics_rro_manifest"})
        self.assertFalse(tree.find("A__phone__auto_generated_rro_product").ast.get("vendor").value)

    def test_prebuilt_apis(self):
        tree = self._tree(
            """prebuilt_apis { name: "sdk", api_dirs: ["9", "10.0", "11", "37.0"], extensions_dir: "extensions" }""",
            ["a/9/public/api/x.txt", "a/10.0/public/api/x.txt", "a/37.0/public/api/x.txt", "a/11/public/api/x.txt", "a/10.0/system/api/x.txt",
             "a/10.0/public/x.jar", "a/extensions/3/system/api/x.txt", "a/dev/public/api/x-incompatibilities.txt"],
            platform_sdk_version_full="10.0", platform_sdk_extension_version=3)
        self.assertEqual(self._list(tree, "x.api.public.latest", "srcs"), ["10.0/public/api/x.txt"])
        self.assertEqual(self._list(tree, "x.api.system.latest", "srcs"), ["extensions/3/system/api/x.txt"])
        self.assertEqual(self._list(tree, "x.api.combined.system.latest", "srcs"),
                         [":x.api.public.latest", ":x.api.system.latest"])
        self.assertEqual(self._list(tree, "x-incompatibilities.api.public.latest", "srcs"),
                         ["dev/public/api/x-incompatibilities.txt"])
        self.assertEqual(self._list(tree, "x-incompatibilities.api.system.latest", "srcs"), [])
        self.assertEqual(self._names(tree)["prebuilt_sdk_public_10_x"], "java_import")
        self.assertIn("x.api.public.10", self._names(tree))
        self.assertIn("x.api.public.37.0", self._names(tree))


if __name__ == "__main__":
    unittest.main()
