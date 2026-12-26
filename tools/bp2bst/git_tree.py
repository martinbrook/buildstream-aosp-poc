"""The names of the files in an Android tree, from its git projects, without a checkout.

The projects are those of a manifest, as for the aosp_tree source plugin. Only the lists of files are downloaded, and
only for the projects that are asked for.
"""

import bisect
import json
import os
import re
import subprocess
from typing import Dict, List, Optional

from .generate import glob_order


def _pattern(glob: str) -> "re.Pattern":
    """What Soong takes a pattern for: ** is any number of directories, and hidden files are left out."""
    directory, name = re.fullmatch(r"(.*/)?([^/]*)", glob, re.DOTALL).groups("")
    hidden = "" if name.startswith(".") or name == "**" else "(?![.])"
    return re.compile(_expression(directory) + hidden + _expression(name))


def _expression(glob: str) -> str:
    result = ""
    for part in re.split(r"(\*\*/|\*\*|\*|\?|\[[^\]]*\])", glob):
        result += {"**/": "(?:[^/.][^/]*/)*", "**": "(?:[^/]+/)*[^/]+", "*": "[^/]*", "?": "[^/]"}.get(part) or (
            part if part.startswith("[") else re.escape(part))
    return result


class GitTree:
    def __init__(self, manifest: str, cache: str, url: str = "https://android.googlesource.com/"):
        with open(manifest, encoding="utf-8") as f:
            self.manifest: Dict[str, List[str]] = json.load(f)
        self.cache, self.url = cache, url
        self._files: Dict[str, List[str]] = {}
        self._links: Dict[str, str] = {}
        self._paths = sorted(self.manifest)
        self.local: Dict[str, str] = {}  # directories that are in no project, by path in the tree

    def add_local(self, path: str, directory: str):
        self.local[path] = directory
        self.manifest[path] = ["", ""]
        self._files[path] = sorted(
            os.path.normpath(os.path.join(path, os.path.relpath(parent, directory), name))
            for parent, _, names in os.walk(directory) for name in names)
        self._paths = sorted(self.manifest)

    def local_path(self, path: str) -> Optional[str]:
        """Where a file or a directory is, if it is not in a project."""
        if not self.local:
            return None
        project = self.project_of(path)
        return os.path.normpath(os.path.join(self.local[project], os.path.relpath(path, project))) if project in self.local else None

    def project_of(self, path: str) -> Optional[str]:
        """The project that a file is in."""
        while path and path not in self.manifest:
            path = os.path.dirname(path)
        return path or None

    def projects_below(self, directory: str) -> List[str]:
        prefix = os.path.join(directory, "") if directory else ""
        start = bisect.bisect_left(self._paths, prefix)
        result = []
        for path in self._paths[start:]:
            if not path.startswith(prefix):
                break
            result.append(path)
        return result

    def _projects(self, directory: str) -> List[str]:
        own = self.project_of(directory)
        return ([own] if own else []) + [p for p in self.projects_below(directory) if p != own]

    def listing(self, project: str) -> List[str]:
        """All files of a project, sorted, by path in the tree."""
        if project not in self._files:
            name, commit = self.manifest[project]
            path = os.path.join(self.cache, commit + ".json")
            if not os.path.exists(path):
                self._download(name, commit, path)
            with open(path, encoding="utf-8") as f:
                content = json.load(f)
            self._files[project] = sorted(os.path.join(project, p) for p in content["files"])
            for link, target in content["links"].items():
                link = os.path.join(project, link)
                self._links[link] = os.path.normpath(os.path.join(os.path.dirname(link), target))
        return self._files[project]

    def _download(self, name: str, commit: str, path: str):
        os.makedirs(self.cache, exist_ok=True)
        repo = os.path.join(self.cache, commit + ".git")
        git = ["git", "-C", repo]
        fetch = ["-c", "fetch.negotiationAlgorithm=noop", "fetch", "--quiet", "--no-tags",
                 "--no-write-fetch-head", "--filter=blob:none"]
        subprocess.run(["git", "init", "--quiet", "--bare", repo], check=True)
        subprocess.run(git + fetch + ["--depth=1", self.url + name, commit], check=True)
        output = subprocess.run(git + ["ls-tree", "-r", "-z", commit], stdout=subprocess.PIPE, check=True).stdout
        files, links = [], {}
        for entry in output.decode(errors="surrogateescape").split("\0"):
            if entry:
                info, _, file = entry.partition("\t")
                files.append(file)
                if info.startswith("120000 "):
                    links[file] = info.split(" ")[2]
        if links:
            subprocess.run(git + fetch + ["--stdin", self.url + name], check=True, text=True,
                           input="".join(blob + "\n" for blob in sorted(set(links.values()))))
            for file, blob in links.items():
                links[file] = subprocess.run(
                    git + ["cat-file", "blob", blob], stdout=subprocess.PIPE, check=True).stdout.decode()
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump({"files": files, "links": links}, f)
        os.rename(path + ".new", path)

    def check_out(self, project: str, patterns: List[str], directory: str):
        """Write the files of a project that match patterns, as in .gitignore, to a directory."""
        name, commit = self.manifest[project]
        if os.path.exists(os.path.join(directory, ".git")):
            return
        os.makedirs(directory, exist_ok=True)
        git = ["git", "-C", directory]
        for command in (["init", "--quiet"], ["config", "remote.origin.url", self.url + name],
                        ["config", "remote.origin.promisor", "true"],
                        ["config", "remote.origin.partialclonefilter", "blob:none"],
                        ["sparse-checkout", "set", "--no-cone", *patterns],
                        ["fetch", "--quiet", "--no-tags", "--depth=1", "origin", commit],
                        ["checkout", "--quiet", "--detach", commit]):
            subprocess.run(git + command, check=True)

    def links_below(self, directory: str) -> Dict[str, str]:
        """The symbolic links below a directory, with the paths that they lead to."""
        return {path: self._links[path] for path in self.below(directory) if path in self._links}

    def link_in(self, path: str) -> Optional[str]:
        """The symbolic link that a path goes through, if any."""
        project = self.project_of(path)
        if project is None:
            return None
        self.listing(project)
        while path and path not in self._links:
            path = os.path.dirname(path)
        return path or None

    def real_path(self, path: str) -> str:
        """The path without symbolic links."""
        for _ in range(20):
            link = self.link_in(path)
            if link is None:
                break
            path = os.path.normpath(os.path.join(self._links[link], os.path.relpath(path, link)))
        return path

    def below(self, directory: str) -> List[str]:
        """All files below a directory."""
        prefix = os.path.join(directory, "") if directory else ""
        result = []
        for project in self._projects(directory):
            files = self.listing(project)
            start = bisect.bisect_left(files, prefix)
            for path in files[start:]:
                if not path.startswith(prefix):
                    break
                result.append(path)
        return result

    def is_directory(self, path: str) -> bool:
        prefix = os.path.join(path, "")
        project = self.project_of(path)
        if project:
            files = self.listing(project)
            position = bisect.bisect_left(files, prefix)
            if position < len(files) and files[position].startswith(prefix):
                return True
        return bool(self.projects_below(path))

    def is_file(self, path: str) -> bool:
        project = self.project_of(path)
        if project is None:
            return False
        files = self.listing(project)
        position = bisect.bisect_left(files, path)
        return position < len(files) and files[position] == path

    def find(self, pattern: str) -> List[str]:
        """The files that match a pattern, in the order of Soong: those in a directory before those below it.

        Links to directories are followed where the pattern names them, not where it has a wildcard.
        """
        directory = re.split(r"[*?\[]", pattern)[0].rpartition("/")[0]
        expression, real = _pattern(pattern), self.real_path(directory)
        found = self.below(real)
        if real != directory:
            found = [os.path.join(directory, os.path.relpath(p, real)) for p in found]
        return sorted((p for p in found if expression.fullmatch(p)), key=glob_order)
