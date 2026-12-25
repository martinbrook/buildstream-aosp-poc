"""What matters about an ELF file when comparing two builds of it."""

import re
import subprocess
from dataclasses import dataclass, field

READELF_ARGS = ["-W", "-h", "-l", "-S", "-d", "--dyn-syms"]

HEADER = re.compile(r"^\s*(Type|Machine):\s+(.*?)\s*$")
DYNAMIC = re.compile(r"^\s*0x[0-9a-f]+\s+\(?([A-Z_0-9]+)\)?\s+(.*?)\s*$")
LOAD = re.compile(r"^\s*LOAD\s.*\s(0x[0-9a-f]+)\s*$")
INTERPRETER = re.compile(r"\[Requesting program interpreter: (.*)\]")
SECTION = re.compile(r"^\s*\[\s*\d+\]\s+(\.\S+)\s+\S+\s+[0-9a-f]+\s+[0-9a-f]+\s+([0-9a-f]+)\s")
SYMBOL = re.compile(
    r"^\s*\d+:\s+[0-9a-f]+\s+\S+\s+(\S+)\s+(GLOBAL|WEAK|UNIQUE)\s+(\S+)\s+(?:\[.*?\]\s+)?(\S+)\s+(\S+)"
)


@dataclass
class Elf:
    """The properties that have to be equal, and the section sizes, which may differ."""

    type: str = ""
    machine: str = ""
    interpreter: str = ""
    soname: str = ""
    needed: list = field(default_factory=list)
    runpath: str = ""
    flags: set = field(default_factory=set)
    load_alignment: set = field(default_factory=set)
    exports: set = field(default_factory=set)
    imports: set = field(default_factory=set)
    sections: dict = field(default_factory=dict)


def parse(text):
    """Parse the output of GNU or LLVM readelf for READELF_ARGS."""
    elf = Elf()
    for line in text.splitlines():
        if match := HEADER.match(line):
            value = match[2].split(" ")[0] if match[1] == "Type" else match[2]
            setattr(elf, match[1].lower(), value)
        elif match := INTERPRETER.search(line):
            elf.interpreter = match[1]
        elif match := LOAD.match(line):
            elf.load_alignment.add(int(match[1], 16))
        elif match := SECTION.match(line):
            elf.sections[match[1]] = int(match[2], 16)
        elif match := SYMBOL.match(line):
            kind, binding, _, index, name = match.groups()
            if index == "UND":
                elf.imports.add((name, binding))
            else:
                elf.exports.add((name, kind, binding))
        elif match := DYNAMIC.match(line):
            _dynamic(elf, match[1], match[2])
    return elf


def _dynamic(elf, tag, value):
    name = value[value.find("[") + 1:value.rfind("]")] if "[" in value else value
    if tag == "NEEDED":
        elf.needed.append(name)
    elif tag == "SONAME":
        elf.soname = name
    elif tag in ("RUNPATH", "RPATH"):
        elf.runpath = name
    elif tag in ("FLAGS", "FLAGS_1"):
        elf.flags.update(f"{tag}:{flag}" for flag in value.replace("Flags:", "").split())


def is_elf(path):
    with open(path, "rb") as f:
        return f.read(4) == b"\x7fELF"


def read(path, readelf="readelf"):
    result = subprocess.run(
        [readelf, *READELF_ARGS, path], capture_output=True, text=True, check=True, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}
    )
    return parse(result.stdout)
