"""All Android.bp files of an AOSP tree, evaluated together.

This does what Soong does before it splits modules into variants: variables
are inherited from the directories above, module types that depend on Soong
config variables are resolved, namespaces decide which module a name refers
to, and defaults are applied.

What select() and the arch and target properties do depends on the variant, so
a module is evaluated for a given architecture and operating system.
"""

import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple, Union

from . import ast
from .evaluator import (BuildConfig, EvalError, Evaluator, extract_string, extract_string_list,
                        merge)
from .generate import GENERATORS, Settings, generate, to_ast
from .parser import parse_file

CONDITIONS_DEFAULT = "conditions_default"

# Files that make Soong ignore a directory: see ui/build/finder.go
PRUNE_FILES = {".out-dir", ".find-ignore"}

# Definitions that are not modules themselves
DEFINITION_TYPES = {
    "soong_config_module_type",
    "soong_config_module_type_import",
    "soong_config_string_variable",
    "soong_config_bool_variable",
    "soong_namespace",
    "package",
}

SoongConfig = Dict[str, Dict[str, Union[str, bool, int]]]


@dataclass
class ConfigModuleType:
    """A module type with properties that depend on Soong config variables."""

    base: str
    namespace: str
    bool_variables: List[str] = field(default_factory=list)
    value_variables: List[str] = field(default_factory=list)
    string_variables: List[str] = field(default_factory=list)


@dataclass
class TreeModule:
    """A module as written, before it is evaluated."""

    path: str  # of the directory, "" for the root
    ast: ast.Module
    type: str  # after resolving soong_config_module_type
    config_type: Optional[ConfigModuleType]
    variables: Dict[str, ast.Expression]
    namespace: str
    created_by: Optional["TreeModule"] = None

    @property
    def name(self) -> str:
        return self.ast.name

    @property
    def is_prebuilt(self) -> bool:
        return is_prebuilt_type(self.type)

    def __str__(self):
        return f"//{self.path}:{self.name}"


# Module types that may stand in for a module of the same name built from source:
# those that call InitPrebuiltModule() or one of its variants in Soong
PREBUILT_TYPES = {
    "android_app_import",
    "android_app_set",
    "android_library_import",
    "android_test_import",
    "apex_set",
    "dex_import",
    "java_api_contribution_import",
    "java_import",
    "java_import_host",
    "java_sdk_library_import",
    "java_system_modules_import",
    "java_test_import",
    "prebuilt_apex",
    "prebuilt_bootclasspath_fragment",
    "prebuilt_build_tool",
    "prebuilt_platform_compat_config",
    "prebuilt_stubs_sources",
    "prebuilt_systemserverclasspath_fragment",
}


# Types that leave their own name to one of the modules that they create
NAME_SUFFIXES = {
    "aidl_interface": "_interface",
    "hidl_interface": "_interface",
    "sysprop_library": "_sysprop_library",
    "java_stats_log_library": "_stats_log_library",
}


def _whole_static(name: str) -> ast.MapExpr:
    return ast.MapExpr([ast.Property("whole_static_libs", ast.ListExpr([ast.StringExpr(name)]))])


# Java modules that are installed, and so compiled to dex files, unless they say otherwise themselves: Soong sets this
# before it applies the defaults, so that "installable: false" in defaults has no effect
INSTALLABLE_TYPES = {
    "android_app", "android_test", "android_test_helper_app", "java_binary", "java_binary_host", "java_fuzz",
    "java_library_host", "java_sdk_library", "java_test", "java_test_helper_library", "java_test_host",
    "java_test_import",
}

# Where Soong has the modules that it makes for the images of a product: at the top of the tree
PRODUCT_DIRECTORY = ""

# The Rust standard library, for C and C++ that links Rust. See ccDefaultsRustStaticStdHook()
RUST_STATIC_STD = ast.MapExpr([ast.Property("target", ast.MapExpr([
    ast.Property("android", _whole_static("libstd")),
    ast.Property("linux_glibc", _whole_static("libstd.linux-x86")),
]))])


# The version of the compiler, unless the release configuration has another
CLANG = "clang-r596125"

# Soong compiles these without tables that "ld -r" makes invalid
OBJECT_FILE_TYPES = {"cc_object"}

# What the load hooks in art/build/art.go add to all code of ART, and to its art_global_defaults
ART_HOST_CODEGEN = ["arm", "arm64", "riscv64", "x86", "x86_64"]
ART_TARGET = to_ast({"target": {"android": {"cflags": ["-DART_TARGET", "-DART_TARGET_ANDROID"]}}})
_READ_BARRIER = ["-DART_USE_READ_BARRIER=1", "-DART_READ_BARRIER_TYPE_IS_BAKER=1"]
_ART_FRAMES = ["-Wframe-larger-than=1744", "-DART_FRAME_SIZE_LIMIT=1744"]
_ART_DELTAS = ["-DART_BASE_ADDRESS_MIN_DELTA=(-0x1000000)", "-DART_BASE_ADDRESS_MAX_DELTA=0x1000000"]
ART_GLOBAL = to_ast({
    "cflags": [
        "-O3", "-DART_DEFAULT_GC_TYPE_IS_CMC", *_READ_BARRIER, "-DART_USE_GENERATIONAL_GC=1", "-DART_USE_TLAB=1",
        *(f"-DART_STACK_OVERFLOW_GAP_{arch}=8192" for arch in ("arm", "arm64", "riscv64", "x86", "x86_64")),
        "-DART_PAGE_SIZE_AGNOSTIC=1", "-DUSE_D8_DESUGAR=1"],
    "asflags": _READ_BARRIER,
    "target": {
        "android": {"cflags": [*_ART_FRAMES, "-DART_BASE_ADDRESS=0x70000000", *_ART_DELTAS]},
        "host": {"cflags": [*_ART_FRAMES, "-DART_BASE_ADDRESS=0x70000000", *_ART_DELTAS]},
    },
})


def clang_version(config: BuildConfig) -> str:
    return str(config.release_flags.get("RELEASE_BUILD_CLANG_VERSION") or CLANG)


def is_prebuilt_type(name: str) -> bool:
    return name in PREBUILT_TYPES or name.startswith(("cc_prebuilt_", "rust_prebuilt_"))


def find_files(root: str) -> List[str]:
    """The Android.bp files that Soong would read, relative to root."""
    result = []
    for directory, subdirectories, names in os.walk(root):
        if not PRUNE_FILES.isdisjoint(names):
            subdirectories.clear()
            continue
        subdirectories[:] = [
            d for d in subdirectories if d not in (".git", ".repo") and (directory != root or d != "out")
        ]
        if "Android.bp" in names:
            result.append(os.path.relpath(os.path.join(directory, "Android.bp"), root))
    return sorted(result)


def _parse(arguments: Tuple[str, str]) -> ast.File:
    """Parse a file, and those that it names in the variable "build"."""
    root, path = arguments
    file = parse_file(os.path.join(root, path))
    evaluator = Evaluator()
    todo = [file]
    while todo:
        for assignment in todo.pop().assignments:
            if assignment.name == "build":
                for name in extract_string_list(evaluator.evaluate(assignment.value)):
                    extra = parse_file(os.path.join(root, os.path.dirname(path), name))
                    file.defs.extend(extra.defs)
                    todo.append(extra)
    return file


class Tree:
    """The modules of an AOSP tree."""

    def __init__(self, soong_config: Optional[SoongConfig] = None):
        self.soong_config = soong_config or {}
        # namespace -> name -> module. Prebuilts are kept apart, as "prebuilt_NAME"
        self.modules: Dict[str, Dict[str, TreeModule]] = {"": {}}
        self.imports: Dict[str, List[str]] = {}
        # The licences of the modules in a directory that name none themselves
        self.default_licenses: Dict[str, List[str]] = {}
        self.problems: List[str] = []
        # The architectures that ART generates code for, by default only that of the device
        self.codegen_arches: List[str] = []
        self._defaults: Dict[Tuple[int, str, str], ast.MapExpr] = {}

    def set_device_arches(self, arches: Iterable[str]):
        """See defaultDeviceCodegenArches() in art/build/codegen.go."""
        also = {"arm64": "arm", "x86_64": "x86"}
        self.codegen_arches = sorted({a for arch in arches for a in (arch, also.get(arch, arch))})
        self._defaults.clear()

    @classmethod
    def load(cls, root: str, soong_config: Optional[SoongConfig] = None, jobs: Optional[int] = None,
             product_file: Optional[str] = None, local: Optional[Dict[str, str]] = None) -> "Tree":
        """The tree in a directory, with the images of a product from a file like Android.bp.

        More directories with an Android.bp can be added, by their paths in the tree.
        """
        paths = find_files(root)
        with ProcessPoolExecutor(jobs) as executor:
            files = list(executor.map(_parse, ((root, p) for p in paths), chunksize=100))
        tree = cls(soong_config)
        by_directory = {os.path.dirname(p): file for p, file in zip(paths, files)}
        if product_file:
            images = _parse(os.path.split(os.path.abspath(product_file)))
            by_directory.setdefault(PRODUCT_DIRECTORY, ast.File("")).defs += images.defs
        for path, directory in (local or {}).items():
            for name in find_files(directory):
                by_directory[os.path.normpath(os.path.join(path, os.path.dirname(name)))] = _parse((directory, name))
        tree.add_files(by_directory)
        return tree

    # ---- Loading -------------------------------------------------------------

    def add_files(self, files: Dict[str, ast.File]):
        """Add the files, given by directory. All of the tree has to be added at once."""
        variables = self._variables(files)

        for path, file in files.items():
            for module in file.modules:
                if module.type == "soong_namespace":
                    evaluated = Evaluator(variables[path]).evaluate_module(module)
                    self.imports[path] = extract_string_list(evaluated.get("imports"))
                    self.modules.setdefault(path, {})
                elif module.type == "package":
                    evaluated = Evaluator(variables[path]).evaluate_module(module)
                    self.default_licenses[path] = extract_string_list(evaluated.get("default_applicable_licenses"))

        string_variables = self._string_variables(files)
        types = {
            path: self._config_types(file, variables[path], string_variables) for path, file in files.items()
        }
        for path, file in files.items():
            known = dict(types[path])
            for module in file.modules:
                if module.type == "soong_config_module_type_import":
                    evaluated = Evaluator(variables[path]).evaluate_module(module)
                    source = os.path.dirname(extract_string(evaluated.get("from")) or "")
                    for name in extract_string_list(evaluated.get("module_types")):
                        if name in types.get(source, {}):
                            known[name] = types[source][name]
                        else:
                            self.problems.append(f"//{path}: no module type {name} in //{source}")
            namespace = self._namespace_of(path)
            for module in file.modules:
                if module.type not in DEFINITION_TYPES:
                    self._add_module(path, module, known.get(module.type), variables[path], namespace)

    def generate(self, config: BuildConfig, settings: Settings) -> int:
        """Add the modules that others create. Returns how many there are.

        What they inherit is evaluated for the given architecture and operating system.
        """
        todo = [m for m in self.all_modules() if m.type in GENERATORS]
        count = 0
        while todo:
            parent = todo.pop()
            try:
                created = generate(parent.path, self.evaluate(parent, config), settings)
            except EvalError as error:
                self.problems.append(f"{parent} creates no modules: {error}")
                continue
            for module in created:
                entry = TreeModule(parent.path, module, module.type, None, {}, parent.namespace, parent)
                if self._insert(entry):
                    count += 1
                    if entry.type in GENERATORS:
                        todo.append(entry)
        return count

    def _variables(self, files: Dict[str, ast.File]) -> Dict[str, Dict[str, ast.Expression]]:
        """The variables of each directory, with those inherited from above."""
        result: Dict[str, Dict[str, ast.Expression]] = {}
        for path in sorted(files, key=lambda p: p.split("/") if p else []):
            parent = path
            inherited: Dict[str, ast.Expression] = {}
            while parent:
                parent = os.path.dirname(parent)
                if parent in result:
                    inherited = result[parent]
                    break
            if files[path].assignments:
                evaluator = Evaluator(inherited)
                evaluator.add_file_variables(files[path])
                result[path] = evaluator.variables
            else:
                result[path] = inherited
        return result

    @staticmethod
    def _string_variables(files: Dict[str, ast.File]) -> set:
        return {
            module.name
            for file in files.values()
            for module in file.modules
            if module.type == "soong_config_string_variable"
        }

    @staticmethod
    def _config_types(file: ast.File, variables: dict, string_variables: set) -> Dict[str, ConfigModuleType]:
        result = {}
        for module in file.modules:
            if module.type == "soong_config_module_type":
                evaluated = Evaluator(variables).evaluate_module(module)
                names = extract_string_list(evaluated.get("variables"))
                result[module.name] = ConfigModuleType(
                    base=extract_string(evaluated.get("module_type")),
                    namespace=extract_string(evaluated.get("config_namespace")),
                    bool_variables=extract_string_list(evaluated.get("bool_variables"))
                    + [n for n in names if n not in string_variables],
                    value_variables=extract_string_list(evaluated.get("value_variables"))
                    + extract_string_list(evaluated.get("list_variables")),
                    string_variables=[n for n in names if n in string_variables],
                )
        return result

    def _namespace_of(self, path: str) -> str:
        while path and path not in self.imports:
            path = os.path.dirname(path)
        return path

    def _add_module(self, path, module, config_type, variables, namespace):
        name = module.name
        if name is None:
            value = module.get("name")
            if value is None:
                return
            # The name is an expression
            name = extract_string(Evaluator(variables).evaluate(value))
            module = ast.Module(
                module.type,
                [ast.Property("name", ast.StringExpr(name))]
                + [p for p in module.properties if p.name != "name"],
            )
        entry = TreeModule(
            path, module, config_type.base if config_type else module.type, config_type, variables, namespace
        )
        self._insert(entry)

    def _insert(self, entry: TreeModule) -> bool:
        modules = self.modules[entry.namespace]
        key = self.unique_name(entry)
        if key in modules:
            self.problems.append(f"{entry} is defined by {modules[key]} already")
            return False
        modules[key] = entry
        return True

    @staticmethod
    def unique_name(module: TreeModule) -> str:
        """The name that Soong gives to a module, to tell apart those with the same name."""
        if module.is_prebuilt:
            return f"prebuilt_{module.name}"
        if module.type in NAME_SUFFIXES:
            return module.name + NAME_SUFFIXES[module.type]
        if module.type == "ndk_library":
            return f"{module.name}.ndk"
        if module.type == "vndk_prebuilt_shared":
            evaluator = Evaluator(module.variables)
            version, arch = (
                extract_string(evaluator.evaluate(module.ast.get(name) or ast.StringExpr("")))
                for name in ("version", "target_arch")
            )
            return f"{module.name}.vndk.{version}.{arch}"
        return module.name

    def output_name(self, module: TreeModule) -> str:
        """The name of its output directory. Prebuilts that nothing is built instead of have a plain one."""
        if module.is_prebuilt and not any(
                module.name in self.modules.get(n, {}) for n in self.visible_namespaces(module.namespace)):
            return module.name
        return self.unique_name(module)

    # ---- Access --------------------------------------------------------------

    def all_modules(self):
        for modules in self.modules.values():
            yield from modules.values()

    def visible_namespaces(self, namespace: str) -> List[str]:
        if not namespace:
            return [""]
        return [namespace, *self.imports[namespace], ""]

    def find(self, name: str, namespace: str = "") -> Optional[TreeModule]:
        """The module a name refers to when used in a namespace.

        A module built from source is preferred over a prebuilt one.
        """
        if name.startswith("//"):
            path, _, name = name[2:].partition(":")
            # Any directory of the namespace will do: see ModuleFromName() in android/namespace.go
            return self._find(name, [self._namespace_of(path)])
        return self._find(name, self.visible_namespaces(namespace))

    def _find(self, name: str, namespaces: List[str]) -> Optional[TreeModule]:
        for candidate in namespaces:
            modules = self.modules.get(candidate, {})
            module = modules.get(name) or modules.get(f"prebuilt_{name}")
            if module is not None:
                return module
        return None

    def evaluate(self, module: TreeModule, config: BuildConfig) -> ast.Module:
        """Evaluate a module for a variant, with its defaults applied."""
        merged = self.own_properties(module, config)
        found: List[TreeModule] = []
        self._collect_defaults(module, merged, config, found)
        for defaults in found:
            merged = merge(_inheritable(self.own_properties(defaults, config)), merged)
        properties = [p for p in merged.properties if p.name not in ("name", "defaults")]
        return ast.Module(module.type, [ast.Property("name", ast.StringExpr(module.name))] + properties)

    def _collect_defaults(self, module, properties, config, found):
        for name in extract_string_list(properties.get("defaults")):
            defaults = self.find(name, module.namespace)
            if defaults is None:
                raise EvalError(f"{module}: no defaults {name}")
            if module.type == "aidl_interface" and defaults.type != "aidl_interface_defaults":
                # Soong passes on what both types of modules have, which is nothing that matters here
                continue
            if not any(defaults is f for f in found):
                found.append(defaults)
                self._collect_defaults(defaults, self.own_properties(defaults, config), config, found)

    def own_properties(self, module: TreeModule, config: BuildConfig) -> ast.MapExpr:
        if not module.type.endswith("defaults"):
            return self._evaluate_own(module, config)
        # Defaults tend to be used by many modules
        key = (id(module), config.os, config.arch)
        if key not in self._defaults:
            self._defaults[key] = self._evaluate_own(module, config)
        return self._defaults[key]

    def _evaluate_own(self, module: TreeModule, config: BuildConfig) -> ast.MapExpr:
        evaluated = Evaluator(module.variables, config).evaluate_module(module.ast)
        properties = ast.MapExpr([p for p in evaluated.properties if p.name != "soong_config_variables"])
        conditional = evaluated.get("soong_config_variables")
        if module.config_type is not None and isinstance(conditional, ast.MapExpr):
            for extra in self._config_properties(module.config_type, conditional):
                properties = merge(properties, extra)
        if module.type == "cc_defaults_rust_static_std":
            properties = merge(properties, RUST_STATIC_STD)
        if module.type in OBJECT_FILE_TYPES:
            properties = merge(ast.MapExpr([ast.Property("cflags", to_ast(["-fno-addrsig"]))]), properties)
        codegen = properties.get("codegen")
        if module.type.startswith("art_") and isinstance(codegen, ast.MapExpr):
            for system, arches in (("android", self.codegen_arches or [config.arch]), ("host", ART_HOST_CODEGEN)):
                for arch in arches:
                    if codegen.get(arch) is not None:
                        specific = ast.MapExpr([ast.Property(system, codegen.get(arch))])
                        properties = merge(properties, ast.MapExpr([ast.Property("target", specific)]))
        if module.type.startswith("art_cc_") and module.type != "art_cc_defaults" or module.type == "art_global_defaults":
            properties = merge(properties, ART_TARGET)
        if module.type == "art_global_defaults":
            properties = merge(properties, ART_GLOBAL)
            clang = f"prebuilts/clang/host/linux-x86/{clang_version(config)}"
            properties = merge(properties, to_ast({"target": {"host": {"cflags": [f'-DART_CLANG_PATH="{clang}"']}}}))
        if module.type in INSTALLABLE_TYPES and properties.get("installable") is None:
            properties = merge(properties, ast.MapExpr([ast.Property("installable", ast.BoolExpr(True))]))
        return properties

    def _config_properties(self, config_type: ConfigModuleType, conditional: ast.MapExpr):
        """The properties that apply for the values of the Soong config variables."""
        values = self.soong_config.get(config_type.namespace, {})

        for name in config_type.string_variables:
            branches = conditional.get(_property_name(name))
            if isinstance(branches, ast.MapExpr):
                value = str(values.get(name, ""))
                chosen = branches.get(_property_name(value)) if value else None
                yield chosen or branches.get(CONDITIONS_DEFAULT) or ast.MapExpr()

        for name in config_type.bool_variables + config_type.value_variables:
            branch = conditional.get(_property_name(name))
            if not isinstance(branch, ast.MapExpr):
                continue
            is_bool = name in config_type.bool_variables
            if _is_true(values.get(name)) if is_bool else name in values:
                chosen = ast.MapExpr([p for p in branch.properties if p.name != CONDITIONS_DEFAULT])
                value = values[name]
                yield chosen if is_bool else _substitute(chosen, " ".join(value) if isinstance(value, list) else str(value))
            else:
                yield branch.get(CONDITIONS_DEFAULT) or ast.MapExpr()


def _inheritable(properties: ast.MapExpr) -> ast.MapExpr:
    """What defaults pass on: not their name, nor whether they are visible themselves."""
    return ast.MapExpr(
        [p for p in properties.properties if p.name not in ("name", "defaults", "defaults_visibility")]
    )


def _property_name(variable: str) -> str:
    """See CanonicalizeToProperty() in build/soong/android/soongconfig/modules.go."""
    return "".join(c if c.isalnum() and c.isascii() else "_" for c in variable)


def _is_true(value) -> bool:
    return value is True or str(value).lower() in ("1", "y", "yes", "on", "true")


def _substitute(value: ast.Expression, text: str) -> ast.Expression:
    """Replace %s by the value of a variable."""
    if isinstance(value, ast.StringExpr):
        return ast.StringExpr(value.value.replace("%s", text))
    if isinstance(value, ast.ListExpr):
        return ast.ListExpr([_substitute(v, text) for v in value.values])
    if isinstance(value, ast.MapExpr):
        return ast.MapExpr([ast.Property(p.name, _substitute(p.value, text)) for p in value.properties])
    return value
