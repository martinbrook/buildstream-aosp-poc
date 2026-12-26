"""Tests for evaluating several Android.bp files together."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from bp2bst.evaluator import BuildConfig, EvalError, extract_string, extract_string_list
from bp2bst.tree import Tree


class TestTree(unittest.TestCase):

    def _load(self, files, soong_config=None):
        with tempfile.TemporaryDirectory() as root:
            for name, text in files.items():
                path = os.path.join(root, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
            return Tree.load(root, soong_config, jobs=1)

    def _strings(self, tree, name, prop, **config):
        value = tree.evaluate(tree.find(name), BuildConfig(**config)).get(prop)
        return extract_string_list(value)

    def test_inherited_variables(self):
        tree = self._load({
            "a/Android.bp": 'flags = ["-A"]\n',
            "a/b/c/Android.bp": 'more = flags + ["-C"]\ncc_library { name: "x", cflags: more }\n',
        })
        self.assertEqual(self._strings(tree, "x", "cflags"), ["-A", "-C"])

    def test_build_files(self):
        tree = self._load({
            "a/Android.bp": 'build = ["more.bp"]\ncc_library { name: "x", srcs: files }\n',
            "a/more.bp": 'files = ["x.c"]\n',
        })
        self.assertEqual(self._strings(tree, "x", "srcs"), ["x.c"])

    def test_defaults_from_another_directory(self):
        tree = self._load({
            "a/Android.bp": 'cc_defaults { name: "d", defaults: ["e"], srcs: ["d.c"] }\n'
                            'cc_defaults { name: "e", srcs: select(arch(), { "arm64": ["arm.c"], default: ["e.c"] }) }\n',
            "b/Android.bp": 'cc_library { name: "x", defaults: ["d"], srcs: ["x.c"] }\n'
                            'cc_library { name: "y", defaults: ["nowhere"] }\n',
        })
        self.assertEqual(self._strings(tree, "x", "srcs"), ["e.c", "d.c", "x.c"])
        self.assertEqual(self._strings(tree, "x", "srcs", arch="arm64"), ["arm.c", "d.c", "x.c"])
        with self.assertRaises(EvalError):
            tree.evaluate(tree.find("y"), BuildConfig())

    def test_defaults_of_aidl_interface(self):
        tree = self._load({
            "Android.bp": 'cc_defaults { name: "c", min_sdk_version: "30" }\n'
                          'aidl_interface_defaults { name: "a", imports: ["i"] }\n'
                          'aidl_interface { name: "x", defaults: ["c", "a"] }\n',
        })
        evaluated = tree.evaluate(tree.find("x_interface"), BuildConfig())
        self.assertIsNone(evaluated.get("min_sdk_version"))
        self.assertEqual(self._strings(tree, "x_interface", "imports"), ["i"])

    def test_namespaces(self):
        module = 'cc_library { name: "x", stem: "%s" }\n'
        tree = self._load({
            "Android.bp": module % "root",
            "a/Android.bp": 'soong_namespace { imports: ["b"] }\n',
            "a/lib/Android.bp": 'cc_library { name: "only_a" }\n',
            "b/Android.bp": "soong_namespace {}\n" + module % "b",
        })
        path = lambda found: found.path if found else None
        self.assertEqual(path(tree.find("x")), "")
        self.assertEqual(path(tree.find("x", "a")), "b")
        self.assertEqual(path(tree.find("only_a")), None)
        self.assertEqual(path(tree.find("//a/lib:only_a")), "a/lib")
        self.assertEqual(path(tree.find("//a:only_a")), "a/lib")
        self.assertEqual(path(tree.find("//a/other:only_a")), "a/lib")
        self.assertEqual(path(tree.find("//b:only_a")), None)
        self.assertEqual(tree.problems, [])

    def test_same_name(self):
        tree = self._load({
            "a/Android.bp": 'java_import { name: "x" }\nndk_library { name: "x" }\njava_import { name: "y" }\n',
            "b/Android.bp": 'java_library { name: "x" }\n',
            "c/Android.bp": 'java_library { name: "x" }\n',
        })
        self.assertEqual(tree.find("x").type, "java_library")
        self.assertEqual(tree.find("prebuilt_x").type, "java_import")
        self.assertEqual(tree.find("x.ndk").type, "ndk_library")
        self.assertEqual(tree.find("y").type, "java_import")
        self.assertEqual(tree.problems, ["//c:x is defined by //b:x already"])

    CONFIG_TYPES = {
        "a/Android.bp": """
            soong_config_string_variable { name: "board", values: ["one", "two-b"] }
            soong_config_module_type {
                name: "my_defaults", module_type: "cc_defaults", config_namespace: "acme",
                variables: ["board"], bool_variables: ["fast"], value_variables: ["size"],
                properties: ["cflags"],
            }
        """,
        "b/Android.bp": """
            soong_config_module_type_import { from: "a/Android.bp", module_types: ["my_defaults"] }
            my_defaults {
                name: "d",
                cflags: ["-Dalways"],
                soong_config_variables: {
                    board: { two_b: { cflags: ["-Dtwo"] }, conditions_default: { cflags: ["-Dother"] } },
                    fast: { cflags: ["-O3"], conditions_default: { cflags: ["-O1"] } },
                    size: { cflags: ["-Dsize=%s"], conditions_default: { cflags: ["-Dnosize"] } },
                },
            }
            cc_library { name: "x", defaults: ["d"] }
        """,
    }

    def test_config_module_type(self):
        tree = self._load(self.CONFIG_TYPES, {"acme": {"board": "two-b", "fast": True, "size": "4"}})
        self.assertEqual(self._strings(tree, "x", "cflags"), ["-Dalways", "-Dtwo", "-O3", "-Dsize=4"])
        self.assertEqual(tree.find("d").type, "cc_defaults")

    def test_config_module_type_default(self):
        tree = self._load(self.CONFIG_TYPES)
        self.assertEqual(self._strings(tree, "x", "cflags"), ["-Dalways", "-Dother", "-O1", "-Dnosize"])

    def test_pruned_directory(self):
        tree = self._load({
            "a/.find-ignore": "",
            "a/b/Android.bp": 'cc_library { name: "x" }\n',
            "out/Android.bp": 'cc_library { name: "x" }\n',
        })
        self.assertEqual(list(tree.all_modules()), [])


if __name__ == "__main__":
    unittest.main()
