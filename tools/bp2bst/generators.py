"""How to generate sources from declarations: AIDL, HIDL, feature flags, system properties, XML schemas and so on."""

import os
import re
import shlex
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from .cc_deps import CcVariant
from .cc_flags import NO_VARIANT, CcFlags, Source
from .properties import Properties
from .tree import TreeModule

HOST_OUT = "out/host/linux-x86"
BUILD_TOOLS = "prebuilts/build-tools/linux-x86/bin"
JDK = "prebuilts/jdk/jdk25/linux-x86"
VERSION_SUFFIX = re.compile(r"-V(\d+)$")


class Unsupported(Exception):
    """There is no way to build this kind of module yet."""


@dataclass
class Step:
    """A command, run from the top of the tree. For compiling a file: only its language, which stands for options."""

    command: str
    outs: List[str]
    ins: List[str]
    language: str = ""
    response: Optional[str] = None  # the content of $out.rsp
    suffix: str = ".rsp"  # or another file next to the output


@dataclass
class Recipe:
    """What a variant needs, and what to run for it."""

    steps: List[Step] = field(default_factory=list)
    flags: Dict[str, str] = field(default_factory=dict)  # options for each language
    texts: Dict[str, str] = field(default_factory=dict)  # files to write
    include_dirs: List[str] = field(default_factory=list)
    uses: List[str] = field(default_factory=list)  # other files that commands read
    installs: Dict[str, str] = field(default_factory=dict)  # other places for its files
    runtime: List[str] = field(default_factory=list)  # what is needed along with it


def aidl_type(path: str) -> str:
    """The name of an interface without the I. See aidl_to_cpp_common.cpp."""
    name = os.path.splitext(os.path.basename(path))[0]
    return name[1:] if len(name) >= 2 and name[0] == "I" and name[1].upper() == name[1] else name


class Generators:
    """For the modules of a tree."""

    def __init__(self, flags: CcFlags, tool):
        self.flags = flags
        self.resolver = flags.resolver
        self._tool = tool  # finds the output of a program for the build machine
        self._value_sets: Dict[int, Dict[str, List[str]]] = {}

    def _files(self, directories: Iterable[str], extension: str) -> List[str]:
        return [p for d in directories for p in self.resolver.settings.files(f"{d}/**/*{extension}" if d != "."
                                                                            else f"**/*{extension}")]

    def _release_flag(self, name: str):
        return self.resolver.config.release_flags.get(name)

    # ---- Feature flags -------------------------------------------------------

    def aconfig_library(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Step:
        declarations = self.resolver.find(properties.string("aconfig_declarations"), module)
        if declarations is None:
            raise Unsupported("aconfig library without declarations")
        package = self.resolver.properties(declarations, variant.target).string("package")
        gen_dir = self.flags.gen_dir(module, variant)
        name = package.replace(".", "_")
        cache = self._aconfig_cache(declarations)
        return Step(f"{BUILD_TOOLS}/aconfig create-cpp-lib --mode {properties.string('mode', 'production')} "
                    f"--package {package} --cache {cache} --out {gen_dir}",
                    [f"{gen_dir}/{name}.cc", f"{gen_dir}/include/{name}.h"], [cache])

    def _aconfig_cache(self, declarations: TreeModule) -> str:
        return self.flags.out_dir(declarations, NO_VARIANT, f"{declarations.name}.aconfig.pb")

    def aconfig_declarations(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Recipe:
        """See aconfig/aconfig_declarations.go. Those for other releases are not made."""
        package = properties.string("package")
        sources = self.flags.expand(module, variant, properties.strings("srcs"), [])
        values = []
        for name in str(self._release_flag("RELEASE_ACONFIG_VALUE_SETS") or "").split():
            value_set = self.resolver.find(name, module)
            values += self._aconfig_values(value_set).get(package, []) if value_set else []
        groups = [self._aconfig_cache(found) for name in properties.strings("group_declarations")
                  if (found := self.resolver.find(name, module)) is not None]
        options = [f"--declarations {p}" for p in sources] + [f"--values {p}" for p in values]
        command = [f"{BUILD_TOOLS}/aconfig create-cache --package {package}"]
        if properties.string("container"):
            command.append(f"--container {properties.string('container')}")
        out = self._aconfig_cache(module)
        command.append(f"@{out}.rsp")
        permission = self._release_flag("RELEASE_ACONFIG_FLAG_DEFAULT_PERMISSION")
        command += [f"--default-permission {permission}"] if permission else []
        command.append(f"--allow-read-write {self._yes(not self._release_flag('RELEASE_ACONFIG_REQUIRE_ALL_READ_ONLY'))}")
        # build/tools is a link to build/make/tools that repo makes
        namespaces = str(self._release_flag("RELEASE_MAINLINE_BETA_NAMESPACE_CONFIG") or "").replace(
            "build/tools/", "build/make/tools/", 1)
        command += [f"--mainline-beta-namespace-config {namespaces}"] if namespaces else []
        command.append(f"--force-read-only {self._yes(self._release_flag('RELEASE_CONFIG_FORCE_READ_ONLY'))}")
        command += [f"--group-cache {p}" for p in groups] + [f"--cache {out}"]
        ins = sources + values + groups + ([namespaces] if namespaces else [])
        return Recipe([Step(" ".join(command), [out], ins, response=" ".join(options))])

    @staticmethod
    def _yes(value) -> str:
        return "true" if value else "false"

    def _aconfig_values(self, value_set: TreeModule) -> Dict[str, List[str]]:
        """The files of an aconfig_value_set, by package. See aconfig/aconfig_value_set.go."""
        key = id(value_set)
        if key not in self._value_sets:
            target = self.resolver.common_target(device=True)
            own = self.resolver.properties(value_set, target)
            names = set()
            prefix = value_set.name.replace("aconfig_value_set", "aconfig-values", 1)
            for path in self.flags.expand(value_set, NO_VARIANT, own.strings("srcs"), []):
                directory, slash, _ = os.path.relpath(path, value_set.path).partition("/")
                if slash:
                    names.add(f"{prefix}-{directory}-all")
            result: Dict[str, List[str]] = {}
            for name in sorted(names) + own.strings("values"):
                found = self.resolver.find(name, value_set)
                if found is None:
                    raise Unsupported(f"aconfig_values {name}")
                values = self.resolver.properties(found, target)
                result[values.string("package")] = self.flags.expand(found, NO_VARIANT, values.strings("srcs"), [])
            self._value_sets[key] = result
        return self._value_sets[key]

    # ---- In C and C++ modules ------------------------------------------------

    def atoms_library(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Step:
        """See atomsapigen/cc_atomslog_library.go."""
        gen_dir = self.flags.gen_dir(module, variant)
        atoms = properties.string("atoms_module")
        name = properties.string("basename") or f"statslog_{atoms}"
        tool = f"{HOST_OUT}/bin/stats-log-api-gen"
        header, source = f"{gen_dir}/include/{name}.h", f"{gen_dir}/{name}.cpp"
        options = ["--omitExtraSrcs"] + ([f"--module {atoms}"] if atoms else [])
        version = self.flags.min_sdk_version(module, properties, variant)
        if version:
            options.append(f"--minApiLevel {version if version.isdigit() else 10000}")
        if properties.string("interface"):
            options.append(f"--interface {properties.string('interface')}")
        if properties.strings("proto_srcs"):
            raise Unsupported("atoms with proto_srcs")
        options += ["--type-safe"] if properties.string("gen_type") == "typesafe" else []
        namespace, options = f"--namespace {properties.string('namespace')}", " ".join(options)
        return Step(f"{tool} --header {header} {namespace} {options} && "
                    f"{tool} --cpp {source} {namespace} --importHeader {name}.h {options}",
                    [source, header], [self._tool("stats-log-api-gen", module)])

    def sysprop(self, module: TreeModule, variant: CcVariant, path: Source, generated: str) -> Step:
        gen_dir, name = self.flags.gen_dir(module, variant), path.relative + ".h"
        headers = [f"{gen_dir}/{d}/include/{name}" for d in ("sysprop", "sysprop/public")]
        return Step(f"{HOST_OUT}/bin/sysprop_cpp --header-dir={os.path.dirname(headers[0])} "
                    f"--public-header-dir={os.path.dirname(headers[1])} --source-dir={os.path.dirname(generated)} "
                    f"--include-name={name} {path}", [generated] + headers, [path, self._tool("sysprop_cpp", module)])

    def aidl(self, module: TreeModule, properties: Properties, variant: CcVariant, paths: List[Source]) -> List[Step]:
        """The .aidl files in srcs, and those of the libraries. See genAidl() and compilerFlags()."""
        own = properties.group("aidl")
        options = own.strings("flags")
        includes = self.flags._paths(module, own.strings("local_include_dirs")) + own.strings("include_dirs")
        libraries = [self.resolver.find(n, module) for n in own.strings("libs")]
        if None in libraries:
            raise Unsupported("AIDL libraries that do not exist")
        for library in libraries:
            includes += [d for d in self._aidl_dirs(library) if d not in includes]
        options += [f"-I{d}" for d in includes]
        options += ["-t"] if own.bool("generate_traces", True) else []
        version = self.flags.min_sdk_version(module, properties, variant) or "platform_apis"
        options.append(f"--min_sdk_version={version}")
        ins = self._files(includes, ".aidl")
        steps = []
        for path in paths:
            root = path.removesuffix(path.relative)
            near = [] if root.startswith("out/") else self._files([root.rstrip("/") or "."], ".aidl")
            steps.append(self._aidl_cpp(module, variant, "aidl", path, options + [f"-I{root}"], ins + near))
        for library in libraries:
            theirs = self.resolver.properties(library, variant.target)
            top = os.path.normpath(os.path.join(library.path, theirs.string("strip_import_prefix")))
            for path in self.flags.expand(library, variant, theirs.strings("srcs"), []):
                steps.append(self._aidl_cpp(module, variant, "aidl_library", Source(path, os.path.relpath(path, top)),
                                            options, ins))
        return steps

    def _aidl_dirs(self, library: TreeModule) -> List[str]:
        """The directories that the files of an aidl_library include others from."""
        properties = self.resolver.properties(library, self.resolver.common_target(device=True))
        result = [os.path.normpath(os.path.join(library.path, properties.string("strip_import_prefix")))]
        for name in properties.strings("deps"):
            found = self.resolver.find(name, library)
            if found is not None:
                result += [d for d in self._aidl_dirs(found) if d not in result]
        return result

    def _aidl_cpp(self, module, variant, directory: str, path: Source, options: List[str], ins: List[str]) -> Step:
        out_dir = self.flags.gen_dir(module, variant, directory)
        base = os.path.join(out_dir, os.path.splitext(path.relative)[0])
        folder, name = os.path.dirname(base), aidl_type(path)
        outs = [f"{base}.cpp", f"{base}.h", f"{folder}/Bn{name}.h", f"{folder}/Bp{name}.h"]
        return Step(f"{HOST_OUT}/bin/aidl-cpp --ninja {' '.join(options)} {path} {out_dir} {outs[0]}", outs,
                    [path, self._tool("aidl-cpp", module)] + ins)

    # ---- AIDL interfaces: system/tools/aidl/build ----------------------------

    def _aidl_imports(self, module: TreeModule, own: Properties, version: str, following: str) -> List[str]:
        """The preprocessed files of what a version of an interface imports. See getImports() and getDeps()."""
        names = own.strings("imports")
        for entry in own.maps("versions_with_info"):
            if entry.string("version") == version:
                names = entry.strings("imports")
        stable = not own.bool("unstable") and version not in ("", following)
        result = []
        for name in names:
            match = VERSION_SUFFIX.search(name)
            found = self.resolver.find(f"{VERSION_SUFFIX.sub('', name)}_interface", module)
            if found is None:
                raise Unsupported(f"AIDL interface {name}")
            result.append(self._preprocessed(found, match[1] if match else "latest" if stable else ""))
        return result

    @staticmethod
    def _aidl_versions(own: Properties) -> Tuple[List[str], str]:
        """The frozen versions, and the next one."""
        versions = own.strings("versions") or [e.string("version") for e in own.maps("versions_with_info")]
        return versions, "" if own.bool("unstable") else str(int(versions[-1]) + 1) if versions else "1"

    def _interface(self, module: TreeModule) -> Properties:
        return self.resolver.properties(module, self.resolver.common_target(device=True))

    def _preprocessed(self, interface: TreeModule, version: str) -> str:
        versions, following = self._aidl_versions(self._interface(interface))
        if version == "latest":
            version = versions[-1] if versions else following
        return self.flags.out_dir(interface, NO_VARIANT, version or following, "preprocessed.aidl")

    def aidl_interface(self, module: TreeModule) -> Recipe:
        """What other interfaces need of this one. See buildPreprocessed()."""
        own, recipe = self._interface(module), Recipe()
        versions, following = self._aidl_versions(own)
        name = module.name
        includes = own.strings("include_dirs")
        headers = [d for n in own.strings("headers") if (found := self.resolver.find(n, module)) is not None
                   for d in self._aidl_dirs(found)]
        near = self._files(includes + headers + [
            os.path.normpath(os.path.join(module.path, own.string("local_include_dir")))], ".aidl")
        for version in [*versions, following]:
            names, root = own.strings("srcs"), own.string("local_include_dir")
            if version != following:
                root = f"aidl_api/{name}/{version}"
                names = [os.path.relpath(p, module.path) for p in self._files([f"{module.path}/{root}"], ".aidl")]
            sources, directories = self.flags.aidl_sources(module, names, root)
            if not sources:
                continue
            imports = self._aidl_imports(module, own, version, following)
            out = self._preprocessed(module, version)
            options = ["--structured"] if not own.bool("unstable") else []
            options += [f"--stability {own.string('stability')}"] if own.string("stability") else []
            options += [f"-p{p}" for p in imports] + [f"-I{d}" for d in directories + includes + headers + includes]
            recipe.steps.append(Step(f"{BUILD_TOOLS}/aidl --preprocess {out} {' '.join(options)} {' '.join(sources)}",
                                     [out], [*sources, *imports, *near]))
        return recipe

    def aidl_gen_rule(self, module: TreeModule) -> Recipe:
        own, recipe = self._interface(module), Recipe()
        interface = self.resolver.find(f"{own.string('base_name')}_interface", module)
        if interface is None:
            raise Unsupported("AIDL sources without an interface")
        theirs = self._interface(interface)
        versions, following = self._aidl_versions(theirs)
        version, lang, unstable = own.string("version"), own.string("lang"), own.bool("unstable")
        sources, directories = self.flags.aidl_sources(module, own.strings("srcs"), own.string("aidl_root"))
        imports = self._aidl_imports(interface, theirs, version, following)
        includes = theirs.strings("include_dirs")
        includes = includes + [d for n in own.strings("headers") if (found := self.resolver.find(n, module)) is not None
                               for d in self._aidl_dirs(found)]
        gen_dir = self.flags.gen_dir(module, NO_VARIANT)
        near = self._files(includes + [
            os.path.normpath(os.path.join(module.path, theirs.string("local_include_dir")))], ".aidl")
        near += [*sources, *imports]
        frozen = False
        options = own.strings("flags")
        if not unstable:
            root = os.path.normpath(os.path.join(module.path, own.string("aidl_root")))
            options += ["--structured", f"--version {version or 1}"]
            hash_file = f"{root}/.hash"
            frozen = bool(self.resolver.settings.files(hash_file))
            options.append(f"--hash $(tail -1 '{hash_file}')" if frozen else "--hash notfrozen")
            near += [hash_file] if frozen else []
        options += [option for name, option in (("gen_rpc", "--rpc"), ("gen_trace", "-t"), ("gen_mockall", "--mockall"))
                    if own.bool(name)]
        options += [f"--stability {own.string('stability')}"] if own.string("stability") else []
        level = "platform_apis" if own.bool("platform_apis") else own.string("min_sdk_version") or "current"
        options.append(f"--min_sdk_version {level}")
        options += [f"-p{p}" for p in imports]
        if version.isdigit() and int(version) > 1 and not unstable and not frozen \
                and not self._release_flag("RELEASE_AIDL_USE_UNFROZEN") and not theirs.bool("always_use_unfrozen"):
            previous = f"{module.path}/aidl_api/{own.string('base_name')}/{int(version) - 1}"
            options += [f"--previous_api_dir={previous}", f"--previous_hash $(tail -1 '{previous}/.hash')"]
            near += self._files([previous], ".aidl") + [f"{previous}/.hash"]
        options += ["--log"] if own.bool("gen_log") and lang not in ("java", "rust") else []
        search = " ".join([f"-I{d}" for d in includes] + [f"-N{d}" for d in directories])
        prefix = "aidl/" if lang == "ndk" else ""
        for path, out in zip(sources, self.flags.outputs(module, NO_VARIANT)):
            outs, header_option = [str(out)], ""
            if lang not in ("java", "rust"):
                header_option = f"-h {gen_dir}/include "
                if lang != "cpp-analyzer":
                    folder = os.path.dirname(f"{gen_dir}/include/{prefix}{out.relative}")
                    base = os.path.splitext(os.path.basename(out))[0]
                    outs += [f"{folder}/{n}.h" for n in (base, f"Bp{aidl_type(path)}", f"Bn{aidl_type(path)}")]
            recipe.steps.append(Step(
                f"{BUILD_TOOLS}/aidl --lang={lang} {' '.join(options)} --ninja -d {out}.d {header_option}-o {gen_dir} "
                f"{search} {path}", outs, [path, *near]))
        if lang in ("cpp", "ndk") and version and not unstable:
            name = own.string("base_name")
            macro = "AIDL_VERSION_" + re.sub(r"[.-]", "_", name).upper()
            recipe.texts[f"{gen_dir}/include/{prefix}{name}.h"] = f"#pragma once\n#define {macro} {version}\n"
        return recipe

    # ---- HIDL: system/tools/hidl/build ----------------------------------------

    def hidl_gen_rule(self, module: TreeModule) -> Recipe:
        own = self._interface(module)
        language = own.string("language")
        outs = self.flags.outputs(module, NO_VARIANT)
        if language not in ("c++-sources", "c++-headers"):
            raise Unsupported(f"HIDL in {language}")
        options, ins = [], self.flags._paths(module, own.strings("inputs"))
        for name in [own.string("fq_name")] + own.strings("interfaces"):
            found = self.resolver.find(f"{name}_interface", module)
            if found is None:
                raise Unsupported(f"HIDL interface {name}")
            theirs = self._interface(found)
            root = self.resolver.find(theirs.string("root"), found)
            if root is None:
                raise Unsupported(f"HIDL root {theirs.string('root')}")
            path = self._interface(root).string("path") or root.path
            options.append(f"-r{theirs.string('root')}:{path}")
            package, _, version = name.partition("@")
            ins += self._files([f"{path}/{package.removeprefix(theirs.string('root') + '.').replace('.', '/')}/{version}"],
                               ".hal")
        root = self.resolver.find(own.string("root"), module)
        if root is not None:
            directory = self._interface(root).string("path") or root.path
            ins += self.resolver.settings.files(f"{directory}/current.txt")
            options += ["-F"] if self._interface(root).bool("require_frozen") else []
        gen_dir = self.flags.gen_dir(module, NO_VARIANT)
        return Recipe([Step(f"{BUILD_TOOLS}/hidl-gen -R -p . -d {gen_dir}/deps.d -o {gen_dir} -L {language} "
                            f"{' '.join(dict.fromkeys(options))} {own.string('fq_name')}", outs, ins)])

    # ---- Others --------------------------------------------------------------

    def xsd_config(self, module: TreeModule) -> Recipe:
        """The C++ sources and headers. See system/tools/xsdc/build/xsdc.go."""
        own = self._interface(module)
        out_dir = self.flags.gen_dir(module, NO_VARIANT, "cpp")
        sources = self.flags.expand(module, NO_VARIANT, own.strings("srcs"), [])
        options = ["-w"] if own.bool("gen_writer") else []
        options += [option for name, option in (
            ("nullability", "-n"), ("gen_has", "-g"), ("enums_only", "-e"), ("parser_only", "-x"),
            ("boolean_getter", "-b"), ("tinyxml", "-t")) if own.bool(name)]
        options += [f"-r {n}" for n in own.strings("root_elements")]
        tool = f"{HOST_OUT}/bin/xsdc"
        copy = self.flags.gen_dir(module, NO_VARIANT, f"{module.name}.xsd")
        return Recipe([
            Step(f"PATH={JDK}/bin:$PATH {tool} {sources[0]} -p {own.string('package_name')} -o {out_dir} -c "
                 f"{' '.join(options)}", self.flags.xsd_outputs(module, own) + self.flags.xsd_outputs(module, own, "include/", ".h"),
                 [*sources, *self.flags.expand(module, NO_VARIANT, own.strings("include_files"), []), tool]),
            Step(f"cp {sources[0]} {copy}", [copy], sources[:1])])

    def gensrcs(self, module: TreeModule, properties: Properties, variant: CcVariant, expand) -> Recipe:
        """Runs the command for each source. See NewGenSrcs()."""
        recipe = Recipe()
        sources = self.flags.expand(module, variant, properties.strings("srcs"), properties.strings("exclude_srcs"))
        for path, out in zip(sources, self.flags.outputs(module, variant)):
            command, ins = expand([path], [out])
            recipe.steps.append(Step(f"bash -c {shlex.quote(command)}", [out], [path, *ins]))
        recipe.uses = [*sources, *self.flags.expand(module, variant, properties.strings("data"), [])]
        return recipe
