"""Compare what BuildStream built with the output of Soong, byte by byte.

    python3 -m tools.bp2bst.check_files AOSP

AOSP is a checkout with Soong's out/. Which files the elements of elements/android/modules contain comes from
BuildStream's cache, where files are stored under their SHA-256, so nothing has to be checked out. Of an element that
was built more than once, the latest build counts.

aapt2 writes the name of the build into what it makes, which is "eng" in Soong's and was "bst" here. Files that differ in
nothing else are counted as "same but the build's name". For archives that is about their entries, not about a
signature between these.
"""

import argparse
import collections
import hashlib
import itertools
import os
import re
import sys
import zipfile
from typing import Dict, Iterator, Tuple

from buildstream._protos.build.bazel.remote.execution.v2 import remote_execution_pb2
from buildstream._protos.buildstream.v2 import artifact_pb2

TOP = "aosp/"
# Commands and logs, which differ or which Soong does not keep
IGNORED = (".d", ".rsp", ".flags", ".ninja")
ELEMENTS = ("android-modules-", "android-dexpreopt")
# The version of aapt2 with the name of the build, and the files that have it
AAPT2_VERSION = re.compile(rb"(?<![\d.])(\d+\.\d+-)(?:eng|bst)")
RESOURCES = (".flat", ".flata", ".apk", ".arsc")


class Cache:
    def __init__(self, directory: str):
        self._objects = os.path.join(directory, "cas", "objects")
        self._refs = os.path.join(directory, "artifacts", "refs")

    def path(self, digest: str) -> str:
        return os.path.join(self._objects, digest[:2], digest[2:])

    def _read(self, digest, message):
        with open(self.path(digest.hash), "rb") as f:
            message.ParseFromString(f.read())
        return message

    def artifacts(self, project: str) -> Iterator[Tuple[str, artifact_pb2.Artifact]]:
        """The latest successful build of each element."""
        top = os.path.join(self._refs, project)
        for name in sorted(os.listdir(top)):
            if not name.startswith(ELEMENTS):
                continue
            paths = sorted((e.stat().st_mtime, e.path) for e in os.scandir(os.path.join(top, name)))
            for _, path in reversed(paths):
                artifact = artifact_pb2.Artifact()
                with open(path, "rb") as f:
                    artifact.ParseFromString(f.read())
                if artifact.build_success:
                    yield name, artifact
                    break

    def files(self, digest, prefix: str = "") -> Iterator[Tuple[str, str]]:
        """Paths with their hashes."""
        directory = self._read(digest, remote_execution_pb2.Directory())
        for node in directory.files:
            yield prefix + node.name, node.digest.hash
        for node in directory.directories:
            yield from self.files(node.digest, f"{prefix}{node.name}/")


def hash_of(path: str) -> str:
    result = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            result.update(block)
    return result.hexdigest()


def _without_name(content: bytes) -> bytes:
    return AAPT2_VERSION.sub(rb"\1", content)


def _resources(path: str) -> Iterator[Tuple]:
    """The content of a file, or of an archive entry by entry, without the name of the build."""
    if not zipfile.is_zipfile(path):
        with open(path, "rb") as f:
            yield (_without_name(f.read()),)
        return
    with zipfile.ZipFile(path) as archive:
        for entry in archive.infolist():
            yield (entry.filename, entry.date_time, entry.flag_bits, entry.compress_type, entry.external_attr,
                   entry.file_size, _without_name(archive.read(entry)))


def compare(theirs: str, ours: str, digest: str) -> str:
    """Compares a file of Soong with one of the cache, which has the given hash."""
    if hash_of(theirs) == digest:
        return "same"
    if theirs.endswith(RESOURCES) and all(
            a == b for a, b in itertools.zip_longest(_resources(theirs), _resources(ours))):
        return "same but the build's name"
    return "different"


def kind_of(path: str) -> str:
    base = os.path.basename(path)
    if "/gen/" in path:
        return "generated"
    if ".so" in base:
        return "unstripped .so" if "/unstripped/" in path else ".so"
    return os.path.splitext(base)[1] or "program"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("aosp", nargs="?", help="without it, only the hashes are listed")
    parser.add_argument("--cache", default=os.path.expanduser("~/.cache/buildstream"))
    parser.add_argument("--project", default="buildstream-aosp-poc")
    parser.add_argument("--show", type=int, default=20, metavar="N", help="the number of examples for each kind")
    args = parser.parse_args()

    cache = Cache(args.cache)
    counts: Dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    examples = collections.defaultdict(list)
    for _, artifact in cache.artifacts(args.project):
        for path, digest in cache.files(artifact.files):
            path = path.removeprefix(TOP)
            if not path.startswith("out/soong/") or path.endswith(IGNORED):
                continue
            if not args.aosp:
                print(digest, path)
                continue
            theirs = os.path.join(args.aosp, path)
            result = compare(theirs, cache.path(digest), digest) if os.path.isfile(theirs) else "only ours"
            counts[kind_of(path)][result] += 1
            if not result.startswith("same"):
                examples[result, kind_of(path)].append(path)
    for kind, results in sorted(counts.items(), key=lambda item: -sum(item[1].values())):
        print(f"{kind}: " + ", ".join(f"{name} {number}" for name, number in results.most_common()))
    for (result, kind), paths in sorted(examples.items()):
        print(f"\n{result}, {kind}:")
        print("\n".join(f"  {p}" for p in paths[:args.show]))
    return 1 if any(c["different"] for c in counts.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
