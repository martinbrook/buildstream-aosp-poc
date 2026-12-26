"""The licences of what is in a package.

Soong writes a file about the licences of each module, with the modules that it is made from, and a program that reads the
files of all modules that end up in a package. See android/license_metadata.go, and tools/compliance in build/make.

Only few of those files make a difference for a package: it has the texts of everything that is part of it. So this follows
the same rules to find what is part of it, and then has the same program read one file for each different licence.
"""

import os
import shlex
import urllib.parse
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Set, Tuple

from .cc_deps import BIONIC, CC_TYPES, CcVariant
from .cc_flags import NO_VARIANT, CcFlags
from .generators import HOST_OUT, Step, Unsupported
from .git_tree import GitTree
from .java_deps import APP_TYPES, JAVA_TYPES
from .rust_deps import RUST_TYPES
from .tree import TreeModule
from .variants import images_of

Node = Tuple[TreeModule, CcVariant]

# Modules that have no licences themselves
EXEMPT = {"license", "license_kind", "gen_notice"}
# Dependencies that are only used while running or building, so that they are not a part of the module
DYNAMIC = {"sanitizer", "lib", "sdk lib", "java 9 lib", "bootclasspath", "system modules", "uses library",
           "compat library", "jni", "boot jar", "fragment", "hidden api annotations"}
TOOLCHAIN = {"tool", "plugin", "exported plugin", "errorprone plugin", "kotlin plugin", "compose plugin", "lint check",
             "java strict plugin", "kotlin strict plugin"}
# These know which prebuilts are used instead of the sources, and depend on the list of those
COMPILER, CONTRIBUTIONS = "dex2oatd", "all_apex_contributions"
# Installed along with the module
UNRELATED = {"required"}
# What is installed along with the module, and so is listed for packages as if it were in them
INSTALLED = {"sanitizer", "runtime", "jni", "permissions", "rustlib", "std", "proc macro"}
# Projects in these directories are named after the directory: see safePathPrefixes in policy_policy.go
NAMED_BY_PATH = ("external/", "art/", "build/", "cts/", "dalvik/", "developers/", "development/", "frameworks/", "packages/",
                 "prebuilts/", "sdk/", "system/", "test/", "toolchain/", "tools/")
METADATA = ("METADATA.android", "METADATA")


@dataclass(frozen=True)
class Licence:
    """What a module says about its licence."""

    package: str = ""
    kinds: Tuple[str, ...] = ()
    conditions: Tuple[str, ...] = ()
    texts: Tuple[str, ...] = ()  # PATH or PATH:NAME

    @property
    def files(self) -> List[str]:
        return [t.partition(":")[0] for t in self.texts]


@dataclass(frozen=True)
class Part:
    """A licence in a package, of a project, whose name is only used if nothing else says what it is."""

    licence: Licence
    project: str
    name: str = "module"


class Licenses:
    def __init__(self, flags: CcFlags, files: GitTree, tool: Callable[[str, TreeModule], str]):
        self.flags, self.files, self._tool = flags, files, tool
        self.resolver = flags.resolver
        self._found: Dict[int, Licence] = {}
        self._deps: Dict[Tuple[int, CcVariant], Tuple[List[Node], List[Node]]] = {}

    def of(self, module: TreeModule) -> Licence:
        """See licensesPropertyFlattener()."""
        if id(module) not in self._found:
            self._found[id(module)] = self._licence(module)
        return self._found[id(module)]

    def _licence(self, module: TreeModule) -> Licence:
        if module.type in EXEMPT:
            return Licence()
        target, tree = self.flags.device_common.target, self.resolver.tree
        names = self.resolver.properties(module, target).strings("licenses")
        package, kinds, conditions, texts = "", set(), set(), set()
        for name in names or tree.default_licenses.get(module.path, []):
            found = self.resolver.find(name, module)
            if found is None or found.type != "license":
                continue
            own = self.resolver.properties(found, target)
            package = package or own.string("package_name")
            for kind in own.strings("license_kinds"):
                kinds.add(kind)
                declared = self.resolver.find(kind, found)
                if declared is not None:
                    conditions.update(self.resolver.properties(declared, target).strings("conditions"))
            name = f":{urllib.parse.quote_plus(own.string('package_name'))}" if own.string("package_name") else ""
            single = [own.string("license_text")] if own.string("license_text") else []
            texts.update(p + name for p in self.flags.expand(found, NO_VARIANT, own.strings("license_text") or single, []))
        return Licence(package, tuple(sorted(kinds)), tuple(sorted(conditions)), tuple(sorted(texts)))

    def _deps_of(self, module: TreeModule, variant: CcVariant) -> Tuple[List[Node], List[Node]]:
        """What a module is made from, and what is installed along with it."""
        key = (id(module), variant)
        if key not in self._deps:
            made_from, installed = [], []
            own = self.resolver.properties(module, variant.target)
            embeds = module.type in APP_TYPES and self.resolver.embeds_libraries(module, own)
            for dep in self.resolver.deps(module, variant):
                if dep.kind in UNRELATED:
                    continue
                other, theirs = self.resolver.resolve(module, variant, dep)
                if other is None or other.type in EXEMPT:
                    continue
                part_of_it = (dep.kind not in DYNAMIC | TOOLCHAIN or dep.kind == "tool" and module.type in RUST_TYPES
                              or dep.kind == "lib" and module.type == "java_sdk_library")
                if part_of_it and dep.kind != "shared" and dep.rust != "dylib":
                    made_from.append((other, theirs))
                if not self.only_in_packages(other, theirs) and (
                        dep.kind in INSTALLED and not (dep.kind == "jni" and embeds) or dep.kind == "shared" or (
                        dep.kind == "implementation" and module.type == "java_sdk_library")):
                    installed.append((other, theirs))
            for name in self._prebuilts_of(module):
                other = self.resolver.find(name, module)
                if other is None:
                    continue
                theirs = self.resolver.properties(other, variant.target)
                if theirs.bool("enabled", True) and variant.image in images_of(other.type, theirs.map):
                    made_from.append((other, variant))
            self._deps[key] = made_from, installed
        return self._deps[key]

    def only_in_packages(self, module: TreeModule, variant: CcVariant) -> bool:
        """Whether a module is never installed itself, as only packages may have it: see markPlatformAvailability()."""
        if (variant.apex or not variant.target.is_device or variant.image == "recovery"
                or module.type not in CC_TYPES | RUST_TYPES | JAVA_TYPES):
            return False
        own = self.resolver.properties(module, variant.target)
        available = own.strings("apex_available") + (
            own.group("shared").strings("apex_available") if variant.link == "shared" else [])
        bootstrap = module.name in BIONIC and not self.resolver.config.release_flags.get("RELEASE_DEPRECATE_RUNTIME_APEX")
        return bool(available) and "//apex_available:platform" not in available and not bootstrap

    @staticmethod
    def _prebuilts_of(module: TreeModule) -> List[str]:
        """What Soong adds to choose between sources and prebuilts: see PrebuiltSourceDepsMutator()."""
        if module.is_prebuilt:
            return [CONTRIBUTIONS]
        return [CONTRIBUTIONS] * (module.type == "bootclasspath_fragment") + [f"prebuilt_{module.name}"]

    def installed_along(self, module: TreeModule, variant: CcVariant) -> List[Node]:
        """What is installed along with a module, without what it only names as required."""
        return self._deps_of(module, variant)[1]

    @staticmethod
    def _closure(start: Iterable[Node], more: Callable[[TreeModule, CcVariant], Iterable[Node]]) -> List[Node]:
        found: Dict[Tuple[int, CcVariant], Node] = {(id(m), v): (m, v) for m, v in start}
        todo = list(found.values())
        while todo:
            for node in more(*todo.pop()):
                key = (id(node[0]), node[1])
                if key not in found:
                    found[key] = node
                    todo.append(node)
        return list(found.values())

    def parts(self, package: TreeModule, variant: CcVariant) -> List[Part]:
        """The licences of what is in a package.

        That is what the package depends on, what would be installed along with that, and what those are made from.
        """
        direct = [(m, v) for dep in self.resolver.deps(package, variant) if dep.kind not in UNRELATED
                  for m, v in [self.resolver.resolve(package, variant, dep)] if m is not None and m.type not in EXEMPT]
        # Every package can compile code, so it depends on the compiler
        compiler = self.resolver.find(COMPILER, package)
        if compiler is not None:
            direct.append((compiler, CcVariant(self.resolver.first_target(device=False))))
        listed = self._closure(direct, lambda m, v: self._deps_of(m, v)[1])
        return self._made_of(listed)

    def _made_of(self, nodes: Iterable[Node]) -> List[Part]:
        """The licences of modules, and of what these are made from."""
        result: Set[Part] = set()
        for module, theirs in self._closure(nodes, lambda m, v: self._deps_of(m, v)[0]):
            if self.of(module).texts:
                result.add(self._part(module, theirs))
        return sorted(result, key=lambda p: (p.licence.texts, p.licence.package, p.project, p.name, p.licence.kinds))

    def _part(self, module: TreeModule, variant: CcVariant) -> Part:
        licence, project = self.of(module), self.files.project_of(module.path) or module.path
        if licence.package or project.startswith(NAMED_BY_PATH):
            return Part(licence, project)
        return Part(licence, project, os.path.basename(self.flags.out_dir(module, variant)))

    def _metadata(self, project: str) -> List[str]:
        return next(([p] for p in (os.path.join(project, n) for n in METADATA) if self.files.is_file(p)), [])

    def notice(self, module: TreeModule, variant: CcVariant, installed: List[str], strip: List[str]) -> Step:
        """The page with all licences, for the package that these files are installed for."""
        output, directory = self.flags.out_dir(module, variant, "NOTICE.html.gz"), self.flags.out_dir(module, variant, "licenses")
        parts, own = self.parts(module, variant), self._part(module, variant)
        paths = self._paths(directory, parts)
        root = self.flags.out_dir(module, variant, "meta_lic")
        lines = [*map(self._write, paths, parts), self._write(
            root, own, [*(f"-d {p}" for p in paths), *(f"-i {shlex.quote(p)}" for p in installed), "--is_container"])]
        prefixes = " ".join(f"--strip_prefix {p}" for p in strip)
        return self._read(module, "htmlnotice", directory, output, [own, *parts], lines,
                          f"--product {module.name} {prefixes} {root}")

    def text(self, module: TreeModule, output: str) -> Step:
        """The licences of some libraries: see gen_notice.go."""
        variant, product = self.flags.device_common, f"out/target/product/{self.resolver.settings.variables['DeviceName']}"
        directory, names = os.path.join(os.path.dirname(output), "licenses"), []
        used, lines, roots = [], [], []
        for name in self.resolver.properties(module, variant.target).strings("for"):
            found = self.resolver.find(name, module)
            if found is None:
                raise Unsupported(f"notice for {name}")
            names.append(name)
            own = self.resolver.properties(found, variant.target)
            parts = self._made_of([(found, variant)])
            paths = self._paths(f"{directory}/{name}", parts)
            # The page names what has no package by this directory
            root = f"{directory}/{name}/{os.path.basename(self.flags.out_dir(found, variant))}/meta_lic"
            jars = [f"out/host/linux-x86/framework/{name}-hostdex.jar"] * own.bool("hostdex")
            jars.append(f"{product}/system/framework/{name}.jar")
            itself = self._part(found, variant)
            used += [itself, *parts]
            lines += [*map(self._write, paths, parts), self._write(
                root, itself, [*(f"-d {p}" for p in paths), *(f"-i {p}" for p in jars)])]
            roots.append(root)
        prefixes = f"--strip_prefix {product}/ --strip_prefix out/"
        return self._read(module, "textnotice", directory, output, used, lines,
                          f"--product {names[0]} {prefixes} {' '.join(roots)}")

    @staticmethod
    def _paths(directory: str, parts: List[Part]) -> List[str]:
        return [f"{directory}/{number}/{part.name}/meta_lic" for number, part in enumerate(parts)]

    @staticmethod
    def _write(path: str, part: Part, more: Iterable[str] = ()) -> str:
        """The command that writes the file about one licence."""
        values = [("-r", part.project), ("-p", part.licence.package), *(("-k", k) for k in part.licence.kinds),
                  *(("-c", c) for c in part.licence.conditions), *(("-n", t) for t in part.licence.texts)]
        options = [f"{name} {shlex.quote(value)}" for name, value in values if value]
        return f"mkdir -p {os.path.dirname(path)} && {HOST_OUT}/bin/build_license_metadata -o {path} " + " ".join(
            [*options, *more])

    def _read(self, module: TreeModule, tool: str, directory: str, output: str, parts: List[Part], lines: List[str],
              options: str) -> Step:
        """Writes the files about licences, and has a program read them."""
        # The programs find the project of a file by these directories
        projects = sorted({p for part in parts for p in (
            part.project, *(self.files.project_of(f) or "" for f in part.licence.files)) if p})
        marks = tuple(f"{p}/.git" for p in projects)
        lines = [f"mkdir -p {' '.join(marks)}", *lines]
        needed = sorted({f for part in parts for f in part.licence.files} | {f for p in projects for f in self._metadata(p)})
        return Step(f"rm -rf {directory} && . {output}.commands && {HOST_OUT}/bin/{tool} -o {output} {options}", [output],
                    [*needed, self._tool("build_license_metadata", module), self._tool(tool, module)],
                    response=" && ".join(lines), suffix=".commands", directories=marks)
