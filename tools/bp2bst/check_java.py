"""Compare the commands of a Soong build for Java modules with those of java_actions.py."""

import collections
import os
import re

from .cc_flags import CcFlags, Defaults
from .check_commands import Report, read_commands, words
from .evaluator import EvalError
from .generators import Unsupported
from .java_actions import JavaActions
from .java_deps import JAVA_TYPES
from .variants import COMMON

# Names of the same rule. Soong writes what is to be in a file to another one first.
RULES = {"CpRule": "Cp", "rawFileCopy": "writeFile"}
# Rules of a module itself, with one command for everything
OWN_RULE = "m."


def text_of(aosp, path):
    with open(os.path.join(aosp, path), encoding="utf-8") as f:
        return f.read()


def options_of(command):
    """The options in a whole command."""
    return [o for word in command for o in (word.split() if word.startswith("FLAGS=") else [word]) if o.startswith("-")]


def sandboxed_command(aosp, command):
    """The command that Soong runs in a sandbox. It is in a file, and has other paths for the results."""
    match = re.search(r"--manifest (\S+\.textproto)", command)
    if not match or not os.path.exists(os.path.join(aosp, match[1])):
        return command
    text = text_of(aosp, match[1])
    parts = re.findall(r'^\s*command:\s*"((?:[^"\\]|\\.)*)"', text, re.M)
    command = " && ".join(re.sub(r"\\(.)", r"\1", part) for part in parts)
    moved = re.search(r'from:\s*"out/([^"]*)"\s*to:\s*"([^"]*)"', text)
    if moved:
        command = command.replace("__SBOX_SANDBOX_DIR__/out", moved[2].removesuffix(moved[1]).rstrip("/"))
    return command


def compare(report, label, info, module, words_of, aosp):
    """Whether the files are made by the same rules, from the same files and with the same variables."""
    ours = {out: action for action in info.actions for out in action.outs}
    done = set()
    for edge in module["edges"]:
        rule = RULES.get(edge["rule"].rpartition(".")[2], edge["rule"].rpartition(".")[2])
        outs, ins = ([" ".join(words_of(p)) for p in edge[key]] for key in ("outs", "ins"))
        action = next((ours[p] for p in outs if p in ours), None)
        if action is None:
            report.results[f"only Soong's: {rule}"]["count"] += 1
            report.options["only Soong's", "rule"][rule].append(f"{label} {outs[:1]}")
            continue
        done.add(id(action))
        if rule == "writeFile" and action.rule == rule:
            report.compare("writeFile", label, action.vars["content"].split(), text_of(aosp, ins[0]).split())
            continue
        report.compare(f"{rule} inputs", label, [action.rule] + action.ins, [rule] + ins)
        if edge["rule"].startswith(OWN_RULE):
            command = module.get("rules", {}).get(edge["rule"], {}).get("command", "")
            report.compare(f"{rule} command", label, options_of(words(action.vars.get("command", ""))),
                           options_of(words(sandboxed_command(aosp, " ".join(words_of(command))))))
            continue
        for name in sorted(set(action.vars) | set(edge["vars"])):
            report.compare(f"{rule} {name}", label, words(action.vars.get(name, "")),
                           words_of(edge["vars"].get(name, "")))
    for action in info.actions:
        if id(action) in done:
            continue
        report.results[f"only ours: {action.rule}"]["count"] += 1
        report.options["only ours", "rule"][action.rule].append(f"{label} {action.outs[0]}")


def check(args, product, tree, resolver, parse_variant):
    soong = os.path.join(args.aosp, "build", "soong")
    defaults = Defaults(soong, product.config.release_flags,
                        product.settings.page_size, product.settings.page_size_macro)
    actions = JavaActions(CcFlags(resolver, defaults), soong)
    targets = {(t.os, COMMON): t for t in map(resolver.common_target, (True, False))}
    modules = collections.defaultdict(list)
    for names in tree.modules.values():
        for key, module in names.items():
            if module.type in JAVA_TYPES:
                modules[key].append(module)
    report = Report(args.examples, args.top, bool(args.modules))
    problems, done = collections.defaultdict(list), collections.Counter()
    names = set(args.modules)
    for module, words_of in read_commands(
            args.commands, lambda m: m["name"] in modules and (not names or m["name"] in names)):
        label = f"{module['name']} {module['variant']}"
        variant = parse_variant(module["variant"], targets, [])
        found = [m for m in modules[module["name"]]
                 if module["path"].startswith(os.path.join(m.path, "")) or len(modules[module["name"]]) == 1]
        if variant is None or not found:
            problems["not understood"].append(label)
            continue
        found.sort(key=lambda m: -len(m.path))
        try:
            info = actions.info(found[0], variant)
        except Unsupported as error:
            problems[f"not supported: {error}"].append(label)
            continue
        except (EvalError, LookupError, TypeError, ValueError) as error:
            problems[f"{type(error).__name__}: {error}"[:200]].append(label)
            continue
        done[found[0].type] += 1
        compare(report, label, info, module, words_of, args.aosp)
    print(f"{sum(done.values())} compared: {dict(done.most_common())}")
    for problem, labels in sorted(problems.items(), key=lambda p: -len(p[1])):
        print(f"{len(labels):6} {problem}: {'; '.join(labels[:args.examples])}")
    report.print()
