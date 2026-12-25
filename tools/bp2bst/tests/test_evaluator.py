"""Tests for the evaluator."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from bp2bst.parser import parse_string
from bp2bst.evaluator import BuildConfig, EvalError, Evaluator, extract_string_list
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
