"""Extraction of the default compiler flags from Soong's sources.

They are lists of strings in build/soong/cc/config/*.go. Keeping them in
step with the Android release by hand would be error prone, as there are well
over a hundred.
"""

import json
import re
from typing import List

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
        r"^(?:\t|var )%s\s*=\s*(?:slices\.Concat\()?\[\]string\{(?:\}|\n(.*?)^\t?\})" % re.escape(name),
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
