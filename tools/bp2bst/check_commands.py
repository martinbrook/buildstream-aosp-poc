"""Compare the options that cc_flags.py works out with those in the commands of a Soong build."""

import collections
import gzip
import json
import os
import re
import shlex

from .cc_deps import CC_TYPES
from .cc_flags import CcFlags, Defaults, language
from .evaluator import EvalError
from .ninja import expand

# Options that belong together with the next word
PAIRS = {"-isystem", "-include", "-target", "-mllvm", "-Xclang", "--sysroot", "-idirafter", "-iquote"}


def words(options):
    """The options as a list, with those joined that have a separate value."""
    result, pending = [], ""
    for word in shlex.split(options.replace("$$", "$")):
        if pending:
            result.append(f"{pending} {word}")
            pending = ""
        elif word in PAIRS:
            pending = word
        elif word != "$":  # it stands for a space at the start
            result.append(word)
    return result + [pending] * bool(pending)


def read_commands(directory, wanted):
    """The modules that ninja.py found, with their variables replaced."""
    with gzip.open(os.path.join(directory, "globals.json.gz"), "rt", encoding="utf-8") as f:
        variables = json.load(f)["variables"]
    values = {name: expand(value, [("", variables)]) for name, value in variables.items()}
    with gzip.open(os.path.join(directory, "modules.jsonl.gz"), "rt", encoding="utf-8") as f:
        for line in f:
            module = json.loads(line)
            if wanted(module):
                scopes = [("m.", module["vars"]), ("", values)]
                yield module, lambda value, scopes=scopes: words(expand(value, scopes))


def read_flags(aosp, module, path):
    """The options in a file, which Soong uses when there are many of them. It is a copy of one with a hash as name."""
    for edge in module["edges"]:
        if path in edge["outs"]:
            with open(os.path.join(aosp, edge["ins"][0]), encoding="utf-8") as f:
                return words(f.read())
    return ["@" + path]


def general(option):
    """Without what is particular to a module, to count similar differences together."""
    option = re.sub(r"out/soong/\.intermediates/.*/gen(/|$)", r"GEN\1", option)
    return re.sub(r"^(-D__)\w+(_API__=)", r"\1X\2", option)


class Report:
    def __init__(self, examples, top, details=False):
        self.examples, self.top, self.details = examples, top, details
        self.results = collections.defaultdict(collections.Counter)
        self.options = collections.defaultdict(lambda: collections.defaultdict(list))

    def compare(self, kind, label, ours, theirs):
        if ours == theirs:
            self.results[kind]["same"] += 1
            return
        missing = collections.Counter(theirs) - collections.Counter(ours)
        extra = collections.Counter(ours) - collections.Counter(theirs)
        if not missing and not extra:
            self.results[kind]["other order"] += 1
            first = next(i for i, (a, b) in enumerate(zip(ours, theirs)) if a != b)
            self.options[kind, "order"][f"{general(theirs[first])} before {general(ours[first])}"].append(label)
            return
        self.results[kind]["different"] += 1
        if self.details:
            print(f"{label} {kind}\n    missing: {' '.join(missing)}\n    extra: {' '.join(extra)}")
        for title, found in (("missing", missing), ("extra", extra)):
            for option in {general(o) for o in found}:
                self.options[kind, title][option].append(label)

    def print(self):
        for kind, results in self.results.items():
            print(f"{kind}: {dict(results)}")
        for (kind, title), options in self.options.items():
            print(f"\n{kind}, {title}: {len(options)}")
            for option, labels in sorted(options.items(), key=lambda i: -len(i[1]))[:self.top]:
                step = max(1, len(labels) // self.examples)
                print(f"{len(labels):6} {option}    {'; '.join(labels[::step][:self.examples])}")


def check(args, product, tree, resolver, targets, arches, parse_variant):
    defaults = Defaults(os.path.join(args.aosp, "build", "soong"), product.config.release_flags,
                        product.settings.page_size, product.settings.page_size_macro)
    flags = CcFlags(resolver, defaults)
    # By name and file, as a name can be in several namespaces
    modules = collections.defaultdict(list)
    for names in tree.modules.values():
        for key, module in names.items():
            if module.type in CC_TYPES | {"ndk_library"}:
                modules[key].append(module)
    report = Report(args.examples, args.top, bool(args.modules))
    problems = collections.defaultdict(list)
    names = set(args.modules)

    def wanted(module):
        return module["name"] in modules and (not names or module["name"] in names)

    for module, words_of in read_commands(args.commands, wanted):
        label = f"{module['name']} {module['variant']}"
        edges = [e for e in module["edges"] if e["rule"] in ("g.cc.cc", "g.cc.ccNoDeps", "g.cc.ld", "g.cc.partialLd")]
        if not edges:
            continue
        candidates = [m for m in modules[module["name"]]
                      if module["path"].startswith(os.path.join(m.path, "")) or len(modules[module["name"]]) == 1]
        variant = parse_variant(module["variant"], targets, arches)
        if not candidates or variant is None:
            problems["not understood"].append(label)
            continue
        candidates.sort(key=lambda m: -len(m.path))
        try:
            ours = flags.flags(candidates[0], variant)
        except EvalError as error:
            problems["error"].append(f"{label}: {error}")
            continue
        seen = set()
        for edge in edges:
            linked = edge["rule"] in ("g.cc.ld", "g.cc.partialLd")
            kind = "link" if linked else language(edge["ins"][0])
            value = edge["vars"].get("ldFlags" if linked else "cFlags", "")
            if (kind, value) in seen:
                continue
            seen.add((kind, value))
            theirs = words_of(value)
            theirs = [o for word in theirs for o in (
                read_flags(args.aosp, module, word[1:]) if word.startswith("@") else [word])]
            options = ours.link() if linked else ours.compile(kind)
            report.compare(kind, label, words(" ".join(options)), theirs)
            if linked and edge["rule"] == "g.cc.ld":
                report.compare("extra libraries", label, ours.extra_libs, words_of(edge["vars"].get("extraLibFlags", "")))
    for problem, labels in problems.items():
        print(f"{len(labels)} {problem}: {'; '.join(labels[:args.top])}")
    report.print()
