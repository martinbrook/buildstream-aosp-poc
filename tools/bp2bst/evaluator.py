"""Evaluation of Android.bp expressions for one build configuration.

Resolves variable references and select() expressions, and evaluates + for
lists, strings, integers and maps.
"""

from dataclasses import dataclass, field
from typing import Dict, Optional, Union

from . import ast


class EvalError(Exception):
    pass


@dataclass
class BuildConfig:
    """What select() conditions are evaluated against."""

    arch: str = "x86_64"
    os: str = "android"
    release_flags: Dict[str, Union[str, bool]] = field(default_factory=dict)
    # namespace -> name -> value. The product makefiles set these
    soong_config: Dict[str, Dict[str, Union[str, bool, int]]] = field(default_factory=dict)
    # As for an "userdebug" build
    product_variables: Dict[str, Union[str, bool]] = field(
        default_factory=lambda: {
            "build_from_text_stub": False,
            "debuggable": True,
            "eng": False,
            "use_debug_art": False,
            "selinux_ignore_neverallows": False,
            "unbundled_build": False,
            "always_use_prebuilt_sdks": False,
        }
    )

    def condition_value(self, condition: ast.SelectCondition) -> Union[str, bool, int, None]:
        """The value of a select() condition, None if it is undefined.

        See EvaluateConfiguration() in build/soong/android/module.go.
        """
        if condition.name == "arch":
            return self.arch
        if condition.name == "os":
            return self.os
        if condition.name == "release_flag":
            return self.release_flags.get(condition.args[0])
        if condition.name == "product_variable":
            if condition.args[0] in self.product_variables:
                return self.product_variables[condition.args[0]]
            if condition.args[0] == "device_primary_arch":
                return self.arch
        if condition.name == "soong_config_variable":
            namespace, name = condition.args
            return self.soong_config.get(namespace, {}).get(name)
        raise EvalError(f"Unknown select condition: {condition}")


class Evaluator:
    """Evaluates Blueprint AST expressions given a variable scope."""

    def __init__(self, variables: Optional[Dict[str, ast.Expression]] = None,
                 config: Optional[BuildConfig] = None):
        self.variables: Dict[str, ast.Expression] = dict(variables or {})
        self.config = config or BuildConfig()

    def add_file_variables(self, file: ast.File):
        """Register all top-level assignments from a file."""
        for defn in file.defs:
            if isinstance(defn, ast.Assignment):
                existing = self.variables.get(defn.name)
                if defn.assigner == "+=" and existing is not None:
                    self.variables[defn.name] = ast.OperatorExpr(
                        left=existing, op="+", right=defn.value
                    )
                else:
                    self.variables[defn.name] = defn.value

    def evaluate(self, expr: ast.Expression) -> ast.Expression:
        """Recursively evaluate an expression to a concrete value.

        The result is an UnsetExpr where a select() leaves a property unset.
        """
        if isinstance(expr, ast.VariableRef):
            if expr.name not in self.variables:
                raise EvalError(f"Undefined variable: {expr.name}")
            return self.evaluate(self.variables[expr.name])

        if isinstance(expr, ast.OperatorExpr):
            return self._add(self.evaluate(expr.left), self.evaluate(expr.right))

        if isinstance(expr, ast.ListExpr):
            return ast.ListExpr(values=[self.evaluate(v) for v in expr.values])

        if isinstance(expr, ast.MapExpr):
            return ast.MapExpr(properties=self._evaluate_properties(expr.properties))

        if isinstance(expr, ast.SelectExpr):
            return self._select(expr)

        return expr

    def evaluate_module(self, module: ast.Module) -> ast.Module:
        """Evaluate all property values in a module."""
        return ast.Module(
            type=module.type,
            properties=self._evaluate_properties(module.properties),
        )

    def _evaluate_properties(self, properties: list) -> list:
        evaluated = [
            ast.Property(name=p.name, value=self.evaluate(p.value)) for p in properties
        ]
        return [p for p in evaluated if not isinstance(p.value, ast.UnsetExpr)]

    def _add(self, left: ast.Expression, right: ast.Expression) -> ast.Expression:
        if isinstance(left, ast.UnsetExpr):
            return right
        if isinstance(right, ast.UnsetExpr):
            return left
        if type(left) is type(right):
            if isinstance(left, ast.ListExpr):
                return ast.ListExpr(values=left.values + right.values)
            if isinstance(left, (ast.StringExpr, ast.IntExpr)):
                return type(left)(value=left.value + right.value)
            if isinstance(left, ast.MapExpr):
                return merge(left, right)
        raise EvalError(f"Cannot add {left} and {right}")

    def _select(self, expr: ast.SelectExpr) -> ast.Expression:
        values = [self.config.condition_value(c) for c in expr.conditions]
        for patterns, result in expr.cases:
            if all(_matches(p, v) for p, v in zip(patterns, values)):
                bindings = {
                    p.binding: _to_expression(v)
                    for p, v in zip(patterns, values) if p.binding
                }
                scope = Evaluator({**self.variables, **bindings}, self.config)
                return scope.evaluate(result)
        raise EvalError(f"No branch of {expr} matches {values}")


def _matches(pattern: ast.SelectPattern, value) -> bool:
    if pattern.kind == "default":
        return True
    if pattern.kind == "any":
        return value is not None
    # Unlike Python, Blueprint does not consider true and 1 to be equal
    return type(pattern.value) is type(value) and pattern.value == value


def _to_expression(value) -> ast.Expression:
    if isinstance(value, bool):
        return ast.BoolExpr(value)
    if isinstance(value, int):
        return ast.IntExpr(value)
    if isinstance(value, list):
        return ast.ListExpr([ast.StringExpr(v) for v in value])
    return ast.StringExpr(value)


def merge(base: ast.Expression, overlay: ast.Expression) -> ast.Expression:
    """Append a property value to another, as Soong does.

    Lists are concatenated and maps merged. Otherwise the overlay wins.
    """
    if isinstance(base, ast.ListExpr) and isinstance(overlay, ast.ListExpr):
        return ast.ListExpr(values=base.values + overlay.values)

    if isinstance(base, ast.MapExpr) and isinstance(overlay, ast.MapExpr):
        merged = {p.name: p.value for p in base.properties}
        for prop in overlay.properties:
            if prop.name in merged:
                merged[prop.name] = merge(merged[prop.name], prop.value)
            else:
                merged[prop.name] = prop.value
        return ast.MapExpr(
            properties=[ast.Property(name=k, value=v) for k, v in merged.items()]
        )

    return overlay


def extract_string(expr: ast.Expression) -> Optional[str]:
    """Extract a string value from an expression, or None."""
    if isinstance(expr, ast.StringExpr):
        return expr.value
    return None


def extract_string_list(expr: ast.Expression) -> list:
    """Extract a list of strings from a list expression."""
    if isinstance(expr, ast.ListExpr):
        return [v.value for v in expr.values if isinstance(v, ast.StringExpr)]
    return []


def extract_bool(expr: ast.Expression) -> Optional[bool]:
    """Extract a boolean value from an expression, or None."""
    if isinstance(expr, ast.BoolExpr):
        return expr.value
    return None
