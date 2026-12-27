"""List what is installed on the partitions, to compare it with Soong's.

  python3 -m tools.bp2bst.list_installed AOSP [IMAGE...] > installed.tsv

Every line has the image, the path in it, the file that is copied there or the target of a link, and the module.
"""

import argparse
import os
import sys

from .android import load_tree
from .cc_deps import CcVariant
from .cc_flags import CcFlags, Defaults
from .elements import Elements
from .git_tree import GitTree
from .graph import walk
from .java_actions import JavaActions
from .other_deps import FILESYSTEM_TYPES, OtherResolver
from .product import load_product
from .rust_actions import Actions


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("aosp")
    parser.add_argument("images", nargs="*", help="modules, instead of all that the device uses")
    parser.add_argument("--product-dir", default="products/aosp_cf_x86_64_only_phone")
    parser.add_argument("--manifest", default="manifests/android-17.0.0_r2.json")
    parser.add_argument("--url", default="https://android.googlesource.com/")
    parser.add_argument("--cache", default=os.path.expanduser("~/.cache/bp2bst"))
    args = parser.parse_args()

    files, product = GitTree(args.manifest, args.cache, args.url), load_product(args.product_dir, args.aosp)
    args.product = os.path.basename(os.path.normpath(args.product_dir))
    names, args.images = args.images, None
    product.settings.find, product.settings.links = files.find, files.links_below
    tree = load_tree(args, product)
    resolver = OtherResolver(tree, product.config, product.settings, product.targets)
    soong = os.path.join(args.aosp, "build", "soong")
    defaults = Defaults(soong, product.config.release_flags, product.settings.page_size, product.settings.page_size_macro)
    flags = CcFlags(resolver, defaults)
    elements = Elements(Actions(flags, soong), JavaActions(flags, soong), files, defaults.clang_dir)
    phone = CcVariant(resolver.first_target(device=True))
    if names:
        images = [(tree.find(name), phone) for name in names]
    else:
        graph = walk(resolver, [(m, CcVariant(resolver.common_target(device=True))) for m in tree.all_modules()
                                if m.type == "android_device"])
        images = [(m, graph.variants[n]) for n, m in graph.modules.items() if m.type in FILESYSTEM_TYPES]
    for module, variant in images:
        for other in (False, True):
            name = module.name + ":system_other" * other
            for path, file in sorted(elements.filesystems.contents(module, variant, other).files.items()):
                print(name, path, file.link and f"-> {file.link}" or file.source, file.owner, sep="\t")
    return 0


if __name__ == "__main__":
    sys.exit(main())
