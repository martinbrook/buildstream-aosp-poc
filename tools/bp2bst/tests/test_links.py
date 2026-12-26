import os
import tempfile
import unittest

from tools.bp2bst.generate import Settings


class LinksTest(unittest.TestCase):

    def test_links_in_a_checkout(self):
        """A link to a directory is listed itself, and not what is in it."""
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "res", "values-a"))
            for path in ("res/values-a/x.xml", "res/y.xml"):
                with open(os.path.join(root, path), "w", encoding="utf-8"):
                    pass
            os.symlink("values-a", os.path.join(root, "res", "values-b"))
            settings = Settings(root=root)
            self.assertEqual(["res/values-b", "res/y.xml", "res/values-a/x.xml"], settings.files("res/**/*"))
            self.assertEqual({"res/values-b": "res/values-a"}, settings.links_below("res"))
