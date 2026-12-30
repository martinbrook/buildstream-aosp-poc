import unittest
from dataclasses import replace

from tools.bp2bst.cc_deps import CcResolver, CcVariant, native_api_level
from tools.bp2bst.check import parse_variant
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.parser import parse_string
from tools.bp2bst.tree import Tree
from tools.bp2bst.variants import Target

DEVICE = Target("android", "x86_64")
SILVERMONT = Target("android", "x86_64", arch_variation="x86_64_silvermont")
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
        self.assertEqual(deps["crt"], ["crtbegin_so", "crtend_so", "crt_pad_segment"])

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

    def test_denylists(self):
        text = """all_artless_denylists { name: "x" }
            artless_denylist { name: "libb_denylist", symbol_file: "b.map.txt" } artless_denylist { name: "liba_denylist" }"""
        deps = self._deps(text, CcVariant(DEVICE, link="shared"))
        self.assertEqual(deps["whole static"], ["liba_denylist", "libb_denylist"])
        self.assertEqual(deps["shared"], ["liblog", "libc", "libm", "libdl"])
        header = [self._deps(text, CcVariant(DEVICE, link="static"), name).get("header")
                  for name in ("liba_denylist", "libb_denylist")]
        self.assertEqual(header, [None, ["liblog_headers"]])

    def test_static_binary(self):
        deps = self._deps("""cc_binary { name: "x", static_executable: true }""", CcVariant(DEVICE))
        self.assertEqual(deps["shared"], ["libc", "libm", "libdl"])  # not linked, but used for their macros
        self.assertEqual(deps["crt"], ["crtbegin_static", "crtend_android"])
        self.assertIn("libc", deps["static"])

    def test_host_test(self):
        deps = self._deps("""cc_test_host { name: "x", srcs: ["a.proto"], proto: { type: "full" } }""", CcVariant(HOST))
        self.assertEqual(deps, {"static": ["libgtest_main", "libgtest"], "shared": ["libprotobuf-cpp-full", "libc++"]})

    def test_disabled(self):
        self.assertEqual(self._deps("""cc_binary { name: "x", enabled: false }""", CcVariant(DEVICE)), {})

    def test_parse_variant(self):
        targets = {("android", "x86_64_silvermont"): SILVERMONT}
        for name, expected in {
            "android_vendor_x86_64_silvermont_static_cfi": CcVariant(SILVERMONT, "vendor", "static", cfi=True),
            "android_x86_64_silvermont_sdk_shared_current": CcVariant(SILVERMONT, "", "shared", True, "current"),
            "android_x86_64_silvermont_static_afdo-a_b_lto-none_apex10000_p_sabi": CcVariant(
                SILVERMONT, "", "static", afdo="a_b", lto="lto-none", apex="apex10000_p", sabi=True),
            "android_x86_64_silvermont_apex31": CcVariant(SILVERMONT, apex="apex31"),
        }.items():
            parsed = parse_variant(name, targets, ["x86_64_silvermont", "x86_64"])
            self.assertEqual(parsed, expected)
            self.assertEqual(parsed.name, name)

    def _resolve(self, text, variant, settings=None):
        tree = Tree()
        tree.add_files({"": parse_string(text)})
        resolver = CcResolver(tree, BuildConfig(), settings)
        module = tree.find("x")
        return {(d.kind, d.name): resolver.resolve(module, variant, d)[1].name
                for d in resolver.deps(module, variant) if tree.find(d.name)}

    def test_transitions(self):
        text = """cc_library { name: "x", afdo: true, sanitize: { cfi: true }, static_libs: ["s", "no_cfi", "no_lto"],
                shared_libs: ["d", "stubs", "stubs#impl"], header_libs: ["h"], stubs: { symbol_file: "x.map" }, stl: "none" }
            cc_library_static { name: "s" } cc_library_static { name: "no_cfi", sanitize: { cfi: false } }
            cc_library_static { name: "no_lto", lto: { never: true } }
            cc_library { name: "d" } cc_library { name: "stubs", stubs: { versions: ["S"] } }
            cc_library_headers { name: "h" }"""
        found = self._resolve(text, CcVariant(DEVICE, link="shared", cfi=True, apex="apex31"))
        self.assertEqual(found["static", "s"], "android_x86_64_static_cfi_afdo-x_apex31_sabi")
        self.assertEqual(found["static", "no_cfi"], "android_x86_64_static_afdo-x_apex31_sabi")
        self.assertEqual(found["shared", "d"], "android_x86_64_shared_apex31")
        self.assertEqual(found["header", "h"], "android_x86_64_cfi_apex31")
        self.assertEqual(found["own static", "x"], "android_x86_64_static_afdo-x")
        self.assertEqual(found["reuse", "x"], "android_x86_64_static_cfi_afdo-x_apex31_sabi")
        found = self._resolve(text, CcVariant(DEVICE, link="static", lto="lto-none", apex="apex31"))
        self.assertEqual(found["static", "s"], "android_x86_64_static_lto-none_apex31")
        self.assertEqual(found["static", "no_lto"], "android_x86_64_static_apex31")
        self.assertEqual(found["shared", "d"], "android_x86_64_shared")

    def test_sanitizers_of_arm64(self):
        text = """cc_library_shared { name: "x", sanitize: { scs: true, cfi: true }, static_libs: ["s", "never"],
                shared_libs: ["d", "h"], stl: "none" }
            cc_library_static { name: "s" } cc_library_static { name: "never", sanitize: { never: true } }
            cc_library { name: "d" } cc_library { name: "h", sanitize: { hwaddress: true, cfi: true } }"""
        arm64 = Target("android", "arm64")
        found = self._resolve(text, CcVariant(arm64, link="shared", scs=True, cfi=True))
        self.assertEqual(found["static", "s"], "android_arm64_static_scs_cfi")
        self.assertEqual(found["static", "never"], "android_arm64_static")
        self.assertEqual(found["shared", "d"], "android_arm64_shared")
        self.assertEqual(found["shared", "h"], "android_arm64_shared_hwasan")
        self.assertEqual(self._resolve(text, CcVariant(DEVICE, link="shared"))["shared", "h"], "android_x86_64_shared_cfi")
        name = "android_arm64_static_hwasan_scs_cfi_apex36"
        self.assertEqual(parse_variant(name, {("android", "arm64"): arm64}, ["arm64"]).name, name)

    def test_sandbox(self):
        text = """cc_library_static { name: "x", lfi_libs: ["b"], stl: "none" }
            cc_binary { name: "b", static_libs: ["s"], static_executable: true, system_shared_libs: [], stl: "none",
                lfi_supported: true, lfi: { enabled: true } }
            cc_library_static { name: "s", lfi_supported: true }"""
        found = self._resolve(text, CcVariant(DEVICE, link="static", cfi=True, apex="apex31"))
        self.assertEqual(found["lfi", "b"], "android_lfi_x86_64_lfi_stores_and_loads_apex31")
        tree = Tree()
        tree.add_files({"": parse_string(text)})
        resolver = CcResolver(tree, BuildConfig())
        variant = CcVariant(replace(DEVICE, lfi=True), apex="apex31")
        deps = resolver.deps(tree.find("b"), variant)
        self.assertEqual([d.name for d in deps], ["s"])  # no builtins and no crt*.o
        self.assertEqual(resolver.resolve(tree.find("b"), variant, deps[0])[1].name,
                         "android_lfi_x86_64_static_lfi_stores_and_loads_apex31")

    def test_ubsan_runtime(self):
        text = """cc_binary { name: "x", static_libs: ["s"] } cc_library_static { name: "s", static_libs: ["t"] }
            cc_library_static { name: "t", sanitize: { integer_overflow: true } }"""
        self.assertEqual(self._deps(text, CcVariant(DEVICE))["runtime static"], ["libclang_rt.ubsan_minimal"])

    def test_profile_and_platform(self):
        text = """cc_library { name: "x", afdo: true, stl: "none", product_variables: { debuggable: { static_libs: ["d"] } },
            apex_available: ["a"], stubs: { symbol_file: "x.map" }, required: ["r"],
            target: { platform: { required: ["p"] }, recovery: { required: ["q"] }, vendor: { no_stubs: true } } }
            cc_library { name: "d" }"""
        settings = Settings(afdo_profiles={"x": "//profiles:x"})
        tree = Tree()
        tree.add_files({"": parse_string(text)})
        resolver = CcResolver(tree, BuildConfig(), settings)
        module = tree.find("x")
        deps = resolver.deps(module, CcVariant(DEVICE, link="shared"))
        names = {(d.kind, d.name) for d in deps}
        self.assertLessEqual({("profile", "//profiles:x"), ("static", "d"), ("required", "p")}, names)
        self.assertNotIn(("required", "q"), names)
        # Not installed for the platform, so that its ABI is not described
        found = {d.name: resolver.resolve(module, CcVariant(DEVICE, link="shared"), d)[1] for d in deps}
        self.assertFalse(found["d"].sabi)
        self.assertEqual(resolver.stub_versions(module, CcVariant(DEVICE, "vendor", "shared")), [])
        self.assertNotIn("profile", {d.kind for d in resolver.deps(module, CcVariant(DEVICE, link="static"))})

    def test_only_partition(self):
        text = """cc_library { name: "x", shared_libs: ["product", "both"], stl: "none", system_shared_libs: [] }
            cc_library { name: "product", product_specific: true } cc_library { name: "both", vendor_available: true }"""
        found = self._resolve(text, CcVariant(DEVICE, link="shared"))
        self.assertEqual(found["shared", "product"], "android_product_x86_64_shared")
        self.assertEqual(found["shared", "both"], "android_x86_64_shared")

    def test_art_codegen(self):
        text = """art_cc_library { name: "x", codegen: { x86: { static_libs: ["i"] }, arm: { static_libs: ["a"] } } }"""
        self.assertIn("i", self._deps(text, CcVariant(DEVICE, link="shared"))["static"])
        self.assertNotIn("a", self._deps(text, CcVariant(DEVICE, link="shared"))["static"])
        self.assertIn("a", self._deps(text, CcVariant(HOST, link="shared"))["static"])

    def test_aidl_imports(self):
        text = """aidl_interface { name: "a", versions: ["1", "2"] } aidl_interface { name: "b", unstable: true }
            aidl_interface { name: "x" }
            cc_library { name: "x", stl: "none", system_shared_libs: [],
                aidl_interface: { name: "x", lang: "ndk", version: "%s", imports: ["a", "b", "c-V3"] } }"""
        self.assertEqual(self._deps(text % "1", CcVariant(HOST, link="static"))["shared"],
                         ["a-V3-ndk", "b-ndk", "c-V3-ndk"])

    def test_sources(self):
        deps = self._deps("""cc_library { name: "x", srcs: ["a.c", ":b", "//d:e{.x}"], version_script: ":f{.map}" }""",
                          CcVariant(HOST, link="static"))
        self.assertEqual(deps["source"], ["b", "//d:e", "f"])

    def test_native_api_level(self):
        for version, expected in {"14": "23", "S": "31", "minimum": "23", "current": "current", "36.0": "36",
                                  "37.0": "37.0"}.items():
            self.assertEqual(native_api_level(version), expected)


if __name__ == "__main__":
    unittest.main()
