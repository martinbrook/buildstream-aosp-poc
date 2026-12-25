import os
import tempfile
import unittest

from tools.bp2bst.ninja import expand, parse_build, read

TEXT = """\
g.config.Bin = prebuilts/clang
rule g.cc.cc
    command = ${g.config.Bin}/clang $cFlags -o $out $in
# # # # # #
# Module:  libz
# Variant:
# android_shared
# Type:    cc_library
# Factory: x
# Defined: external/zlib/Android.bp:12:1

m.libz_android_shared.cFlags = -O3 $
    -DNAME=a$$b
build out/a$ b.o: g.cc.cc external/zlib/a.c | tool $
    header.h || order
    cFlags = ${m.libz_android_shared.cFlags} -Wall
    postCmd = 
build out/libz.so | out/libz.toc: g.cc.ld out/a$ b.o

# # # # # #
# Module:  other
# Variant: android_shared
# Type:    cc_library

m.other_android_shared.cFlags = -O0
build x: g.cc.cc y
    cFlags = -g
"""


class NinjaTest(unittest.TestCase):
    def test_read(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "build.ninja")
            with open(path, "w", encoding="utf-8") as f:
                f.write(TEXT)
            modules = []
            rest = read([path], {("libz", "android_shared")}, modules.append)
        self.assertEqual(rest["variables"], {"g.config.Bin": "prebuilts/clang"})
        self.assertEqual(list(rest["rules"]), ["g.cc.cc"])
        module, = modules
        self.assertEqual((module["name"], module["path"]), ("libz", "external/zlib/Android.bp:12:1"))
        compile_edge, link_edge = module["edges"]
        self.assertEqual(compile_edge, {
            "rule": "g.cc.cc", "outs": ["out/a b.o"], "ins": ["external/zlib/a.c"], "implicit": ["tool", "header.h"],
            "order_only": ["order"], "vars": {"cFlags": "${m.cFlags} -Wall", "postCmd": ""}})
        self.assertEqual(link_edge["implicit_outs"], ["out/libz.toc"])
        self.assertEqual(expand(compile_edge["vars"]["cFlags"], [("m.", module["vars"])]), "-O3 -DNAME=a$$b -Wall")

    def test_parse_build(self):
        self.assertEqual(parse_build("build a: phony")["ins"], [])


if __name__ == "__main__":
    unittest.main()
