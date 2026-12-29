import glob
import os
import unittest

import yaml

from tools.bp2bst.parser import parse_file
from tools.bp2bst.product import VARIABLES

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


class ProductsTest(unittest.TestCase):
    """The descriptions in products/."""

    def test_products(self):
        directories = glob.glob(os.path.join(ROOT, "products", "*"))
        self.assertTrue(directories)
        for directory in directories:
            with self.subTest(directory):
                with open(os.path.join(directory, "settings.yaml"), encoding="utf-8") as f:
                    settings = yaml.safe_load(f)
                self.assertEqual(settings.keys() - {"release_config", "build_variant", "local", "patches", *VARIABLES}, set())
                names = [m.name for m in parse_file(os.path.join(directory, "images.bp")).modules]
                self.assertEqual(len(names), len(set(names)))


if __name__ == "__main__":
    unittest.main()
