import unittest

from tools.bp2bst.import_product import to_blueprint
from tools.bp2bst.parser import parse_string


class ImportProductTest(unittest.TestCase):
    def test_modules(self):
        text = to_blueprint([
            {"name": "x_image", "type": "android_filesystem", "properties": {
                "Name": "x_image", "Stem": "x.img", "Partition_size": 8589934592, "Use_avb": False, "Type": "",
                "Multilib": {"Lib64": {"Deps": ["a", "b"]}, "Lib32": {"Deps": []}}, "Visibility": ["//x"],
                "Symlinks": [{"Name": "init", "Target": "/system/bin/init"}]}},
            {"name": "a", "type": "android_device", "properties": {}},
            {"name": "f", "type": "filegroup", "directory": "x/y", "properties": {"Srcs": ["a.txt", ":b"]}}])
        device, image, files = parse_string(text).modules
        self.assertEqual((device.type, image.name), ("android_device", "x_image"))
        self.assertEqual([p.name for p in image.properties],
                         ["name", "stem", "partition_size", "use_avb", "multilib", "symlinks"])
        self.assertEqual([v.value for v in files.get("srcs").values], ["x/y/a.txt", ":b"])
        self.assertEqual(image.get("partition_size").value, 8589934592)
        self.assertEqual([v.value for v in image.get("multilib").get("lib64").get("deps").values], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
