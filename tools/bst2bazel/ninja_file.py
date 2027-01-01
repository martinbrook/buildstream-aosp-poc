"""Reads the ninja files that tools/bp2bst writes. Only the syntax in these is understood, see Elements._ninja()."""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

NAME = re.compile(r"\$flags_(\w+)")


@dataclass
class Command:
    outs: List[str]
    ins: List[str]
    sources: List[str]  # those of the inputs that are in $in
    command: str = ""
    language: str = ""  # for compiling a file, instead of the command
    compiler: str = ""
    response: str = None  # the content of a response file
    response_file: str = ""


def words(text: str) -> List[str]:
    """Paths with ninja's escapes for spaces, colons and dollar signs."""
    return [re.sub(r"\$(.)", r"\1", w) for w in re.findall(r"(?:\$.|[^\s$])+", text)]


def unescape(text: str) -> str:
    return re.sub(r"\$(.)", r"\1", text)


def split_build(line: str) -> Tuple[str, str]:
    """The outputs, and the rule with the inputs."""
    return re.fullmatch(r"build ((?:\$.|[^$:])+): (.*)", line).groups()


def read(lines) -> Tuple[List[Command], Dict[str, str]]:
    """The commands, and the options for each language."""
    flags: Dict[str, str] = {}
    result: List[Tuple[Command, Dict[str, str]]] = []
    values = None
    for line in lines:
        line = line.rstrip("\n")
        if line.startswith("build "):
            outs, rest = split_build(line)
            rule, _, ins = rest.partition(" ")
            named = ins.partition(" || ")[0].partition(" | ")[0]
            command = Command([w for w in words(outs) if w != "|"],
                              list(dict.fromkeys(w for w in words(ins) if w not in ("|", "||"))), words(named))
            values = {"rule": rule}
            result.append((command, values))
        elif line.startswith("  "):
            if values is not None:
                name, _, value = line.strip().partition(" = ")
                values[name] = value
        elif line:
            values = None
            name, separator, value = line.partition(" = ")
            if separator and name.startswith("flags_"):
                flags[name[len("flags_"):]] = unescape(value)
    for command, values in result:
        if values["rule"] == "cc":
            command.language, command.compiler = NAME.fullmatch(values["flags"]).group(1), values["compiler"]
            continue
        command.command = unescape(values["cmd"])
        if values["rule"] == "run_rsp":
            command.response = unescape(values.get("response", ""))
            command.response_file = unescape(values.get("rspfile", "")) or command.outs[0] + unescape(values.get("suffix", ""))
    return [command for command, _ in result], flags
