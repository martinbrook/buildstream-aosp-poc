"""aosp_tree - stage files of the Android source tree, whatever git projects they are in

Android consists of more than a thousand git projects, each checked out at some
path. A manifest file in this BuildStream project lists them with the commits to
build. This source takes paths in the tree and finds the projects itself.

Each project is one blobless, depth 1 repository on disk, however many elements
use it. If its URL is that of a local directory, nothing is copied.

**Usage:**

.. code:: yaml

   kind: aosp_tree

   # The projects, by path in the tree: {"bionic": ["platform/bionic", "<commit>"]}.
   # Set in project.conf
   manifest: manifests/android-17.0.0_r2.json

   # Prefix of the URLs of projects, normally by way of an alias. Set in project.conf
   url: "aosp:"

   # Files and directories to stage, by path in the tree
   files:
   - bionic/libc/bionic/abort.cpp

   # Directories of which only the headers are staged
   headers:
   - bionic/libc/include

   # Directories to leave out of the above
   except:
   - bionic/libc/include/bits
"""

import fcntl
import hashlib
import json
import os
import re
import subprocess
from contextlib import contextmanager

from buildstream import Source, SourceError, SourceInfoMedium, SourceVersionType, utils

# What is included by other files. Those without an extension are of the C++ standard library
HEADER = re.compile(r"(^|/)[^/.]+$|\.(h|hh|hpp|hxx|h\+\+|H|inc|inl|def|ipp|tcc|td|in|x|macros|modulemap)$")

SUBMODULE = "160000"
LINK = "120000"


class AospTreeSource(Source):

    BST_MIN_VERSION = "2.5"

    # Manifests that were read, by their path
    _manifests = {}

    def configure(self, node):
        node.validate_keys(["manifest", "url", "files", "headers", "except", *Source.COMMON_CONFIG_KEYS])
        self.url = node.get_str("url")
        self.files = node.get_str_list("files", [])
        self.headers = node.get_str_list("headers", [])
        self.left_out = node.get_str_list("except", [])
        manifest = self._read_manifest(os.path.join(self.get_project_directory(), node.get_str("manifest")))

        # The paths to stage, by project
        self.projects = {}
        for kind, paths in (("files", self.files), ("headers", self.headers)):
            for path in paths:
                project = self._project_of(path, manifest)
                name, commit = manifest[project]
                self.projects.setdefault((project, name, commit), {"files": [], "headers": []})[kind].append(path)
        for _, name, _ in self.projects:
            self.mark_download_url(self.url + name)

    def preflight(self):
        self.host_git = utils.get_host_tool("git")

    def get_unique_key(self):
        return [self.url, [list(project) for project in self.projects], self.files, self.headers, self.left_out]

    # The manifest names the commits, so there is nothing to track
    def load_ref(self, node):
        pass

    def get_ref(self):
        return None if not self.projects else [commit for _, _, commit in self.projects]

    def set_ref(self, ref, node):
        pass

    def is_cached(self):
        return os.path.exists(self._marker())

    def fetch(self):  # pylint: disable=arguments-differ
        for (project, name, commit), paths in self.projects.items():
            url = self.translate_url(self.url + name)
            repo = self._repo(name)
            with self._locked(repo):
                self._prepare(repo, url, commit)
                blobs = sorted({blob for _, blob, _ in self._list(repo, project, commit, paths)})
                missing = self._missing(repo, blobs)
                if missing:
                    self._download(repo, missing, name)
        os.makedirs(os.path.dirname(self._marker()), exist_ok=True)
        with open(self._marker(), "w", encoding="utf-8"):
            pass

    def stage(self, directory):
        for (project, name, commit), paths in self.projects.items():
            repo = self._repo(name)
            entries = self._list(repo, project, commit, paths)
            for (mode, _, path), content in zip(entries, self._read(repo, [blob for _, blob, _ in entries])):
                target = os.path.join(directory, path)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                if mode == LINK:
                    os.symlink(content, target)
                    continue
                with open(target, "wb") as f:
                    f.write(content)
                os.chmod(target, 0o755 if mode == "100755" else 0o644)

    def collect_source_info(self):
        return [
            self.create_source_info(
                self.translate_url(self.url + name), SourceInfoMedium.GIT, SourceVersionType.COMMIT, commit)
            for _, name, commit in self.projects
        ]

    # ---- Paths ---------------------------------------------------------------

    @classmethod
    def _read_manifest(cls, path):
        if path not in cls._manifests:
            with open(path, encoding="utf-8") as f:
                cls._manifests[path] = json.load(f)
        return cls._manifests[path]

    def _project_of(self, path, manifest):
        project = path
        while project and project not in manifest:
            project = os.path.dirname(project)
        if not project:
            raise SourceError("{}: '{}' is not in any project".format(self, path), reason="no-project")
        return project

    # The files to stage, as a mode, a blob and the path in the tree
    def _list(self, repo, project, commit, paths):
        def relative(path):
            return os.path.relpath(path, project)

        everything = [relative(p) for p in paths["files"] + paths["headers"]]
        _, output = self.check_output(
            [self.host_git, "-C", self._reader(), "ls-tree", "-r", "-z", commit, "--", *([] if "." in everything else everything)],
            env=self._env(repo),
            fail="Failed to list the files of {}".format(project),
        )
        left_out = tuple(os.path.join(p, "") for p in self.left_out)
        headers = tuple("" if p == "." else os.path.join(p, "") for p in map(relative, paths["headers"]))
        files = {relative(p) for p in paths["files"]}
        directories = tuple("" if p == "." else os.path.join(p, "") for p in files)
        result, found = [], set()
        for entry in output.split("\0"):
            if not entry:
                continue
            info, _, path = entry.partition("\t")
            mode, _, blob = info.split(" ")
            found.add(path)
            if mode == SUBMODULE:
                continue
            full = os.path.join(project, path)
            if path not in files:
                if full.startswith(left_out):
                    continue
                if not path.startswith(directories) and not (path.startswith(headers) and HEADER.search(path)):
                    continue
            result.append((mode, blob, full))
        for path in files - found - {"."}:
            if not any(other.startswith(path + "/") for other in found):
                raise SourceError("{}: there is no '{}' in {}".format(self, path, project), reason="no-file")
        return result

    # ---- Repositories --------------------------------------------------------

    # Git tries to download what is missing, or gives up, in a repository that is known to be incomplete. So its
    # files are read by way of one that knows nothing.
    def _reader(self):
        reader = os.path.join(self.get_mirror_directory(), "reader")
        if not os.path.isdir(reader):
            with self._locked(reader):
                if not os.path.isdir(reader):
                    self.call([self.host_git, "init", "--quiet", "--bare", reader + ".new"],
                              fail="Failed to initialize repository")
                    os.rename(reader + ".new", reader)
        return reader

    @staticmethod
    def _env(repo):
        return {**os.environ, "GIT_OBJECT_DIRECTORY": os.path.join(repo, "objects")}

    def _repo(self, name):
        return os.path.join(self.get_mirror_directory(), utils.url_directory_name(self.url + name))

    # A file that says that all that this source needs was downloaded
    def _marker(self):
        key = hashlib.sha256(repr(self.get_unique_key()).encode()).hexdigest()
        return os.path.join(self.get_mirror_directory(), "fetched", key[:2], key)

    @contextmanager
    def _locked(self, repo):
        with open(repo + ".lock", "w", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def _git(self, repo, *arguments, fail, **options):
        self.call([self.host_git, "-C", repo, *arguments], fail=fail, **options)

    def _prepare(self, repo, url, commit):
        if not os.path.isdir(repo):
            temporary = repo + ".new"
            self.call([self.host_git, "init", "--quiet", "--bare", temporary], fail="Failed to initialize repository")
            for key, value in (
                ("remote.origin.url", url),
                ("remote.origin.promisor", "true"),
                ("remote.origin.partialclonefilter", "blob:none"),
                ("gc.auto", "0"),
                ("maintenance.auto", "false"),
            ):
                self._git(temporary, "config", key, value, fail="Failed to configure repository")
            objects = self._local_objects(url)
            if objects:
                with open(os.path.join(temporary, "objects", "info", "alternates"), "w", encoding="utf-8") as f:
                    f.write(objects + "\n")
            os.rename(temporary, repo)
        if self._missing(repo, [commit]):
            self._git(repo, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--depth=1", "origin", commit,
                      fail="Failed to fetch {} from {}".format(commit, url), fail_temporarily=True)

    @staticmethod
    def _local_objects(url):
        if not url.startswith("file://"):
            return None
        path = url[len("file://"):]
        for repo in (path + ".git", path):
            objects = os.path.join(repo, "objects")
            if os.path.isdir(objects):
                return os.path.realpath(objects)
        return None

    def _run(self, repo, arguments, objects):
        return subprocess.run([self.host_git, "-C", self._reader(), *arguments], check=True,
                              input="".join(o + "\n" for o in objects).encode(), stdout=subprocess.PIPE, env=self._env(repo)).stdout

    def _missing(self, repo, objects):
        output = self._run(repo, ["cat-file", "--batch-check=%(objectname)"], objects)
        return [line.split()[0] for line in output.decode().splitlines() if line.endswith(" missing")]

    def _download(self, repo, blobs, name):
        with self.tempdir() as directory:
            path = os.path.join(directory, "blobs")
            with open(path, "w", encoding="utf-8") as f:
                f.writelines(blob + "\n" for blob in blobs)
            with open(path, encoding="utf-8") as stdin:
                # There is nothing to tell the server that we have
                self._git(repo, "-c", "fetch.negotiationAlgorithm=noop", "fetch", "--quiet", "--no-tags",
                          "--no-write-fetch-head", "--filter=blob:none", "--stdin", "origin", stdin=stdin,
                          fail="Failed to download {} files of {}".format(len(blobs), name), fail_temporarily=True)

    # The contents of blobs, in order
    def _read(self, repo, blobs):
        output = memoryview(self._run(repo, ["cat-file", "--batch"], blobs))
        position = 0
        for _ in blobs:
            end = position
            while output[end] != 0x0A:
                end += 1
            size = int(bytes(output[position:end]).split()[2])
            yield bytes(output[end + 1:end + 1 + size])
            position = end + 1 + size + 1


def setup():
    return AospTreeSource
