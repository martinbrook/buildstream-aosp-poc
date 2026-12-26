"""Build flags of an Android release configuration.

Many modules select() on flags like release_flag("RELEASE_USE_RUST_BZIP2").
The values are in build/release, which has for each configuration, such as
"cp4a", a file release_configs/cp4a.textproto naming the configurations that
it inherits from, and a directory flag_values/cp4a with its own values.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Set, Union

Value = Union[str, bool]

_STRING_FIELD = r'^\s*%s\s*:\s*"([^"]*)"'
_WORKFLOWS = ["", "LAUNCH", "PREBUILT", "MANUAL", "MANUAL_NO_INHERIT", "MANUAL_BUILD_VARIANT", "MANUAL_BUILD_VARIANT_PLUS"]
_VALUE_SETS = {  # which no file declares, see release_configs.go
    "name": "RELEASE_ACONFIG_VALUE_SETS", "namespace": "build",
    "description": "Aconfig value sets assembled by release-config",
    "value": {"Val": {"UnspecifiedValue": False}}, "workflow": _WORKFLOWS.index("MANUAL"),
    "containers": ["system", "system_ext", "product", "vendor"]}
_MAPS = ["", "gms_mainline/required", "native_omapi"]  # directories with flags or values that Android builds use
_BUILD_PREFIX = re.compile("[a-z][a-z][0-9][0-9a-z]")
_BOOL_VALUE = re.compile(r"^\s*bool_value\s*:\s*(true|false)", re.MULTILINE)


class ReleaseConfigError(Exception):
    pass


def load(release_dir: str, name: str, variant: str = "", changed: Optional[Set[str]] = None) -> Dict[str, Value]:
    """The flags of a configuration, given a checkout of build/release, for a build variant such as "userdebug".

    Flags without a value are left out: they are undefined in select(). The names of those that a configuration sets,
    also to what they are by default, are added to "changed".
    """
    name = _aliases(release_dir).get(name, name)

    flags: Dict[str, Value] = {}
    for directory in _directories(release_dir):
        _load_values(os.path.join(directory, "flag_declarations"), flags)
    declared = flags
    flags = {}
    _apply(release_dir, name, flags, [])
    if variant and {**declared, **flags}.get("RELEASE_BUILD_USE_VARIANT_FLAGS"):
        _apply(release_dir, variant, flags, [])
    if changed is not None:
        changed.update(flags)
    return {**declared, **flags}


def partition_flags(release_dir: str, flags: Dict[str, Value], changed: Set[str], value_sets: List[str]) -> Dict[str, str]:
    """The list of the flags that each partition has as etc/build_flags.json. See WritePartitionBuildFlags().

    Those that are off or empty are left out, unless a configuration sets them to that.
    """
    values = {**flags, "RELEASE_ACONFIG_VALUE_SETS": " ".join(dict.fromkeys(value_sets))}
    declarations = [_VALUE_SETS]
    for top in _directories(release_dir):
        directory = os.path.join(top, "flag_declarations")
        default = re.findall(_STRING_FIELD % "default_containers", _read(
            os.path.join(top, "release_config_map.textproto")), re.MULTILINE)
        for file in os.listdir(directory) if os.path.isdir(directory) else []:
            if file.endswith(".textproto"):
                declarations.append(_declaration(_read(os.path.join(directory, file)), default))
    result: Dict[str, List[Any]] = {}
    for declaration in sorted(declarations, key=lambda d: d["name"]):
        value = values.get(declaration["name"])
        if value or declaration["name"] in changed:
            for partition in declaration["containers"]:
                result.setdefault(partition, []).append({"flag_declaration": declaration, "value": _go_value(value)})
    return {partition: _go_json({"flags": items}) for partition, items in result.items()}


def _declaration(text: str, containers: List[str]) -> Dict[str, Any]:
    text = re.sub(r"^\s*#.*$", "", text, flags=re.MULTILINE)

    def strings(name: str) -> List[str]:
        # A long text can be in several parts
        found = re.findall(rf'^\s*{name}\s*:\s*((?:"(?:[^"\\]|\\.)*"\s*)+)', text, re.MULTILINE)
        return ["".join(json.loads(p) for p in re.findall(r'"(?:[^"\\]|\\.)*"', f.replace("\\'", "'"))) for f in found]

    result: Dict[str, Any] = {n: strings(n)[0] for n in ("name", "namespace", "description") if strings(n)}
    if strings("bugs"):
        result["bugs"] = strings("bugs")
    result["value"] = _go_value(_value(text))
    result["workflow"] = _WORKFLOWS.index(re.search(r"^\s*workflow\s*:\s*(\w+)", text, re.MULTILINE)[1])
    result["containers"] = strings("containers") or containers
    return result


def _go_value(value: Optional[Value]) -> Dict[str, Any]:
    kind = "UnspecifiedValue" if value is None else "BoolValue" if isinstance(value, bool) else "StringValue"
    return {"Val": {kind: False if value is None else value}}


def _go_json(value: Any) -> str:
    """As Go writes it, with the characters of HTML escaped."""
    text = json.dumps(value, indent=2, ensure_ascii=False)
    return re.sub("[<>&\u2028\u2029]", lambda m: f"\\u{ord(m[0]):04x}", text)


def _apply(release_dir: str, name: str, flags: Dict[str, Value], parents: List[str]):
    if name in parents:
        raise ReleaseConfigError(f"Release configuration {name} inherits from itself")
    directories = _directories(release_dir)
    paths = [os.path.join(d, "release_configs", f"{name}.textproto") for d in directories]
    if not any(map(os.path.exists, paths)):
        raise ReleaseConfigError(f"Unknown release configuration: {name}")
    for path in filter(os.path.exists, paths):
        for inherited in re.findall(_STRING_FIELD % "inherits", _read(path), re.MULTILINE):
            _apply(release_dir, inherited, flags, parents + [name])
    if _BUILD_PREFIX.fullmatch(name):
        flags["RELEASE_PLATFORM_VERSION"] = name.upper()
    for directory in directories:
        _load_values(os.path.join(directory, "flag_values", name), flags)


def _directories(release_dir: str) -> List[str]:
    return [d for d in (os.path.join(release_dir, m) for m in _MAPS) if os.path.isdir(d)]


def _load_values(directory: str, flags: Dict[str, Value]):
    if not os.path.isdir(directory):
        return
    for file in sorted(os.listdir(directory)):
        if file.endswith(".textproto"):
            value = _value(_read(os.path.join(directory, file)))
            if value is not None:
                flags[file.removesuffix(".textproto")] = value


def _value(text: str) -> Optional[Value]:
    match = _BOOL_VALUE.search(text)
    if match:
        return match.group(1) == "true"
    match = re.search(_STRING_FIELD % "string_value", text, re.MULTILINE)
    return match.group(1) if match else None


def _aliases(release_dir: str) -> Dict[str, str]:
    text = _read(os.path.join(release_dir, "release_config_map.textproto"))
    return {
        match.group(1): match.group(2)
        for match in re.finditer(
            r'aliases\s*:?\s*\{\s*name\s*:\s*"([^"]*)"\s*target\s*:\s*"([^"]*)"\s*\}', text
        )
    }


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()
