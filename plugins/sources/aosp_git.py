"""aosp_git - stage part of an AOSP git project at a pinned commit

AOSP's prebuilts repositories are far too large to mirror in full (the clang
repository alone carries several complete toolchains), so this source makes a
blobless, depth 1 fetch of a single commit and then downloads only the files
selected by ``subdir`` and ``paths``.

**Usage:**

.. code:: yaml

   kind: aosp_git

   # The project, normally by way of the ``aosp`` alias
   url: aosp:platform/external/zlib

   # Tag or branch to follow with ``bst source track``
   track: android-17.0.0_r2

   # The commit to build
   ref: e0436b83e21fce225a50a4c1327be6f7261d1076

   # Optional: directory in the repository to stage as the root
   subdir: contrib

   # Optional: git pathspecs, relative to ``subdir``, to stage. The default
   # is to stage everything.
   paths:
   - bin/clang-22
   - ":(exclude)docs"
"""

import hashlib
import os
import re
import tempfile
from contextlib import contextmanager

from buildstream import Source, SourceError, SourceInfoMedium, SourceVersionType, utils


class AospGitSource(Source):

    BST_MIN_VERSION = "2.5"

    def configure(self, node):
        node.validate_keys(["url", "track", "ref", "subdir", "paths", *Source.COMMON_CONFIG_KEYS])

        self.original_url = node.get_str("url")
        self.tracking = node.get_str("track", None)
        self.subdir = node.get_str("subdir", "").strip("/")
        self.paths = node.get_str_list("paths", [])
        self.mark_download_url(self.original_url)
        self.load_ref(node)

    def preflight(self):
        self.host_git = utils.get_host_tool("git")

    def get_unique_key(self):
        return [self.original_url, self.ref, self.subdir, self.paths]

    def load_ref(self, node):
        self.ref = node.get_str("ref", None)
        if self.ref is not None and not re.fullmatch(r"[0-9a-f]{40}", self.ref):
            raise SourceError("{}: ref must be a full commit id, got '{}'".format(self, self.ref), reason="invalid-ref")

    def get_ref(self):
        return self.ref

    def set_ref(self, ref, node):
        node["ref"] = self.ref = ref

    def track(self):  # pylint: disable=arguments-differ
        if not self.tracking:
            return None

        url = self.translate_url(self.original_url)
        # An annotated tag is followed by a "^{}" entry naming its commit
        names = [
            "refs/tags/{}^{{}}".format(self.tracking),
            "refs/tags/{}".format(self.tracking),
            "refs/heads/{}".format(self.tracking),
        ]
        with self.timed_activity("Tracking {} from {}".format(self.tracking, url)):
            _, output = self.check_output(
                [self.host_git, "ls-remote", url, *names],
                fail="Failed to list the refs of {}".format(url),
                fail_temporarily=True,
            )
        refs = {name: sha for sha, name in (line.split("\t") for line in output.splitlines())}
        for name in names:
            if name in refs:
                return refs[name]
        raise SourceError("{}: no tag or branch '{}' in {}".format(self, self.tracking, url), reason="track-not-found")

    def is_cached(self):
        # The directory is renamed into place once complete, see fetch()
        return os.path.isdir(self._repo())

    def fetch(self):  # pylint: disable=arguments-differ
        if self.is_cached():
            return

        url = self.translate_url(self.original_url)
        with self.timed_activity("Fetching {} from {}".format(self.ref[:12], url)), self.tempdir() as tmpdir:
            repo = os.path.join(tmpdir, "repo")

            self.call([self.host_git, "init", "--quiet", "--bare", repo], fail="Failed to initialize repository")
            for key, value in (
                ("remote.origin.url", url),
                ("remote.origin.promisor", "true"),
                ("remote.origin.partialclonefilter", "blob:none"),
                ("gc.auto", "0"),
                ("maintenance.auto", "false"),
            ):
                self.call([self.host_git, "-C", repo, "config", key, value], fail="Failed to configure repository")

            self.call(
                [self.host_git, "-C", repo, "fetch", "--quiet", "--no-tags", "--depth=1", "origin", self.ref],
                fail="Failed to fetch {} from {}".format(self.ref, url),
                fail_temporarily=True,
            )

            self._fetch_blobs(repo)

            # Make sure that it can be staged before saying that it is cached
            self._checkout(repo, os.path.join(tmpdir, "worktree"))

            # Another element using the same source may have got here first
            try:
                utils.move_atomic(repo, self._repo())
            except utils.DirectoryExistsError:
                pass

    def stage(self, directory):
        with self.timed_activity("Staging {} from {}".format(self.ref[:12], self.original_url), silent_nested=True):
            self._checkout(self._repo(), directory)

    def collect_source_info(self):
        return [
            self.create_source_info(
                self.translate_url(self.original_url),
                SourceInfoMedium.GIT,
                SourceVersionType.COMMIT,
                self.ref,
                version_guess=self.tracking,
            )
        ]

    # The repository is specific to the selected files, so that its presence
    # means that they are all available.
    def _repo(self):
        key = hashlib.sha256(repr(self.get_unique_key()).encode()).hexdigest()
        return os.path.join(self.get_mirror_directory(), key)

    # Download the selected files. Git would do so by itself when checking them
    # out, but one at a time.
    def _fetch_blobs(self, repo):
        with self._index(repo) as env:
            _, output = self.check_output(
                [self.host_git, "ls-files", "--stage", "-z", "--error-unmatch", "--", *self._pathspecs()],
                env=env,
                fail="Failed to find the files to stage",
            )

        # "<mode> <object> <stage>\t<path>", mode 160000 being a submodule
        entries = [entry.split("\t")[0].split(" ") for entry in output.split("\0") if entry]
        blobs = sorted({blob for mode, blob, _ in entries if mode != "160000"})

        with tempfile.TemporaryFile("w+") as stdin:
            stdin.writelines(blob + "\n" for blob in blobs)
            stdin.seek(0)
            self.call(
                [
                    self.host_git,
                    # There is nothing to tell the server that we have
                    "-c",
                    "fetch.negotiationAlgorithm=noop",
                    "-C",
                    repo,
                    "fetch",
                    "--quiet",
                    "--no-tags",
                    "--no-write-fetch-head",
                    "--filter=blob:none",
                    "--stdin",
                    "origin",
                ],
                stdin=stdin,
                fail="Failed to download {} files".format(len(blobs)),
                fail_temporarily=True,
            )

    def _checkout(self, repo, worktree):
        os.makedirs(worktree, exist_ok=True)
        with self._index(repo) as env:
            self.call(
                [self.host_git, "checkout", "--quiet", "--", *self._pathspecs()],
                cwd=worktree,
                env={**env, "GIT_WORK_TREE": worktree},
                fail="Failed to check out {}".format(self.ref),
            )

    def _pathspecs(self):
        return self.paths or ["."]

    # The environment for git commands that work on the files below subdir
    @contextmanager
    def _index(self, repo):
        with self.tempdir() as tmpdir:
            env = {
                **os.environ,
                "GIT_DIR": repo,
                "GIT_WORK_TREE": tmpdir,
                "GIT_INDEX_FILE": os.path.join(tmpdir, "index"),
                # Fail, rather than access the network, if a file is missing
                "GIT_NO_LAZY_FETCH": "1",
            }
            treeish = "{}:{}".format(self.ref, self.subdir) if self.subdir else self.ref
            self.call(
                [self.host_git, "read-tree", treeish],
                env=env,
                fail="Failed to read {}".format(treeish),
            )
            yield env


def setup():
    return AospGitSource
