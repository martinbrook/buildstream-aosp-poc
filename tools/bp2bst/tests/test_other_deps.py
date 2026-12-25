import unittest

from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.java_deps import common
from tools.bp2bst.other_deps import OtherResolver
from tools.bp2bst.parser import parse_string
from tools.bp2bst.tree import Tree
from tools.bp2bst.variants import Target

DEVICE = Target("android", "x86_64")
HOST = Target("linux_glibc", "x86_64")


class OtherDepsTest(unittest.TestCase):
    def _deps(self, text, variant=CcVariant(common(DEVICE))):
        """Kind -> name -> the variant that is meant, None if there is no such module."""
        tree = Tree()
        tree.add_files({"": parse_string(text)})
        resolver = OtherResolver(tree, BuildConfig(), Settings(), [HOST, DEVICE])
        module = tree.find("x")
        result = {}
        for dep in resolver.deps(module, variant):
            found, resolved = resolver.resolve(module, variant, dep)
            result.setdefault(dep.kind, {})[dep.name] = resolved.name if found else None
        return result

    def test_genrule(self):
        deps = self._deps(
            """genrule { name: "x", tools: ["tool", ":script"], srcs: ["a", ":b"] }
            cc_binary_host { name: "tool" } python_binary_host { name: "script" } filegroup { name: "b" }""",
            CcVariant(Target("", "")))
        self.assertEqual(deps["tool"], {"tool": "linux_glibc_x86_64", "script": "linux_glibc_x86_64"})
        self.assertEqual(list(deps["source"]), ["b"])

    def test_python(self):
        deps = self._deps('python_binary_host { name: "x", srcs: ["a.proto"], libs: ["y"] }', CcVariant(HOST))
        self.assertEqual(list(deps["python"]), ["y", "libprotobuf-python", "py3-stdlib-prebuilt"])
        self.assertEqual(list(deps["launcher"]), ["py3-launcher", "py3-launcher-autorun"])

    def test_apex(self):
        deps = self._deps(
            """apex { name: "x", key: "k", min_sdk_version: "31", binaries: ["b"], java_libs: ["j"],
                native_shared_libs: ["l", "m"], multilib: { both: { exclude_native_shared_libs: ["m"] } } }
            apex_key { name: "k" } cc_binary { name: "b" } cc_library { name: "l" } cc_library { name: "m" }
            java_library { name: "j" }""", CcVariant(common(DEVICE), apex="x"))
        self.assertEqual(deps["key"], {"k": "android_common"})
        self.assertEqual(deps["content"], {
            "l": "android_x86_64_shared_apex31", "b": "android_x86_64_apex31", "j": "android_common_apex31"})

    def test_sanitized_apex(self):
        text = """phony { name: "x", required: ["a"] } apex { name: "a", binaries: ["b"], prebuilts: ["p"] }
            cc_binary { name: "b", sanitize: { cfi: %s } } prebuilt_etc { name: "p", vendor: true }"""
        self.assertEqual(self._deps(text % "true")["required"], {"a": "android_common_cfi_a"})
        self.assertEqual(self._deps(text % "false")["required"], {"a": "android_common_a"})
        deps = self._deps(text.replace('"x"', '"y"').replace('"a"', '"x"') % "false",
                          CcVariant(common(DEVICE), apex="x"))
        self.assertEqual(deps["content"], {"b": "android_x86_64_apex10000", "p": "android_vendor_x86_64"})

    def test_required(self):
        deps = self._deps(
            """cc_library { name: "x", vendor: true, required: ["system", "both"] }
            cc_library { name: "system" } cc_library { name: "both", vendor_available: true }""",
            CcVariant(DEVICE, "vendor", "shared"))
        self.assertEqual(deps["required"], {
            "system": "android_x86_64_shared", "both": "android_vendor_x86_64_shared"})
        deps = self._deps('phony { name: "x", required: ["r"] } rust_ffi_shared { name: "r" }', CcVariant(DEVICE))
        self.assertEqual(deps["required"], {"r": "android_x86_64_shared"})

    def test_filesystem(self):
        deps = self._deps(
            """android_filesystem { name: "x", deps: ["b", "l"], multilib: { common: { deps: ["j"] } } }
            cc_binary { name: "b" } cc_library { name: "l" } java_library { name: "j" }""")
        self.assertEqual(deps["file"], {
            "j": "android_common", "b": "android_x86_64", "l": "android_x86_64_shared"})


if __name__ == "__main__":
    unittest.main()
