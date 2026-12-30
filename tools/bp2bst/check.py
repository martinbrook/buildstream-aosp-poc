#!/usr/bin/env python3
"""Check what bp2bst makes of an AOSP tree against Soong.

Usage:
    python3 -m tools.bp2bst.check variants AOSP REFERENCE
    python3 -m tools.bp2bst.check deps AOSP REFERENCE
    python3 -m tools.bp2bst.check walk AOSP REFERENCE --images PRODUCT.bp [MODULE...]
    python3 -m tools.bp2bst.check commands AOSP REFERENCE COMMANDS [MODULE...]
    python3 -m tools.bp2bst.check reachable REFERENCE [MODULE...]

REFERENCE is a directory with data from a Soong build:
    *.variables       the soong.variables files of the product
    variants.tsv.gz   name, type, directory, variant
    deps.tsv.gz       name, variant, dependency, its variant, tag

"variants" compares operating systems, partitions and architectures, "deps" what each
variant of a module needs of other modules, and how that is linked. "walk" follows
these from a module, by default the device, without using Soong's list. "reachable"
counts what a module, by default the device, needs directly or indirectly. "commands"
compares options for the compiler and linker with those that ninja.py wrote to COMMANDS.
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

from . import check_commands, check_java
from . import product as products
from .cc_deps import CC_TYPES, SANITIZERS, CcVariant
from .evaluator import EvalError
from .graph import walk
from .java_deps import JAVA_TYPES, OVERRIDE_TYPES, common
from .other_deps import OtherResolver
from .rust_deps import RUST_TYPES
from .tree import NAME_SUFFIXES, Tree
from .variants import COMMON, COMMON_OS, MODULE_TYPES, Target, Variant, base_variants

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


# What follows the architecture in the name of a variant
LINKING = re.compile(
    r"(?:_(?P<sdk>sdk))?(?:_(?P<link>static|shared))?(?:_(?P<version>\d+(?:\.\d+)?|current))?"
    r"(?:_(?P<rust>rlib|dylib|source))?(?:_(?P<std>rlib-std|dylib-std|rlib-core))?"
    r"(?:_(?P<hwasan>hwasan))?(?:_(?P<scs>scs))?(?:_(?P<cfi>cfi))?"
    r"(?:_afdo-(?P<afdo>.+?))?(?:_(?P<lto>lto-\w+?))?(?:_(?P<apex>apex\d+(?:_p)?|prebuilt_.+?))?(?:_(?P<sabi>sabi))?$")


def parse_variant(name, targets, arches):
    """The variant of a C, C++ or Rust module, None if it is something else."""
    base = base_of(name, arches)
    target = targets.get((base.os, base.arch))
    if target is None:
        return None
    match = LINKING.match(name[name.index(f"_{base.arch}") + 1 + len(base.arch):])
    if match is None:
        return None
    parts = match.groupdict()
    return CcVariant(target, base.image, parts["link"] or "", bool(parts["sdk"]), parts["version"] or "",
                     parts["rust"] or "", parts["std"] or "", bool(parts["cfi"]), parts["afdo"] or "",
                     parts["lto"] or "", parts["apex"] or "", bool(parts["sabi"]), scs=bool(parts["scs"]),
                     hwasan=bool(parts["hwasan"]))


def parse_java_variant(name, targets, overrides):
    """The variant of a Java module or an app, None if it is something else."""
    if not name:
        return CcVariant(Target("", ""))
    os_name, found, rest = name.partition(f"_{COMMON}")
    os_name, _, image = os_name.partition("_") if os_name.startswith("android_") else (os_name, "", "")
    target = targets.get((os_name, COMMON))
    if not found or target is None:
        return None
    rest = rest[1:]
    sanitizers = {}
    for name in SANITIZERS:
        sanitizers[name] = rest.startswith(f"{name}_")
        rest = rest.removeprefix(f"{name}_")
    override = next((o for o in overrides if rest == o or rest.startswith(o + "_")), "")
    return CcVariant(target, image, override=override, apex=rest[len(override):].lstrip("_"), **sanitizers)


def load_product(args):
    if args.product_dir:
        return products.load_product(args.product_dir, args.aosp)
    return products.load_soong_variables(sorted(glob.glob(os.path.join(args.reference, "*.variables"))))


def load_tree(args, product):
    images = args.images or args.product_dir and os.path.join(args.product_dir, "images.bp")
    tree = Tree.load(args.aosp, product.soong_config, product_file=images, local=getattr(args, "local", None))
    product.settings.root = args.aosp
    product.settings.product = args.product
    print(f"{tree.generate(product.config, product.settings)} modules that others create")
    return tree


# Dependencies that are not about compiling and linking
OTHER_TAGS = {
    "android/soong/android.licensesDependencyTag", "android/soong/android.defaultsDependencyTag",
    "android/soong/android.HostToolDepTagType", "android/soong/android.apexContributionsDepTag",
    "android/soong/android.prebuiltDependencyTag", "android/soong/aidl.interfaceDepTag",
    "android/soong/aidl.importInterfaceDepTag", "android/soong/dexpreopt.dex2oatDependencyTag",
}


def plain(name):
    return name[len("prebuilt_"):] if name.startswith("prebuilt_") else name


def check_deps(args):
    product = load_product(args)
    targets = {(t.os, t.variation): t for t in product.targets}
    arches = sorted({t.variation for t in product.targets}, key=len, reverse=True)
    tree = load_tree(args, product)
    resolver = OtherResolver(tree, product.config, product.settings, product.targets)
    code = CC_TYPES | RUST_TYPES | {"ndk_library"}
    targets.update({(t.os, COMMON): common(t) for t in product.targets if not t.native_bridge})
    overrides = sorted((m.name for m in tree.all_modules() if m.type in OVERRIDE_TYPES), key=len, reverse=True)
    modules = {}
    for names in tree.modules.values():
        for key, module in names.items():
            modules[key, module.path or "."] = modules[key, module.path] = module
            if module.type != "ndk_library":
                modules.setdefault((module.name, module.path or "."), module)
                modules.setdefault((module.name, module.path), module)

    only = None
    if args.only:
        with open(args.only, encoding="utf-8") as f:
            only = {tuple(line.rstrip("\n").split("\t")) for line in f}
    variants = collections.defaultdict(list)
    for name, _, directory, variant in read_tsv(os.path.join(args.reference, "variants.tsv.gz")):
        # The types in the reference do not tell what the modules that others create are
        module = modules.get((name, directory))
        if module is not None and not INFORMATION.match(module.type) \
                and (only is None or (name, variant) in only):
            variants[name, variant].append(module)
    edges = collections.defaultdict(list)
    for name, variant, dep, dep_variant, tag in read_tsv(os.path.join(args.reference, "deps.tsv.gz")):
        ignored = tag in OTHER_TAGS and not (dep.endswith("_interface") and name.endswith("-source"))
        if (name, variant) in variants and not ignored and dep != "all_apex_contributions":
            edges[name, variant].append((plain(dep), dep_variant, tag))

    results = {"C, C++ and Rust": collections.Counter(), "Java": collections.Counter(), "Others": collections.Counter()}
    problems = collections.defaultdict(list)
    counts = collections.Counter()

    def record(result, text):
        counts[result] += 1
        problems[result].append(text)

    # The dependencies in the reference do not tell which namespace a module is in
    ambiguous = [key for key, found in variants.items() if len(found) > 1]
    print(f"{len(ambiguous)} variants of modules in several namespaces are left out:", *sorted(ambiguous)[:10])
    for (name, variant), (module, *others) in sorted(variants.items(), key=lambda i: (i[1][0].path, i[0])):
        if others:
            continue
        java = module.type in JAVA_TYPES
        common_code = module.type not in code and (not variant or f"_{COMMON}" in variant)
        parsed = (parse_java_variant(variant, targets, overrides) if common_code
                  else parse_variant(variant, targets, arches))
        if parsed is None or parsed.name != variant:
            record("not understood", f"{module.type} {name} {variant}")
            continue
        label = f"{module.type} {name} {variant}"
        try:
            ours = [(dep, *resolver.resolve(module, parsed, dep)) for dep in resolver.deps(module, parsed)]
        except EvalError as error:
            record("error", f"{label}: {error}")
            continue
        theirs = collections.defaultdict(set)
        for dep, dep_variant, tag in edges[name, variant]:
            theirs[dep].add(dep_variant)
        exact, named, bad = set(), set(), False
        for dep, found, resolved in ours:
            dep_name = dep.name.rpartition(":")[2]
            named.add(dep_name)
            if dep_name not in theirs:
                record(f"missing in reference: {dep.kind}", f"{label}: {dep_name}")
                # Soong leaves out what is required but does not exist for a target
                bad = bad or dep.kind != "required"
            elif dep.kind == "profile":
                exact.add((dep_name, f"android_{parsed.target.variation}"))
            elif found is None and dep.kind != "required":
                bad = True
                record(f"not found: {dep.kind}", f"{label}: {dep.name}")
                exact |= {(dep_name, v) for v in theirs[dep_name]}
            elif found is None or INFORMATION.match(found.type) or module.type == "ndk_library":
                exact |= {(dep_name, v) for v in theirs[dep_name]}
            elif resolved.name in theirs[dep_name]:
                exact.add((dep_name, resolved.name))
            else:
                bad = True
                record(f"other variant: {dep.kind}",
                       f"{label}: {dep_name} {resolved.name}, Soong {sorted(theirs[dep_name])}")
        for dep, dep_variant, tag in edges[name, variant]:
            if dep not in named:
                bad = True
                record(f"only in reference: {tag}", f"{label}: {dep} {dep_variant}")
            elif (dep, dep_variant) not in exact:
                bad = True
                record(f"variant only in reference: {tag}", f"{label}: {dep} {dep_variant}")
        language = "Java" if java else "C, C++ and Rust" if module.type in code else "Others"
        results[language]["different" if bad else "same"] += 1
    for language, result in results.items():
        print(f"Variants of {language}:", dict(result))
    for result, count in counts.most_common():
        print(f"\n{count} {result}")
        step = max(1, len(problems[result]) // args.examples)
        for example in problems[result][::step][:args.examples]:
            print(f"    {example}")


def check_variants(args):
    product = load_product(args)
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

    tree = load_tree(args, product)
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


def compare_walk(args, graph):
    """Show where the ways of Soong and of us part, instead of all that follows from it."""
    with open(args.needed, encoding="utf-8") as f:
        needed = {(plain(n), v) for n, v in (line.rstrip("\n").split("\t") for line in f)}
    types = {(plain(n), v): base_type(t) for n, t, _, v in
             read_tsv(os.path.join(args.reference, "variants.tsv.gz")) if (plain(n), v) in needed}
    ours = {node: (plain(node[0].rpartition(":")[2]), node[1]) for node in graph.deps}
    walked = set(ours.values())
    build = {ours[n] for n, m in graph.modules.items() if not INFORMATION.match(m.type)}
    their_build = {n for n in needed if not INFORMATION.match(types.get(n, ""))}
    print(f"To build: {len(build & needed)} in both, {len(build - needed)} only ours, "
          f"{len(their_build - walked)} only Soong's")

    groups = collections.defaultdict(dict)
    for node, deps in graph.deps.items():
        for dep in deps:
            if ours[node] in needed and ours[dep] not in needed:
                key = graph.modules[node].type, graph.kinds[dep, node], graph.modules[dep].type
                groups[key].setdefault(ours[dep], ours[node])
    _show_groups("Only ours, first needed by", groups, args)

    groups = collections.defaultdict(dict)
    for name, variant, dep, dep_variant, tag in read_tsv(os.path.join(args.reference, "deps.tsv.gz")):
        node, dep = (plain(name), variant), (plain(dep), dep_variant)
        if node in walked and dep in needed and dep not in walked and node in needed \
                and not INFORMATION.match(types.get(dep, "")):
            groups[types.get(node, "?"), tag.rpartition("/")[2], types.get(dep, "?")].setdefault(dep, node)
    _show_groups("Only Soong's, first needed by", groups, args)


def _show_groups(title, groups, args):
    print(f"{title}:")
    for key, found in sorted(groups.items(), key=lambda g: -len(g[1]))[:args.top]:
        print(f"{len(found):6} {' > '.join(key)}")
        step = max(1, len(found) // args.examples)
        for dep, node in list(found.items())[::step][:args.examples]:
            print(f"           {' '.join(node)} > {' '.join(dep)}")


def check_walk(args):
    product = load_product(args)
    tree = load_tree(args, product)
    resolver = OtherResolver(tree, product.config, product.settings, product.targets)
    target = resolver.common_target(device=True)
    start = [tree.find(n) for n in args.modules] or [m for m in tree.all_modules() if m.type == "android_device"]
    graph = walk(resolver, [(m, CcVariant(target)) for m in start if m is not None])
    information = sum(bool(INFORMATION.match(m.type)) for m in graph.modules.values())
    print(f"{len(graph.deps)} variants, {len(graph.deps) - information} of them need building, "
          f"{sum(map(len, graph.deps.values()))} dependencies")
    print("Cycle:", graph.cycle() or "none")
    print(f"{len(graph.missing)} missing:")
    for name, reason in list(graph.missing.items())[:args.top]:
        print(f"    {name}: {reason[:200]}")
    if args.needed:
        compare_walk(args, graph)
    if args.save:
        with open(args.save, "w", encoding="utf-8") as f:
            f.writelines(f"{name.rpartition(':')[2]}\t{variant}\n" for name, variant in sorted(graph.deps))


def check_options(args):
    product = load_product(args)
    tree = load_tree(args, product)
    resolver = OtherResolver(tree, product.config, product.settings, product.targets)
    targets = {(t.os, t.variation): t for t in product.targets}
    arches = sorted({t.variation for t in product.targets}, key=len, reverse=True)
    check_commands.check(args, product, tree, resolver, targets, arches, parse_variant)


def check_java_options(args):
    product = load_product(args)
    tree = load_tree(args, product)
    resolver = OtherResolver(tree, product.config, product.settings, product.targets)
    check_java.check(args, product, tree, resolver, parse_java_variant)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    variants = commands.add_parser("variants")
    variants.add_argument("aosp")
    variants.add_argument("--product", default="aosp_cf_x86_64_only_phone", help="for the names of overlays")
    variants.add_argument("reference")
    variants.add_argument("--images", help="only the images of the product, with the settings of the reference")
    variants.add_argument("--product-dir", help="use our product, such as products/aosp_cf_x86_64_only_phone")
    variants.add_argument("--only", help="a file from reachable --save: leave out all other modules")
    variants.set_defaults(func=check_variants)
    deps = commands.add_parser("deps")
    deps.add_argument("aosp")
    deps.add_argument("reference")
    deps.add_argument("--images", help="only the images of the product, with the settings of the reference")
    deps.add_argument("--product-dir", help="use our product, such as products/aosp_cf_x86_64_only_phone")
    deps.add_argument("--product", default="aosp_cf_x86_64_only_phone", help="for the names of overlays")
    deps.add_argument("--only", help="a file from reachable --save: leave out all other variants")
    deps.add_argument("--examples", type=int, default=6)
    deps.set_defaults(func=check_deps)
    walked = commands.add_parser("walk")
    walked.add_argument("aosp")
    walked.add_argument("reference")
    walked.add_argument("modules", nargs="*")
    walked.add_argument("--images", help="only the images of the product, with the settings of the reference")
    walked.add_argument("--product-dir", help="use our product, such as products/aosp_cf_x86_64_only_phone")
    walked.add_argument("--product", default="aosp_cf_x86_64_only_phone", help="for the names of overlays")
    walked.add_argument("--needed", help="a file from reachable --save, to compare with")
    walked.add_argument("--examples", type=int, default=3)
    walked.add_argument("--save", help="write the names and variants to a file")
    walked.add_argument("--top", type=int, default=100)
    walked.set_defaults(func=check_walk)
    for name, function in (("commands", check_options), ("java-commands", check_java_options)):
        options = commands.add_parser(name)
        options.add_argument("aosp")
        options.add_argument("reference")
        options.add_argument("commands")
        options.add_argument("modules", nargs="*")
        options.add_argument("--images", help="only the images of the product, with the settings of the reference")
        options.add_argument("--product-dir", help="use our product, such as products/aosp_cf_x86_64_only_phone")
        options.add_argument("--product", default="aosp_cf_x86_64_only_phone", help="for the names of overlays")
        options.add_argument("--examples", type=int, default=3)
        options.add_argument("--top", type=int, default=40)
        options.set_defaults(func=function)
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
