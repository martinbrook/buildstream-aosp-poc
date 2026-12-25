"""Build flags of an Android release configuration.

Many modules select() on flags like release_flag("RELEASE_USE_RUST_BZIP2").
The values are in build/release, which has for each configuration, such as
"cp4a", a file release_configs/cp4a.textproto naming the configurations that
it inherits from, and a directory flag_values/cp4a with its own values.
"""

import os
import re
from typing import Dict, List, Optional, Union

Value = Union[str, bool]

_STRING_FIELD = r'^\s*%s\s*:\s*"([^"]*)"'
_BOOL_VALUE = re.compile(r"^\s*bool_value\s*:\s*(true|false)", re.MULTILINE)


class ReleaseConfigError(Exception):
    pass


def load(release_dir: str, name: str, variant: str = "") -> Dict[str, Value]:
    """The flags of a configuration, given a checkout of build/release, for a build variant such as "userdebug".

    Flags without a value are left out: they are undefined in select().
    """
    name = _aliases(release_dir).get(name, name)

    flags: Dict[str, Value] = {}
    _load_values(os.path.join(release_dir, "flag_declarations"), flags)
    _apply(release_dir, name, flags, [])
    if variant and flags.get("RELEASE_BUILD_USE_VARIANT_FLAGS"):
        _apply(release_dir, variant, flags, [])
    return flags


def _apply(release_dir: str, name: str, flags: Dict[str, Value], parents: List[str]):
    if name in parents:
        raise ReleaseConfigError(f"Release configuration {name} inherits from itself")
    path = os.path.join(release_dir, "release_configs", f"{name}.textproto")
    if not os.path.exists(path):
        raise ReleaseConfigError(f"Unknown release configuration: {name}")
    for inherited in re.findall(_STRING_FIELD % "inherits", _read(path), re.MULTILINE):
        _apply(release_dir, inherited, flags, parents + [name])
    _load_values(os.path.join(release_dir, "flag_values", name), flags)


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
