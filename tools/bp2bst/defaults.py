"""cc_defaults inheritance resolution for Android.bp modules.

Modules reference `defaults: ["name1", "name2"]` to inherit properties. As in
applyDefaults() of build/soong/android/defaults.go, the defaults are visited
depth first and each is *prepended* to what the module has by then. So for
strings and booleans the module wins, followed by the defaults that are listed
first, while lists end up in the reverse order: name2, name1, module.
"""

from typing import Dict, List, Tuple

from . import ast
from .evaluator import extract_string_list, merge


class DefaultsResolver:
    """Resolves defaults inheritance chains."""

    def __init__(self):
        # name -> Module for all defaults modules
        self.defaults_registry: Dict[str, ast.Module] = {}

    def register_defaults(self, modules: List[ast.Module]):
        """Register all defaults modules from a parsed file."""
        for module in modules:
            if module.type.endswith("_defaults") and module.name:
                self.defaults_registry[module.name] = module

    def resolve(self, module: ast.Module) -> ast.Module:
        """Resolve defaults for a module, returning a new module with merged properties."""
        return self.resolve_with_unknown(module)[0]

    def resolve_with_unknown(self, module: ast.Module) -> Tuple[ast.Module, List[str]]:
        """Like resolve(), and also returns the names of defaults that are not known."""
        found: List[ast.Module] = []
        unknown: List[str] = []
        self._collect_defaults(module, found, unknown)

        merged = ast.MapExpr(properties=_inheritable(module))
        for defaults in found:
            merged = merge(ast.MapExpr(properties=_inheritable(defaults)), merged)

        name = [p for p in module.properties if p.name == "name"]
        return ast.Module(type=module.type, properties=name + merged.properties), unknown

    def _collect_defaults(self, module: ast.Module, found: list, unknown: list):
        for name in extract_string_list(module.get("defaults")):
            defaults = self.defaults_registry.get(name)
            if defaults is None:
                if name not in unknown:
                    unknown.append(name)
            elif defaults not in found:
                found.append(defaults)
                self._collect_defaults(defaults, found, unknown)


def _inheritable(module: ast.Module) -> list:
    return [p for p in module.properties if p.name not in ("name", "defaults")]
