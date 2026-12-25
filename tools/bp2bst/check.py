#!/usr/bin/env python3
"""Check what bp2bst makes of an AOSP tree against Soong.

Usage:
    python3 -m tools.bp2bst.check variants AOSP REFERENCE
    python3 -m tools.bp2bst.check reachable REFERENCE [MODULE...]

REFERENCE is a directory with data from a Soong build:
    *.variables       the soong.variables files of the product
    variants.tsv.gz   name, type, directory, variant
    deps.tsv.gz       name, variant, dependency, its variant, tag

"variants" compares operating systems, partitions and architectures. "reachable" counts
what a module, by default the device, needs directly or indirectly.
"""

import argparse
import collections
import csv
import dataclasses
import glob
import gzip
import os
import re
import sys

from .evaluator import EvalError
from .product import load_soong_variables
from .tree import NAME_SUFFIXES, Tree
from .variants import COMMON, COMMON_OS, MODULE_TYPES, Variant, base_variants

IMAGE = re.compile(
    r"_((?:vendor_|debug_|ota_recovery_)?ramdisk|recovery|(?:vendor|product)(?:\.\w+?)?)_"
    r"(?=$|common|native_bridge|lfi_|arm|x86|riscv)")

OSES = ["linux_glibc", "linux_bionic", "linux_musl", "darwin", "windows", "android", COMMON_OS]


# Types that only hold information for other modules, so that they need no build element of their own
INFORMATION = re.compile(
    r"license(_kind)?$|package$|team$|filegroup$|dirgroup$|aconfig_values$|aconfig_value_set$|.*_defaults$|"
    r"(aidl|hidl)_interface$|aidl_library$|hidl_package_root$|java_api_contribution(_import)?$|apex_contributions$|"
    r"bootstrap_go_package$|blueprint_go_binary$|cc_library_headers$|cc_prebuilt_library_headers$|kernel_headers$"
)


def base_type(module_type):
    """Without what Soong adds to the types of modules that other modules create."""
    return re.split(r"\.go_|__", module_type)[0]


def read_tsv(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        yield from csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)


def base_of(variant, arches):
    """The OS and architecture in the name of a variant, such as android_vendor_x86_64_shared."""
    os_name = next((o for o in OSES if variant == o or variant.startswith(o + "_")), "")
    if not os_name:
        return Variant()
    rest = variant[len(os_name):] + "_"
    arch = next((a for a in arches if f"_{a}_" in rest), "")
    image = IMAGE.match(rest)
    return Variant(os_name, arch, image.group(1) if image else "")


def check_variants(args):
    product = load_soong_variables(sorted(glob.glob(os.path.join(args.reference, "*.variables"))))
    print("Targets:", ", ".join(f"{t.os} {t.variation}" for t in product.targets))
    arches = sorted({t.variation for t in product.targets} | {COMMON}, key=len, reverse=True)
    arches = [f"lfi_{a}" for a in arches] + arches

    reference = collections.defaultdict(set)
    types = {}
    for name, module_type, directory, variant in read_tsv(os.path.join(args.reference, "variants.tsv.gz")):
        if name != "name":
            reference[name, directory].add(base_of(variant, arches))
            types[name, directory] = module_type

    if args.only:
        with open(args.only, encoding="utf-8") as f:
            needed = {line.split("\t")[0] for line in f}
        reference = {key: value for key, value in reference.items() if key[0] in needed}
        print(f"Only the {len(reference)} modules that are needed")

    tree = Tree.load(args.aosp, product.soong_config)
    product.settings.root = args.aosp
    product.settings.product = args.product
    print(f"{tree.generate(product.config, product.settings)} modules that others create")
    print(f"{sum(1 for _ in tree.all_modules())} modules here, {len(reference)} in the reference")
    for problem in tree.problems[:20]:
        print("Problem:", problem)

    results = collections.defaultdict(collections.Counter)
    examples = collections.defaultdict(list)

    def record(module_type, result, example):
        results[module_type][result] += 1
        if len(examples[module_type, result]) < 3:
            examples[module_type, result].append(example)

    seen = set()
    for namespace, modules in tree.modules.items():
        for key, module in modules.items():
            names = [(n, module.path or ".") for n in (key, module.name)] + [(key, module.path)]
            if module.type in NAME_SUFFIXES or module.type == "ndk_library":
                names = names[:1]
            found = next((n for n in names if n in reference), None)
            if found is None:
                if not args.only:
                    record(module.type, "not in reference", str(module))
                continue
            seen.add(found)
            if module.type not in MODULE_TYPES:
                ok = reference[found] == {Variant()}
                record(module.type, "same" if ok else "unknown type", f"{module}: {_show(reference[found])}")
                continue
            try:
                ours = set(base_variants(tree, module, product.targets, product.config)) or {Variant()}
            except EvalError as e:
                record(module.type, "error", str(e)[:200])
                continue
            theirs = reference[found]
            record(module.type, "same" if ours == theirs else "different",
                   f"{module}: Soong {_show(theirs)}, here {_show(ours)}")

    total = sum(results.values(), collections.Counter())
    print("Total:", dict(total))
    generated = collections.Counter(types[key] for key in reference if key not in seen)
    print(f"Only in the reference: {sum(generated.values())}:", dict(generated.most_common(40)))
    for module_type, _ in generated.most_common(40):
        if base_type(module_type) not in ("package", "soong_namespace") and "soong_config" not in module_type:
            missing = [f"//{path}:{name}" for name, path in reference if (name, path) not in seen
                       and types[name, path] == module_type]
            print(f"    {module_type}:", ", ".join(missing[:4]))
    for module_type, counts in sorted(results.items(), key=lambda i: -(sum(i[1].values()) - i[1]["same"])):
        if set(counts) == {"same"}:
            continue
        print(f"\n{module_type}: {dict(counts)}")
        for result in counts:
            if result != "same":
                for example in examples[module_type, result]:
                    print(f"    {result}: {example}")


def _show(variants):
    return "[" + ", ".join(sorted("/".join(v for v in dataclasses.astuple(x) if v) or "-" for x in variants)) + "]"


def check_reachable(args):
    types = {}
    for name, module_type, _, variant in read_tsv(os.path.join(args.reference, "variants.tsv.gz")):
        types[name, variant] = module_type
    edges = collections.defaultdict(list)
    for name, variant, dep, dep_variant, tag in read_tsv(os.path.join(args.reference, "deps.tsv.gz")):
        edges[name, variant].append(((dep, dep_variant), tag))

    names = set(args.modules)
    start = [n for n, t in types.items() if n[0] in names or (not names and base_type(t) == "android_device")]
    print("Starting at:", ", ".join(" ".join(s) for s in start[:20]))
    seen, todo, tags = set(start), list(start), collections.Counter()
    while todo:
        for target, tag in edges[todo.pop()]:
            if target not in seen:
                seen.add(target)
                todo.append(target)
                tags[tag] += 1
    print(f"{len(seen)} variants of {len({n for n, _ in seen})} modules, of {len(types)} variants in all")
    systems = collections.Counter(next((o for o in OSES if v.startswith(o)), "none") for _, v in seen)
    print("By OS:", dict(systems.most_common()))
    kinds = collections.Counter(base_type(types.get(s, "?")) for s in seen)
    information = sum(count for kind, count in kinds.items() if INFORMATION.match(kind))
    print(f"{information} of them only hold information, {len(seen) - information} need building")
    generated = collections.Counter(types.get(s, "?") for s in seen if base_type(types.get(s, "?")) != types.get(s, "?"))
    print(f"{sum(generated.values())} are of modules that others create:", dict(generated.most_common(30)))
    print(f"By type, {len(kinds)} types:")
    covered = 0
    for index, (kind, count) in enumerate(kinds.most_common(), 1):
        covered += count
        if index <= args.top:
            print(f"    {count:6} {100 * covered / len(seen):5.1f}% {kind}")
    arches = r"(native_bridge_)?(lfi_)?(x86_64_silvermont|arm64_armv8-a|x86_64|x86|common)"
    kinds = collections.Counter(re.sub(arches, "ARCH", v) for n, v in seen if types.get((n, v), "").startswith("cc_"))
    print(f"C and C++ variants, {len(kinds)} kinds:", dict(kinds.most_common(args.top)))
    if args.save:
        with open(args.save, "w", encoding="utf-8") as f:
            f.writelines(f"{name}\t{variant}\n" for name, variant in sorted(seen))
    print("First reached through:", dict(tags.most_common(25)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    variants = commands.add_parser("variants")
    variants.add_argument("aosp")
    variants.add_argument("--product", default="aosp_cf_x86_64_only_phone", help="for the names of overlays")
    variants.add_argument("reference")
    variants.add_argument("--only", help="a file from reachable --save: leave out all other modules")
    variants.set_defaults(func=check_variants)
    reachable = commands.add_parser("reachable")
    reachable.add_argument("reference")
    reachable.add_argument("modules", nargs="*")
    reachable.add_argument("--save", help="write the names and variants to a file")
    reachable.add_argument("--top", type=int, default=100)
    reachable.set_defaults(func=check_reachable)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
