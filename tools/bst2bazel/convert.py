"""Write a Bazel workspace that builds the same as the elements of this BuildStream project.

    python3 -m tools.bst2bazel.convert WORKSPACE ELEMENT...

The elements have the whole plan: what each variant of a module needs, and its commands. This turns each command into
an action of its own, for which it finds out what the command reads. The workspace gets:

- a package for each variant, at the path of its output in Android, such as out/soong/.intermediates/external/zlib/libz
- headers/ with the groups of headers, and tools/ with the elements below elements/android-tools
- aosp/, with the files of Android that are needed
- root/, with the shell and the C library for the sandbox
"""

import argparse
import collections
import functools
import json
import os
import re
import shutil
import sys
from typing import Dict, Iterable, List, Optional, Set

import yaml

from tools.bp2bst.elements import PROVIDED
from tools.bst2bazel import ninja_file
from tools.bst2bazel.sources import Sources, place as place_file

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = "android-tools/"
# What compilations need. All others are only for commands that are not compilations
COMPILER = ("android-tools/base.bst", "android-tools/clang.bst", "android-tools/host-sysroot.bst",
            "android-tools/flex-headers.bst", "android-tools/llvm-headers.bst")
CLANG = os.path.dirname(next(p for p in PROVIDED if p.endswith("/lib/libclang.so")))[:-len("/lib")] + "/bin"
HOST_OUT = "out/host/linux-x86"
OVERLAY = "overlay/"
# What the scripts of elements/android-tools make, besides what is in PROVIDED
MORE_OUTPUTS = {
    "android-tools/xsdc-build.bst": ["out/host/linux-x86/bin/xsdc", "out/host/linux-x86/framework/xsdc.jar"],
    "android-tools/jdwpgen-build.bst": ["out/host/linux-x86/bin/jdwpgen", "out/host/linux-x86/framework/jdwpgen.jar"],
}
OUTPUT_DIRECTORIES = {"android-tools/jdk.bst": ["prebuilts/jdk/jdk25/linux-x86"]}
# Words of a command that can be paths
PATH = re.compile(r"[\w@%+.~#-]*(?:/[\w@%+.~#-]+)+")
OPTION = re.compile(r"^-[IL]")
INCLUDED = re.compile(r"\.(c|cc|cpp|cxx|C|S|s|asm)$")
ABSOLUTE = re.compile(r"(?<![\w.}-])/aosp(?![\w-])")
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def unique(items: Iterable) -> list:
    return list(dict.fromkeys(items))


def literal(value) -> str:
    """A value in Starlark."""
    if isinstance(value, bool):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


def call(rule: str, **attributes) -> str:
    lines = [f"    {name} = {literal(value)}," for name, value in attributes.items() if value not in ([], {}, None, "")]
    return "\n".join([f"{rule}(", *lines, ")"])


def parents(path: str) -> Iterable[str]:
    while "/" in path:
        path = path.rpartition("/")[0]
        yield path


class Element:
    def __init__(self, name: str, root: str):
        with open(os.path.join(root, "elements", name), encoding="utf-8") as f:
            data = yaml.load(f, Loader=LOADER)
        self.name, self.root, self.kind = name, root, data["kind"]
        self.sources: List[dict] = data.get("sources", [])
        self.config: dict = data.get("config", {})
        self.environment: Dict[str, str] = data.get("environment", {})
        self.variables: Dict[str, str] = data.get("variables", {})
        self.build = data.get("build-depends", []) + data.get("depends", [])
        self.runtime = data.get("runtime-depends", []) + data.get("depends", [])
        if self.kind == "aosp_ninja":
            self.output: str = self.config["output"]
            self.installs: Dict[str, str] = {
                os.path.normpath(k): os.path.normpath(v) for k, v in self.config.get("installs", {}).items()}
            path = os.path.join(root, "elements", os.path.dirname(name), self.config["ninja-file"])
            with open(path, encoding="utf-8") as f:
                self.commands, self.flags = ninja_file.read(f)
            for command in self.commands:
                command.outs, command.ins = ([os.path.normpath(p) for p in paths] for paths in (command.outs, command.ins))
            self.made = {p for c in self.commands for p in c.outs}
            self.provides = self.made | self.installs.keys()


class Converter:
    def __init__(self, roots: List[str], sources: Sources):
        self.roots = roots  # BuildStream projects to look for elements in
        self.sources = sources
        self.packages: Dict[str, List[str]] = collections.defaultdict(list)
        self.elements: Dict[str, Element] = {}
        self.missing: Dict[str, Set[str]] = collections.defaultdict(set)
        self.hidden = 0  # inputs that the commands name, but the elements don't list
        self._tops: Dict[str, str] = {}

    # ---- Reading the elements ------------------------------------------------

    def load(self, names: Iterable[str]):
        pending = list(names)
        while pending:
            name = pending.pop()
            if name in self.elements:
                continue
            root = next((r for r in self.roots if os.path.exists(os.path.join(r, "elements", name))), None)
            if root is None:
                raise SystemExit(f"there is no element {name}")
            self.elements[name] = Element(name, root)
            pending += self.elements[name].build + self.elements[name].runtime
        self.variants = [e for e in self.elements.values() if e.kind == "aosp_ninja"]
        self._by_output = {e.output: e for e in self.variants}
        self._elsewhere = {p: e for e in self.variants for p in e.provides if not p.startswith(e.output + "/")}
        for element in self.variants:
            self._tops[element.output] = [d for d in (element.output, *parents(element.output)) if d in self._by_output][-1]

    @functools.lru_cache(maxsize=None)
    def needs(self, name: str) -> List[str]:
        """What there is to build an element, as BuildStream stages it: its dependencies with what these need to run."""
        result: Dict[str, None] = {}
        for dependency in self.elements[name].build:
            result.update(dict.fromkeys(self.closure(dependency)))
        return list(result)

    @functools.lru_cache(maxsize=None)
    def closure(self, name: str) -> List[str]:
        result: Dict[str, None] = {}
        pending = [name]
        while pending:
            current = pending.pop()
            if current not in result:
                result[current] = None
                pending += reversed(self.elements[current].runtime)
        return list(result)

    # ---- Names in Bazel ------------------------------------------------------

    @functools.lru_cache(maxsize=None)
    def source_label(self, path: str) -> str:
        project = self.sources.project_of(path) or ""
        return f"@aosp//{project}:{path[len(project):].lstrip('/')}"

    def package(self, path: str) -> str:
        """The package for a file below out/: that of the module whose output directory it is in, or its directory."""
        for directory in parents(path):
            if directory in self._tops:
                return self._tops[directory]
        # Some tools make files at several places there
        return HOST_OUT if path.startswith(HOST_OUT + "/") else os.path.dirname(path)

    @functools.lru_cache(maxsize=None)
    def output_label(self, path: str) -> str:
        if not path.startswith("out/"):
            path = OVERLAY + path
        package = self.package(path)
        return f"//{package}:{path[len(package) + 1:]}"

    def target(self, element: Element) -> str:
        """The target of a variant."""
        top = self._tops[element.output]
        inner = os.path.relpath(element.output, top)
        return f"//{top}:" + ("variant" if inner == "." else f"variant/{inner}")

    @staticmethod
    def group_label(name: str) -> str:
        directory = name[:-len(".bst")]
        if name.startswith(TOOLS):
            return f"//tools:{directory[len(TOOLS):]}"
        return f"//groups/{directory}:files"

    # ---- Files ---------------------------------------------------------------

    def _files(self, element: Element) -> List[str]:
        """The sources of an element by path in the tree, without links that can't be inputs of an action.

        Links to directories are made by each action instead.
        """
        result = self._chosen(element)
        self._links_of[element.name] = {p: self.directories[p] for p in result if p in self.directories}
        return [p for p in result if self.links.get(p, True)]

    @functools.lru_cache(maxsize=None)
    def _chosen(self, element: Element) -> List[str]:
        """All sources of an element. For import elements, its paths have aosp/ in front."""
        result = []
        for source in element.sources:
            if source["kind"] == "aosp_tree":
                result += self.sources.select(source)
            elif source["kind"] == "local":
                if source["path"].endswith(".ninja"):
                    continue
                origin = os.path.join(self.roots[0], source["path"])
                directory = re.sub(r"^aosp(/|$)", "", source.get("directory", "."))
                for path in [origin] if os.path.isfile(origin) else sorted(
                        os.path.join(parent, n) for parent, _, names in os.walk(origin) for n in names):
                    relative = os.path.basename(path) if path == origin else os.path.relpath(path, origin)
                    target = os.path.normpath(os.path.join(directory, relative))
                    self.sources.local[target] = path
                    result.append(target)
            elif source["kind"] != "aosp_git":  # that is only for the C library, see write_root()
                raise SystemExit(f"{element.name}: sources of the kind {source['kind']} are not supported")
        return unique(result)

    # ---- Writing -------------------------------------------------------------

    def convert(self, tops: List[str]):
        self.links: Dict[str, bool] = {}  # for each link, if it leads to a file that is there
        self.directories: Dict[str, str] = {}  # links to directories
        self._links_of: Dict[str, Dict[str, str]] = {}
        wanted = {p for e in self.elements.values() for s in e.sources if s["kind"] == "aosp_tree"
                  for p in s.get("files", []) + s.get("headers", [])}
        self.sources.load(wanted)
        # First choose all files, to know which links lead to one of them
        for element in self.elements.values():
            self._chosen(element)
        self._resolve_links()
        for element in self.elements.values():
            self._files(element)
        for element in self.elements.values():
            if element.kind == "aosp_ninja":
                self._variant(element)
            elif element.name.startswith(TOOLS):
                self._tool(element)
            else:
                self._group(element)
        for name in tops:
            targets = [self.target(self.elements[n]) for n in self.closure(name) if self.elements[n].kind == "aosp_ninja"]
            self.packages[""].append(call("filegroup", name=os.path.basename(name)[:-len(".bst")], srcs=targets))

    def _resolve_links(self):
        links = [p for p in self.sources.wanted if self.sources.is_link(p)]
        projects = collections.defaultdict(list)
        for path in links:
            name, commit, blob, _ = self.sources.wanted[path]
            projects[name, commit].append((path, blob))
        targets = {}
        for (name, commit), entries in projects.items():
            for (path, _), content in zip(entries, self.sources.contents(name, commit, [b for _, b in entries])):
                targets[path] = os.path.normpath(os.path.join(os.path.dirname(path), content.decode()))
        directories = {d for p in self.sources.wanted for d in parents(p)}
        for path in links:
            target, seen = targets[path], {path}
            while target in targets and target not in seen:
                seen.add(target)
                target = targets[target]
            self.links[path] = target not in targets and (target in self.sources.wanted or target in self.sources.local)
            if not self.links[path] and target in directories:
                self.directories[path] = os.path.relpath(targets[path], os.path.dirname(path))

    def _group(self, element: Element):
        srcs = [self.source_label(p) for p in self._files(element)]
        srcs += [self.target(self.elements[d]) if self.elements[d].kind == "aosp_ninja" else self.group_label(d)
                 for d in unique(element.build + element.runtime) if not d.startswith(TOOLS)]
        label = self.group_label(element.name)
        self.packages[label[2:].partition(":")[0]].append(call("filegroup", name="files", srcs=unique(srcs)))

    def _tool(self, element: Element):
        name = self.group_label(element.name).partition(":")[2]
        dependencies = [self.group_label(d) for d in unique(element.build + element.runtime)]
        if element.kind in ("import", "stack"):
            if any(s["kind"] == "aosp_git" for s in element.sources) or element.config.get("target"):
                self.packages["tools"].append(call("filegroup", name=name))  # the C library is in root/
                return
            srcs = []
            for path in self._files(element):
                if path.startswith("out/"):
                    with open(self.sources.local.pop(path), encoding="utf-8") as f:
                        self.packages[self.package(path)].append(call(
                            "text", name=os.path.basename(path) + ".text", out=os.path.basename(path), content=f.read()))
                    srcs.append(self.output_label(path))
                elif path.startswith(("bin/", "usr/", "lib64")):
                    self.sources.local.pop(path, None)  # part of root/
                else:
                    srcs.append(self.source_label(path))
            self.packages["tools"].append(call("filegroup", name=name, srcs=srcs + dependencies))
            return
        outputs = unique([p for p, e in PROVIDED.items() if e == element.name and not p.endswith("/")]
                         + MORE_OUTPUTS.get(element.name, []))
        directories = OUTPUT_DIRECTORIES.get(element.name, [])
        text = "\n".join(element.config["commands"])
        for variable, value in element.variables.items():
            text = text.replace("%{" + variable + "}", value)
        text = re.sub(r"(?<![\w.])/tools/", "$aosp/tools/", text.replace("%{install-root}", "$install"))
        # With --config=fast the inputs are links to files that can't be changed
        text = text.replace("cp -a /aosp/", "cp -aL /aosp/")
        search = element.environment.get("PATH", "")
        needed = self.needs(element.name)
        # Outputs have to be below the package, so these targets are not in tools/
        package = HOST_OUT if outputs else OVERLAY.rstrip("/")
        self.packages[package].append(call(
            "script", name=name + ".script", script=ABSOLUTE.sub("$aosp", f"export PATH={search}\n{text}"),
            srcs=[self.group_label(n) for n in needed], outs=[os.path.relpath(p, package) for p in outputs], paths=outputs,
            directories=directories, overlays=self._overlays(needed)))
        self.packages["tools"].append(call("filegroup", name=name, srcs=[f"//{package}:{name}.script"] + [
            self.group_label(d) for d in element.runtime]))

    def _overlays(self, needed: List[str]) -> List[str]:
        paths = [d for n in needed for d in OUTPUT_DIRECTORIES.get(n, [])]
        for name in needed:
            if self.elements[name].kind == "aosp_ninja":
                paths += [p for p in self.elements[name].provides if not p.startswith("out/")]
        return sorted(set(paths))

    def _find(self, token: str, needed: Set[str], own: Element) -> List[str]:
        """Which outputs of other elements a path in a command stands for: a file, or all of a directory."""
        if token in self._elsewhere:
            return [token] if self._elsewhere[token].name in needed else []
        for directory in (token, *parents(token)):
            element = self._by_output.get(directory)
            if element is None:
                continue
            if element is own or element.name not in needed:
                return []
            if token in element.provides:
                # Modules of a Rust crate are found next to its first file
                return [token] + [p for p in element.made if token.endswith(".rs") and p != token and p.endswith(".rs")]
            return sorted(p for p in element.made if p.startswith(token + "/"))
        return []

    def _variant(self, element: Element):
        needed = self.needs(element.name)
        names = set(needed)
        files = self._files(element)
        in_files = set(files)
        groups = [n for n in needed if not n.startswith(TOOLS) and self.elements[n].kind != "aosp_ninja"]
        group_of = {re.sub(r"^.*?/headers/", "", n)[:-len(".bst")]: i for i, n in enumerate(groups) if "/headers/" in n}
        others = [i for i, n in enumerate(groups) if "/headers/" not in n]
        labels: Dict[str, int] = {}
        outs = [p for c in element.commands for p in c.outs]
        position = {p: i for i, p in enumerate(outs)}
        directories = element.config.get("directories", [])
        top = self._tops[element.output]

        def source(label: str) -> int:
            return labels.setdefault(label, len(labels))

        @functools.lru_cache(maxsize=None)
        def named(text: str):
            """The outputs of others, the outputs of this element, and the groups of headers that a text names."""
            tokens = unique(OPTION.sub("", t) for t in PATH.findall(text))
            tokens = unique(os.path.normpath(t) for t in tokens if t)
            others_ = unique(p for t in tokens if "/" in t for p in self._find(t, names, element))
            return others_, [t for t in tokens if t in position], [group_of[t] for t in tokens if t in group_of]

        steps = []
        # Programs of the build, with all that these load
        host = unique(p for n in needed if self.elements[n].kind == "aosp_ninja"
                      for p in self.elements[n].installs if p.startswith(HOST_OUT + "/") or not p.startswith("out/"))
        mentioned = {p for c in element.commands for p in c.ins}
        unnamed = [p for p in files if p not in mentioned]
        included: Set[int] = set()
        languages: Set[str] = set()
        for command in element.commands:
            step = {"o": [position[p] for p in command.outs]}
            text = element.flags[command.language] if command.language else "\n".join([command.command, command.response or ""])
            outputs, own, headers = named(text)
            inputs, made = [], []
            for path in command.ins:
                if path in position:
                    made.append(path)
                elif path in in_files:
                    inputs.append(self.source_label(path))
                    if not command.language and path.endswith(".h"):
                        # It can include the headers next to it
                        headers = headers + [group_of[d] for d in parents(path) if d in group_of][:1]
                elif path.startswith("out/") or path in self._elsewhere:
                    found = self._find(path, names, element)
                    if found:
                        inputs += [self.output_label(p) for p in found]
                    elif path not in PROVIDED:
                        below = [p for p in outs if p.startswith(path + "/")]
                        made += below
                        if not below:
                            self.missing[element.name].add(path)
                else:
                    below = [p for p in files if p.startswith(path + "/")]
                    inputs += [self.source_label(p) for p in below]
                    covering = [group_of[d] for d in (path, *parents(path)) if d in group_of]
                    headers = headers + covering[:1]
                    if not below and not covering and not any(path.startswith(p.rstrip("/")) for p in PROVIDED):
                        self.missing[element.name].add(path)
            listed = len(inputs) + len(made)
            made = unique(made + [p for p in own if p not in command.outs])
            if command.language:
                if command.language not in languages:
                    languages.add(command.language)
                    included.update(source(self.output_label(p)) for p in outputs)
                step.update(l=command.language, c=f"{CLANG}/{command.compiler}", s=command.sources, p=command.outs[0])
            else:
                inputs = unique(inputs + [self.output_label(p) for p in outputs])
                self.hidden += len(inputs) + len(made) - listed
                step["c"] = command.command
                inputs += [self.source_label(p) for p in unnamed]
                # These include each other, also those with a command of their own
                kinds = tuple({os.path.splitext(p)[1] for p in command.ins} & {".asm", ".proto"})
                if kinds:
                    inputs += [self.source_label(p) for p in files if p.endswith(kinds)]
                if command.response is not None:
                    step.update(r=command.response, p=command.response_file)
                # A tool reads what it wants of the directories that it gets
                step["h"] = unique(headers + others)
                if directories:
                    step["d"] = directories
                elsewhere = {p: position[p] for p in command.outs if not p.startswith(element.output + "/")}
                if elsewhere:
                    step["d"] = unique(step.get("d", []) + [os.path.dirname(p) for p in elsewhere])
                    step["e"] = elsewhere
            step["i"] = [source(label) for label in unique(inputs)]
            step["m"] = [position[p] for p in made]
            steps.append({k: v for k, v in step.items() if v != []})
        if languages:
            included.update(source(self.source_label(p)) for p in files)
        tools = [n for n in needed if n.startswith(TOOLS)]
        overlays = self._overlays(needed)
        host_labels = [self.output_label(p) for p in host]
        name = self.target(element).partition(":")[2]
        needs_tools = any(not c.language for c in element.commands)
        self.packages[top].append(call(
            "variant", name=name, steps=[literal(s) for s in steps], flags=element.flags,
            outs=[self._declared(p, element) for p in outs], srcs=list(labels), included=sorted(included),
            headers=[self.group_label(n) for n in groups],
            compiler=[self.group_label(n) for n in tools if n in COMPILER],
            tools=([self.group_label(n) for n in tools if n not in COMPILER] + host_labels) if needs_tools else [],
            overlays=overlays, links={p: t for n in [element.name, *groups] for p, t in self._links_of[n].items()}))
        for path, origin in element.installs.items():
            place = path if path.startswith("out/") else OVERLAY + path
            package = self.package(place)
            relative = os.path.relpath(place, package)
            source_ = f"//{top}:{self._declared(origin, element)}"
            self.packages[package].append(call("place", name=relative + ".place", src=source_, out=relative))

    def _declared(self, path: str, element: Element) -> str:
        """The name of an output in the package of its module."""
        if path.startswith(element.output + "/"):
            return path[len(self._tops[element.output]) + 1:]
        return os.path.join(os.path.relpath(element.output, self._tops[element.output]), "elsewhere", path).removeprefix("./")

    def write(self, workspace: str):
        # A package that is not there any more would hide files of the one around it
        state = os.path.join(workspace, ".packages.json")
        if os.path.exists(state):
            with open(state, encoding="utf-8") as f:
                for package in set(json.load(f)) - self.packages.keys():
                    os.remove(os.path.join(workspace, package, "BUILD.bazel"))
        write(state, json.dumps(sorted(self.packages)))
        for package, texts in self.packages.items():
            rules = sorted({t.partition("(")[0] for t in texts} - {"filegroup"})
            lines = [f'load("//:defs.bzl", {", ".join(map(literal, rules))})'] if rules else []
            lines.append('package(default_visibility = ["//visibility:public"])')
            write(os.path.join(workspace, package, "BUILD.bazel"), "\n\n".join(lines + texts) + "\n")
        shutil.copy(os.path.join(HERE, "workspace", "defs.bzl"), workspace)
        with open(os.path.join(HERE, "workspace", "bazelrc"), encoding="utf-8") as f:
            write(os.path.join(workspace, ".bazelrc"), f.read().replace("@WORKSPACE@", os.path.abspath(workspace)))
        write(os.path.join(workspace, "MODULE.bazel"), '\n'.join([
            'module(name = "android")', 'bazel_dep(name = "aosp")', 'local_path_override(module_name = "aosp", path = "aosp")', '']))
        write(os.path.join(workspace, ".bazelignore"), "aosp\nroot\n")

    def write_tree(self, tree: str):
        """A package for each git project with files."""
        projects = collections.defaultdict(list)
        for path in [*self.sources.wanted, *self.sources.local]:
            if not self.links.get(path, True):
                continue
            project = self.sources.project_of(path) or ""
            projects[project].append(os.path.relpath(path, project) if project else path)
        projects[""].append("BUILD.bazel")
        for project, files in projects.items():
            write(os.path.join(tree, project, "BUILD.bazel"),
                  'package(default_visibility = ["//visibility:public"])\n\n' + f"exports_files({json.dumps(sorted(set(files)), ensure_ascii=False, indent=1)})\n")
        write(os.path.join(tree, "MODULE.bazel"), 'module(name = "aosp")\n')


def write(path: str, text: str):
    """Write a file, if it changes."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            if f.read() == text:
                return
    except FileNotFoundError:
        pass
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(text)


def write_root(converter: Converter, root: str, tree: str):
    """What the sandbox has besides the tree. Bazel can't mount a path at two places, so these are copies."""
    element = converter.elements["android-tools/host-glibc.bst"]
    for directory in ("lib/x86_64-linux-gnu", "lib64"):
        for source in element.sources:
            name, commit, subdir = source["url"].partition(":")[2], source["ref"], source["subdir"]
            patterns = [re.compile(re.escape(p).replace(r"\*", "[^/]*")) for p in source["paths"]]
            entries = {p[len(subdir) + 1:]: e for p, e in converter.sources.entries(name, commit).items() if p.startswith(subdir + "/")}
            chosen = [(p, *e) for p, e in entries.items() if any(r.fullmatch(p) for r in patterns)]
            for (path, mode, _), content in zip(chosen, converter.sources.contents(name, commit, [b for _, _, b in chosen])):
                place_file(os.path.join(root, directory, path), content, mode)
    tools = os.path.join(tree, "prebuilts/build-tools/linux-x86")
    # The shell looks for its own libraries next to it, and in lib64 one directory above
    for name in os.listdir(os.path.join(tools, "lib64")):
        copy(os.path.join(tools, "lib64", name), os.path.join(root, "lib64", name))
    for name, program in (("bash", "bash"), ("sh", "bash"), ("env", "toybox")):
        # Both have all, as /bin is a link to /usr/bin on many systems
        for directory in ("bin", "usr/bin"):
            copy(os.path.join(tools, "bin", program), os.path.join(root, directory, name))


def copy(source: str, target: str):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if not os.path.exists(target):
        shutil.copy(source, target)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("workspace")
    parser.add_argument("elements", nargs="+", help="such as android/native.bst")
    parser.add_argument("--project", default=".", help="this BuildStream project")
    parser.add_argument("--generated", help="another directory with generated elements, from --output-dir of tools.bp2bst.android")
    parser.add_argument("--manifest", default="manifests/android-17.0.0_r2.json")
    parser.add_argument("--url", default="https://android.googlesource.com/", help="of the git projects")
    parser.add_argument("--cache", default=os.path.expanduser("~/.cache/bp2bst"), help="for the git projects")
    parser.add_argument("--no-sources", action="store_true", help="only write the packages, for a look at the graph")
    args = parser.parse_args()
    sources = Sources(os.path.join(args.project, args.manifest), args.cache, args.url)
    converter = Converter([args.project] + [args.generated] * bool(args.generated), sources)
    converter.load(args.elements)
    print(f"{len(converter.variants)} variants with {sum(len(e.commands) for e in converter.variants)} commands")
    converter.convert(args.elements)
    converter.write(args.workspace)
    tree = os.path.join(args.workspace, "aosp")
    converter.write_tree(tree)
    print(f"{len(sources.wanted)} files of Android, {converter.hidden} inputs that the elements don't list")
    if not args.no_sources:
        print(f"{sources.write(tree)} files written")
        write_root(converter, os.path.join(args.workspace, "root"), tree)
    for name, paths in sorted(converter.missing.items()):
        print(f"Missing for {name}: {', '.join(sorted(paths)[:4])}")
    return 1 if converter.missing else 0


if __name__ == "__main__":
    sys.exit(main())
