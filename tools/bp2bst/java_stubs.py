"""Stubs of an API, for others to compile against: see droidstubs.go and ApiLibrary in java.go in build/soong/java."""

import os
import re
from typing import Callable, Dict, List, Tuple

from .cc_actions import unique
from .cc_flags import Source
from .generate import API_SCOPES
from .generators import HOST_OUT, JDK, Unsupported
from .java_deps import JAVA_TYPES
from .java_module import JAVA_VERSIONS, LAMBDA_STUBS, DepSet, JavaFlags, JavaInfo, JavaModule, base_of, join_paths
from .properties import Properties
from .tree import TreeModule

# Has the APIs that updatable modules provide, unlike android.jar
UPDATABLE_JAR = "android-plus-updatable.jar"
DOCUMENTATION = "--error-when-new-category Documentation --hide Deprecated --hide IntDef --hide Nullable"
# From the narrowest to the widest
API_ORDER = {name: index for index, name in enumerate([
    "public", "system", "test", "module-lib", "system-server", "", "core", "core-platform", "intra-core",
    "core-platform-plus-public", "core-platform-legacy"]) if name}
METALAVA_OPTIONS = [
    "--color", "--quiet", "--include-annotations",
    "--force-convert-to-warning-nullability-annotations +*:-android.*:+android.icu.*:-dalvik.*",
    "--repeat-errors-max 10", "--hide UnresolvedImport", "--hide InvalidNullabilityOverride", "--hide ChangedDefault"]


class ApiLibrary(JavaModule):
    """Stubs made from the text files that describe an API: see ApiLibrary in java.go."""

    def run(self) -> JavaInfo:
        own, name, info = self.properties, self.module.name, self.info
        found: Dict[str, List[str]] = {}
        contributions, flags = [], JavaFlags(version=JAVA_VERSIONS.get(
            *[self.java.release_flag("RELEASE_SDK_JAVA_VERSION") or "1.8"] * 2))
        aconfig: List[str] = []
        annotations: List[str] = []
        rules, system_jars = "", []
        for dep in self.resolver.deps(self.module, self.variant):
            other, variant = self.resolver.resolve(self.module, self.variant, dep)
            if other is None:
                continue
            theirs = self.resolver.properties(other, self.variant.target)
            if dep.kind == "api contribution" and other.type.startswith("java_api_contribution"):
                paths = self.flags.expand(other, variant, [theirs.string("api_file")], [])
                contributions.append((API_ORDER.get(theirs.string("api_surface"), 0), paths[0]))
            elif dep.kind in ("sdk lib", "lib", "bootclasspath", "static lib", "java 9 lib") and \
                    other.type in JAVA_TYPES - {"java_system_modules", "java_system_modules_import"}:
                kind = "lib" if dep.kind == "sdk lib" else dep.kind
                jars = self.java.info(other, variant)
                found.setdefault(kind, []).extend(jars.header_jars)
                aconfig += jars.aconfig_files if kind != "java 9 lib" else []
            elif dep.kind == "system modules":
                system = self.java.info(other, variant)
                system_jars, flags.system_modules = system.header_jars, system.system_modules
            elif dep.kind == "aconfig":
                aconfig += self.java.aconfig_caches(other)
            elif dep.name == "stub-annotations-sources":
                annotations += self.flags.outputs(other, variant)
            elif dep.name == "stub-annotations-jarjar-rules":
                rules = self.flags.outputs(other, variant)[0]
        sdk = self.sdk()
        flags.classpath, flags.java9_classpath = found.get("lib", []), found.get("java 9 lib", [])
        flags.boot_classpath = system_jars + found.get("bootclasspath", [])
        if not sdk.from_modules and self.sdk_version[0] != "none":
            flags.boot_classpath += [f"{self.prebuilt_sdk()}/android.jar", LAMBDA_STUBS]
        texts = [path for _, path in sorted(contributions, key=lambda c: c[0])]
        classpath = system_jars + flags.classpath + flags.boot_classpath[len(system_jars):]
        stubs = self._metalava(texts, classpath, aconfig)
        flags.javac = " ".join(own.strings("javacflags"))
        if flags.system_modules is None and flags.uses_modules:
            places = unique([self.out("metalava", "stubsDir")] + [os.path.dirname(p) for p in annotations])
            flags.javac += f" --patch-module=java.base={':'.join(places)}"
        compiled = self.out("javac", "stubs.jar")
        jar = self.out("jarjar", "stubs.jar") if rules else compiled
        self.javac(jar, self.out(name, "anno.srcjar"), "shard0", annotations if rules else [], [stubs], flags)
        if rules:
            self.jarjar(compiled, jar, rules)
        output = self.add("merge_zips", self.out(name, f"{name}.jar"), [compiled] + found.get("static lib", []))
        info.header_jars = info.local_header_jars = info.jars = info.jars_with_resources = [output]
        info.dex_jar = self.encode_dex(self.dex(output, flags.boot_classpath, False), True)
        info.unrenamed_header_jar = info.output = output
        info.static_header_jars = info.static_repackaged_header_jars = info.static_jars = DepSet([output])
        info.is_stub = True
        return info

    def _metalava(self, texts: List[str], classpath: List[str], aconfig: List[str]) -> str:
        """The Java sources of the stubs."""
        own, stubs = self.properties, self.out("metalava", "stubsDir")
        configs = self.files([":metalava-config-files"])
        flags_config = self.metalava_flags(own.string("stubs_type"), aconfig)
        previous = self.files([own.string("previous_api")]) if own.string("previous_api") else []
        surface = own.string("api_surface")
        options = ["--source-files " + " ".join(texts), *METALAVA_OPTIONS, *(f"--config-file {p}" for p in configs)]
        options += [f"--api-surface {surface}"] * bool(surface) + [join_paths("--classpath ", classpath)]
        options += [f"--stubs {stubs}"] + [f"--migrate-nullness {p}" for p in previous]
        options.append(f"--config-file {flags_config}")
        return self.metalava("metalava", self.out("metalava", f"{self.module.name}-stubs.srcjar"), stubs, texts, options,
                             classpath + configs + previous + [flags_config])


class DroidStubs(JavaModule):
    """Stubs made from the sources, and the text files that describe the API: see droidstubs.go."""

    def run(self) -> JavaInfo:
        if self.module.type == "prebuilt_stubs_sources":
            return self._prebuilt()
        own, info = self.properties, self.info
        self._collect()
        checks = own.group("check_api")
        self.released = checks.group("last_released")
        self.has_released = bool(self.released.string("api_file"))
        self.checked = self.has_released or bool(checks.group("current").string("api_file"))
        names = [n for tag in ("", ".exportable") for n in self._stubs(tag)]
        info.tagged = {tag: [path] for tag, path in names if path}
        info.output = info.tagged.get("", [""])[0]
        return info

    def _prebuilt(self) -> JavaInfo:
        source = self.properties.strings("srcs")[0]
        path = os.path.normpath(os.path.join(self.module.path, source))
        if not source.endswith(".srcjar"):
            directory, files = path, self.files([f"{source}/**/*"])
            path = self.out(f"{self.module.name}-stubs.srcjar")
            self.add("zip src", path, files, {"command": (
                f"{HOST_OUT}/bin/soong_zip -write_if_changed -jar -o {path} -C {directory} -r {path}.rsp")})
        self.info.output = path
        self.info.tagged = {"": [path], ".exportable": [path]}
        return self.info

    def _source_caches(self, sources: List[str], module: TreeModule) -> List[str]:
        """The flags whose libraries are among the sources, also in groups of files."""
        result = []
        for name in sources:
            match = re.match(r":([^{}]+)", name)
            found = self.resolver.find(match[1], module) if match else None
            if found is None:
                continue
            if found.type in ("java_aconfig_library", "aconfig_declarations_group"):
                result += self.java.aconfig_caches(found)
            elif found.type == "filegroup":
                theirs = self.resolver.properties(found, self.variant.target)
                result += self._source_caches(theirs.strings("srcs") + theirs.strings("device_common_srcs"), found)
        return result

    def _collect(self):
        """The sources and what they need: see Javadoc.collectDeps()."""
        own = self.properties
        classpath, boot, self.aconfig, include_dirs = [], [], [], []
        sdk = self.sdk()
        if self.device and not sdk.from_modules and self.sdk_version[0] != "none":
            boot = [f"{self.prebuilt_sdk()}/android.jar", LAMBDA_STUBS]
        for kind, _, _, info, paths in self.deps:
            if kind == "bootclasspath":
                boot += info.header_jars if info.system_modules else info.jars
            elif kind in ("lib", "sdk lib"):
                classpath += paths if info is None else info.header_jars
                if info is not None:
                    include_dirs += info.aidl_include_dirs
                    self.aconfig += info.aconfig_files
        self.classpath = boot + classpath
        self.aconfig += [path for name in own.strings("aconfig_declarations")
                         for path in self.java.aconfig_caches(self.resolver.find(name, self.module))]
        self.aconfig += self._source_caches(own.strings("srcs"), self.module)
        sources = self.files(own.strings("srcs"), own.strings("exclude_srcs"))
        self.inputs = list(sources)
        packages = own.strings("filter_packages")
        if packages:
            sources = [p for p in sources if not p.endswith(".java") or
                       os.path.dirname(p.relative).replace("/", ".").startswith(tuple(packages))]
        interfaces = [p for p in sources if p.endswith(".aidl")]
        sources = [self.logtags(p) if p.endswith(".logtags") else p for p in sources if not p.endswith(".aidl")]
        if interfaces:
            sources += self._aidl(interfaces, include_dirs)
        self.source_jars = [p for p in sources if p.endswith(".srcjar")]
        self.sources = [p for p in sources if not p.endswith(".srcjar")]

    def _aidl(self, paths: List[Source], include_dirs: List[str]) -> List[Source]:
        own = self.properties.group("aidl")
        preprocessed = self.preprocessed_aidl()
        first = [f"-p{preprocessed}"] if preprocessed else [" ".join(f"-I{d}" for d in include_dirs)]
        dirs = self.directories(own.strings("local_include_dirs")) + own.strings("include_dirs")
        near = [self.module.path] + [f"{self.module.path}/src"] * bool(self.flags.glob(f"{self.module.path}/src/**/*"))
        bases = unique(map(base_of, paths))
        options = first + [" ".join(f"-I{d}" for d in dirs)] + [f"-I{d}" for d in near] + [
            " ".join(f" -I{d}" for d in bases), f"--min_sdk_version={self.effective(self.min_sdk_version)}"]
        return self.aidl(paths, options, [preprocessed] if preprocessed else [], include_dirs + dirs + near + bases)

    def _stubs(self, tag: str) -> List[Tuple[str, str]]:
        """One kind of stubs. Returns its files, with their tags."""
        own, name = self.properties, self.module.name
        kind = tag[1:] or "everything"
        stubs, outs, needed = self.out(kind, "stubsDir"), [], list(self.classpath)
        configs = self.files([":metalava-config-files"])
        needed += self.inputs + self.source_jars + configs
        output = self.out(kind, f"{name}-stubs.srcjar")
        surface = own.string("api_surface")
        java = own.string("java_version")
        options = [f"--java-source {java or self.java_version()}", f"@{self.out(f'{kind}.metalava.rsp')}",
                   f"@{self.out(kind, 'srcjars', 'list')}"]
        if not self.device:
            options.append(f"--jdk-home {JDK}")
        options += [join_paths("--classpath ", self.classpath), "--color", "--quiet", "--repeat-errors-max 10",
                    "--hide UnresolvedImport", f"--source-model-provider {own.string('source_model_provider', 'turbine')}"]
        options += [f"--config-file {p}" for p in configs] + [f"--api-surface {surface}"] * bool(surface)
        result = [(tag, output if own.bool("generate_stubs", True) else "")]

        def extra(option: str, *parts: str) -> str:
            path = self.out(kind, *parts)
            options.append(f"{option} {path}")
            outs.append(path)
            return path

        current = own.group("check_api").group("current")
        for option, filename, suffix, source in (
                ("--api", "api_filename", "api", "api_file"),
                ("--removed-api", "removed_api_filename", "removed", "removed_api_file")):
            path = extra(option, own.string(filename) or f"{name}_{suffix}.txt")
            if not self.checked and not own.string(filename):
                path = ""
            result.append((f"{tag}.{'removed-' if suffix == 'removed' else ''}api.txt", path))
        if own.bool("generate_proguard_flags"):
            result.append((f"{tag}.proguard.flags", extra("--proguard", "proguard.flags")))
        if own.bool("generate_stubs", True):
            options.append(f"--{'doc-' if own.bool('create_doc_stubs') else ''}stubs {stubs}")
            if not own.bool("create_doc_stubs") and not own.bool("output_javadoc_comments"):
                options.append("--exclude-documentation-from-stubs")
        metadata = self.out(kind, "metadata") if own.bool("write_sdk_values") else ""
        if metadata:
            options.append(f"--sdk-values {metadata}")
        annotations = self._annotations(options, needed, extra)
        if annotations:
            result.append((f"{tag}.annotations.zip", annotations))
        levels = self._levels(tag, options, needed, extra)
        if levels:
            result.append((f"{tag}.api_versions.xml", levels))
        if self.has_released:
            options += ["--check-compatibility disabled"] * (not self.released.bool("enabled", True))
            for option, key in (("api:released", "api_file"), ("removed:released", "removed_api_file")):
                files = self.files([self.released.string(key)])
                options += [f"--check-compatibility:{option} {p}" for p in files]
                needed += files
            self._option_file(options, needed, "--baseline:compatibility:released", self.released.string("baseline_file"))
        options += self._arguments(needed)
        config = self.metalava_flags(kind, self.aconfig)
        options.append(f"--config-file {config}")
        needed.append(config)
        lint = own.group("check_api").group("api_lint")
        baseline = lint.string("baseline_file")
        if baseline and not baseline.startswith(":") and not self.flags.glob(f"{self.module.path}/{baseline[:-1]}[{baseline[-1]}]"):
            baseline = ""  # a java_sdk_library may have one
        options.append("--format 6.0:style=java")
        if not tag:
            options.append("--format-defaults overloaded-method-order=source,add-additional-overrides=yes")
            self._lint(lint, baseline, options, needed, extra)
            if current.string("api_file"):
                self._option_file(options, needed, "--use-same-format-as", current.string("api_file"))
        elif lint.bool("enabled"):
            self._option_file(options, needed, "--baseline:api-lint", baseline)
        if tag or not lint.bool("enabled"):
            options.append(DOCUMENTATION)
        jars = self.out(kind, "srcjars")
        before = (f"rm -rf {jars} && mkdir -p {jars} && "
                  f'{HOST_OUT}/bin/zipsync -d {jars} -l {jars}/list -f "*.java" {" ".join(self.source_jars)} && ')
        if metadata:
            path = self.out(kind, f"{name}-metadata.zip")
            outs.append(path)
            result.append((f"{tag}.metadata.zip", path))
        self.metalava(f"metalava{'_' * bool(tag)}{tag[1:]}", output, stubs, self.sources, options, needed, before, outs,
                      own.bool("high_mem"))
        self.info.actions[-1].vars["response_file"] = self.out(f"{kind}.metalava.rsp")
        if metadata:
            self.info.actions[-1].vars["command"] += (
                f" && {HOST_OUT}/bin/soong_zip -write_if_changed -d -o {path} -C {metadata} -D {metadata}")
        return result

    def _option_file(self, options: List[str], needed: List[str], option: str, name: str):
        """An option with a file, if there is one."""
        for path in self.files([name]) if name else []:
            options.append(f"{option} {path}")
            needed.append(path)

    def _annotations(self, options: List[str], needed: List[str], extra: Callable) -> str:
        """See annotationsFlags() and inclusionAnnotationsFlags()."""
        own, result = self.properties, ""
        validated = own.string("validate_nullability_from_list")
        if own.bool("annotations_enabled"):
            options += ["--include-annotations", "--exclude-annotation androidx.annotation.RequiresApi"]
            self._option_file(options, needed, "--migrate-nullness", own.string("previous_api"))
            self._option_file(options, needed, "--validate-nullability-from-list", validated)
            if validated or "--validate-nullability-from-merged-stubs" in own.string("args"):
                extra("--nullability-warnings-txt", f"{self.module.name}_nullability_warnings.txt")
            result = extra("--extract-annotations", f"{self.module.name}_annotations.zip")
            self._directories("merge_annotations_dirs", "--merge-qualifier-annotations", options, needed)
            options += ["--hide HiddenTypedefConstant", "--hide SuperfluousPrefix"]
        self._directories("merge_inclusion_annotations_dirs", "--merge-inclusion-annotations", options, needed)
        return result

    def _directory(self, name: str) -> Tuple[str, List[str]]:
        """What a droiddoc_exported_dir stands for."""
        found = self.resolver.find(name, self.module)
        path = os.path.normpath(os.path.join(
            found.path, self.resolver.properties(found, self.variant.target).string("path")))
        return path, self.flags.glob(f"{path}/**/*")

    def _directories(self, key: str, option: str, options: List[str], needed: List[str]):
        for name in self.properties.strings(key):
            path, files = self._directory(name)
            options.append(f"{option} {path}")
            needed += files

    def _levels(self, tag: str, options: List[str], needed: List[str], extra: Callable) -> str:
        """In which version each part of the API came: see apiLevelsAnnotationsFlags()."""
        own = self.properties
        if not own.bool("api_levels_annotations_enabled"):
            found = self.resolver.find(own.string("api_levels_module"), self.module)
            if found is not None:
                path = self.java.info(found, self.variant).tagged[f"{tag}.api_versions.xml"][0]
                options.append(f"--apply-api-levels {path}")
                needed.append(path)
            return ""
        settings = self.java.settings
        result = extra("--generate-api-levels", "api-versions.xml")
        options.append(f"--api-version-range 1:{settings.platform_sdk_version_full}")
        filename = own.string("api_levels_jar_filename", "android.jar")
        names = {filename} | ({f"android.test.{n}.jar" for n in ("base", "mock", "runner")}
                              if filename == "android.jar" else set())
        surfaces = ["system-server", "module-lib", "system", "public"]
        surfaces = surfaces[surfaces.index(own.string("api_levels_sdk_type", "public")):]
        extension_info = own.string("extensions_info_file")
        pattern = "|".join(surfaces[:2] if len(surfaces) == 4 else surfaces[:1])
        directories, extensions = [], ""
        for name in own.strings("api_levels_annotations_dirs"):
            directory, files = self._directory(name)
            directories.append(directory)
            for path in files:
                if extension_info and re.match(rf"{re.escape(directory)}/extensions/[0-9]+/({pattern})/.*\.jar", path):
                    extensions = extensions or f"{directory}/extensions"
                    needed.append(path)
                elif os.path.basename(path) in names or extension_info and os.path.basename(path) == UPDATABLE_JAR:
                    needed.append(path)
        for surface in surfaces:
            jars = [UPDATABLE_JAR] * (surface in ("module-lib", "system-server")) + [filename]
            jars += ["{library}.jar"] * (len(names) > 1)
            options += [f"--android-jar-pattern {directory}/{{version:major.minor?}}/{surface}/{jar}"
                        for directory in directories for jar in jars]
            if extensions:
                options.append(f"--android-jar-pattern {extensions}/{{version:extension}}/{surface}/{{module}}.jar")
        if extension_info:
            self._option_file(options, needed, "--sdk-extensions-info", extension_info)
            options += [f"--sdk-extension-version-range 1:{settings.platform_sdk_extension_version}",
                        "--api-version-for-sdk-extension 10000"]
        options.append(f"--apply-api-levels {result}")
        return result

    def _arguments(self, needed: List[str]) -> List[str]:
        """See expandArgs()."""
        own = self.properties
        files = {label: self.files([label]) for label in own.strings("arg_files")}
        needed += [p for paths in files.values() for p in paths]

        def replacement(match):
            if match[1].startswith("location "):
                return " ".join(files[match[1][len("location "):].strip()])
            if match[1] == "genDir":
                return self.gen()
            raise Unsupported(f"droidstubs with $({match[1]})")

        flags = [own.string("args")] if own.string("args") else own.strings("flags")
        return [" ".join(re.sub(r"\$\(([^)]*)\)", replacement, f).split()).replace("$$", "$") for f in flags]

    def _lint(self, lint: Properties, baseline: str, options: List[str], needed: List[str], extra: Callable):
        """Checks the style of the API. The messages of Soong for those who change it are left out."""
        if lint.bool("enabled"):
            options.append("--api-lint")
            self._option_file(options, needed, "--api-lint-previous-api", lint.string("new_since"))
            extra("--report-even-if-suppressed", "api_lint_report.txt")
            if self.module.name in ("android.car-system-stubs-docs", "android.car-stubs-docs"):
                options.append(DOCUMENTATION)
            else:
                options.append("--treat-as-error warning")
            if baseline:
                self._option_file(options, needed, "--baseline:api-lint", baseline)
                extra("--update-baseline:api-lint", "api_lint_baseline.txt")
        if self.has_released and self.released.string("baseline_file"):
            extra("--update-baseline:compatibility:released", "last_released_baseline.txt")


class SdkLibrary(JavaModule):
    """The files of the modules that a java_sdk_library stands for: see sdk_library.go."""

    def run(self) -> JavaInfo:
        info, name = self.info, self.module.name
        found = None
        for kind, _, _, found, _ in self.deps:
            if kind == "implementation":
                break
        else:
            found = None
        if found is not None:
            for key in ("header_jars", "jars", "jars_with_resources", "generated", "dex_jar", "output",
                        "boot_dex_jar", "uncompressed_dex"):
                setattr(info, key, getattr(found, key))
            info.classes_jars = found.jars
        for scope in API_SCOPES.values():
            stubs = self.resolver.find(f"{name}.stubs.source{scope.suffix}", self.module)
            if stubs is None:
                continue
            found = self.java.info(stubs, self.variant)
            theirs = self.resolver.properties(stubs, self.variant.target).group("check_api").group("current")
            for prefix in ("", ".exportable"):
                kind = ".exportable" if self.java.release_flag("RELEASE_HIDDEN_API_EXPORTABLE_STUBS") else prefix
                for tag, component in (("", "stubs.source"), (".api.txt", "api.txt"), (".removed-api.txt", "removed-api.txt"),
                                       (".annotations.zip", "annotations.zip")):
                    if kind + tag in found.tagged:
                        info.tagged[f"{prefix}.{scope.name}.{component}"] = found.tagged[kind + tag]
                for key in ("api_file", "removed_api_file"):
                    if theirs.string(key):
                        component = f"checked-in-{'removed-' * key.startswith('removed')}api.txt"
                        info.tagged[f"{prefix}.{scope.name}.{component}"] = self.files([theirs.string(key)])
        return info
