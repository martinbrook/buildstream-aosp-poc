"""Tests for the full converter pipeline."""

import os
import sys
import tempfile
import unittest

import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from bp2bst.converter import Converter, Project

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
REF = "0123456789abcdef0123456789abcdef01234567"


def convert(projects, **flags):
    converter = Converter("android-17.0.0_r2", ["x86_64", "arm64"], flags)
    result = converter.convert(projects)
    return converter, result, {e.module: e for e in result.elements}


class TestConverterRealFiles(unittest.TestCase):
    """Conversion of Android.bp files of Android 17."""

    def _convert(self, *paths, **flags):
        projects = [Project(path, os.path.join(DATA, path), REF) for path in paths]
        return convert(projects, **flags)

    def test_bzip2_in_c(self):
        _, _, elements = self._convert("external/bzip2")
        self.assertEqual(set(elements), {"libbz", "bzip2_c"})

        libbz = elements["libbz"].variables
        self.assertEqual(libbz["build-type"], "static")
        self.assertIn("blocksort.c", libbz["srcs"])
        self.assertEqual(libbz["stl"], "none")

        bzip2 = elements["bzip2_c"]
        self.assertEqual(bzip2.variables["module-name"], "bzip2")
        self.assertEqual(bzip2.build_depends, ["external/bzip2/libbz.bst"])
        self.assertEqual(bzip2.variables["static-libs"], ["libbz"])
        self.assertEqual(bzip2.variables["lib-include-dirs"], ["libbz/."])

    def test_bzip2_in_rust(self):
        """As in Android 17, where the C library goes by another name."""
        _, result, elements = self._convert(
            "external/bzip2", RELEASE_USE_RUST_BZIP2=True, RELEASE_USE_RUST_BZIP2_CLI=True
        )
        self.assertEqual(set(elements), {"libbz_cc"})
        self.assertIn("liblibbz2_rs_sys_static", result.skipped["libbz"])
        self.assertIn("not enabled", result.skipped["bzip2_c"])

    def test_zlib(self):
        _, result, elements = self._convert("external/zlib")
        libz = elements["libz"]
        self.assertEqual(libz.variables["build-type"], "library")
        self.assertIn("-DCRC32_SIMD_SSE42_PCLMUL", libz.arch_variables["x86_64"]["cflags"])
        # From target.linux_x86_64
        self.assertIn("-DX86_NOT_WINDOWS", libz.arch_variables["x86_64"]["cflags"])
        self.assertIn("-DCRC32_ARMV8_CRC32", libz.arch_variables["arm64"]["cflags"])
        self.assertIn("-DARMV8_OS_LINUX", libz.arch_variables["arm64"]["cflags"])

        self.assertEqual(elements["zlib_bench"].depends, ["external/zlib/libz.bst"])
        self.assertIn(
            "libz: the defaults bug_24465209_workaround are not in any of the projects",
            result.warnings,
        )

    def test_libpng(self):
        converter, _, elements = self._convert("external/zlib", "external/libpng")
        libpng = elements["libpng"]
        self.assertEqual(libpng.depends, ["external/zlib/libz.bst"])
        self.assertEqual(libpng.arch_variables["arm64"]["srcs"], ["*.c", "arm/*"])

        element = yaml.safe_load(converter.format(libpng))
        self.assertEqual(element["kind"], "aosp_cc")
        self.assertEqual(element["sources"][0]["ref"], REF)
        self.assertEqual(element["variables"]["shared-libs"], "libz")
        conditions = [next(iter(c)) for c in element["variables"]["(?)"]]
        self.assertEqual(conditions, ['target_arch == "x86_64"', 'target_arch == "arm64"'])

    def test_missing_dependency(self):
        _, result, _ = self._convert("external/libpng")
        self.assertIn("libz", result.skipped["libpng"])

    def test_generated_headers(self):
        converter, _, elements = self._convert("external/libffi")
        element = yaml.safe_load(converter.format(elements["libffi"]))
        self.assertEqual(
            element["config"]["configure-commands"],
            ["mkdir -p _gen/ffi_header\n"
             "./gen_ffi_header.sh < include/ffi.h.in > _gen/ffi_header/ffi_gen.h\n"],
        )


class TestConverter(unittest.TestCase):

    def _convert(self, text):
        with tempfile.TemporaryDirectory() as directory:
            with open(os.path.join(directory, "Android.bp"), "w", encoding="utf-8") as f:
                f.write(text)
            return convert([Project("system/test", directory, REF)])

    def test_flags_are_quoted(self):
        converter, _, elements = self._convert(
            r'''cc_library { name: "lib", srcs: ["a.c"], cflags: ["-DA=\"b\"", "-include stdio.h"] }'''
        )
        self.assertEqual(elements["lib"].variables["cflags"], ["'-DA=\"b\"'", "-include stdio.h"])
        element = yaml.safe_load(converter.format(elements["lib"]))
        self.assertEqual(element["variables"]["cflags"], "'-DA=\"b\"' -include stdio.h")

    def test_only_external_is_external(self):
        _, _, elements = self._convert('cc_library { name: "lib", srcs: ["a.c"] }')
        self.assertEqual(elements["lib"].variables["external"], "false")

    def test_language_standards(self):
        _, _, elements = self._convert('''cc_library {
            name: "lib", srcs: ["a.c"], c_std: "gnu11", cpp_std: "experimental", gnu_extensions: false,
        }''')
        self.assertEqual(elements["lib"].variables["c-std"], "c11")
        self.assertEqual(elements["lib"].variables["cpp-std"], "c++2c")

    def test_skipped(self):
        _, result, elements = self._convert('''
            cc_library { name: "off", enabled: false }
            cc_library { name: "aidl", srcs: ["a.cpp"], aidl: { include_dirs: ["x"] } }
            cc_library { name: "group", srcs: [":files"] }
            cc_library { name: "loop1", shared_libs: ["loop2"] }
            cc_library { name: "loop2", shared_libs: ["loop1"] }
            cc_library { name: "variants", static: { srcs: ["a.c"] } }
            cc_library { name: "arch", target: { android_arm64: { shared_libs: ["ok"] } } }
            cc_library { name: "bad", srcs: undefined }
            rust_library { name: "rust" }
            cc_library { name: "ok", srcs: ["a.c"], shared_libs: ["libc"] }
        ''')
        self.assertEqual(set(elements), {"ok"})
        self.assertEqual(result.skipped["aidl"], "uses AIDL")
        self.assertIn("itself", result.skipped["loop1"])
        self.assertIn("some architectures", result.skipped["arch"])
        self.assertIn("Undefined variable", result.skipped["bad"])


if __name__ == "__main__":
    unittest.main()
