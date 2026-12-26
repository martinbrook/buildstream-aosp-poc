"""The properties that apply to a module when built for one architecture.

Soong lets properties be set for some targets only, for example
`arch: { arm64: { srcs: [...] } }` and `target: { android: { ... } }`.
"""

from typing import TYPE_CHECKING, List, Optional, Set, Union

from . import ast
from .evaluator import extract_bool, extract_string, extract_string_list, merge

if TYPE_CHECKING:
    from .variants import Target


def _selectors(target: Union[str, "Target"]) -> List[tuple]:
    """Where to find properties for a target, or for a 64-bit Android device given by architecture.

    This is in the order in which Soong merges them: see setOSProperties() and
    getArchProperties() in build/soong/android/arch.go.
    """
    if not isinstance(target, str):
        return _target_selectors(target)
    arch = target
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


def _target_selectors(target: "Target") -> List[tuple]:
    device, linux = target.is_device, target.os not in ("windows", "darwin")
    bionic = target.os in ("android", "linux_bionic")
    libc = {"linux_glibc": "glibc", "linux_musl": "musl"}.get(target.os)
    names = [
        "host" if not device else None,
        "linux" if linux else None,
        "host_linux" if linux and not device else None,
        "bionic" if bionic else None,
        libc,
        target.os,
        "not_windows" if not device and target.os != "windows" else None,
        # All of a device that has 64-bit code
        "android64" if device else None,
    ]
    names_for_arch = [
        "linux" if linux else None,
        "bionic" if bionic else None,
        "host_linux" if linux and not device else None,
        target.os,
        libc,
    ]
    return [("target", n) for n in names if n] + [
        ("arch", target.arch),
        ("multilib", "common" if target.arch == "common" else "lib64" if target.is_64_bit else "lib32"),
    ] + [("target", f"{n}_{target.arch}") for n in names_for_arch if n] + (
        [("target", f"arm_on_{target.arch}")] if target.runs_arm else []) + (
        [("target", "native_bridge")] if target.native_bridge else [])


# Lists in which the values for an architecture or a system go before those for all: they are tagged
# "variant_prepend" in Soong
PREPENDED = {
    "device_first_generated_headers", "export_header_lib_headers", "export_include_dirs", "export_system_include_dirs",
    "generated_headers", "header_libs", "include_dirs", "local_include_dirs", "static_libs", "whole_static_libs",
}


# What the processors of an architecture variant can do, for arch: { x86_64: { ssse3: { ... } } }. This is
# androidArchFeatureMap in build/soong/android/arch_list.go
ARCH_FEATURES = {
    "silvermont": ["ssse3", "sse4", "sse4_1", "sse4_2", "aes_ni", "popcnt"],
    "armv8-a-branchprot": ["branchprot"], "armv8-2a-dotprod": ["dotprod"],
}


def _prepended(module_type: str) -> Set[str]:
    if module_type == "cc_object":
        return PREPENDED | {"shared_libs"}
    if module_type.startswith("rust_") and not module_type.startswith("rust_bindgen"):
        return PREPENDED - {"static_libs", "whole_static_libs"}
    return PREPENDED


def merge_specific(base: ast.MapExpr, specific: ast.MapExpr, prepended: Set[str]) -> ast.MapExpr:
    merged = merge(base, specific)
    properties = []
    for item in merged.properties:
        first, last = base.get(item.name), specific.get(item.name)
        value = item.value
        if isinstance(first, ast.MapExpr) and isinstance(last, ast.MapExpr) and item.name not in ("shared", "static"):
            value = merge_specific(first, last, prepended)
        elif item.name in prepended and isinstance(first, ast.ListExpr) and isinstance(last, ast.ListExpr):
            value = merge(last, first)
        properties.append(ast.Property(item.name, value))
    return ast.MapExpr(properties)


class Properties:
    """Access to the properties of a module for one architecture."""

    def __init__(self, module: ast.Module, arch: Union[str, "Target"]):
        self._target: Optional[ast.Expression] = module.get("target")
        prepended = _prepended(module.type)
        flat = ast.MapExpr(
            properties=[p for p in module.properties if p.name not in ("arch", "multilib", "target")]
        )
        variants = [] if isinstance(arch, str) else arch.variants
        features = variants + [f for v in variants for f in ARCH_FEATURES.get(v, [])]
        for group, name in _selectors(arch):
            specific = module.get(group)
            if isinstance(specific, ast.MapExpr):
                specific = specific.get(name)
                if isinstance(specific, ast.MapExpr):
                    flat = merge_specific(flat, specific, prepended)
                    for feature in features if group == "arch" else ():
                        if isinstance(specific.get(feature), ast.MapExpr):
                            flat = merge_specific(flat, specific.get(feature), prepended)
        self.map = flat

    @classmethod
    def empty(cls) -> "Properties":
        return cls.of(None)

    @classmethod
    def of(cls, value: Optional[ast.Expression]) -> "Properties":
        result = cls.__new__(cls)
        result._target = None
        result.map = value if isinstance(value, ast.MapExpr) else ast.MapExpr()
        return result

    def with_strings(self, name: str, values: List[str]) -> "Properties":
        """A copy with another list in it."""
        result = self.of(ast.MapExpr([p for p in self.map.properties if p.name != name] + [
            ast.Property(name, ast.ListExpr([ast.StringExpr(v) for v in values]))]))
        result._target = self._target
        return result

    def replaced(self, others: "Properties") -> "Properties":
        """A copy with the values of others, where they have one."""
        names = {p.name for p in others.map.properties}
        result = self.of(ast.MapExpr([p for p in self.map.properties if p.name not in names or p.name == "name"]
                                     + [p for p in others.map.properties if p.name not in ("name", "base")]))
        result._target = self._target
        return result

    def group(self, name: str) -> "Properties":
        """The properties in a map, such as those in static: { ... }."""
        return self.of(self.map.get(name))

    def target(self, name: str) -> "Properties":
        """What target: { ... } holds for a partition, which is not merged with the rest."""
        return self.of(self._target.get(name) if isinstance(self._target, ast.MapExpr) else None)

    def integer(self, name: str, default: int = 0) -> int:
        value = self.map.get(name)
        return value.value if isinstance(value, ast.IntExpr) else default

    def number(self, name: str) -> str:
        """A number as text, which is empty if there is none."""
        value = self.map.get(name)
        return str(value.value) if isinstance(value, ast.IntExpr) else ""

    def strings(self, name: str) -> List[str]:
        return extract_string_list(self.map.get(name))

    def string(self, name: str, default: str = "") -> str:
        value = extract_string(self.map.get(name))
        return default if value is None else value

    def bool(self, name: str, default: bool = False) -> bool:
        value = extract_bool(self.map.get(name))
        return default if value is None else value

    def optional_bool(self, name: str) -> Optional[bool]:
        return extract_bool(self.map.get(name))

    def names(self) -> List[str]:
        """The properties that have a value which is not empty."""
        return [p.name for p in self.map.properties if not _is_empty(p.value)]

    def maps(self, name: str) -> List["Properties"]:
        """The items of a list of maps."""
        value = self.map.get(name)
        return [self.of(v) for v in value.values] if isinstance(value, ast.ListExpr) else []

    def map_names(self, name: str) -> List[str]:
        value = self.map.get(name)
        return [p.name for p in value.properties] if isinstance(value, ast.MapExpr) else []


def _is_empty(value: ast.Expression) -> bool:
    if isinstance(value, ast.ListExpr):
        return not value.values
    if isinstance(value, ast.MapExpr):
        return all(_is_empty(p.value) for p in value.properties)
    return isinstance(value, ast.BoolExpr) and not value.value
