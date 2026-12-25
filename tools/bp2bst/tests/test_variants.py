"""Tests for the operating systems and architectures of modules."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from bp2bst.evaluator import BuildConfig
from bp2bst.parser import parse_string
from bp2bst.tree import Tree
from bp2bst.variants import Target, base_variants

LINUX = Target("linux_glibc", "x86_64")
LINUX_32 = Target("linux_glibc", "x86", is_64_bit=False)
WINDOWS = [Target("windows", "x86", is_64_bit=False, host_cross=True), Target("windows", "x86_64", host_cross=True)]
ARM64 = Target("android", "arm64", arch_variation="arm64_armv8-a")
ARM = Target("android", "arm", is_64_bit=False)
BRIDGE = Target("android", "arm64", native_bridge=True)


class TestVariants(unittest.TestCase):

    def _variants(self, text, *targets):
        tree = Tree()
        tree.add_files({"": parse_string(text)})
        variants = base_variants(tree, next(tree.all_modules()), list(targets), BuildConfig())
        return [f"{v.os} {v.arch}".strip() for v in variants]

    def test_library(self):
        self.assertEqual(self._variants('cc_library { name: "x" }', LINUX, ARM64, ARM),
                         ["android arm64_armv8-a", "android arm"])
        self.assertEqual(self._variants('cc_library { name: "x", host_supported: true }', LINUX, LINUX_32, ARM64),
                         ["linux_glibc x86_64", "linux_glibc x86", "android arm64_armv8-a"])
        self.assertEqual(self._variants('cc_library { name: "x", device_supported: false }', LINUX, ARM64), [])

    def test_binary(self):
        self.assertEqual(self._variants('cc_binary { name: "x" }', ARM, ARM64), ["android arm64_armv8-a"])
        self.assertEqual(self._variants('cc_binary { name: "x", compile_multilib: "both" }', ARM, ARM64),
                         ["android arm64_armv8-a", "android arm"])
        self.assertEqual(self._variants('cc_binary { name: "x", compile_multilib: "prefer32" }', ARM64),
                         ["android arm64_armv8-a"])

    def test_multilib_per_os(self):
        text = """cc_library { name: "x", host_supported: true, compile_multilib: "both",
                               target: { android: { compile_multilib: "32" }, host: { compile_multilib: "64" } } }"""
        self.assertEqual(self._variants(text, LINUX, LINUX_32, ARM64, ARM), ["linux_glibc x86_64", "android arm"])

    def test_multilib_for_windows_only(self):
        text = """cc_library { name: "x", host_supported: true, compile_multilib: "both", device_supported: false,
                               target: { windows: { compile_multilib: "first" } } }"""
        self.assertEqual(self._variants(text, LINUX, LINUX_32, *WINDOWS),
                         ["linux_glibc x86_64", "linux_glibc x86", "windows x86"])

    def test_nothing_to_build_for(self):
        self.assertEqual(self._variants('cc_binary { name: "x", compile_multilib: "32" }', ARM64), ["android"])

    def test_lfi(self):
        self.assertEqual(self._variants('cc_binary { name: "x", lfi_supported: true }', ARM64),
                         ["android lfi_arm64_armv8-a", "android arm64_armv8-a"])

    def test_sdk(self):
        self.assertEqual(self._variants('sdk { name: "x", host_supported: true }', LINUX, ARM64),
                         ["linux_glibc common", "android common", "common_os"])

    def test_rust_test(self):
        self.assertEqual(self._variants('rust_test { name: "x", host_supported: true }', LINUX, LINUX_32, ARM64, ARM),
                         ["linux_glibc x86_64", "android arm64_armv8-a", "android arm"])

    def _images(self, properties, module_type="cc_library"):
        tree = Tree()
        tree.add_files({"": parse_string(f'{module_type} {{ name: "x", {properties} }}')})
        return [v.image for v in base_variants(tree, next(tree.all_modules()), [ARM64, BRIDGE], BuildConfig())]

    def test_partitions(self):
        self.assertEqual(self._images("vendor_available: true, product_available: true"), ["", "product", "vendor"])
        self.assertEqual(self._images("vendor: true, recovery_available: true"),
                         ["vendor", "recovery", "ota_recovery_ramdisk"])
        self.assertEqual(self._images("product_specific: true, vendor_available: true"), ["product", "vendor"])
        self.assertEqual(self._images('llndk: { symbol_file: "x.map.txt" }'), ["", "product", "vendor"])
        self.assertEqual(self._images("recovery: true"), ["recovery"])
        self.assertEqual(self._images("recovery_available: true, ota_recovery_ramdisk_available: false"),
                         ["", "recovery"])

    def test_native_bridge_only_for_system(self):
        self.assertEqual(self._images("native_bridge_supported: true, vendor_available: true"), ["", "", "vendor"])

    def test_partitions_of_other_types(self):
        self.assertEqual(self._images("vendor: true, ramdisk_available: true", "prebuilt_etc"), ["ramdisk", "vendor"])
        self.assertEqual(self._images("product_specific: true", "prebuilt_etc"), [""])
        self.assertEqual(self._images("recovery: true", "sh_binary"), ["recovery"])
        self.assertEqual(self._images("vendor_available: true", "cc_genrule"), ["", "vendor"])
        self.assertEqual(self._images("vendor: true", "java_library"), [""])

    def test_cross(self):
        self.assertEqual(self._variants('cc_binary_host { name: "x" }', LINUX, *WINDOWS),
                         ["linux_glibc x86_64", "windows x86"])
        self.assertEqual(self._variants('cc_binary_host { name: "x", host_cross_supported: false }', LINUX, *WINDOWS),
                         ["linux_glibc x86_64"])
        self.assertEqual(self._variants('rust_proc_macro { name: "x" }', LINUX, *WINDOWS), ["linux_glibc x86_64"])

    def test_common(self):
        self.assertEqual(self._variants('java_library { name: "x", host_supported: true }', LINUX, ARM64, ARM),
                         ["linux_glibc common", "android common"])
        self.assertEqual(self._variants('android_app { name: "x", compile_multilib: "both" }', LINUX, ARM64, ARM),
                         ["android common"])

    def test_names(self):
        self.assertEqual(Target("android", "arm64", True, "arm64_armv8-a_cortex-a53").variants, ["armv8-a", "cortex-a53"])
        self.assertEqual(Target("android", "arm64", True, "arm64").variants, [])

    def test_not_specific(self):
        self.assertEqual(self._variants('filegroup { name: "x" }', LINUX, ARM64), [""])

    def test_native_bridge(self):
        self.assertEqual(self._variants('cc_library { name: "x" }', ARM64, BRIDGE), ["android arm64_armv8-a"])
        self.assertEqual(self._variants('cc_library { name: "x", native_bridge_supported: true }', ARM64, BRIDGE),
                         ["android arm64_armv8-a", "android native_bridge_arm64"])


if __name__ == "__main__":
    unittest.main()
