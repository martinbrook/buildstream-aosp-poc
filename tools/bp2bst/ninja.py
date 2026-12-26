"""Take the commands for some modules out of the ninja files that Soong writes, to compare ours with.

Usage:
    python3 -m tools.bp2bst.ninja NEEDED OUTPUT NINJA...

NEEDED has a line with a name and a variant for each module, as "check reachable --save" writes.
OUTPUT becomes a directory with:
    globals.json.gz   the variables and the rules that are not of a module
    modules.jsonl.gz  a line for each module and variant: name, variant, type, path, vars and edges

The names of variables lose the part for the module: "m.libz_android_x86_64_shared.cFlags" becomes
"m.cFlags". Values still have references to other variables, as in "${g.config.ClangBin}/clang".
"""

import collections
import gzip
import json
import os
import re
import sys
from typing import Dict, Iterable, Iterator, List, Tuple

_HEADER = re.compile(r"# (Module|Variant|Type|Defined):\s*(.*)")
_ANY_HEADER = re.compile(r"# (Module|Variant|Type|Factory|Defined):")
_MODULE_VARIABLE = re.compile(r"\$\{m\.[^}]*?\.([^.}]+)\}")
_SEPARATORS = {"|": "implicit", "||": "order_only", "|@": "validations"}


def logical_lines(lines: Iterable[str]) -> Iterator[str]:
    """The lines, with those joined that end in "$"."""
    parts: List[str] = []
    for line in lines:
        line = line.rstrip("\n")
        if parts:
            line = line.lstrip(" ")
        # "$$" is a dollar sign, so that only an odd number continues the line
        if (len(line) - len(line.rstrip("$"))) % 2:
            parts.append(line[:-1])
            continue
        yield "".join(parts) + line
        parts = []
    if parts:
        yield "".join(parts)


def join_headers(lines: Iterable[str]) -> Iterator[str]:
    """The lines, with the headers joined whose value Soong puts on the next line because it is long."""
    header = None
    for line in lines:
        if header is not None:
            if line.startswith("# ") and not _ANY_HEADER.match(line):
                yield f"{header} {line[2:]}"
                header = None
                continue
            yield header
            header = None
        if line.startswith("#") and _ANY_HEADER.fullmatch(line.rstrip()):
            header = line.rstrip()
        else:
            yield line
    if header is not None:
        yield header


def _split_words(text: str) -> List[str]:
    """Split paths, and the separators between them."""
    words, word, index = [], "", 0
    while index < len(text):
        char = text[index]
        if char == "$" and text[index + 1:index + 2] in (" ", ":", "$"):
            word += text[index + 1]
            index += 2
            continue
        if char == ":" and (index + 1 == len(text) or text[index + 1] == " "):
            words += [word, ":"] if word else [":"]
            word = ""
        elif char == " ":
            if word:
                words.append(word)
            word = ""
        else:
            word += char
        index += 1
    return words + [word] if word else words


def parse_build(line: str) -> Dict:
    """An edge, from a line that starts with "build"."""
    words = _split_words(line[len("build "):])
    colon = words.index(":")
    edge = {"rule": words[colon + 1], "outs": [], "ins": []}
    for part, found in (("outs", words[:colon]), ("ins", words[colon + 2:])):
        key = part
        for word in found:
            if word in _SEPARATORS:
                key = _SEPARATORS[word] + ("_outs" if part == "outs" else "")
                edge[key] = []
            else:
                edge[key].append(word)
    return edge


def read(paths: Iterable[str], needed: set, on_module) -> Dict[str, Dict]:
    """Call a function with each module that is needed. Returns what is not of a module."""
    variables: Dict[str, str] = {}
    rules: Dict[str, Dict[str, str]] = collections.defaultdict(dict)
    for path in paths:
        header: Dict[str, str] = {}
        module = None
        target: Dict[str, str] = {}
        wanted = in_module = False
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            for line in join_headers(logical_lines(f)):
                if line.startswith("#"):
                    match = _HEADER.match(line)
                    if match is None:
                        continue
                    if match[1] == "Module":
                        if module:
                            on_module(module)
                        header, module, in_module, wanted = {}, None, True, False
                    header[match[1].lower()] = match[2]
                    if match[1] == "Variant":
                        wanted = (header.get("module"), match[2]) in needed
                    if wanted:
                        if module is None:
                            module = {"vars": {}, "edges": []}
                        module.update(name=header["module"], variant=header.get("variant", ""),
                                      type=header.get("type", ""), path=header.get("defined", ""))
                    continue
                if in_module and not wanted:
                    continue
                if line.startswith(" "):
                    key, _, value = line.lstrip(" ").partition(" = ")
                    target[key] = _MODULE_VARIABLE.sub(r"${m.\1}", value)
                elif line.startswith("build "):
                    if module is None:
                        target = {}
                        continue
                    edge = parse_build(line)
                    for key, values in edge.items():
                        if key != "rule":
                            edge[key] = [_MODULE_VARIABLE.sub(r"${m.\1}", v) for v in values]
                    target = edge["vars"] = {}
                    module["edges"].append(edge)
                elif line.startswith("rule "):
                    name = line[len("rule "):].strip()
                    if module:
                        # The rules of a module are its own. Two can have the same last part, as in "dexpreopt.services"
                        own, short = module.setdefault("rules", {}), "m." + name.rpartition(".")[2]
                        target = own[name if short in own else short] = {}
                    else:
                        target = rules[name]
                elif " = " in line:
                    key, _, value = line.partition(" = ")
                    value = _MODULE_VARIABLE.sub(r"${m.\1}", value)
                    if module is None:
                        variables[key] = value
                    else:
                        module["vars"][key.rpartition(".")[2]] = value
        if module:
            on_module(module)
    return {"variables": variables, "rules": rules}


def expand(value: str, scopes: List[Tuple[str, Dict[str, str]]]) -> str:
    """Replace references to variables, given the prefix of their names and their values."""
    def replacement(match):
        name = match[1] or match[2]
        for prefix, values in scopes:
            if name.startswith(prefix) and name[len(prefix):] in values:
                return expand(values[name[len(prefix):]], scopes)
        return match[0]

    return re.sub(r"\$\{([^}]+)\}|\$(\w+)", replacement, value)


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        needed = {tuple(line.rstrip("\n").split("\t")) for line in f}
    os.makedirs(sys.argv[2], exist_ok=True)
    found = collections.Counter()
    rules = collections.defaultdict(collections.Counter)
    with gzip.open(os.path.join(sys.argv[2], "modules.jsonl.gz"), "wt", encoding="utf-8", compresslevel=4) as output:
        def write(module):
            output.write(json.dumps(module) + "\n")
            found[module["type"]] += 1
            rules[module["type"]].update(e["rule"] for e in module["edges"])

        rest = read(sys.argv[3:], needed, write)
    with gzip.open(os.path.join(sys.argv[2], "globals.json.gz"), "wt", encoding="utf-8") as output:
        json.dump(rest, output)
    print(f"{sum(found.values())} of {len(needed)} modules and variants")
    for name, count in found.most_common():
        print(f"{count:6} {name}: {dict(rules[name].most_common(12))}")


if __name__ == "__main__":
    main()
