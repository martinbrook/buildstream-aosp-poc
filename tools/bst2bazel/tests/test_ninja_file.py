import unittest

from tools.bp2bst.elements import ninja_escape, ninja_path
from tools.bst2bazel.ninja_file import read

TEXT = """builddir = /tmp/ninja

rule run
  command = $cmd

rule cc
  command = x $flags
  rspfile_content = $flags

flags_c = -DA='$$ORIGIN' -O2

build out/a.o: cc d/a.c || out/gen/a.h
  compiler = clang
  flags = $flags_c

build out/a$ b out/c: run out/a.o | d/x$:y
  cmd = echo $$PWD = 1

build out/l: run_rsp out/a.o
  cmd = ld @out/l.rsp
  response = out/a.o
  suffix = .rsp
""".splitlines()


class NinjaFileTest(unittest.TestCase):
    def test_read(self):
        (compiled, run, linked), flags = read(TEXT)
        self.assertEqual(flags, {"c": "-DA='$ORIGIN' -O2"})
        self.assertEqual((compiled.language, compiled.compiler, compiled.outs), ("c", "clang", ["out/a.o"]))
        self.assertEqual((compiled.ins, compiled.sources), (["d/a.c", "out/gen/a.h"], ["d/a.c"]))
        self.assertEqual((run.outs, run.ins, run.sources), (["out/a b", "out/c"], ["out/a.o", "d/x:y"], ["out/a.o"]))
        self.assertEqual((run.command, run.response), ("echo $PWD = 1", None))
        self.assertEqual((linked.response, linked.response_file), ("out/a.o", "out/l.rsp"))

    def test_escapes(self):
        path, command = "out/a b$1:c", "x '$y' $(z)"
        (only,), _ = read([f"build {ninja_path(path)}: run", f"  cmd = {ninja_escape(command)}"])
        self.assertEqual((only.outs, only.ins, only.command), ([path], [], command))
