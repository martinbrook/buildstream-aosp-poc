"""Tests for the comparison with a Soong build."""

import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from compare import cli, elf

GNU = """
  Type:                              DYN (Shared object file)
  Machine:                           AArch64
  [ 1] .text             PROGBITS        0000000000004000 004000 0001a0 00  AX  0   0 16
  [12] .data             PROGBITS        0000000000008000 008000 000010 00  WA  0   0  8
  LOAD           0x000000 0x0000000000000000 0x0000000000000000 0x001000 0x001000 R   0x4000
      [Requesting program interpreter: /system/bin/linker64]
 0x0000000000000001 (NEEDED)             Shared library: [libc.so]
 0x0000000000000001 (NEEDED)             Shared library: [libdl.so]
 0x000000000000000e (SONAME)             Library soname: [libz.so]
 0x000000006ffffffb (FLAGS_1)            Flags: NOW PIE
     1: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND malloc@LIBC (2)
     2: 0000000000004000    12 FUNC    GLOBAL DEFAULT    1 inflate
     3: 0000000000004010    12 FUNC    WEAK   DEFAULT [VARIANT_PCS]    1 deflate
     4: 0000000000004020    12 FUNC    LOCAL  DEFAULT    1 hidden
"""

LLVM = """
  Type:                              DYN (Shared object file)
  0x0000000000000001 (NEEDED)       Shared library: [libc.so]
  0x000000000000000e (SONAME)       Library soname: [libz.so]
  0x000000006ffffffb (FLAGS_1)      NOW
"""


class TestElf(unittest.TestCase):

    def test_gnu(self):
        result = elf.parse(GNU)
        self.assertEqual((result.type, result.machine), ("DYN", "AArch64"))
        self.assertEqual(result.interpreter, "/system/bin/linker64")
        self.assertEqual(result.needed, ["libc.so", "libdl.so"])
        self.assertEqual(result.soname, "libz.so")
        self.assertEqual(result.flags, {"FLAGS_1:NOW", "FLAGS_1:PIE"})
        self.assertEqual(result.load_alignment, {0x4000})
        self.assertEqual(result.sections, {".text": 0x1A0, ".data": 0x10})
        self.assertEqual(result.imports, {("malloc@LIBC", "GLOBAL")})
        self.assertEqual(result.exports, {("inflate", "FUNC", "GLOBAL"), ("deflate", "FUNC", "WEAK")})

    def test_llvm(self):
        result = elf.parse(LLVM)
        self.assertEqual((result.needed, result.soname, result.flags), (["libc.so"], "libz.so", {"FLAGS_1:NOW"}))

    def test_differences(self):
        changed = GNU.replace("libdl.so", "libm.so").replace("GLOBAL DEFAULT    1 inflate", "GLOBAL DEFAULT    1 inflate2")
        differences, notes = cli.compare_elf(elf.parse(GNU), elf.parse(changed.replace("0001a0", "0001b0")))
        self.assertEqual(differences, [
            "needed: libc.so, libdl.so -> libc.so, libm.so",
            "exports: 1 missing: inflate FUNC GLOBAL",
            "exports: 1 extra: inflate2 FUNC GLOBAL",
        ])
        self.assertEqual(notes, [".text: 416 -> 432"])


class TestTrees(unittest.TestCase):

    def setUp(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        self.dir = tmpdir.name

    def _write(self, path, text):
        path = os.path.join(self.dir, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def _run(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = cli.main([os.path.join(self.dir, "ref"), os.path.join(self.dir, "ours")])
        return status, output.getvalue()

    def test_moved_file(self):
        self._write("ref/system/lib64/a", "a")
        self._write("ref/symbols/system/lib64/a", "with symbols")
        self._write("ours/system/lib64/vndk/a", "a")
        status, output = self._run()
        self.assertEqual(status, 0)
        self.assertIn("(reference: system/lib64/a)", output)
        self.assertIn("1 identical, 0 equivalent, 0 different, 0 missing", output)

    def test_problems(self):
        self._write("ref/x/b", "b")
        self._write("ref/y/b", "b")
        self._write("ref/c", "c")
        self._write("ours/b", "b")
        self._write("ours/c", "changed")
        self._write("ours/d", "d")
        status, output = self._run()
        self.assertEqual(status, 1)
        self.assertIn("several files with this name: x/b, y/b", output)
        self.assertIn("0 identical, 0 equivalent, 1 different, 2 missing", output)


if __name__ == "__main__":
    unittest.main()
