import unittest

from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.check import parse_java_variant
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.java_deps import JavaResolver, common, parse_sdk_version
from tools.bp2bst.parser import parse_string
from tools.bp2bst.tree import Tree
from tools.bp2bst.variants import Target

DEVICE = Target("android", "x86_64")
HOST = Target("linux_glibc", "x86_64")


class JavaDepsTest(unittest.TestCase):
    def _deps(self, text, variant=CcVariant(common(DEVICE)), name="x"):
        """Kind -> name -> the variant that is meant, None if there is no such module."""
        tree = Tree()
        tree.add_files({"": parse_string(text)})
        resolver = JavaResolver(tree, BuildConfig(), None, [HOST, DEVICE])
        module = tree.find(name)
        result = {}
        for dep in resolver.deps(module, variant):
            found, resolved = resolver.resolve(module, variant, dep)
            result.setdefault(dep.kind, {})[dep.name] = resolved.name if found else None
        return result

    def test_sdk_versions(self):
        self.assertEqual(parse_sdk_version("system_server_current"), ("system-server", "current"))
        self.assertEqual(parse_sdk_version("34"), ("public", "34"))
        self.assertEqual(parse_sdk_version("core_platform"), ("core_platform", ""))
        self.assertEqual(parse_sdk_version(""), ("private", ""))

    def test_sdk(self):
        deps = self._deps('java_library { name: "x", sdk_version: "module_current", installable: false }')
        self.assertEqual(list(deps["bootclasspath"]), ["android_module_lib_stubs_current", "core-lambda-stubs"])
        self.assertEqual(list(deps["system modules"]), ["core-module-lib-stubs-system-modules"])
        self.assertNotIn("proguard", deps)
        deps = self._deps('java_library { name: "x", installable: true }')
        self.assertEqual(list(deps["sdk lib"]), ["ext", "framework"])
        self.assertIn("legacy.core.platform.api.stubs", deps["proguard"])
        deps = self._deps('java_library { name: "x", vendor: true, sdk_version: "current" }')
        self.assertEqual(list(deps["system modules"]), ["sdk_public_34_system_modules"])
        self.assertNotIn("bootclasspath", deps)
        deps = self._deps('java_library_host { name: "x", srcs: ["a.kt"] }', CcVariant(common(HOST)))
        self.assertEqual(list(deps), ["static lib"])

    def test_apex(self):
        text = """java_library { name: "x", static_libs: ["a"], libs: ["b"], plugins: ["p"], srcs: [":g", ":g2{.jar}"] }
            java_library { name: "a" } java_library { name: "b" } java_plugin { name: "p" } filegroup { name: "g" }"""
        deps = self._deps(text, CcVariant(common(DEVICE), apex="apex31"))
        self.assertEqual(deps["static lib"], {"a": "android_common_apex31"})
        self.assertEqual(deps["lib"], {"b": "android_common"})
        self.assertEqual(deps["plugin"], {"p": "linux_glibc_common"})
        self.assertEqual(deps["source"], {"g": "", "g2": None})

    def test_annotations(self):
        text = """java_library { name: "x", srcs: [":g"], libs: [%s] } filegroup { name: "g", srcs: [":h"] }
            filegroup { name: "h", srcs: ["**/*.%s"] } java_library { name: "framework-annotations-lib" }"""
        self.assertIn("lib", self._deps(text % ("", "aidl")))
        self.assertNotIn("lib", self._deps(text % ("", "proto")))
        self.assertEqual(list(self._deps(text % ('"b"', "java"))["lib"]), ["b"])

    def test_app(self):
        text = """android_app { name: "x", sdk_version: "current", jni_libs: ["j"], use_embedded_native_libs: true,
                certificate: ":key", visibility: ["//other:__pkg__"] }
            cc_library { name: "j", sdk_version: "current" } android_app_certificate { name: "key" }
            override_android_app { name: "y", base: "x" }"""
        deps = self._deps(text)
        self.assertEqual(deps["jni"], {"j": "android_x86_64_sdk_shared"})
        self.assertEqual(deps["source"], {"key": ""})
        self.assertEqual(deps["framework resources"], {"framework-res": None})
        self.assertIn("android.test.base", deps["compat library"])
        self.assertEqual(self._deps(text, name="y")["overridden"], {"x": "android_common_y"})

    def test_fragment(self):
        deps = self._deps("""apex { name: "com.x", min_sdk_version: "31" } java_library { name: "a" }
            bootclasspath_fragment { name: "x", contents: ["a"], fragments: [{ apex: "com.x", module: "f" }],
                additional_stubs: ["android-non-updatable"] }""", CcVariant(common(DEVICE), apex="com.x"))
        self.assertEqual(deps["content"], {"a": "android_common_apex31"})
        self.assertEqual(deps["fragment"], {"com.x": "android_common_com.x"})
        self.assertEqual(len(deps["hidden api stubs"]), 4)

    def test_parse_variant(self):
        targets = {("android", "common"): common(DEVICE)}
        for name in ("", "android_common", "android_common_apex31_p", "android_common_com.x", "android_common_y_apex31"):
            self.assertEqual(parse_java_variant(name, targets, ["y"]).name, name)
        self.assertEqual(parse_java_variant("android_common_y", targets, ["y"]).override, "y")


if __name__ == "__main__":
    unittest.main()
