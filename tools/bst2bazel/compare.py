"""Compare the files that Bazel built with the artifacts of the same elements in BuildStream's cache.

    python3 -m tools.bst2bazel.compare WORKSPACE ELEMENT...

Run it in the BuildStream project, after building the elements with both. It looks at the elements and everything
they are built with. Nothing is checked out: BuildStream's cache has the SHA-256 of each file.

Bazel doesn't make the files of a module that nothing needed for the targets asked for. They are counted as not built.
Exits with 1 if a file is different.
"""

import argparse
import collections
import hashlib
import os
import subprocess
import sys
from typing import Dict, Iterator, List, Set, Tuple

from buildstream._protos.build.bazel.remote.execution.v2 import remote_execution_pb2

PREFIX = "aosp/"


def files(objects: str, digest: str, path: str = "") -> Iterator[Tuple[str, str]]:
    """The path and hash of each file below a directory of the cache."""
    directory = remote_execution_pb2.Directory()
    with open(os.path.join(objects, digest[:2], digest[2:]), "rb") as f:
        directory.ParseFromString(f.read())
    for file in directory.files:
        yield path + file.name, file.digest.hash
    for below in directory.directories:
        yield from files(objects, below.digest.hash, f"{path}{below.name}/")


def compare(objects: str, digests: List[str], built: str) -> Dict[str, Set[str]]:
    """The paths that are identical, different and not built."""
    result: Dict[str, Set[str]] = {"identical": set(), "different": set(), "not built": set()}
    for digest in digests:
        for path, expected in files(objects, digest):
            if not path.startswith(PREFIX):
                continue
            path = path[len(PREFIX):]
            try:
                with open(os.path.join(built, path), "rb") as f:
                    same = hashlib.sha256(f.read()).hexdigest() == expected
                result["identical" if same else "different"].add(path)
            except FileNotFoundError:
                result["not built"].add(path)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("workspace")
    parser.add_argument("elements", nargs="+")
    parser.add_argument("--objects", default=os.path.expanduser("~/.cache/buildstream/cas/objects"))
    args = parser.parse_args()
    shown = subprocess.run(["bst", "--no-colors", "show", "--deps", "all", "--format",
                            "%{name} %{state} %{artifact-cas-digest}", *args.elements],
                           check=True, stdout=subprocess.PIPE, text=True).stdout
    digests, absent = [], 0
    for line in shown.splitlines():
        name, state, *digest = line.split()
        if "/modules/" in name:
            if state == "cached" and digest:
                digests.append(digest[0].split("/")[0])
            else:
                absent += 1
    print(f"{len(digests)} module variants, and {absent} that BuildStream has not built")
    result = compare(args.objects, digests, os.path.join(args.workspace, "bazel-bin"))
    for kind, paths in result.items():
        print(f"{len(paths)} files {kind}")
    for path in sorted(result["different"]):
        print(f"Different: {path}")
    kinds = collections.Counter(os.path.splitext(path)[1] for path in result["not built"])
    print("Not built, by kind:", ", ".join(f"{kind or 'none'} {count}" for kind, count in kinds.most_common(10)))
    return 1 if result["different"] or not result["identical"] else 0


if __name__ == "__main__":
    sys.exit(main())
