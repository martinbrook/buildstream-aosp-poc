"""Write the elements for modules of Android, and for all that these need, below elements/android.

    python3 -m tools.bp2bst.android AOSP MODULE@VARIANT...
    python3 -m tools.bp2bst.android AOSP --native --java
    python3 -m tools.bp2bst.android AOSP --selection

The last writes the elements that are kept in this repository, see android-modules.yaml.

AOSP is a directory with the Android.bp files, and with build/release and build/soong: a checkout, or the result of
"python3 -m tools.bp2bst.android --checkout AOSP". What other files there are comes from the git projects.
"""

import argparse
import collections
import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

import yaml

from .cc_deps import CC_TYPES, CcVariant
from .cc_flags import BPF_TYPES, CcFlags, Defaults
from .check import load_tree, parse_java_variant, parse_variant
from .elements import API_LEVELS, Elements, load_api_levels
from .git_tree import GitTree
from .graph import walk
from .java_actions import JavaActions
from .java_deps import JAVA_TYPES
from .other_deps import FILESYSTEM_TYPES, OtherResolver
from .product import load_product
from .rust_actions import Actions
from .rust_deps import RUST_TYPES
from .sepolicy import POLICY_TYPES


# Stubs without any symbol, for which the linker refuses the version script. Nothing uses them, and Soong only plans them
EMPTY_STUBS = {
    ("libartpalette-system", "shared"): {"1", "2", "3", "4", "5", "6"},
    ("libbinder_rpc_unstable", "shared"): {"current"},
}
# Files that describe the modules: Android.bp files name others with this ending, and the last two end the search for them
DESCRIPTIONS = ["*.bp", ".out-dir", ".find-ignore"]
# What is needed from projects besides these
EXTRA_FILES = {"external/error_prone": ["/soong/error_prone.go"]}


def check_out(files: GitTree, directory: str):
    """Get the files that describe the modules."""
    everything = ("build/release", "build/soong")

    def get(project):
        patterns = ["/*"] if project in everything else [*DESCRIPTIONS, *EXTRA_FILES.get(project, [])]
        files.check_out(project, patterns, os.path.join(directory, project))

    with ThreadPoolExecutor(8) as executor:
        list(executor.map(get, files.manifest))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("aosp")
    parser.add_argument("modules", nargs="*")
    parser.add_argument("--native", action="store_true",
                        help="all modules in C, C++ and Rust that the device needs, as android/native.bst")
    parser.add_argument("--java", action="store_true",
                        help="all modules in Java and Kotlin, and apps, that the device needs, as android/java.bst")
    parser.add_argument("--packaging", action="store_true",
                        help="the SELinux policy and small files as android/packaging.bst, "
                             "the packages as android/apexes.bst and the images as android/images.bst")
    parser.add_argument("--selection", action="store_true", help="those of android-modules.yaml")
    parser.add_argument("--checkout", action="store_true", help="get the files of AOSP first")
    parser.add_argument("--product-dir", default="products/aosp_cf_x86_64_only_phone")
    parser.add_argument("--manifest", default="manifests/android-17.0.0_r2.json")
    parser.add_argument("--url", default="https://android.googlesource.com/", help="of the git projects")
    parser.add_argument("--cache", default=os.path.expanduser("~/.cache/bp2bst"), help="for the names of files")
    parser.add_argument("--output-dir", default=".", help="the BuildStream project")
    args = parser.parse_args()

    files = GitTree(args.manifest, args.cache, args.url)
    if args.checkout:
        check_out(files, args.aosp)
    if args.selection:
        with open("android-modules.yaml", encoding="utf-8") as f:
            selection = yaml.safe_load(f)
        args.local = selection["local"]
        for path, directory in args.local.items():
            files.add_local(path, directory)
        failed = 0
        for args.group, args.product_dir in selection["products"].items():
            args.modules = {group: modules for group, modules in selection["modules"].items()
                            if args.group in selection["only"].get(group, [args.group])}
            failed |= generate(args, files, parser)
        return failed
    args.group = "android"
    return generate(args, files, parser) if args.modules or args.native or args.java or args.packaging else 0


def generate(args, files: GitTree, parser: argparse.ArgumentParser) -> int:
    """Write the elements for a product."""
    product = load_product(args.product_dir, args.aosp)
    args.images, args.product = None, os.path.basename(os.path.normpath(args.product_dir))
    args.local = {**getattr(args, "local", {}), **product.local}
    for path, directory in product.local.items():
        files.add_local(path, directory)
    product.settings.find, product.settings.links = files.find, files.links_below
    tree = load_tree(args, product)
    resolver = OtherResolver(tree, product.config, product.settings, product.targets)
    soong = os.path.join(args.aosp, "build", "soong")
    defaults = Defaults(soong, product.config.release_flags,
                        product.settings.page_size, product.settings.page_size_macro)
    flags = CcFlags(resolver, defaults)
    elements = Elements(Actions(flags, soong), JavaActions(flags, soong), files, defaults.clang_dir, args.group,
                        product.patches)

    targets = {(t.os, t.variation): t for t in product.targets}
    arches = sorted({t.variation for t in product.targets}, key=len, reverse=True)
    top = []
    if args.selection:
        device = next(t for t in product.targets if t.is_device and not t.native_bridge)
        for group, name, end in ((g, *item) for g, modules in args.modules.items() for item in modules.items()):
            module, variant = tree.find(name), parse_variant(f"android_{device.variation}{end}", targets, arches)
            elements.add(module, variant)
            top.append((group, name, elements.actions.flags.out_dir(module, variant)))
    for argument in () if args.selection else args.modules:
        name, _, variant = argument.partition("@")
        module = tree.find(name)
        java = module is not None and (module.type in JAVA_TYPES or variant.endswith("_common"))
        common = {(t.os, "common"): t for t in map(resolver.common_target, (True, False))}
        variant = parse_java_variant(variant, common, []) if java else parse_variant(variant, targets, arches)
        if module is None or variant is None:
            parser.error(f"there is no {argument}")
        elements.add(module, variant)
    groups = {}
    if args.native or args.java or args.packaging:
        target = resolver.common_target(device=True)
        graph = walk(resolver, [(m, CcVariant(target)) for m in tree.all_modules() if m.type == "android_device"])
        kinds = [("native", CC_TYPES | RUST_TYPES | BPF_TYPES | {"ndk_library"})] * args.native
        kinds += [("java", JAVA_TYPES)] * args.java
        kinds += [("packaging", POLICY_TYPES | {"notice_xml"} | elements.small_files.makers.keys()), ("apexes", {"apex", "apex_vndk"}),
                  ("images", FILESYSTEM_TYPES | elements.images.makers.keys())] * args.packaging
        for group, types in kinds:
            groups[group] = []
            for node in graph.deps:
                module, variant = graph.modules[node], graph.variants[node]
                if module.type in types and variant.version not in EMPTY_STUBS.get((module.name, variant.link), ()):
                    elements.add(module, variant)
                    groups[group].append(elements.actions.flags.out_dir(module, variant))

    output = os.path.join(args.output_dir, "elements")
    shutil.rmtree(os.path.join(output, args.group), ignore_errors=True)
    elements.write(output)
    for group, directories in groups.items():
        elements.write_group(output, f"android/{group}.bst", directories)
    if args.selection:
        for _, name, directory in top:
            elements.write_group(output, f"{args.group}/{name}.bst", [directory])
        for group in args.modules:
            elements.write_group(output, f"{args.group}/{group}.bst", [d for g, _, d in top if g == group])
    levels = load_api_levels(os.path.join(soong, "android"))
    with open(os.path.join(args.output_dir, "sources/android-tools/files", API_LEVELS), "w", encoding="utf-8") as f:
        json.dump(levels, f, sort_keys=True, separators=(",", ":"))
    print(f"{len(elements.recipes)} elements")
    reasons = collections.defaultdict(list)
    for directory, reason in elements.unsupported.items():
        reasons[reason].append(directory)
    for reason, directories in sorted(reasons.items()):
        print(f"Not supported: {reason}: {len(directories)}, such as {directories[0]}")
    for name, paths in sorted(elements.missing.items()):
        print(f"Missing for {name}: {', '.join(sorted(paths)[:4])}")
    return 1 if elements.unsupported or elements.missing else 0


if __name__ == "__main__":
    sys.exit(main())
