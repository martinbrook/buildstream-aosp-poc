import os
import tempfile
import unittest
import zipfile

import pytest

pytest.importorskip("buildstream")
from tools.bp2bst.check_files import compare, hash_of  # noqa: E402


class CompareTest(unittest.TestCase):

    def _compare(self, name, theirs, ours):
        """Contents are bytes, or a list of entries for an archive."""
        with tempfile.TemporaryDirectory() as root:
            paths = []
            for side, content in (("a", theirs), ("b", ours)):
                paths.append(os.path.join(root, side + name))
                if isinstance(content, bytes):
                    with open(paths[-1], "wb") as f:
                        f.write(content)
                else:
                    with zipfile.ZipFile(paths[-1], "w", zipfile.ZIP_DEFLATED) as archive:
                        for entry, data in content:
                            archive.writestr(zipfile.ZipInfo(entry), data)
            return compare(*paths, hash_of(paths[1]))

    def test_build_name(self):
        name = "same but the build's name"
        for file, theirs, ours, expected in (
                ("x.flat", b"a 2.20-eng\0", b"a 2.20-eng\0", "same"),
                ("x.flat", b"a 2.20-eng\0", b"a 2.20-bst\0", name),
                ("x.flat", b"a 2.20-eng\0", b"b 2.20-bst\0", "different"),
                ("x.flat", b"a 2.20-eng\0", b"a 2.21-bst\0", "different"),
                ("x.txt", b"a 2.20-eng\0", b"a 2.20-bst\0", "different")):
            with self.subTest(file=file, theirs=theirs, ours=ours):
                self.assertEqual(expected, self._compare(file, theirs, ours))

    def test_archive(self):
        theirs = [("a", b"2.20-eng"), ("b", b"text")]
        for ours, expected in (
                ([("a", b"2.20-bst"), ("b", b"text")], "same but the build's name"),
                ([("a", b"2.20-bst"), ("b", b"other")], "different"),
                ([("b", b"text"), ("a", b"2.20-bst")], "different"),
                ([("a", b"2.20-bst")], "different")):
            with self.subTest(ours=ours):
                self.assertEqual(expected, self._compare("x.apk", theirs, ours))
