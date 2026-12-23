"""Tests for the Android.bp parser."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from bp2bst.parser import ParseError, parse_file, parse_string
from bp2bst import ast


class TestParserBasics(unittest.TestCase):

    def test_empty_file(self):
        f = parse_string("")
        self.assertEqual(len(f.defs), 0)

    def test_comments_only(self):
        f = parse_string("// this is a comment\n/* block comment */\n")
        self.assertEqual(len(f.defs), 0)

    def test_variable_assignment(self):
        f = parse_string('my_var = ["a", "b"]')
        self.assertEqual(len(f.defs), 1)
        self.assertIsInstance(f.defs[0], ast.Assignment)
        self.assertEqual(f.defs[0].name, "my_var")
        self.assertIsInstance(f.defs[0].value, ast.ListExpr)
        self.assertEqual(len(f.defs[0].value.values), 2)

    def test_variable_plus_assign(self):
        f = parse_string('my_var = ["a"]\nmy_var += ["b"]')
        self.assertEqual(len(f.defs), 2)
        self.assertEqual(f.defs[1].assigner, "+=")

    def test_string_concat(self):
        f = parse_string('x = "hello" + " world"')
        self.assertIsInstance(f.defs[0].value, ast.OperatorExpr)
        self.assertEqual(f.defs[0].value.op, "+")

    def test_list_concat(self):
        f = parse_string('x = ["a"] + ["b"]')
        self.assertIsInstance(f.defs[0].value, ast.OperatorExpr)


class TestParserModules(unittest.TestCase):

    def test_simple_module(self):
        f = parse_string('''
            cc_library_static {
                name: "libbz",
                srcs: ["a.c", "b.c"],
            }
        ''')
        self.assertEqual(len(f.modules), 1)
        m = f.modules[0]
        self.assertEqual(m.type, "cc_library_static")
        self.assertEqual(m.name, "libbz")

    def test_nested_map(self):
        f = parse_string('''
            cc_library {
                name: "test",
                arch: {
                    arm: {
                        cflags: ["-marm"],
                    },
                    x86_64: {
                        cflags: ["-msse2"],
                    },
                },
            }
        ''')
        m = f.modules[0]
        arch = m.get("arch")
        self.assertIsInstance(arch, ast.MapExpr)
        self.assertIsNotNone(arch.get("arm"))

    def test_bool_properties(self):
        f = parse_string('''
            cc_library {
                name: "test",
                host_supported: true,
                enabled: false,
            }
        ''')
        m = f.modules[0]
        self.assertIsInstance(m.get("host_supported"), ast.BoolExpr)
        self.assertTrue(m.get("host_supported").value)
        self.assertFalse(m.get("enabled").value)

    def test_multiple_modules(self):
        f = parse_string('''
            package {
                default_applicable_licenses: ["lic"],
            }
            cc_library_static {
                name: "foo",
                srcs: ["a.c"],
            }
            cc_binary {
                name: "bar",
                srcs: ["main.c"],
            }
        ''')
        self.assertEqual(len(f.modules), 3)
        self.assertEqual(f.modules[0].type, "package")
        self.assertEqual(f.modules[1].type, "cc_library_static")
        self.assertEqual(f.modules[2].type, "cc_binary")

    def test_variable_ref_in_property(self):
        f = parse_string('''
            my_srcs = ["a.c", "b.c"]
            cc_library {
                name: "test",
                srcs: my_srcs,
            }
        ''')
        m = f.modules[0]
        srcs = m.get("srcs")
        self.assertIsInstance(srcs, ast.VariableRef)
        self.assertEqual(srcs.name, "my_srcs")

    def test_list_concat_in_property(self):
        f = parse_string('''
            base_flags = ["-Wall"]
            cc_library {
                name: "test",
                cflags: base_flags + ["-Werror"],
            }
        ''')
        m = f.modules[0]
        cflags = m.get("cflags")
        self.assertIsInstance(cflags, ast.OperatorExpr)


class TestParserSelect(unittest.TestCase):
    """select() as used in Android 17."""

    def _parse(self, expression):
        return parse_string(f"x = {expression}").assignments[0].value

    def test_single_condition(self):
        select = self._parse('select(release_flag("RELEASE_FOO"), { true: ["a"], default: unset })')
        self.assertEqual(select.conditions, [ast.SelectCondition("release_flag", ["RELEASE_FOO"])])
        patterns, value = select.cases[0]
        self.assertIs(patterns[0].value, True)
        self.assertEqual(value, ast.ListExpr([ast.StringExpr("a")]))
        patterns, value = select.cases[1]
        self.assertEqual(patterns[0].kind, "default")
        self.assertEqual(value, ast.UnsetExpr())

    def test_multiple_conditions(self):
        select = self._parse('''select((arch(), soong_config_variable("ns", "var")), {
            ("arm64", "default"): 1,
            (default, any): 2,
        })''')
        self.assertEqual([c.name for c in select.conditions], ["arch", "soong_config_variable"])
        # A quoted "default" is a value like any other
        self.assertEqual([p.kind for p in select.cases[0][0]], ["value", "value"])
        self.assertEqual([p.kind for p in select.cases[1][0]], ["default", "any"])

    def test_binding(self):
        select = self._parse('select(release_flag("F"), { any @ version: "v" + version })')
        self.assertEqual(select.cases[0][0], [ast.SelectPattern("any", binding="version")])

    def test_wrong_number_of_patterns(self):
        with self.assertRaises(ParseError):
            self._parse('select((arch(), os()), { ("arm64"): 1 })')

    def test_raw_string(self):
        self.assertEqual(self._parse('`a "b" \\n`'), ast.StringExpr('a "b" \\n'))


class TestParserRealFiles(unittest.TestCase):
    """Tests against Android.bp files of Android 17."""

    DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

    def _names(self, project):
        f = parse_file(os.path.join(self.DATA, "external", project, "Android.bp"))
        return {m.name: m.type for m in f.modules if m.name}

    def test_bzip2(self):
        modules = self._names("bzip2")
        self.assertEqual(modules["libbz"], "cc_library_static")
        self.assertEqual(modules["bzip2_c"], "cc_binary")

    def test_zlib(self):
        self.assertIn("libz", self._names("zlib"))

    def test_libffi(self):
        self.assertEqual(self._names("libffi")["ffi_header"], "genrule")

    def test_libpng(self):
        self.assertIn("libpng", self._names("libpng"))


if __name__ == "__main__":
    unittest.main()
