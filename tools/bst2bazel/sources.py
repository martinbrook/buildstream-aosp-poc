"""The files of the Android tree that elements name, from the git projects of the release.

This chooses the same files as the source plugins aosp_tree and aosp_git, without BuildStream.
"""

import bisect
import json
import os
import re
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Iterable, List, Optional, Tuple

# As in plugins/sources/aosp_tree.py
HEADER = re.compile(r"(^|/)[^/.]+$|\.(h|hh|hpp|hxx|h\+\+|H|inc|inl|def|ipp|tcc|td|in|x|macros|modulemap)$")
# Files that would make a directory a package of its own. None of Android's commands reads one
PACKAGE_FILES = {"BUILD", "BUILD.bazel"}
LINK, SUBMODULE = "120000", "160000"
FETCH = ["-c", "fetch.negotiationAlgorithm=noop", "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--filter=blob:none"]


class Sources:
    def __init__(self, manifest: str, cache: str, url: str):
        with open(manifest, encoding="utf-8") as f:
            self.manifest: Dict[str, List[str]] = json.load(f)
        self.cache, self.url = cache, url
        self._lock = threading.Lock()
        self._entries: Dict[Tuple[str, str], Dict[str, Tuple[str, str]]] = {}
        self._sorted: Dict[Tuple[str, str], List[str]] = {}
        self.wanted: Dict[str, Tuple[str, str, str, str]] = {}  # path in the tree: project, commit, blob, mode
        self.local: Dict[str, str] = {}  # path in the tree: a file of this repository

    def project_of(self, path: str) -> Optional[str]:
        while path and path not in self.manifest:
            path = os.path.dirname(path)
        return path or None

    def _repo(self, name: str, commit: str) -> str:
        """A repository without the contents of files, the same as that of tools/bp2bst/git_tree.py."""
        repo = os.path.join(self.cache, commit + ".git")
        there = os.path.exists(repo) and subprocess.run(
            ["git", "-C", repo, "cat-file", "-e", commit + "^{tree}"], stderr=subprocess.DEVNULL, check=False).returncode == 0
        if not there:
            subprocess.run(["git", "init", "--quiet", "--bare", repo], check=True)
            subprocess.run(["git", "-C", repo, *FETCH, "--depth=1", self.url + name, commit], check=True)
        return repo

    def _reader(self) -> str:
        reader = os.path.join(self.cache, "reader.git")
        with self._lock:
            if not os.path.exists(reader):
                subprocess.run(["git", "init", "--quiet", "--bare", reader], check=True)
        return reader

    def entries(self, name: str, commit: str) -> Dict[str, Tuple[str, str]]:
        """All files of a commit, with their mode and blob."""
        if (name, commit) not in self._entries:
            repo = self._repo(name, commit)
            output = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "-z", commit], check=True, stdout=subprocess.PIPE).stdout
            result = {}
            for entry in filter(None, output.decode(errors="surrogateescape").split("\0")):
                info, _, path = entry.partition("\t")
                mode, _, blob = info.split(" ")
                if mode != SUBMODULE and os.path.basename(path) not in PACKAGE_FILES:
                    result[path] = (mode, blob)
            self._entries[name, commit] = result
        return self._entries[name, commit]

    def _below(self, name: str, commit: str, prefix: str) -> List[str]:
        if (name, commit) not in self._sorted:
            self._sorted[name, commit] = sorted(self.entries(name, commit))
        paths = self._sorted[name, commit]
        start = bisect.bisect_left(paths, prefix)
        # Nothing in a path is above the last character
        return paths[start:bisect.bisect_left(paths, prefix + "\U0010ffff", start)]

    def load(self, paths: Iterable[str]):
        """Get the lists of files of the projects of these paths, several at once."""
        projects = {self.project_of(p) for p in paths} - {None}
        with ThreadPoolExecutor(8) as executor:
            list(executor.map(lambda p: self.entries(*self.manifest[p]), sorted(projects)))

    def select(self, source: dict) -> List[str]:
        """The files of an aosp_tree source, by path in the tree."""
        result = []
        left_out = tuple(os.path.join(p, "") for p in source.get("except", []))
        for kind in ("files", "headers"):
            for place in source.get(kind, []):
                project = self.project_of(place)
                name, commit = self.manifest[project]
                entries = self.entries(name, commit)
                relative = place[len(project) + 1:] or "."
                if relative in entries and kind == "files":
                    found = [relative]
                else:
                    found = [p for p in self._below(name, commit, "" if relative == "." else relative + "/") if not os.path.join(project, p).startswith(left_out)
                             and (kind == "files" or HEADER.search(p))]
                for path in found:
                    full = os.path.join(project, path)
                    mode, blob = entries[path]
                    self.wanted[full] = (name, commit, blob, mode)
                    result.append(full)
        return result

    def is_link(self, path: str) -> bool:
        return path in self.wanted and self.wanted[path][3] == LINK

    def write(self, tree: str):
        """Write all files that were selected to a directory, except for those that are there already."""
        state = os.path.join(tree, ".blobs.json")
        there = {}
        if os.path.exists(state):
            with open(state, encoding="utf-8") as f:
                there = json.load(f)
        projects: Dict[Tuple[str, str], List[Tuple[str, str, str]]] = {}
        for path, (name, commit, blob, mode) in self.wanted.items():
            if there.get(path) != f"{mode} {blob}":
                projects.setdefault((name, commit), []).append((path, blob, mode))
        with ThreadPoolExecutor(6) as executor:
            list(executor.map(lambda item: self._write(tree, *item[0], item[1]), projects.items()))
        for path, source in self.local.items():
            with open(source, "rb") if not os.path.islink(source) else open(os.devnull, "rb") as f:
                content = f.read()
            if os.path.islink(source):
                place(os.path.join(tree, path), os.readlink(source).encode(), LINK)
            else:
                place(os.path.join(tree, path), content, "100755" if os.access(source, os.X_OK) else "100644")
        os.makedirs(tree, exist_ok=True)
        there.update({path: f"{mode} {blob}" for path, (_, _, blob, mode) in self.wanted.items()})
        with open(state, "w", encoding="utf-8") as f:
            json.dump(there, f)
        return sum(map(len, projects.values()))

    def contents(self, name: str, commit: str, blobs: List[str]) -> Iterable[bytes]:
        """The contents of files of a project, in order."""
        repo = self._repo(name, commit)
        unique = sorted(set(blobs))
        # Git tries to download what is missing in a repository that is known to be incomplete. So its files are read by
        # way of one that knows nothing, as in the aosp_tree plugin
        reader, environment = self._reader(), {**os.environ, "GIT_OBJECT_DIRECTORY": os.path.join(repo, "objects")}
        check = subprocess.run(["git", "-C", reader, "cat-file", "--batch-check=%(objectname)"], env=environment,
                               input="".join(b + "\n" for b in unique), text=True, check=True, stdout=subprocess.PIPE).stdout
        missing = [line.split()[0] for line in check.splitlines() if line.endswith(" missing")]
        if missing:
            subprocess.run(["git", "-C", repo, *FETCH, "--stdin", self.url + name], check=True, text=True,
                           input="".join(b + "\n" for b in missing))
        with subprocess.Popen(["git", "-C", reader, "cat-file", "--batch"], env=environment,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as git:
            for blob in blobs:
                git.stdin.write(blob.encode() + b"\n")
                git.stdin.flush()
                size = int(git.stdout.readline().split()[2])
                yield git.stdout.read(size)
                git.stdout.read(1)
            git.stdin.close()

    def _write(self, tree: str, name: str, commit: str, files: List[Tuple[str, str, str]]):
        for (path, _, mode), content in zip(files, self.contents(name, commit, [blob for _, blob, _ in files])):
            place(os.path.join(tree, path), content, mode)


def place(target: str, content: bytes, mode: str):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    # Never write into a file that is there: Bazel's sandboxes have hard links to it
    new = target + ".bst2bazel-new"
    if mode == LINK:
        os.symlink(content, new)
    else:
        with open(new, "wb") as f:
            f.write(content)
        os.chmod(new, 0o755 if mode == "100755" else 0o644)
    os.replace(new, target)
