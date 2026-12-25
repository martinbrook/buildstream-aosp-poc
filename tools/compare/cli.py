#!/usr/bin/env python3
"""Compare files built by BuildStream with those of a Soong build.

Usage:
    python3 -m tools.compare.cli REFERENCE OURS

REFERENCE is a product directory of Soong (out/target/product/NAME) and OURS a
checkout of system.bst. A file is looked up by its path, then by its name if
that is unique in REFERENCE.

Exits with 1 if a file is missing or differs in something other than its size.
"""

import argparse
import filecmp
import os
import sys

from . import elf

# Copies of the installed files that Soong leaves in the product directory
IGNORED_DIRECTORIES = {"obj", "obj_arm", "obj_x86", "symbols", "testcases"}

EQUAL_FIELDS = ["type", "machine", "interpreter", "soname", "needed", "runpath", "flags", "load_alignment"]
SET_FIELDS = ["exports", "imports"]


def list_files(root):
    result = {}
    for directory, subdirectories, names in os.walk(root):
        if directory == root:
            subdirectories[:] = [d for d in subdirectories if d not in IGNORED_DIRECTORIES]
        for name in names:
            path = os.path.join(directory, name)
            result[os.path.relpath(path, root)] = path
    return result


def find(reference, path):
    """Return the path in the reference, or None and the reason."""
    if path in reference:
        return path, None
    same_name = [p for p in reference if os.path.basename(p) == os.path.basename(path)]
    if len(same_name) == 1:
        return same_name[0], None
    if same_name:
        return None, "several files with this name: " + ", ".join(sorted(same_name))
    return None, "not in the reference"


def _show(value):
    if isinstance(value, set):
        value = sorted(value)
    if isinstance(value, list):
        return ", ".join(hex(v) if isinstance(v, int) else str(v) for v in value) or "none"
    return value or "none"


def compare_elf(reference, ours):
    """Return the differences and notes about section sizes."""
    differences = []
    for name in EQUAL_FIELDS:
        a, b = getattr(reference, name), getattr(ours, name)
        if a != b:
            differences.append(f"{name}: {_show(a)} -> {_show(b)}")
    for name in SET_FIELDS:
        a, b = getattr(reference, name), getattr(ours, name)
        for sign, symbols in (("missing", a - b), ("extra", b - a)):
            if symbols:
                names = sorted(" ".join(s) for s in symbols)
                more = f" and {len(names) - 10} more" if len(names) > 10 else ""
                differences.append(f"{name}: {len(names)} {sign}: {', '.join(names[:10])}{more}")
    notes = []
    for section in sorted(reference.sections.keys() | ours.sections.keys()):
        a, b = reference.sections.get(section), ours.sections.get(section)
        if a != b:
            notes.append(f"{section}: {'absent' if a is None else a} -> {'absent' if b is None else b}")
    return differences, notes


def compare_file(reference, ours, readelf):
    if os.path.islink(reference) or os.path.islink(ours):
        a, b = (os.readlink(p) if os.path.islink(p) else "a file" for p in (reference, ours))
        return ([] if a == b else [f"link: {a} -> {b}"]), []
    if filecmp.cmp(reference, ours, shallow=False):
        return [], []
    if elf.is_elf(reference) and elf.is_elf(ours):
        differences, notes = compare_elf(elf.read(reference, readelf), elf.read(ours, readelf))
        return differences, notes or ["same section sizes, but different contents"]
    return ["contents differ"], []


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference")
    parser.add_argument("ours")
    parser.add_argument("--readelf", default="readelf")
    parser.add_argument("--sizes", action="store_true", help="also show how section sizes differ")
    args = parser.parse_args(argv)

    reference, ours = list_files(args.reference), list_files(args.ours)
    if not ours:
        parser.error(f"no files in {args.ours}")
    counts = {"identical": 0, "equivalent": 0, "different": 0, "missing": 0}
    for path in sorted(ours):
        match, reason = find(reference, path)
        if match is None:
            counts["missing"] += 1
            print(f"MISSING    {path}: {reason}")
            continue
        differences, notes = compare_file(reference[match], ours[path], args.readelf)
        status = "different" if differences else "equivalent" if notes else "identical"
        counts[status] += 1
        print(f"{status.upper():<10} {path}" + (f" (reference: {match})" if match != path else ""))
        for line in differences + (notes if args.sizes else []):
            print(f"    {line}")
    print(", ".join(f"{count} {name}" for name, count in counts.items()))
    return 1 if counts["different"] or counts["missing"] else 0


if __name__ == "__main__":
    sys.exit(main())
