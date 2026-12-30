import unittest

from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.check import parse_variant
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.parser import parse_string
from tools.bp2bst.rust_deps import Resolver
from tools.bp2bst.tree import Tree
from tools.bp2bst.variants import Target

DEVICE = Target("android", "x86_64")
HOST = Target("linux_glibc", "x86_64")


class RustDepsTest(unittest.TestCase):
    def _resolver(self, text):
        tree = Tree()
        tree.add_files({"": parse_string(text)})
        return Resolver(tree, BuildConfig(), None, [HOST, DEVICE])

    def _deps(self, text, variant, name="x"):
        """Name -> the variant that is linked, None if there is no such module."""
        resolver = self._resolver(text)
        module = resolver.tree.find(name)
        result = {}
        for dep in resolver.deps(module, variant):
            found, resolved = resolver.resolve(module, variant, dep)
            result.setdefault(dep.kind, {})[dep.name] = resolved.name if found else None
        return result

    def test_binary(self):
        text = """rust_binary { name: "x", rustlibs: ["both", "rlib", "core"], proc_macros: ["macro"], shared_libs: ["c"] }
            rust_library { name: "both" } rust_library_rlib { name: "rlib" }
            rust_library_rlib { name: "core", no_stdlibs: true } rust_proc_macro { name: "macro" } cc_library { name: "c" }
            rust_toolchain_library { name: "libstd", sysroot: true }"""
        deps = self._deps(text, CcVariant(DEVICE, apex="apex31"))
        self.assertEqual(deps["rustlib"], {
            "both": "android_x86_64_dylib_apex31", "rlib": "android_x86_64_rlib_dylib-std_apex31",
            "core": "android_x86_64_rlib_rlib-core_apex31"})
        self.assertEqual(deps["proc macro"], {"macro": "linux_glibc_x86_64"})
        self.assertEqual(deps["std"], {"libstd": "android_x86_64_dylib_apex31"})
        self.assertEqual(deps["shared"], {
            "c": "android_x86_64_shared_apex31", "liblog": None, "libc": None, "libm": None, "libdl": None})
        self.assertEqual(list(deps["crt"]), ["crtbegin_dynamic", "crtend_android"])
        deps = self._deps(text, CcVariant(HOST))
        self.assertEqual(deps["rustlib"]["both"], "linux_glibc_x86_64_rlib_rlib-std")
        self.assertEqual(deps["std"], {"libstd.linux-x86": None})
        self.assertEqual(list(deps["shared"]), ["c"])

    def test_library_without_std(self):
        text = """rust_library_rlib { name: "x", rustlibs: ["a"], no_std: { enabled: true, rustlibs: ["b"] } }
            rust_library { name: "a" } rust_library { name: "b", no_std: { enabled: true } }"""
        deps = self._deps(text, CcVariant(DEVICE, rust="rlib", std="rlib-core"))
        self.assertEqual(deps["rustlib"], {"b": "android_x86_64_rlib_rlib-core"})
        self.assertEqual(list(deps["std"]), ["libcore.rust_sysroot", "libcompiler_builtins.rust_sysroot",
                                             "liballoc.rust_sysroot"])
        deps = self._deps(text, CcVariant(DEVICE, rust="rlib", std="dylib-std"))
        self.assertEqual(deps["rustlib"], {"a": "android_x86_64_rlib_dylib-std"})
        self.assertNotIn("shared", deps)

    def test_generated_source(self):
        text = """rust_bindgen { name: "x", static_libs: ["s"], header_libs: ["h"] } cc_library_static { name: "s" }
            cc_library_headers { name: "h" }"""
        deps = self._deps(text, CcVariant(DEVICE, rust="rlib", std="rlib-std"))
        self.assertEqual(deps["rust source"], {"x": "android_x86_64_source"})
        self.assertEqual(deps["static"]["s"], "android_x86_64_static")
        self.assertNotIn("rust source", self._deps(text, CcVariant(DEVICE, rust="source")))

    def test_from_c(self):
        text = """cc_library_shared { name: "x", static_libs: ["r"], shared_libs: ["both"] }
            rust_ffi_static { name: "r" } rust_ffi { name: "both" }"""
        deps = self._deps(text, CcVariant(DEVICE, link="shared"))
        self.assertEqual(deps["static"]["r"], "android_x86_64_rlib_rlib-std")
        self.assertEqual(deps["shared"]["both"], "android_x86_64_shared")

    def test_hwasan(self):
        text = """cc_library_shared { name: "x", static_libs: ["r"], sanitize: { hwaddress: true } }
            rust_ffi_static { name: "r", rustlibs: ["a", "b"] } rust_library { name: "a" }
            rust_library { name: "b", sanitize: { hwaddress: false } } cc_library { name: "libclang_rt.hwasan" }"""
        arm64 = Target("android", "arm64")
        deps = self._deps(text, CcVariant(arm64, link="shared", hwasan=True))
        self.assertEqual(deps["static"]["r"], "android_arm64_rlib_rlib-std_hwasan")
        self.assertEqual(deps["sanitizer"], {"libclang_rt.hwasan": "android_arm64_shared"})
        deps = self._deps(text, CcVariant(arm64, rust="rlib", std="rlib-std", hwasan=True), "r")
        self.assertEqual(deps["rustlib"], {"a": "android_arm64_rlib_rlib-std_hwasan", "b": "android_arm64_rlib_rlib-std"})
        self.assertEqual(deps["shared"], {"libclang_rt.hwasan": "android_arm64_shared"})

    def test_variants(self):
        resolver = self._resolver("""rust_library { name: "x", no_std: { enabled: true } }""")
        names = [v.name for v in resolver.variants(resolver.tree.find("x"), CcVariant(DEVICE))]
        self.assertEqual(names, ["android_x86_64_rlib_rlib-core", "android_x86_64_rlib_rlib-std",
                                 "android_x86_64_rlib_dylib-std", "android_x86_64_dylib"])
        targets = {("android", "x86_64"): DEVICE}
        for name in names + ["android_x86_64_rlib_rlib-std_apex31_p_sabi", "android_vendor_x86_64_source_apex10000"]:
            self.assertEqual(parse_variant(name, targets, ["x86_64"]).name, name)


if __name__ == "__main__":
    unittest.main()
