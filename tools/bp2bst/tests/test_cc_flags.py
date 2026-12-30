import collections
import unittest
from dataclasses import replace

from tools.bp2bst.cc_flags import CcFlags, is_third_party, language, last_unique, shell_escape
from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.check_commands import general, words
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.other_deps import OtherResolver
from tools.bp2bst.parser import parse_string
from tools.bp2bst.tree import Tree
from tools.bp2bst.variants import Target

DEVICE = Target("android", "x86_64")
HOST = Target("linux_glibc", "x86_64")


class NoDefaults:
    """Leaves out all that comes from Soong itself."""

    flags = collections.defaultdict(list)
    clang_dir = "clang"
    unknown = {"-mno-such-option"}
    c_std, cpp_std, experimental_c_std, experimental_cpp_std = "gnu23", "gnu++23", "gnu2y", "gnu++2c"

    @staticmethod
    def target(_):
        return {"cflags": ["-toolchain"], "ldflags": [], "late": [], "late ld": []}


class CcFlagsTest(unittest.TestCase):
    def _flags(self, text, variant, name="x", path="system/x"):
        tree = Tree()
        tree.add_files({path: parse_string(text)})
        settings = Settings(platform_sdk_version_full="37.0", vendor_api_level="202604")
        resolver = OtherResolver(tree, BuildConfig(), settings, [HOST, DEVICE])
        return CcFlags(resolver, NoDefaults()).flags(tree.find(name), variant)

    def test_memtag(self):
        def options(settings, text="", path="system/x"):
            tree = Tree()
            tree.add_files({path: parse_string('cc_binary { name: "x", srcs: ["a.c"], stl: "none", %s }' % text)})
            target = Target("android", "arm64")
            resolver = OtherResolver(tree, BuildConfig(), Settings(**settings), [HOST, target])
            return [f for f in CcFlags(resolver, NoDefaults()).flags(tree.find("x"), CcVariant(target)).link() if "memtag" in f]

        on = ["-fsanitize-memtag-mode=async", "-fsanitize=memtag-heap"]
        self.assertEqual(options({}), [])
        self.assertEqual(options({}, "sanitize: { memtag_heap: true }"), on)
        self.assertEqual(options({}, "sanitize: { memtag_heap: true, diag: { memtag_heap: true } }")[0],
                         "-fsanitize-memtag-mode=sync")
        self.assertEqual(options({"memtag_heap_async_paths": ["system/x"]}), on)
        self.assertEqual(options({"memtag_heap_async_paths": ["system/x"]}, "sanitize: { memtag_heap: false }"), [])
        self.assertEqual(options({"memtag_heap_async_paths": ["system"], "memtag_heap_exclude_paths": ["system/x"]}), [])

    def test_sanitizers_of_arm64(self):
        text = 'cc_library_shared { name: "x", srcs: ["a.c"], stl: "none", sanitize: { hwaddress: true, undefined: true } }'
        variant = CcVariant(Target("android", "arm64"), link="shared")
        flags = self._flags(text, replace(variant, hwasan=True)).local
        self.assertIn("-fsanitize-hwaddress-abi=platform", flags.c)
        self.assertNotIn("-fsanitize-minimal-runtime", flags.c)
        self.assertIn("-Wl,-mllvm,-instcombine-lower-dbg-declare=0", flags.ld)
        self.assertTrue(any(f.startswith("-fsanitize=") and f.endswith(",hwaddress") for f in flags.asm))
        self.assertIn("-fsanitize=shadow-call-stack", self._flags(
            'cc_library_static { name: "x", srcs: ["a.c"], stl: "none" }', replace(variant, link="static", scs=True)).local.ld)

    def test_order(self):
        flags = self._flags("""cc_library { name: "x", srcs: ["a.c", "b.cpp"], cflags: ["-DA=\\"b\\"", "-mno-such-option", "-w"],
            conlyflags: ["-C"], cppflags: ["-CPP"], export_include_dirs: ["include"], stl: "none", lto: { never: true },
            static: { cflags: ["-STATIC"] }, header_libs: ["h"], export_header_lib_headers: ["h"] }
            cc_library_headers { name: "h", export_include_dirs: ["h"], export_system_include_dirs: ["s"] }""",
                            CcVariant(DEVICE, link="static"))
        c = flags.compile("c")
        self.assertEqual(c[:7], ["-nostdlibinc", "-toolchain", "-target x86_64-linux-android10000", "-DANDROID_STRICT", "-fPIC",
                                 "-Isystem/x/include", "-Isystem/x"])
        self.assertEqual(c[7:14], ["-Isystem/x/h", "-isystem system/x/s", "-Werror", "'-DA=\"b\"'", "-STATIC",
                                   "-std=gnu23", "-C"])
        self.assertIn("-CPP", flags.compile("c++"))
        self.assertNotIn("-C", flags.compile("c++"))

    def test_vendor(self):
        flags = self._flags("""cc_library { name: "x", srcs: ["a.c"], vendor_available: true, stl: "none", gnu_extensions: false,
            lto: { never: true },
            target: { vendor: { cflags: ["-VENDOR"] }, platform: { cflags: ["-PLATFORM"] } } }""",
                            CcVariant(DEVICE, "vendor", "shared"))
        c = flags.compile("c")
        self.assertIn("-D__ANDROID_VENDOR_API__=202604", c)
        self.assertIn("-target x86_64-linux-android37", c)
        self.assertIn("-std=c23", c)
        self.assertIn("-VENDOR", c)
        self.assertNotIn("-Isystem/core/include", c)
        self.assertEqual(flags.link()[-4:], ["-nostdlib", "-Wl,--gc-sections", "-shared", "-Wl,-soname,x.so"])

    def test_stubs_are_used_across_apexes(self):
        text = """cc_library { name: "x", shared_libs: ["b"], stl: "none", system_shared_libs: [] }
            cc_library { name: "b", stl: "none", system_shared_libs: [], export_include_dirs: ["b"],
                stubs: { symbol_file: "b.map", versions: ["29"] }, apex_available: [%s] }"""
        variant = CcVariant(DEVICE, link="shared")
        self.assertIn("-D__B_API__=10000", self._flags(text % '"com.b"', variant).compile("c"))
        self.assertNotIn("-D__B_API__=10000", self._flags(
            text % '"com.b", "//apex_available:platform"', variant).compile("c"))

    def test_sanitizer(self):
        flags = self._flags("""cc_binary { name: "x", srcs: ["a.cpp"], stl: "none", bootstrap: true,
            sanitize: { integer_overflow: true, misc_undefined: ["bounds"], diag: { misc_undefined: ["bounds"] } } }""",
                            CcVariant(DEVICE))
        self.assertIn("-fsanitize=bounds,unsigned-integer-overflow,signed-integer-overflow", flags.local.c)
        self.assertIn("-fno-sanitize-trap=bounds", flags.local.c)
        self.assertNotIn("-fsanitize-minimal-runtime", flags.local.c)
        self.assertEqual(flags.link()[-1], "-Wl,-dynamic-linker,/system/bin/bootstrap/linker64")

    def test_prepended_for_architecture(self):
        flags = self._flags("""cc_binary { name: "x", stl: "none", cflags: ["-a"], local_include_dirs: ["a"],
            arch: { x86_64: { cflags: ["-b"], local_include_dirs: ["b"] } } }""", CcVariant(HOST))
        self.assertEqual(flags.local.common[:2], ["-Isystem/x/b", "-Isystem/x/a"])
        self.assertEqual(flags.local.c, ["-a", "-b"])

    def test_generated(self):
        flags = self._flags("""cc_binary { name: "x", stl: "none", srcs: ["a.proto"], generated_headers: ["g", "d"] }
            genrule { name: "g", out: ["g.h"] } genrule { name: "d", out: ["e/d.h"], export_include_dirs: ["e"] }""",
                            CcVariant(DEVICE))
        root = "-Iout/soong/.intermediates/system/x"
        self.assertEqual([f for f in flags.local.common if f.startswith(root)], [
            f"{root}/x/{CcVariant(DEVICE).name}/gen/proto/system/x", f"{root}/x/{CcVariant(DEVICE).name}/gen/proto",
            f"{root}/g/gen", f"{root}/d/gen/system/x/e", f"{root}/d/gen/e"])

    def test_helpers(self):
        self.assertEqual([is_third_party(p) for p in (
            "external/zlib", "system/x", "vendor/google", "vendor/x", "hardware/ril/include", "hardware/ril")],
            [True, False, True, True, False, True])
        self.assertEqual(last_unique("abcab"), ["c", "a", "b"])
        self.assertEqual(shell_escape("-include a.h"), "-include a.h")
        self.assertEqual(language("a/b.S"), "asm")
        self.assertIsNone(language("a.o"))

    def test_words(self):
        self.assertEqual(words("$ -isystem a '-DA=\"b c\"' -Wl,\\$$ORIGIN"), ["-isystem a", '-DA="b c"', "-Wl,$ORIGIN"])
        self.assertEqual(general("-Iout/soong/.intermediates/a/b/gen/aidl"), "-IGEN/aidl")
        self.assertEqual(general("-D__LIBC_API__=30"), "-D__X_API__=30")
