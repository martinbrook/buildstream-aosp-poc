"""Fetching of a few files from AOSP's git repositories."""

import os
import subprocess
from typing import List

AOSP_URL = "https://android.googlesource.com"


def _git(*args: str, cwd: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, stdout=subprocess.PIPE, text=True
    ).stdout.strip()


def checkout(url: str, tag: str, patterns: List[str], directory: str) -> str:
    """Check out the files matching patterns, and return the commit of the tag."""
    os.makedirs(directory)
    _git("init", "--quiet", cwd=directory)
    _git("remote", "add", "origin", url, cwd=directory)
    _git("config", "remote.origin.promisor", "true", cwd=directory)
    _git("config", "remote.origin.partialclonefilter", "blob:none", cwd=directory)
    _git("sparse-checkout", "set", "--no-cone", *patterns, cwd=directory)
    _git("fetch", "--quiet", "--no-tags", "--depth=1", "origin", f"refs/tags/{tag}", cwd=directory)
    _git("checkout", "--quiet", "--detach", "FETCH_HEAD", cwd=directory)
    return _git("rev-parse", "HEAD", cwd=directory)
