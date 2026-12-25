import unittest

from tools.bp2bst.cc_deps import CcResolver, CcVariant
from tools.bp2bst.check import linking_of
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.parser import parse_string
from tools.bp2bst.tree import Tree
from tools.bp2bst.variants import Target

DEVICE = Target("android", "x86_64")
HOST = Target("linux_glibc", "x86_64")
WINDOWS = Target("windows", "x86", False, host_cross=True)


class CcDepsTest(unittest.TestCase):
    def _deps(self, text, variant, name="x"):
        tree = Tree()
        tree.add_files({"": parse_string(text)})
        deps = CcResolver(tree, BuildConfig()).deps(tree.find(name), variant)
        result = {}
        for dep in deps:
            result.setdefault(dep.kind, []).append(dep.name + (f"#{dep.version}" if dep.version else ""))
        return result

    def test_shared_library(self):
        deps = self._deps("""cc_library { name: "x", shared_libs: ["a", "b#30", "libdl"], static_libs: ["s"],
            static: { static_libs: ["only"] }, shared: { shared_libs: ["c"] },
            target: { vendor: { exclude_shared_libs: ["a"], static_libs: ["v"] }, windows: { static_libs: ["w"] } },
            arch: { x86: { static_libs: ["x86"] } } }""", CcVariant(DEVICE, link="shared"))
        self.assertEqual(deps["own static"], ["x"])
        self.assertEqual(deps["shared"], ["a", "b#30", "c", "libc++", "libc", "libm", "libdl"])
        self.assertEqual(deps["static"], ["s", "libc++demangle", "libunwind", "libclang_rt.builtins"])
        self.assertEqual(deps["object"], ["crtbegin_so", "crtend_so", "crt_pad_segment"])

    def test_vendor_and_windows(self):
        text = """cc_library { name: "x", vendor_available: true, shared_libs: ["a"], system_shared_libs: [], stl: "none",
            target: { vendor: { exclude_shared_libs: ["a"], static_libs: ["v"] }, windows: { static_libs: ["w"] } } }"""
        deps = self._deps(text, CcVariant(DEVICE, "vendor", "static"))
        self.assertNotIn("shared", deps)
        self.assertEqual(deps["static"], ["v", "libclang_rt.builtins"])
        deps = self._deps(text, CcVariant(WINDOWS, link="static"))
        self.assertEqual(deps, {"shared": ["a"], "static": ["w", "libwinpthread"]})

    def test_stubs(self):
        text = """cc_library { name: "x", stubs: { symbol_file: "x.map", versions: ["29"] }, stl: "none",
            llndk: { symbol_file: "x.map", export_llndk_headers: ["h"] }, vendor_available: true, shared_libs: ["a"] }"""
        self.assertEqual(self._deps(text, CcVariant(DEVICE, link="shared"))["own stubs"], ["x#29", "x#current"])
        self.assertEqual(self._deps(text, CcVariant(DEVICE, "vendor", "shared")), {"header": ["h"]})

    def test_sdk(self):
        text = """cc_library_shared { name: "x", sdk_version: "35", stl: "c++_static", shared_libs: ["liblog"] }
            ndk_library { name: "liblog" } ndk_library { name: "libc" }"""
        deps = self._deps(text, CcVariant(DEVICE, link="shared", sdk=True))
        self.assertEqual(deps["shared"], ["liblog.ndk#35", "libc.ndk#35", "libm", "libdl"])
        self.assertIn("ndk_libc++_static", deps["static"])
        self.assertEqual(self._deps(text, CcVariant(DEVICE, link="shared"))["shared"], ["liblog", "libc", "libm", "libdl"])

    def test_static_binary(self):
        deps = self._deps("""cc_binary { name: "x", static_executable: true }""", CcVariant(DEVICE))
        self.assertNotIn("shared", deps)
        self.assertEqual(deps["object"], ["crtbegin_static", "crtend_android"])
        self.assertIn("libc", deps["static"])

    def test_host_test(self):
        deps = self._deps("""cc_test_host { name: "x", srcs: ["a.proto"], proto: { type: "full" } }""", CcVariant(HOST))
        self.assertEqual(deps, {"static": ["libgtest_main", "libgtest"], "shared": ["libprotobuf-cpp-full", "libc++"]})

    def test_disabled(self):
        self.assertEqual(self._deps("""cc_binary { name: "x", enabled: false }""", CcVariant(DEVICE)), {})

    def test_linking_of(self):
        arches = ["x86_64_silvermont", "x86_64", "x86"]
        self.assertEqual(linking_of("android_vendor_x86_64_silvermont_static_cfi", arches), (False, "static", ""))
        self.assertEqual(linking_of("android_x86_64_silvermont_sdk_shared_current", arches), (True, "shared", "current"))
        self.assertEqual(linking_of("android_x86_64_silvermont_shared_37.0", arches), (False, "shared", "37.0"))
        self.assertEqual(linking_of("android_x86_64_silvermont_apex31", arches), (False, "", ""))


if __name__ == "__main__":
    unittest.main()
