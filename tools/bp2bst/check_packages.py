"""Compare the steps for packages and images with those of Soong.

  python3 -m tools.bp2bst.check_packages AOSP STEPS.jsonl TYPE...

Each line of STEPS.jsonl is a step of Soong's: {"outs": [...], "command": "...", "response": "..."}, with all variables
filled in. "response" is the content of the response file, if there is one.
"""

import argparse
import collections
import json
import os
import re
import sys
from typing import Dict, List

from .android import load_tree
from .cc_deps import CcVariant
from .cc_flags import CcFlags, Defaults
from .elements import Elements
from .generators import Unsupported
from .git_tree import GitTree
from .graph import walk
from .java_actions import JavaActions
from .other_deps import OtherResolver
from .product import load_product
from .rust_actions import Actions

# What only differs in how it is written
NOISE = [(re.compile(p), r) for p, r in (
    (r"export JAVA_HOME=\S+; ", ""), (r" # hash of input list: \w+", ""), (r"\( ?echo", "( echo"),
    (r"\$\(dirname (\S+)/[^/ ]+\)", r"\1"), (r"\brm -r?f \S+ && ", ""), (r"\brm -r?f \S+; ", ""),
    (r"unset SOURCE_DATE_EPOCH && ", ""), (r"export PATH=\S+ && ", ""),
    (r"prebuilts/build-tools/path/linux-x86/", ""), (r"prebuilts/build-tools/linux-x86/bin/", ""), (r"'|\\|\"", ""), (r"\s+", " "))]


def words(text: str) -> List[str]:
    for pattern, replacement in NOISE:
        text = pattern.sub(replacement, text)
    return re.split(r"\s+", text.strip())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("aosp")
    parser.add_argument("steps")
    parser.add_argument("types", nargs="+")
    parser.add_argument("--product-dir", default="products/aosp_cf_x86_64_only_phone")
    parser.add_argument("--manifest", default="manifests/android-17.0.0_r2.json")
    parser.add_argument("--url", default="https://android.googlesource.com/")
    parser.add_argument("--cache", default=os.path.expanduser("~/.cache/bp2bst"))
    parser.add_argument("--examples", type=int, default=3)
    parser.add_argument("--write", metavar="FILE", help="also write our own steps to this file, in the same format")
    args = parser.parse_args()

    theirs: Dict[str, dict] = {}
    with open(args.steps, encoding="utf-8") as f:
        for line in f:
            step = json.loads(line)
            theirs.update(dict.fromkeys(step["outs"], step))

    files, product = GitTree(args.manifest, args.cache, args.url), load_product(args.product_dir, args.aosp)
    args.images, args.product = None, os.path.basename(os.path.normpath(args.product_dir))
    product.settings.find, product.settings.links = files.find, files.links_below
    tree = load_tree(args, product)
    resolver = OtherResolver(tree, product.config, product.settings, product.targets)
    soong = os.path.join(args.aosp, "build", "soong")
    defaults = Defaults(soong, product.config.release_flags, product.settings.page_size, product.settings.page_size_macro)
    flags = CcFlags(resolver, defaults)
    elements = Elements(Actions(flags, soong), JavaActions(flags, soong), files, defaults.clang_dir)
    phone = resolver.common_target(device=True)
    graph = walk(resolver, [(m, CcVariant(phone)) for m in tree.all_modules() if m.type == "android_device"])

    ours_as_well = open(args.write, "w", encoding="utf-8") if args.write else None
    counts, examples = collections.Counter(), collections.defaultdict(list)
    for node, module in graph.modules.items():
        if module.type not in args.types:
            continue
        try:
            recipe = elements._recipe(module, graph.variants[node])
        except Unsupported as error:
            counts[f"not generated: {error}"] += 1
            examples[f"not generated: {error}"].append(module.name)
            continue
        for step in recipe.steps:
            if ours_as_well:
                ours_as_well.write(json.dumps({"module": module.name, "outs": step.outs, "ins": step.ins, "command": step.command,
                                               "response": step.response, "response_file": step.outs[0] + step.suffix}) + "\n")
            name = re.sub(re.escape(module.name), "NAME", os.path.basename(step.outs[0]))
            other = theirs.get(step.outs[0])
            if other is None:
                counts[f"{name}: Soong doesn't make it"] += 1
                examples[f"{name}: Soong doesn't make it"].append(step.outs[0])
                continue
            for part, ours, soongs in (("command", step.command, other["command"]),
                                       ("response", step.response or "", other.get("response") or "")):
                ours, soongs = words(ours), words(soongs)
                same = ours == soongs
                key = f"{name} {part}: {'same' if same else 'different'}"
                counts[key] += bool(ours or soongs)
                if not same:
                    only = [collections.Counter(a) - collections.Counter(b) for a, b in ((ours, soongs), (soongs, ours))]
                    examples[key].append(f"{module.name}: ours {list(only[0].elements())[:12]}, "
                                         f"Soong's {list(only[1].elements())[:12]}")
    if ours_as_well:
        ours_as_well.close()
    for key, count in sorted(counts.items()):
        if count:
            print(f"{count:6} {key}")
        for example in examples[key][:args.examples]:
            print(f"         {example}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
