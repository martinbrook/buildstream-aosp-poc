"""Tests for the evaluator and defaults resolver."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from bp2bst.parser import parse_string
from bp2bst.evaluator import BuildConfig, EvalError, Evaluator, extract_string_list
from bp2bst.defaults import DefaultsResolver
from bp2bst import ast


class TestEvaluator(unittest.TestCase):

    def test_resolve_variable(self):
        f = parse_string('my_flags = ["-Wall", "-Werror"]')
        ev = Evaluator()
        ev.add_file_variables(f)
        result = ev.evaluate(ast.VariableRef(name="my_flags"))
        self.assertIsInstance(result, ast.ListExpr)
        self.assertEqual(len(result.values), 2)

    def test_list_concat(self):
        f = parse_string('a = ["x"]\nb = a + ["y"]')
        ev = Evaluator()
        ev.add_file_variables(f)
        result = ev.evaluate(ast.VariableRef(name="b"))
        self.assertIsInstance(result, ast.ListExpr)
        strings = extract_string_list(result)
        self.assertEqual(strings, ["x", "y"])

    def test_plus_assign(self):
        f = parse_string('a = ["x"]\na += ["y"]')
        ev = Evaluator()
        ev.add_file_variables(f)
        result = ev.evaluate(ast.VariableRef(name="a"))
        strings = extract_string_list(result)
        self.assertEqual(strings, ["x", "y"])

    def test_chained_variable_refs(self):
        f = parse_string('''
            base = ["-O2"]
            extended = base + ["-Wall"]
        ''')
        ev = Evaluator()
        ev.add_file_variables(f)
        result = ev.evaluate(ast.VariableRef(name="extended"))
        strings = extract_string_list(result)
        self.assertEqual(strings, ["-O2", "-Wall"])


class TestDefaultsResolver(unittest.TestCase):

    def test_simple_defaults(self):
        f = parse_string('''
            cc_defaults {
                name: "my_defaults",
                cflags: ["-Wall"],
                srcs: ["a.c"],
            }
            cc_library {
                name: "mylib",
                defaults: ["my_defaults"],
                srcs: ["b.c"],
            }
        ''')
        ev = Evaluator()
        ev.add_file_variables(f)
        modules = [ev.evaluate_module(m) for m in f.modules]

        dr = DefaultsResolver()
        dr.register_defaults(modules)

        mylib = modules[1]
        resolved = dr.resolve(mylib)

        self.assertEqual(resolved.name, "mylib")
        cflags = extract_string_list(resolved.get("cflags"))
        self.assertEqual(cflags, ["-Wall"])

        # srcs should be concatenated: defaults + module
        srcs = extract_string_list(resolved.get("srcs"))
        self.assertEqual(srcs, ["a.c", "b.c"])

    def test_chained_defaults(self):
        f = parse_string('''
            cc_defaults {
                name: "base_defaults",
                cflags: ["-O2"],
            }
            cc_defaults {
                name: "extra_defaults",
                defaults: ["base_defaults"],
                cflags: ["-Wall"],
            }
            cc_library {
                name: "mylib",
                defaults: ["extra_defaults"],
            }
        ''')
        ev = Evaluator()
        ev.add_file_variables(f)
        modules = [ev.evaluate_module(m) for m in f.modules]

        dr = DefaultsResolver()
        dr.register_defaults(modules)

        mylib = modules[2]
        resolved = dr.resolve(mylib)

        cflags = extract_string_list(resolved.get("cflags"))
        # base_defaults then extra_defaults -> concat
        self.assertEqual(cflags, ["-O2", "-Wall"])

    def test_map_merge(self):
        f = parse_string('''
            cc_defaults {
                name: "my_defaults",
                arch: {
                    arm: {
                        cflags: ["-marm"],
                    },
                },
            }
            cc_library {
                name: "mylib",
                defaults: ["my_defaults"],
                arch: {
                    x86: {
                        cflags: ["-msse"],
                    },
                },
            }
        ''')
        ev = Evaluator()
        ev.add_file_variables(f)
        modules = [ev.evaluate_module(m) for m in f.modules]

        dr = DefaultsResolver()
        dr.register_defaults(modules)

        mylib = modules[1]
        resolved = dr.resolve(mylib)

        arch = resolved.get("arch")
        self.assertIsNotNone(arch)
        # Should have both arm and x86
        arm = arch.get("arm")
        x86 = arch.get("x86")
        self.assertIsNotNone(arm, "arm arch should be present from defaults")
        self.assertIsNotNone(x86, "x86 arch should be present from module")


    def test_precedence(self):
        """See applyDefaults() in build/soong/android/defaults.go."""
        f = parse_string('''
            cc_defaults { name: "a", stl: "a", cflags: ["-Da"], c_std: "a" }
            cc_defaults { name: "b", stl: "b", cflags: ["-Db"], cpp_std: "b" }
            cc_library { name: "lib", defaults: ["a", "b"], cflags: ["-Dlib"], c_std: "lib" }
        ''')
        dr = DefaultsResolver()
        dr.register_defaults(f.modules)
        resolved = dr.resolve(f.modules[2])

        self.assertEqual(extract_string_list(resolved.get("cflags")), ["-Db", "-Da", "-Dlib"])
        self.assertEqual(resolved.get("stl").value, "a")
        self.assertEqual(resolved.get("c_std").value, "lib")
        self.assertEqual(resolved.get("cpp_std").value, "b")

    def test_unknown_defaults(self):
        f = parse_string('cc_library { name: "lib", defaults: ["elsewhere"] }')
        self.assertEqual(DefaultsResolver().resolve_with_unknown(f.modules[0])[1], ["elsewhere"])


class TestSelect(unittest.TestCase):

    def _evaluate(self, expression, **config):
        evaluator = Evaluator(config=BuildConfig(**config))
        return evaluator.evaluate(parse_string(f"x = {expression}").assignments[0].value)

    def test_release_flag(self):
        expression = 'select(release_flag("F"), { true: "yes", "x": "text", default: "no" })'
        for value, expected in ((True, "yes"), ("x", "text"), (False, "no"), ("true", "no")):
            self.assertEqual(self._evaluate(expression, release_flags={"F": value}).value, expected)
        self.assertEqual(self._evaluate(expression).value, "no")

    def test_any_needs_a_value(self):
        expression = 'select(release_flag("F"), { any @ v: "is " + v, default: "undefined" })'
        self.assertEqual(self._evaluate(expression, release_flags={"F": "x"}).value, "is x")
        self.assertEqual(self._evaluate(expression).value, "undefined")

    def test_multiple_conditions(self):
        expression = '''["a"] + select((os(), arch()), {
            ("android", "arm64"): ["b"],
            (default, default): unset,
        })'''
        self.assertEqual(extract_string_list(self._evaluate(expression, arch="arm64")), ["a", "b"])
        self.assertEqual(extract_string_list(self._evaluate(expression, arch="x86_64")), ["a"])

    def test_unset_property(self):
        f = parse_string('cc_library { name: "lib", stl: select(arch(), { default: unset }) }')
        self.assertIsNone(Evaluator().evaluate_module(f.modules[0]).get("stl"))

    def test_no_match(self):
        with self.assertRaises(EvalError):
            self._evaluate('select(arch(), { "riscv64": "a" })')


if __name__ == "__main__":
    unittest.main()
