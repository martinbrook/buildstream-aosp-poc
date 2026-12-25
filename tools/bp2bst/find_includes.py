"""Find the files that others include by way of "../", for extra_includes.json.

    python3 -m tools.bp2bst.find_includes AOSP

An element only has the sources of its module and the include directories that the module names, so what is next to
those directories has to be known. This reads all C and C++ files in a checkout, so it only has to be run for another
release of Android. The result is by the directory of the files that include others.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Set, Tuple

INCLUDE = re.compile(rb'^\s*#\s*include\s*"([^"\n]+)"', re.MULTILINE)
UP = re.compile(r'^\s*(?:#|%)\s*include\s*"([^"]*\.\./[^"]*)"')
FILES = ["*.h", "*.hh", "*.hpp", "*.hxx", "*.inc", "*.inl", "*.ipp", "*.def", "*.c", "*.cc", "*.cpp", "*.cxx", "*.C", "*.S",
         "*.s", "*.asm"]


def search(aosp: str, project: str) -> List[Tuple[str, str]]:
    """The files of a git project with such a line, and what it includes."""
    result = subprocess.run(
        ["git", "-C", os.path.join(aosp, project), "grep", "-I", "-E", "-z", r'include[[:space:]]*"[^"]*\.\./', "--", *FILES],
        stdout=subprocess.PIPE, check=False).stdout.decode(errors="replace")
    found = []
    for line in result.splitlines():
        name, _, text = line.partition("\0")
        match = UP.match(text)
        if match:
            found.append((os.path.join(project, name), match[1]))
    return found


class Includes:
    def __init__(self, aosp: str):
        self.aosp = aosp
        self._own: Dict[str, List[str]] = {}

    def target(self, path: str, name: str) -> str:
        """Where a name leads, relative to the file that has it. Empty if that is not a file."""
        found = os.path.normpath(os.path.join(os.path.dirname(path), name))
        return found if not found.startswith("..") and os.path.isfile(os.path.join(self.aosp, found)) else ""

    def of(self, path: str) -> List[str]:
        """What a file includes that is found next to it."""
        if path not in self._own:
            with open(os.path.join(self.aosp, path), "rb") as f:
                names = [n.decode(errors="replace") for n in INCLUDE.findall(f.read())]
            self._own[path] = [t for t in (self.target(path, n) for n in names) if t]
        return self._own[path]

    def closure(self, path: str) -> Set[str]:
        seen, todo = set(), [path]
        while todo:
            current = todo.pop()
            if current not in seen:
                seen.add(current)
                todo += self.of(current)
        return seen


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("aosp")
    parser.add_argument("--manifest", default="manifests/android-17.0.0_r2.json")
    parser.add_argument("--output", default=os.path.join(os.path.dirname(__file__), "extra_includes.json"))
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()

    with open(args.manifest, encoding="utf-8") as f:
        projects = [p for p in json.load(f) if os.path.isdir(os.path.join(args.aosp, p))]
    includes, result = Includes(args.aosp), {}
    with ThreadPoolExecutor(args.jobs) as executor:
        for found in executor.map(lambda p: search(args.aosp, p), projects):
            for path, name in found:
                target, directory = includes.target(path, name), os.path.dirname(path)
                if target and not target.startswith(directory + "/"):
                    result.setdefault(directory, set()).update(
                        t for t in includes.closure(target) if not t.startswith(directory + "/"))
    with open(args.output, "w", encoding="utf-8") as f:
        lines = [f"  {json.dumps(d)}: {json.dumps(sorted(t))}" for d, t in sorted(result.items())]
        f.write("{\n" + ",\n".join(lines) + "\n}\n")
    print(f"{len(result)} directories")
    return 0


if __name__ == "__main__":
    sys.exit(main())
