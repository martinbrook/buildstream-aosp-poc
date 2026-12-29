"""Tests for the product settings and the names of variants."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from bp2bst.check import base_of
from bp2bst.product import from_soong_variables, load_product
from bp2bst.variants import Variant

VARIABLES = {
    "HostArch": "x86_64", "HostSecondaryArch": "x86",
    "DeviceArch": "x86_64", "DeviceArchVariant": "silvermont", "DeviceCpuVariant": "", "DeviceSecondaryArch": "",
    "NativeBridgeArch": "arm64", "NativeBridgeArchVariant": "armv8-a", "NativeBridgeCpuVariant": "generic",
    "Debuggable": True,
    "VendorVars": {"acme": {"fast": "true", "size": "0x10", "board": "one"}},
    "VendorVarTypes": {"acme": {"fast": "bool", "size": "int"}},
    "BuildFlags": {"RELEASE_A": "true", "RELEASE_B": "text", "RELEASE_C": ""},
    "BuildFlagTypes": {"RELEASE_A": "bool", "RELEASE_B": "string", "RELEASE_C": "unspecified"},
}


class TestProduct(unittest.TestCase):

    def test_variables(self):
        product = from_soong_variables(VARIABLES)
        self.assertEqual([(t.os, t.variation) for t in product.targets], [
            ("linux_glibc", "x86_64"), ("linux_glibc", "x86"),
            ("android", "x86_64_silvermont"), ("android", "native_bridge_arm64_armv8-a"),
        ])
        self.assertEqual(product.soong_config, {"acme": {"fast": True, "size": 16, "board": "one"}})
        self.assertEqual(product.config.release_flags, {"RELEASE_A": True, "RELEASE_B": "text"})
        self.assertTrue(product.config.product_variables["debuggable"])
        self.assertFalse(product.config.product_variables["eng"])

    def test_own_product(self):
        with tempfile.TemporaryDirectory() as directory:
            def write(path, text):
                os.makedirs(os.path.dirname(os.path.join(directory, path)), exist_ok=True)
                with open(os.path.join(directory, path), "w", encoding="utf-8") as f:
                    f.write(text)

            write("build/release/release_config_map.textproto", "")
            write("build/release/release_configs/r1.textproto", 'name: "r1"\n')
            write("build/release/flag_values/r1/RELEASE_A.textproto", 'name: "RELEASE_A"\nvalue: {\n  bool_value: true\n}\n')
            write("p/settings.yaml", "release_config: r1\nDeviceArch: x86_64\nDebuggable: true\n")
            product = load_product(os.path.join(directory, "p"), directory)
            self.assertEqual([t.variation for t in product.targets], ["x86_64"])
            self.assertEqual(product.config.release_flags, {"RELEASE_A": True})
            self.assertEqual((product.local, product.patches, product.settings.partition_paths), ({}, {}, {}))
            write("p/settings.yaml", "release_config: r1\nlocal: {device/x: products/p/device}\npatches: {a/b: [x.patch]}\n"
                                     "ProductPath: system/product\nOdmDlkmPath: vendor/odm_dlkm\nHasSystemOther: false\n")
            product = load_product(os.path.join(directory, "p"), directory)
            self.assertEqual(product.local, {"device/x": "products/p/device"})
            self.assertEqual(product.patches, {"a/b": ["x.patch"]})
            self.assertEqual(product.settings.partition_paths, {"product": "system/product", "odm_dlkm": "vendor/odm_dlkm"})
            self.assertFalse(product.settings.has_system_other)
            write("p/settings.yaml", "release_config: r1\nDebugable: true\n")
            with self.assertRaisesRegex(ValueError, "Debugable"):
                load_product(os.path.join(directory, "p"), directory)

    def test_variant_names(self):
        arches = ["native_bridge_arm64_armv8-a", "x86_64_silvermont", "common", "x86_64", "x86"]
        for name, expected in {
            "android_vendor_x86_64_silvermont_static_cfi": ("android", "x86_64_silvermont", "vendor"),
            "android_vendor.31_x86_64_silvermont_shared": ("android", "x86_64_silvermont", "vendor.31"),
            "android_vendor_ramdisk_x86_64_silvermont": ("android", "x86_64_silvermont", "vendor_ramdisk"),
            "android_recovery_common": ("android", "common", "recovery"),
            "android_native_bridge_arm64_armv8-a_static": ("android", "native_bridge_arm64_armv8-a"),
            "linux_glibc_x86_shared": ("linux_glibc", "x86"),
            "android_common_apex10000": ("android", "common"),
            "": ("", ""),
        }.items():
            self.assertEqual(base_of(name, arches), Variant(*expected), name)


if __name__ == "__main__":
    unittest.main()
