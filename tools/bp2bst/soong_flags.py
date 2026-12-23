"""Extraction of the default compiler flags from Soong's sources.

They are lists of strings in build/soong/cc/config/*.go. Keeping them in
step with the Android release by hand would be error prone, as there are well
over a hundred.
"""

import json
import os
import re
from typing import Dict, List

# variable -> (Go file, name of the list)
GLOBAL_FLAGS = {
    "soong-common-cflags": ("global.go", "commonGlobalCflags"),
    "soong-device-cflags": ("global.go", "deviceGlobalCflags"),
    "soong-common-cppflags": ("global.go", "commonGlobalCppflags"),
    "soong-device-cppflags": ("global.go", "deviceGlobalCppflags"),
    "soong-asflags": ("global.go", "commonGlobalAsflags"),
    "soong-external-cflags": ("global.go", "extraExternalCflags"),
    "soong-no-override-cflags": ("global.go", "noOverrideGlobalCflags"),
    "soong-no-override-external-cflags": ("global.go", "noOverrideExternalGlobalCflags"),
}

_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')


class FlagsError(Exception):
    pass


def _unquote(string: str) -> str:
    # The escape sequences that are of any use here are the same in JSON
    return json.loads(f'"{string}"')


def go_string_list(source: str, name: str) -> List[str]:
    """The value of `name = []string{ ... }`, or of a slices.Concat() starting
    with such a list. In that case only the first list is returned."""
    match = re.search(
        r"^\t%s\s*=\s*(?:slices\.Concat\()?\[\]string\{(?:\}|\n(.*?)^\t\})" % re.escape(name),
        source,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        raise FlagsError(f"Cannot find the list {name}")
    flags = []
    for line in (match.group(1) or "").splitlines():
        line = line.strip()
        if line and not line.startswith("//"):
            string = _STRING.match(line)
            if not string:
                raise FlagsError(f"Unexpected line in {name}: {line}")
            flags.append(_unquote(string.group(1)))
    return flags


def go_variant_flags(source: str, variant: str) -> List[str]:
    """The flags of an entry in a map from architecture variants to flags."""
    match = re.search(r'^\t\t"%s":\s*(?:\[\]string)?\{([^}]*)\}' % re.escape(variant), source, re.MULTILINE)
    if not match:
        raise FlagsError(f"Cannot find the architecture variant '{variant}'")
    return [_unquote(string) for string in _STRING.findall(match.group(1))]


def extract(soong_dir: str) -> Dict[str, List[str]]:
    """All flags as BuildStream variables, given a checkout of build/soong."""

    def read(name):
        with open(os.path.join(soong_dir, "cc", "config", name), encoding="utf-8") as f:
            return f.read()

    sources = {name: read(name) for name in ("global.go", "x86_64_device.go", "arm64_device.go")}
    flags = {
        variable: go_string_list(sources[file], name)
        for variable, (file, name) in GLOBAL_FLAGS.items()
    }
    flags["soong-device-ldflags"] = (
        go_string_list(sources["global.go"], "deviceGlobalLdflags")
        + go_string_list(sources["global.go"], "commonGlobalLdflags")
    )
    # The default architecture variants of AOSP's generic devices
    for arch, prefix, variant in (("x86_64", "x86_64", ""), ("arm64", "arm64", "armv8-a")):
        source = sources[f"{arch}_device.go"]
        flags[f"soong-{arch}-cflags"] = (
            go_string_list(source, f"{prefix}Cflags") + go_variant_flags(source, variant)
        )
        flags[f"soong-{arch}-ldflags"] = go_string_list(source, f"{prefix}Ldflags")
    return flags
