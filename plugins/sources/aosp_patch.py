"""aosp_patch - change files that the sources before it have staged

**Usage:**

.. code:: yaml

   kind: aosp_patch

   # A patch in the format of git, in this BuildStream project
   path: products/kw_arm64/patches/NetBpfLoad.patch

   # The directory that the paths in the patch start at, normally with "directory", which all sources have
   directory: packages/modules/Connectivity

All files that the patch changes have to be there, and nothing is changed if a part of it does not fit.
"""

import os

from buildstream import Source, utils


class AospPatchSource(Source):

    BST_MIN_VERSION = "2.5"
    BST_REQUIRES_PREVIOUS_SOURCES_STAGE = True

    def configure(self, node):
        node.validate_keys(["path", *Source.COMMON_CONFIG_KEYS])
        self.path = self.node_get_project_path(node.get_scalar("path"), check_is_file=True)
        self.patch = os.path.join(self.get_project_directory(), self.path)

    def preflight(self):
        self.host_git = utils.get_host_tool("git")

    def get_unique_key(self):
        return [self.path, utils.sha256sum(self.patch)]

    # The patch is in the project, so there is nothing to track or to fetch
    def is_resolved(self):
        return True

    def is_cached(self):
        return True

    def load_ref(self, node):
        pass

    def get_ref(self):
        return None

    def set_ref(self, ref, node):
        pass

    def fetch(self):  # pylint: disable=arguments-differ
        pass

    def stage(self, directory):
        # In a repository, git would leave out what is not below the current directory
        env = {**os.environ, "GIT_CEILING_DIRECTORIES": os.path.dirname(os.path.realpath(directory))}
        self.call([self.host_git, "apply", "--whitespace=nowarn", self.patch], cwd=directory, env=env,
                  fail="{} does not fit".format(self.path))

    def get_source_fetchers(self):
        return []


def setup():
    return AospPatchSource
