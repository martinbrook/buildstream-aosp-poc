"""The properties that apply to a module when built for one architecture.

Soong lets properties be set for some targets only, for example
`arch: { arm64: { srcs: [...] } }` and `target: { android: { ... } }`.
"""

from typing import List

from . import ast
from .evaluator import extract_bool, extract_string, extract_string_list, merge


def _selectors(arch: str) -> List[tuple]:
    """Where to find properties for a 64-bit Android device.

    This is in the order in which Soong merges them: see setOSProperties() and
    getArchProperties() in build/soong/android/arch.go.
    """
    return [
        ("target", "linux"),
        ("target", "bionic"),
        ("target", "android"),
        ("target", "android64"),
        ("arch", arch),
        ("multilib", "lib64"),
        ("target", f"linux_{arch}"),
        ("target", f"bionic_{arch}"),
        ("target", f"android_{arch}"),
    ]


class Properties:
    """Access to the properties of a module for one architecture."""

    def __init__(self, module: ast.Module, arch: str):
        flat = ast.MapExpr(
            properties=[p for p in module.properties if p.name not in ("arch", "multilib", "target")]
        )
        for group, name in _selectors(arch):
            specific = module.get(group)
            if isinstance(specific, ast.MapExpr):
                specific = specific.get(name)
                if isinstance(specific, ast.MapExpr):
                    flat = merge(flat, specific)
        self.map = flat

    def strings(self, name: str) -> List[str]:
        return extract_string_list(self.map.get(name))

    def string(self, name: str, default: str = "") -> str:
        value = extract_string(self.map.get(name))
        return default if value is None else value

    def bool(self, name: str, default: bool = False) -> bool:
        value = extract_bool(self.map.get(name))
        return default if value is None else value

    def names(self) -> List[str]:
        """The properties that have a value which is not empty."""
        return [p.name for p in self.map.properties if not _is_empty(p.value)]

    def map_names(self, name: str) -> List[str]:
        value = self.map.get(name)
        return [p.name for p in value.properties] if isinstance(value, ast.MapExpr) else []


def _is_empty(value: ast.Expression) -> bool:
    if isinstance(value, ast.ListExpr):
        return not value.values
    if isinstance(value, ast.MapExpr):
        return all(_is_empty(p.value) for p in value.properties)
    return isinstance(value, ast.BoolExpr) and not value.value
