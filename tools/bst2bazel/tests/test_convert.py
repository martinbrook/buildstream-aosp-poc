import json
import os
import subprocess
import tempfile
import unittest

from tools.bst2bazel.convert import Converter
from tools.bst2bazel.sources import Sources

TOP = "out/soong/.intermediates"


def git(directory, *arguments):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", directory, *arguments],
                          check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


class ConvertTest(unittest.TestCase):
    """A library with a generated header, and a program that links it, as elements."""

    FILES = {"a.c": "", "inc/a.h": "", "real/b.h": "", "link": "->real", "gone": "->nowhere", "x.asm": "", "y.asm": "", "BUILD": "x", "lost": "->lost"}
    ELEMENTS = {
        "android-tools/base.bst": "kind: stack\n",
        "android/headers/d/inc.bst": "kind: import\nsources:\n- kind: aosp_tree\n  directory: aosp\n  headers: [d/inc]\n",
        "android/modules/gen.bst": f"""kind: aosp_ninja
build-depends: [android-tools/base.bst]
config: {{ninja-file: gen.ninja, output: {TOP}/gen}}
""",
        "android/modules/gen.ninja": f"""
build {TOP}/gen/inc/g.h: run
  cmd = echo > {TOP}/gen/inc/g.h

build {TOP}/gen/other: run
  cmd = echo > {TOP}/gen/other

build {TOP}/gen/mod.rs {TOP}/gen/part.rs: run
  cmd = echo > {TOP}/gen/mod.rs; echo > {TOP}/gen/part.rs
""",
        "android/modules/gen/inner.bst": f"""kind: aosp_ninja
build-depends: [android-tools/base.bst]
config:
  ninja-file: inner.ninja
  output: {TOP}/gen/inner
  installs: {{out/host/linux-x86/bin/t: {TOP}/gen/inner/t}}
""",
        "android/modules/gen/inner.ninja": f"""
build {TOP}/gen/inner/t: run
  cmd = echo > {TOP}/gen/inner/t
""",
        "android/modules/lib.bst": f"""kind: aosp_ninja
build-depends: [android-tools/base.bst, android/headers/d/inc.bst, android/modules/gen.bst, android/modules/gen/inner.bst]
sources:
- kind: aosp_tree
  files: [d/a.c, d/x.asm, d/y.asm, d/inc/a.h, d/link, d/real, d/gone, d/lost]
config: {{ninja-file: lib.ninja, output: {TOP}/lib}}
""",
        "android/modules/lib.ninja": f"""
flags_c = -Id/inc -I{TOP}/gen/inc

build {TOP}/lib/a.o: cc d/a.c
  compiler = clang
  flags = $flags_c

build {TOP}/lib/lib.so: run {TOP}/lib/a.o
  cmd = out/host/linux-x86/bin/t --script={TOP}/gen/other {TOP}/lib/a.o

build {TOP}/lib/x.o: run d/x.asm d/inc/a.h
  cmd = yasm d/x.asm

build {TOP}/lib/y.o: run d/y.asm
  cmd = yasm d/y.asm

build {TOP}/lib/crate.rlib: run {TOP}/gen/mod.rs
  cmd = out/host/linux-x86/bin/t {TOP}/gen/mod.rs
""",
    }

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = temporary.name
        repo = os.path.join(self.root, "git")
        for directory, files in ((repo, self.FILES), (os.path.join(self.root, "elements"), self.ELEMENTS)):
            for name, content in files.items():
                path = os.path.join(directory, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                if content.startswith("->"):
                    os.symlink(content[2:], path)
                else:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(content)
        git(repo, "init", "--quiet")
        git(repo, "config", "uploadpack.allowAnySHA1InWant", "true")
        git(repo, "config", "uploadpack.allowFilter", "true")
        git(repo, "add", "--all")
        git(repo, "commit", "--quiet", "--message=x")
        manifest = os.path.join(self.root, "manifest.json")
        with open(manifest, "w", encoding="utf-8") as f:
            json.dump({"d": ["git", git(repo, "rev-parse", "HEAD")]}, f)
        self.sources = Sources(manifest, os.path.join(self.root, "cache"), f"file://{self.root}/")
        self.converter = Converter([self.root], self.sources)
        self.converter.load(["android/modules/lib.bst"])
        self.converter.convert(["android/modules/lib.bst"])

    def attributes(self, package, rule="variant"):
        """The attributes of the targets in a package, by name."""
        result = {}
        rules = {name: lambda name, _rule=name, **values: result.update({name: values} if _rule == rule else {})
                 for name in ("variant", "place", "filegroup")}
        exec("\n".join(self.converter.packages[package]), {**rules})  # pylint: disable=exec-used
        return result

    def test_inputs(self):
        library = self.attributes(f"{TOP}/lib")["variant"]
        compiled, linked, assembled, _, crate = map(json.loads, library["steps"])
        srcs = library["srcs"]
        # The generated header is not listed by the element, and the file next to it is not needed
        self.assertEqual({srcs[i] for i in library["included"]}, {
            f"//{TOP}/gen:inc/g.h", *(f"@aosp//d:{name}" for name in ("a.c", "real/b.h", "inc/a.h", "x.asm", "y.asm"))})
        self.assertEqual([srcs[i] for i in compiled["i"]], ["@aosp//d:a.c"])
        self.assertEqual(library["headers"], ["//groups/android/headers/d/inc:files"])
        self.assertIn(f"//{TOP}/gen:other", [srcs[i] for i in linked["i"]])
        self.assertEqual(linked["m"], [0])
        self.assertLessEqual({"@aosp//d:x.asm", "@aosp//d:y.asm"}, {srcs[i] for i in assembled["i"]})
        self.assertEqual(assembled["h"], [0])
        self.assertNotIn("h", linked)
        self.assertLessEqual({f"//{TOP}/gen:mod.rs", f"//{TOP}/gen:part.rs"}, {srcs[i] for i in crate["i"]})
        self.assertEqual(library["tools"], ["//out/host/linux-x86:bin/t"])
        self.assertFalse(self.converter.missing)

    def test_links(self):
        library = self.attributes(f"{TOP}/lib")["variant"]
        self.assertEqual(library["links"], {"d/link": "real"})
        self.assertFalse([s for s in library["srcs"] if "gone" in s or "lost" in s])

    def test_packages(self):
        """A variant below the directory of another is in its package, as its files would be hidden otherwise."""
        self.assertNotIn(f"{TOP}/gen/inner", self.converter.packages)
        self.assertEqual(set(self.attributes(f"{TOP}/gen")), {"variant", "variant/inner"})
        self.assertEqual(self.attributes("out/host/linux-x86", "place")["bin/t.place"]["src"], f"//{TOP}/gen:inner/t")

    def test_tree(self):
        tree = os.path.join(self.root, "tree")
        self.assertEqual(self.sources.write(tree), 8)
        self.assertEqual(os.readlink(os.path.join(tree, "d/link")), "real")
        self.assertFalse(os.path.exists(os.path.join(tree, "d/BUILD")))
        self.assertEqual(self.sources.write(tree), 0)


if __name__ == "__main__":
    unittest.main()
