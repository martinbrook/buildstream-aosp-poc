"""AOSP C/C++ build element plugin for BuildStream.

Builds what Soong calls cc_library, cc_library_static, cc_library_shared,
cc_library_headers and cc_binary for an Android device, with the compiler
flags that Soong uses. The variables to set and the command templates are in
aosp_cc.yaml.
"""

from buildstream import BuildElement


class AospCcElement(BuildElement):

    BST_MIN_VERSION = "2.0"


def setup():
    return AospCcElement
