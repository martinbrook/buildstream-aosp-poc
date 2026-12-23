"""Conversion of Soong modules to BuildStream elements.

All projects are parsed first, so that modules can refer to each other. Each
module is then worked out once for every architecture. What differs ends up in
a conditional, so that there is a single element per module.
"""

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Union

from . import ast
from .defaults import DefaultsResolver
from .evaluator import BuildConfig, EvalError, Evaluator
from .parser import parse_file
from .properties import Properties

BUILD_TYPES = {
    "cc_library": "library",
    "cc_library_static": "static",
    "cc_library_shared": "shared",
    "cc_library_headers": "headers",
    "cc_binary": "binary",
}

# Not worth a mention when skipped: these do not describe something to build,
# or are there for the benefit of other modules
SILENT_TYPES = {"package", "license", "genrule", "filegroup"}

# Libraries that come with the toolchain and that everything is linked with
SYSTEM_LIBS = {"libc", "libm", "libdl"}

# Properties that would change what gets built, and that we cannot handle
UNSUPPORTED_PROPERTIES = {
    "generated_sources": "uses generated sources",
    "aidl": "uses AIDL",
    "proto": "uses protocol buffers",
    "yacc": "uses yacc",
    "lex": "uses lex",
    "static_executable": "is a static executable",
    "include_dirs": "uses include_dirs",
    "version_script": "uses a version script",
}

# Properties that have an effect on the output, but not on whether it works
IGNORED_PROPERTIES = ("sanitize", "afdo", "pgo", "lto", "product_variables")

# Of the "static" and "shared" maps, those that change what gets built
VARIANT_PROPERTIES = {"enabled", "srcs", "cflags", "static_libs", "shared_libs", "whole_static_libs"}

STLS = {
    "": "libc++",
    "libc++": "libc++",
    "c++_shared": "libc++",
    "libc++_static": "libc++_static",
    "c++_static": "libc++_static",
    "none": "none",
}


class Skip(Exception):
    """Raised for modules that cannot be converted, giving the reason."""


@dataclass
class Project:
    """A git project of the AOSP tree."""

    path: str  # in the AOSP tree, such as "external/zlib"
    directory: str  # where it is checked out
    ref: str  # the commit
    bp: str = "Android.bp"  # which file to convert

    @property
    def name(self) -> str:
        """The name of the git repository."""
        return f"platform/{self.path}"

    @property
    def subdir(self) -> str:
        return os.path.dirname(self.bp)


@dataclass
class Element:
    """A BuildStream element for one module."""

    module: str
    project: Project
    depends: List[str] = field(default_factory=list)
    build_depends: List[str] = field(default_factory=list)
    variables: Dict[str, Any] = field(default_factory=dict)
    # arch -> variables
    arch_variables: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    configure_commands: List[str] = field(default_factory=list)

    @property
    def filename(self) -> str:
        return f"{self.project.path}/{self.module}.bst"


@dataclass
class ConversionResult:
    elements: List[Element] = field(default_factory=list)
    skipped: Dict[str, str] = field(default_factory=dict)  # module -> reason
    warnings: List[str] = field(default_factory=list)


@dataclass
class _Module:
    project: Project
    type: str
    # arch -> properties, or the reason why there are none
    properties: Dict[str, Union[Properties, Skip]] = field(default_factory=dict)


class Converter:
    """Converts the modules of AOSP projects to BuildStream elements."""

    def __init__(self, tag: str, arches: List[str], release_flags: Dict[str, Union[str, bool]]):
        self.tag = tag
        self.arches = arches
        self.configs = {
            arch: BuildConfig(arch=arch, release_flags=release_flags) for arch in arches
        }
        self.modules: Dict[str, _Module] = {}
        self.result = ConversionResult()
        self._elements: Dict[str, Element] = {}
        self._converting: List[str] = []

    def convert(self, projects: List[Project]) -> ConversionResult:
        for arch in self.arches:
            self._load(projects, arch)

        for name in self.modules:
            try:
                self._element(name)
            except Skip as e:
                self.result.skipped[name] = str(e)
        self.result.elements = list(self._elements.values())
        return self.result

    # ---- Loading -------------------------------------------------------------

    def _load(self, projects: List[Project], arch: str):
        defaults = DefaultsResolver()
        evaluated = []
        for project in projects:
            file = parse_file(os.path.join(project.directory, project.bp))
            evaluator = Evaluator(config=self.configs[arch])
            evaluator.add_file_variables(file)
            for module in file.modules:
                try:
                    resolved = evaluator.evaluate_module(module)
                except EvalError as e:
                    if module.name:
                        self._module(project, module).properties[arch] = Skip(str(e))
                    continue
                evaluated.append((project, resolved))
        defaults.register_defaults([module for _, module in evaluated])

        for project, module in evaluated:
            if not module.name or module.type.endswith("_defaults"):
                continue
            resolved, unknown = defaults.resolve_with_unknown(module)
            if module.type in BUILD_TYPES:
                for name in unknown:
                    self._warn(f"{module.name}: the defaults {name} are not in any of the projects")
            self._module(project, module).properties[arch] = Properties(resolved, arch)

    def _module(self, project: Project, module: ast.Module) -> _Module:
        # Other types may have the same name, notably ndk_library
        known = self.modules.get(module.name)
        if known is None or (known.type not in BUILD_TYPES and known.type != module.type):
            known = self.modules[module.name] = _Module(project, module.type)
        elif known.type != module.type:
            return _Module(project, module.type)
        return known

    def _warn(self, message: str):
        if message not in self.result.warnings:
            self.result.warnings.append(message)

    # ---- Conversion ----------------------------------------------------------

    def _element(self, name: str) -> Element:
        """Convert a module, after those that it depends on."""
        if name in self._elements:
            return self._elements[name]
        if name in self.result.skipped:
            raise Skip(self.result.skipped[name])
        if name in self._converting:
            raise Skip("depends on itself")

        module = self.modules[name]
        if module.type not in BUILD_TYPES:
            raise Skip(f"{module.type} modules are not supported")

        self._converting.append(name)
        try:
            element = Element(module=name, project=module.project)
            for arch in self.arches:
                self._convert_for(element, module, arch)
            self._share_variables(element)
            self._elements[name] = element
            return element
        finally:
            self._converting.pop()

    def _convert_for(self, element: Element, module: _Module, arch: str):
        props = module.properties[arch]
        if isinstance(props, Skip):
            raise props
        build_type = BUILD_TYPES[module.type]
        self._check(element.module, props, arch)

        shared = [lib for lib in props.strings("shared_libs") if lib not in SYSTEM_LIBS]
        static = props.strings("static_libs")
        whole = props.strings("whole_static_libs")
        headers = props.strings("header_libs")
        if whole and build_type in ("static", "library"):
            # Before anything else, for a better reason if it is not there
            self._dependencies(whole)
            raise Skip("whole_static_libs in a static library are not supported")

        depends = self._dependencies(shared)
        build_depends = self._dependencies(static + whole + headers)
        if arch != self.arches[0] and (
            [e.filename for e in depends] != element.depends
            or [e.filename for e in build_depends] != element.build_depends
        ):
            raise Skip("depends on other modules for some architectures only")
        element.depends = [e.filename for e in depends]
        element.build_depends = [e.filename for e in build_depends]

        generated, commands = self._generated_headers(module, props, arch, "generated_headers")
        exported, _ = self._generated_headers(module, props, arch, "export_generated_headers")
        element.configure_commands = commands

        export_dirs = _directories(props.strings("export_include_dirs") + exported)
        include_dirs = _directories(props.strings("local_include_dirs") + generated)
        stl = props.string("stl")
        if stl not in STLS:
            raise Skip(f"uses the C++ library {stl}")

        variables = {
            "module-name": props.string("stem", element.module),
            "build-type": build_type,
            "srcs": props.strings("srcs") if build_type != "headers" else [],
            "exclude-srcs": props.strings("exclude_srcs"),
            "cflags": _flags(props.strings("cflags")),
            "conlyflags": _flags(props.strings("conlyflags")),
            "cppflags": _flags(
                (["-frtti"] if props.bool("rtti") else []) + props.strings("cppflags")
            ),
            "asflags": _flags(props.strings("asflags")),
            "ldflags": _flags(props.strings("ldflags")),
            "include-dirs": [d for d in include_dirs if d not in export_dirs],
            "export-include-dirs": export_dirs,
            "lib-include-dirs": self._lib_include_dirs(depends + build_depends, arch),
            "shared-libs": self._lib_names(shared, arch),
            "static-libs": self._lib_names(static, arch),
            "whole-static-libs": self._lib_names(whole, arch),
        }
        variables = {name: value for name, value in variables.items() if value}
        if props.string("c_std"):
            variables["c-std"] = _standard(props, "c_std", {"experimental": "gnu2y"})
        if props.string("cpp_std"):
            variables["cpp-std"] = _standard(props, "cpp_std", {"experimental": "gnu++2c"})
        if STLS[stl] != "libc++":
            variables["stl"] = STLS[stl]
        if not module.project.path.startswith("external/"):
            variables["external"] = "false"
        element.arch_variables[arch] = variables

    def _check(self, name: str, props: Properties, arch: str):
        """Raise Skip if the module cannot be built."""
        if not props.bool("enabled", True):
            raise Skip(f"not enabled for {arch}")
        if not props.bool("device_supported", True):
            raise Skip("is for the host only")

        present = props.names()
        for prop, reason in UNSUPPORTED_PROPERTIES.items():
            if prop in present:
                raise Skip(reason)
        for variant in ("static", "shared"):
            differences = VARIANT_PROPERTIES.intersection(props.map_names(variant))
            if differences:
                raise Skip(f"has {', '.join(sorted(differences))} for the {variant} library only")
        for source in props.strings("srcs"):
            if source.startswith(":") or source.startswith("//"):
                raise Skip(f"has the sources of another module, {source}")
        for prop in IGNORED_PROPERTIES:
            if prop in present:
                self._warn(f"{name}: '{prop}' is ignored")

    def _dependencies(self, names: List[str]) -> List[Element]:
        elements: List[Element] = []
        for name in names:
            if name not in self.modules:
                raise Skip(f"depends on {name}, which is not in any of the projects")
            try:
                element = self._element(name)
            except Skip as e:
                raise Skip(f"depends on {name}: {e}") from e
            if element not in elements:
                elements.append(element)
        return elements

    # A dependency's variables are shared between architectures by now

    def _lib_names(self, names: List[str], arch: str) -> List[str]:
        return [self._variable(self._elements[name], "module-name", arch) for name in names]

    def _lib_include_dirs(self, libs: List[Element], arch: str) -> List[str]:
        return [
            f"{self._variable(lib, 'module-name', arch)}/{directory}"
            for lib in libs
            for directory in self._variable(lib, "export-include-dirs", arch) or []
        ]

    @staticmethod
    def _variable(element: Element, name: str, arch: str):
        return element.arch_variables.get(arch, {}).get(name, element.variables.get(name))

    def _generated_headers(self, module: _Module, props: Properties, arch: str, prop: str):
        """Directories with generated headers and the commands that make them.

        This is for simple rules, that run a script in the same project.
        """
        directories, commands = [], []
        for name in props.strings(prop):
            rule = self.modules.get(name)
            if rule is None or rule.type != "genrule" or rule.project is not module.project:
                raise Skip(f"has headers generated by {name}")
            rule_props = rule.properties[arch]
            if isinstance(rule_props, Skip):
                raise rule_props
            directory = f"_gen/{name}"
            directories.append(directory)
            commands.append(_genrule_command(name, rule_props, directory))
        return directories, commands

    def _share_variables(self, element: Element):
        """Move what is the same for all architectures out of the conditionals."""
        first = element.arch_variables[self.arches[0]]
        for name, value in first.items():
            if all(v.get(name) == value for v in element.arch_variables.values()):
                element.variables[name] = value
        element.arch_variables = {
            arch: {k: v for k, v in variables.items() if k not in element.variables}
            for arch, variables in element.arch_variables.items()
        }

    # ---- Output --------------------------------------------------------------

    def report(self) -> List[str]:
        """What was not converted, or not entirely."""
        lines = [f"warning: {warning}" for warning in self.result.warnings]
        for name, reason in self.result.skipped.items():
            if self.modules[name].type not in SILENT_TYPES:
                lines.append(f"skipped: {self.modules[name].type} {name}: {reason}")
        return lines

    def format(self, element: Element) -> str:
        """An element as the text of a .bst file."""
        project = element.project
        lines = [
            f"# {element.module} of {project.path}/{project.bp} in {self.tag}",
            "# Generated by bp2bst, do not edit: see aosp-modules.yaml",
            "",
            "kind: aosp_cc",
            "",
            "build-depends:",
            "- base/aosp-sdk.bst",
            *(f"- {d}" for d in element.build_depends),
        ]
        if element.depends:
            lines += ["", "depends:", *(f"- {d}" for d in element.depends)]
        lines += [
            "",
            "sources:",
            "- kind: aosp_git",
            f"  url: aosp:{project.name}",
            f"  track: {self.tag}",
            f"  ref: {project.ref}",
        ]
        if project.subdir:
            lines.append(f"  subdir: {project.subdir}")

        lines += ["", "variables:"]
        for name, value in element.variables.items():
            lines += _format_variable(name, value, "  ")
        if any(element.arch_variables.values()):
            lines.append("  (?):")
            for arch, variables in element.arch_variables.items():
                if variables:
                    lines.append(f"  - target_arch == \"{arch}\":")
                    for name, value in variables.items():
                        lines += _format_variable(name, value, "      ")

        if element.configure_commands:
            lines += ["", "config:", "  configure-commands:"]
            for command in element.configure_commands:
                lines.append("  - |")
                lines += [f"    {line}" for line in command.splitlines()]
        return "\n".join(lines) + "\n"


def _format_variable(name: str, value: Union[str, List[str]], indent: str) -> List[str]:
    text = value if isinstance(value, str) else " ".join(value)
    if len(text) <= 60:
        # A plain YAML scalar is fine for words, everything else is quoted
        if not re.fullmatch(r"[A-Za-z0-9_./+][A-Za-z0-9_./+= -]*", text):
            text = '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
        return [f"{indent}{name}: {text}"]
    return [f"{indent}{name}: >-", *(f"{indent}  {item}" for item in value)]


def _directories(directories: List[str]) -> List[str]:
    return list(dict.fromkeys(os.path.normpath(d) for d in directories))


def _flags(flags: List[str]) -> List[str]:
    """Quote flags for the shell. As in Soong, a space separates flags."""
    return [
        "'" + flag.replace("'", "'\\''") + "'" if re.search(r"[^A-Za-z0-9 @%_+=:,./-]", flag) else flag
        for flag in flags
    ]


def _standard(props: Properties, name: str, aliases: Dict[str, str]) -> str:
    standard = aliases.get(props.string(name), props.string(name))
    if not props.bool("gnu_extensions", True):
        standard = standard.replace("gnu", "c", 1)
    return standard


def _genrule_command(name: str, props: Properties, directory: str) -> str:
    if props.strings("tools"):
        raise Skip(f"has headers generated by {name}, with a tool that has to be built")
    sources = props.strings("srcs")
    outputs = [f"{directory}/{out}" for out in props.strings("out")]

    def expand(match: "re.Match[str]") -> str:
        variable = match.group(1)
        if variable == "in":
            return " ".join(sources)
        if variable == "out":
            return " ".join(outputs)
        if variable == "genDir":
            return directory
        location = re.fullmatch(r"location (\S+)", variable)
        if location and not location.group(1).startswith(":"):
            return "./" + location.group(1)
        raise Skip(f"has headers generated by {name}, using $({variable})")

    command = re.sub(r"\$\(([^)]*)\)", expand, props.string("cmd"))
    directories = sorted({os.path.dirname(out) for out in outputs})
    return f"mkdir -p {' '.join(directories)}\n{command}"
