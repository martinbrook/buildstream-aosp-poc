"""What all types of Java modules have in common: the files they pass on, and the commands that several types use."""

import functools
import os
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, Iterable, List, Optional, Set, Tuple

from .cc_actions import Action, unique
from .cc_deps import CcVariant
from .cc_flags import Source
from .generate import SDK_CODENAMES
from .generators import HOST_OUT, JDK
from .java_deps import BINARY_TYPES, JAVA_TYPES, TEST_TYPES, JavaSdk, parse_sdk_version
from .properties import Properties
from .tree import TreeModule

if TYPE_CHECKING:
    from .java_actions import JavaActions
    from .java_classpath import HiddenApi
    from .java_resources import Resources

FUTURE = 10000
LAMBDA_STUBS = "prebuilts/sdk/tools/core-lambda-stubs.jar"
JAVAC_LIMIT = JARS_LIMIT = 64 * 1024

JAVA_VERSIONS = {"6": "1.8", "1.6": "1.8", "7": "1.8", "1.7": "1.8", "8": "1.8", "9": "1.9"}  # javac 25 has no older ones
FRAMEWORK_AIDL = "out/soong/framework.aidl"
NON_UPDATABLE_FRAMEWORK_AIDL = "out/soong/framework_non_updatable.aidl"
HIDDEN_API_FLAGS = "out/soong/hiddenapi/hiddenapi-flags.csv"
METALAVA_VM = (
    """-J-XX:OnError="cat hs_err_pid%p.log" -J-XX:CICompilerCount=6 -J-XX:+UseDynamicNumberOfGCThreads """
    "-J-XX:+TieredCompilation -J-XX:ReservedCodeCacheSize=128m")


class DepSet:
    """Paths of a module and of those that it needs, as in blueprint/depset."""

    def __init__(self, direct: Iterable = (), transitive: Iterable["DepSet"] = (), last: bool = False,
                 topological: bool = False):
        self.direct, self.transitive = list(direct), list(transitive)
        self.topological = topological  # what others need comes after all of those: TOPOLOGICAL
        self.last = last or topological  # those of the module itself come after the others: POSTORDER
        if topological:
            self.direct.reverse()
            self.transitive.reverse()
        self._list: Optional[list] = None

    def to_list(self) -> list:
        if self._list is None:
            result: Dict[str, None] = {}
            seen: Set[int] = set()

            def visit(node: "DepSet"):
                seen.add(id(node))
                if not self.last:
                    result.update(dict.fromkeys(node.direct))
                for other in node.transitive:
                    if id(other) not in seen:
                        visit(other)
                if self.last:
                    result.update(dict.fromkeys(node.direct))

            visit(self)
            self._list = list(reversed(result)) if self.topological else list(result)
        return list(self._list)


@dataclass
class SystemModules:
    directory: str
    files: List[str]


@dataclass
class Proguard:
    """Files with rules for R8, and those that they include: see ProguardSpecInfo."""

    files: DepSet = field(default_factory=DepSet)
    included: DepSet = field(default_factory=DepSet)
    exported: DepSet = field(default_factory=DepSet)  # also to modules that only compile against this one
    exported_included: DepSet = field(default_factory=DepSet)


@dataclass
class JavaInfo:
    """What others need to know of a module: JavaInfo and other providers in Soong."""

    header_jars: List[str] = field(default_factory=list)
    local_header_jars: List[str] = field(default_factory=list)
    unrenamed_header_jar: str = ""
    repackaged_header_jars: List[str] = field(default_factory=list)
    local_repackaged_header_jars: List[str] = field(default_factory=list)
    kotlin_header_jars: List[str] = field(default_factory=list)
    exported_header_jars: List[str] = field(default_factory=list)  # of exported_static_libs
    local_r_jars: List[str] = field(default_factory=list)  # its class R, for resources
    jars: List[str] = field(default_factory=list)
    jars_with_resources: List[str] = field(default_factory=list)
    resource_jars: List[str] = field(default_factory=list)
    static_header_jars: DepSet = field(default_factory=DepSet)
    static_repackaged_header_jars: DepSet = field(default_factory=DepSet)
    static_jars: DepSet = field(default_factory=DepSet)
    static_resource_jars: DepSet = field(default_factory=DepSet)
    r8_libs: DepSet = field(default_factory=DepSet)
    r8_static_libs: DepSet = field(default_factory=DepSet)
    proguard: "Proguard" = field(default_factory=lambda: Proguard())
    aidl_include_dirs: List[str] = field(default_factory=list)
    plugins: List[str] = field(default_factory=list)  # exported ones
    plugin_classes: List[str] = field(default_factory=list)
    system_modules: Optional[SystemModules] = None
    sources: List[str] = field(default_factory=list)
    aconfig_files: List[str] = field(default_factory=list)
    is_stub: Optional[bool] = None  # None if Soong doesn't know
    renames: Dict[str, str] = field(default_factory=dict)
    dex_jar: str = ""
    boot_dex_jar: str = ""  # without what it says on who may use it
    uncompressed_dex: bool = False
    classes_jars: List[str] = field(default_factory=list)  # with the annotations that this comes from
    boot_profile: str = ""
    hidden_api: Optional["HiddenApi"] = None
    output: str = ""
    manifest: str = ""
    generated: List[str] = field(default_factory=list)  # .srcjar files
    resources: Optional["Resources"] = None
    flag_files: List[str] = field(default_factory=list)  # the flags that resources can depend on
    jni_packages: List[str] = field(default_factory=list)  # with native libraries of an .aar
    tagged: Dict[str, List[str]] = field(default_factory=dict)  # other files, by their tags
    installs: List[Tuple[str, str]] = field(default_factory=list)  # other files, with their paths on the device
    actions: List[Action] = field(default_factory=list)


@dataclass
class JavaFlags:
    """See javaBuilderFlags."""

    version: str = "21"
    boot_classpath: List[str] = field(default_factory=list)
    classpath: List[str] = field(default_factory=list)
    direct_classpath: List[str] = field(default_factory=list)
    dex_classpath: List[str] = field(default_factory=list)
    java9_classpath: List[str] = field(default_factory=list)
    processor_path: List[str] = field(default_factory=list)
    processors: List[str] = field(default_factory=list)
    system_modules: Optional[SystemModules] = None
    javac: str = ""
    javac_files: List[str] = field(default_factory=list)
    strict_processors: List[str] = field(default_factory=list)
    allowed_deps: List[str] = field(default_factory=list)
    kotlin_plugins: List[str] = field(default_factory=list)
    compose_plugin: str = ""
    kotlinc: str = ""
    plugin_outputs: List[str] = field(default_factory=list)  # names of more files that annotation processors write

    @property
    def uses_modules(self) -> bool:
        return self.version != "1.8"


def join_paths(option: str, paths: List[str], separator: str = ":") -> str:
    return option + separator.join(paths) if paths else ""


def shards(items: List[str], size: int) -> List[List[str]]:
    return [items[i:i + size] for i in range(0, len(items), size)]


def match_escape(path: str) -> str:
    """For tools that take patterns: see pathtools.MatchEscape()."""
    return re.sub(r"([*?\[\]\\])", r"\\\1", path)


def base_of(path: Source) -> str:
    """The directory that a file is relative to."""
    return os.path.normpath(path.removesuffix(path.relative) or ".")


def replace_extension(path: str, extension: str) -> str:
    return f"{os.path.splitext(path)[0]}.{extension}"


class JavaModule:
    """What the types of modules have in common."""

    def __init__(self, java: "JavaActions", module: TreeModule, properties: Properties, variant: CcVariant):
        self.java, self.module, self.properties, self.variant = java, module, properties, variant
        self.flags, self.resolver = java.flags, java.resolver
        self.device = variant.target.is_device
        self.info = JavaInfo()
        self.stem = properties.string("stem") or module.name
        self.jar_name = f"{self.stem}.jar"
        self.is_app = module.type == "android_app"

    def out(self, *parts: str) -> str:
        return self.flags.out_dir(self.module, self.variant, *parts)

    def gen(self, *parts: str) -> str:
        return self.flags.gen_dir(self.module, self.variant, *parts)

    def add(self, rule: str, outs, ins, values: Optional[Dict[str, str]] = None, implicits: Iterable[str] = ()) -> str:
        outs = [outs] if isinstance(outs, str) else outs
        self.info.actions.append(Action(rule, outs, list(ins), values or {}, list(implicits)))
        return outs[0]

    def write(self, path: str, content: str) -> str:
        return self.add("writeFile", path, [], {"content": content})

    def files(self, names: List[str], excluded: Iterable[str] = ()) -> List[Source]:
        return self.flags.expand(self.module, self.variant, names, list(excluded))

    def directories(self, names: List[str]) -> List[str]:
        return unique(os.path.normpath(os.path.join(self.module.path, n)) for n in names)

    @functools.cached_property
    def deps(self) -> List[Tuple[str, TreeModule, CcVariant, Optional[JavaInfo], List[str]]]:
        """The kind of each dependency, with the module and what it has: jars or, if it's not of Java, files."""
        result = []
        for dep in self.resolver.deps(self.module, self.variant):
            if dep.kind in ("required", "lint check", "source"):
                continue
            found, variant = self.resolver.resolve(self.module, self.variant, dep)
            if found is None:
                continue
            if found.type in ("java_sdk_library", "java_sdk_library_import"):
                continue
            if found.type in JAVA_TYPES - {"droidstubs", "droiddoc", "platform_compat_config"}:
                result.append((dep.kind, found, variant, self.java.info(found, variant), []))
            else:
                result.append((dep.kind, found, variant, None, self.flags.outputs(found, variant)))
        return result

    def combine(self, output: str, jars: List[str], manifest: str = "", files: Iterable[str] = (),
                directories: Iterable[str] = ()) -> str:
        """See TransformJarsToJar()."""
        options = [f"-m  {manifest}"] if manifest else []
        options += [f"-stripDir  {d}" for d in directories] + [f"-stripFile  {f}" for f in files]
        options += ["-stripFile module-info.class", "-stripFile META-INF/versions/*/module-info.class"]
        rule = "combineJarRsp" if len(" ".join(jars)) > JARS_LIMIT else "combineJar"
        return self.add(rule, output, jars, {"jarArgs": " ".join(options)}, [manifest] if manifest else [])

    def jarjar(self, output: str, jar: str, rules: str, total: int = 1, index: int = 0) -> str:
        """Gives classes other names."""
        return self.add("jarjar", output, [jar], {
            "rulesFile": rules, "total_shards": str(total), "shard_index": str(index)}, [rules])

    def javac(self, output: str, generated: str, place: str, java: List[str], source_jars: List[str], flags: JavaFlags,
              annotations: Iterable[str] = (), needed: Iterable[str] = (), more_outputs: Iterable[str] = ()) -> str:
        """See transformJavaToClasses(). What annotation processors write goes to "generated"."""
        more = list(more_outputs)
        needed, classpath = list(needed) + source_jars, flags.classpath
        if flags.uses_modules:
            boot = "--system=none" if self.device else ""
            if flags.system_modules:
                boot = f"--system={flags.system_modules.directory}"
                needed += flags.system_modules.files
            classpath = flags.java9_classpath + classpath
        else:
            needed += flags.boot_classpath
            boot = join_paths("-bootclasspath ", flags.boot_classpath) or ('-bootclasspath ""' if self.device else "")
        option = join_paths("-classpath ", classpath)
        if len(option) > JAVAC_LIMIT:
            path = self.write(f"{output}.classpath", option)
            needed.append(path)
            option = f"@{path}"
        needed += [*classpath, *flags.processor_path, *annotations, *flags.javac_files]
        return self.add("javac", [output, generated, *more], java, {
            "javacFlags": flags.javac + "".join(f" -Asoong.plugin_outputs.{os.path.basename(p)}={p}" for p in more), "bootClasspath": boot, "classpath": option,
            "processorpath": join_paths("-processorpath ", flags.processor_path),
            "processor": f"-processor {','.join(flags.processors)}" if flags.processors else "-proc:none",
            "processorOutputs": " ".join(more), "srcJars": " ".join(source_jars), "srcJarDir": self.out("javac", place, "srcjars"),
            "outDir": self.out("javac", place, "classes"), "annoDir": self.out("javac", place, "anno"),
            "annoSrcJar": generated, "genAnnoSrcJars": " ".join(annotations), "javaVersion": flags.version}, needed)

    def metalava_flags(self, kind: str, aconfig: List[str]) -> str:
        """Which of the APIs behind a flag are part of the stubs: see generateMetalavaFlagConfigArgs()."""
        options, filters = "", ""
        if kind == "everything":
            options = "--override-flag-state=ENABLED --override-flag-permission=READ_WRITE"
        elif kind == "exportable":
            filters = "--filter='state:ENABLED+permission:READ_ONLY'"
            if self.java.release_flag("RELEASE_EXPORT_RUNTIME_APIS"):
                filters += " --filter='permission:READ_WRITE'"
        released = self.add("gatherReleasedFlaggedApisRule", self.out(f"released-flags-{kind}.pb"), aconfig, {
            "flags_path": " ".join(f"--cache {p}" for p in aconfig), "filter_args": filters})
        return self.add("generateMetalavaFlagConfigRule", self.out(f"flags-config-{kind}.xml"), [released], {"args": options})

    def sdk(self) -> JavaSdk:
        return self.resolver.java_sdk(self.module, self.properties)

    def preprocessed_aidl(self) -> str:
        """The interfaces and parcelables of the API, in one file."""
        kind = self.sdk_version[0]
        if not self.device or kind in ("private", "none", "core_platform"):
            return ""
        if not self.sdk().from_modules:
            return f"{os.path.dirname(self.prebuilt_sdk())}/public/framework.aidl"
        return NON_UPDATABLE_FRAMEWORK_AIDL if kind == "module-lib" else "" if kind == "core" else FRAMEWORK_AIDL

    # ---- Generated sources --------------------------------------------------------

    def logtags(self, path: Source) -> Source:
        output = self.gen("logtags", replace_extension(
            path if not path.startswith("out/") else path.partition("/gen/")[2], "java"))
        self.add("logtags", output, [path])
        return Source(output, replace_extension(path.relative, "java"))

    def aidl(self, paths: List[Source], options: List[str], needed: List[str], directories: List[str],
             allowed: Optional[Set[str]] = None) -> List[Source]:
        """Java sources for interfaces: see genAidl(). Those not in "allowed" have to say who may use them."""
        needed = needed + [p for d in directories for p in self.flags.glob(f"{d}/**/*.aidl")]
        result = []
        for index, shard in enumerate(shards(paths, 50)):
            output, work = (self.gen("aidl", f"aidl{index}.{e}") for e in ("srcjar", "tmp"))
            each = "".join(
                f"{HOST_OUT}/bin/aidl $FLAGS "
                f"{'' if allowed is None or p in allowed else '-Wmissing-permission-annotation -Werror'} {p} "
                f"{work}/{replace_extension(p, 'java')} && " for p in shard)
            self.add("aidl" if len(paths) <= 50 else f"aidl_{index}", output, shard, {"command": (
                f"rm -rf {work} && mkdir -p {work} && FLAGS=' {' '.join(options)}' && {each}"
                f"{HOST_OUT}/bin/soong_zip -srcjar -write_if_changed -o {output} -C {work} -D {work} && rm -rf {work}")},
                needed)
            result.append(Source(output, os.path.basename(output)))
        return result

    def metalava(self, rule: str, output: str, stubs: str, texts: List[str], options: List[str], needed: List[str],
                 before: str = "", outs: List[str] = (), high_memory: bool = False) -> str:
        """Runs the tool that makes stubs from sources or from text files."""
        home = f"{os.path.dirname(output)}/home"
        command = (
            f"rm -rf {stubs} {home} && mkdir -p {stubs} {home} && {before}ANDROID_PREFS_ROOT={home} "
            f"PATH={JDK}/bin:$PATH {HOST_OUT}/bin/metalava {METALAVA_VM} -J--add-opens=java.base/java.util=ALL-UNNAMED "
            f"-J-XX:+UseParallelGC -J-Xmx{8 if high_memory else 4}G {' '.join(o for o in options if o)} && "
            f"{HOST_OUT}/bin/soong_zip -write_if_changed -jar -o {output} -C {stubs} -D {stubs}")
        return self.add(rule, [output, *outs], texts, {"command": command}, needed)

    # ---- API levels ------------------------------------------------------------

    @functools.cached_property
    def in_vendor(self) -> bool:
        return any(self.properties.bool(p) for p in ("vendor", "proprietary", "soc_specific", "device_specific"))

    @functools.cached_property
    def sdk_version(self) -> Tuple[str, str]:
        """The kind of API, and the level as a string: "current" for the one being built."""
        kind, level = parse_sdk_version(self.properties.string("sdk_version"))
        return kind, level or {"none": "(no version)"}.get(kind, "current")

    def effective(self, level: str) -> int:
        """See ApiLevel.EffectiveVersion(). A level without a number, such as "current", is 10000."""
        level = str(SDK_CODENAMES.get(level, level)).partition(".")[0]
        return int(level) if level.isdigit() else FUTURE

    @functools.cached_property
    def min_sdk_version(self) -> str:
        level = self.properties.string("min_sdk_version") or self.sdk_version[1]
        return str(SDK_CODENAMES.get(level, level))

    def java_version(self) -> str:
        own = self.properties.string("java_version")
        if own:
            return JAVA_VERSIONS.get(own, own)
        if not self.device:
            return "21"
        kind, level = self.sdk_version
        if self.in_vendor and kind in ("public", "system") and level == "current":
            level = "34"
        number = self.effective(level)
        return "1.8" if number <= 29 else "1.9" if number <= 31 else "11" if number <= 33 else "21"

    def prebuilt_sdk(self) -> str:
        """The directory in prebuilts/sdk for modules that use an earlier API."""
        kind, level = self.sdk_version
        if self.in_vendor and kind in ("public", "system") and level == "current":
            level = "34"
        major, _, minor = level.partition(".")
        level = f"{major}.{minor or 0}" if int(major) >= 37 or minor not in ("", "0") else major
        return f"prebuilts/sdk/{level}/{kind}"

    # ---- Dalvik ------------------------------------------------------------------

    def _dex_flags(self) -> List[str]:
        """See dexCommonFlags()."""
        own = self.properties
        options = [o for o in own.strings("dxflags") if o not in ("--core-library", "--dex", "--multi-dex")]
        for path in self.files(own.strings("main_dex_rules")):
            options += ["--main-dex-rules", path]
        debug, release = "--debug" in options, "--release" in options
        options = [o for o in options if o not in ("--debug", "--release")]
        if debug:
            options.append("--debug")
        elif release or not self.optimized and (self.is_app or (
                self.java.release_flag("RELEASE_D8_RELEASE_MODE_BY_DEFAULT") and self.module.type not in TEST_TYPES)):
            options.append("--release")
        platform = self.sdk_version[0] in ("core_platform", "test", "test_frameworks_core", "private")
        level = self.effective(self.min_sdk_version)
        if not own.bool("no_dex_container") and level >= 36 and self.java.release_flag("RELEASE_USE_DEX_V41"):
            options.insert(0, "-JDcom.android.tools.r8.dexContainerExperiment")
        if not self.java.release_flag("RELEASE_R8_MINIMIZE_SYNTHETIC_NAMES"):
            options.append("--verbose-synthetic-names")
        options.insert(0, "-JDcom.android.tools.r8.enableListIterationRewriting=1")
        if level == FUTURE:
            level = int(self.java.settings.platform_sdk_version_full.partition(".")[0])
        return options + [f"--min-api {level}"] + ["--android-platform-build"] * platform

    @functools.cached_property
    def optimized(self) -> bool:
        """Whether R8 is used."""
        own = self.properties.group("optimize")
        disabled = self.properties.bool("is_stubs_module") or (
            own.bool("force_disabled_with_source_stubs") and not self.java.settings.build_from_text_stub)
        return not disabled and own.bool("enabled", self.is_app)

    def _dex_values(self, uncompressed: bool) -> Dict[str, str]:
        return {
            "zipFlags": "--ignore_missing_files --quiet" + " -L 0" * uncompressed, "outDir": self.out("dex"),
            "mergeZipsFlags": '-stripFile "META-INF/**/*.kotlin_module" -stripFile "**/*.kotlin_builtins"'
            if self.properties.bool("exclude_kotlinc_generated_files") else ""}

    def dex(self, jar: str, libraries: List[str], uncompressed: bool, rules: Iterable[str] = (), resources: str = ""
            ) -> str:
        """See compileDex(). R8 takes more rules, and leaves out resources that aren't used."""
        output, values = self.out("dex", self.jar_name), self._dex_values(uncompressed)
        profile = self.properties.group("dex_preopt")
        profiles = self.files([profile.string("profile")]) if profile.bool("enable_profile_rewriting") else []
        outs, more = [output], [o for p in profiles for o in ("--art-profile", p, self.out("profile.prof.txt"))]
        if self.optimized:
            self._r8(jar, libraries, values, list(rules), resources, more)
        else:
            outs += [self.out("profile.prof.txt")] * bool(profiles)
            self.add("d8", outs, [jar], {
                **values, "d8Flags": " ".join(self._dex_flags() + [f"--lib {p}" for p in libraries] + more)},
                libraries + profiles)
        return self.add("zipalign", self.out("aligned", self.jar_name), [output]) if uncompressed else output

    def _r8(self, jar: str, libraries: List[str], values: Dict[str, str], rules: List[str], resources: str,
            profile: List[str]):
        """See r8Flags()."""
        own, flag = self.properties.group("optimize"), self.java.release_flag
        app = self.is_app
        stable = self.sdk_version[0] not in ("core_platform", "test", "test_frameworks_core", "private")
        first = []
        if not stable or self.sdk_version[0] == "system-server":
            first = [p for kind, _, _, info, _ in self.deps if kind == "proguard" and info
                     for p in info.repackaged_header_jars]
        packaged, given = set(self.info.r8_static_libs.to_list()), list(dict.fromkeys(libraries))
        libraries = list(dict.fromkeys(
            first + libraries + [p for p in self.info.r8_libs.to_list() if p not in packaged]))
        files = [f"build/make/core/{n}.flags" for n in ("proguard", "proguard/checknotnull")]
        if not flag("RELEASE_R8_OMIT_GLOBAL_ENUM_KEEPS"):
            files.append("build/make/core/proguard/enumvalues.flags")
        files += rules + self.files(own.strings("proguard_flags_files"))
        files += [p for kind, _, _, _, paths in self.deps if kind == "proguard flags" for p in paths]
        sources = [p for kind, _, _, info, _ in self.deps if kind == "trace references" and info for p in info.jars]
        if sources:
            files.append(self.add("traceReferences", self.out("proguard", "trace_references.flags"), [jar], {
                "sources": " ".join(f"--source {p}" for p in sources),
                "libs": " ".join(f"--lib {p}" for p in given)}, sources + given))
        files = list(dict.fromkeys(files))
        needed = libraries + files + self.info.proguard.included.to_list() + self.files(
            own.strings("included_proguard_flags_files")) + [
            "build/make/core/proguard_basic_keeps.flags", "build/make/core/proguard/kotlin.flags"]
        common = self._dex_flags()
        options = common + [
            f"--{'classpath' if own.bool('import_libraries_as_classpath') else 'lib'} {p}" for p in libraries]
        options += [f"-include {p}" for p in files] + own.strings("proguard_flags")
        options += ["--ignore-library-extends-program"] * own.bool("ignore_library_extends_program")
        options += ["--force-proguard-compatibility"] * own.bool("proguard_compatibility")
        options += ["--protect-api-surface"] * own.bool("protect_api_surface")
        profiles = self.properties.group("dex_preopt")
        guided = profiles.bool("profile_guided", bool(profiles.string("profile")))
        optimize = own.bool("optimize", app and bool(flag("RELEASE_R8_OPTIMIZE_BY_DEFAULT")) and not (
            guided and not profiles.bool("enable_profile_rewriting")))
        if (optimize or own.bool("obfuscate")) and "--debug" not in common:
            options += ["--map-id-template", "%MAP_HASH", "--source-file-template", '"go/retraceme %MAP_ID"']
        options += ["-dontshrink"] * (not own.bool("shrink", app)) + ["-dontoptimize"] * (not optimize)
        options += ["-dontobfuscate"] * (not own.bool("obfuscate"))
        options += ["-ignorewarnings"] * own.bool("ignore_warnings", not optimize)
        names = ("proguard_dictionary", "proguard_usage.zip", "proguard_configuration")
        outs = [self.out("dex", self.jar_name), *map(self.out, names)]
        if resources:
            values["resourcesOutput"] = self.out("package-res-shrunken.apk")
            outs.append(values["resourcesOutput"])
            needed.append(resources)
            options += ["--resource-input", resources, "--resource-output", values["resourcesOutput"]]
            if self.shrinks_optimized:
                options.append("--optimized-resource-shrinking")
                options += ["--force-optimized-resource-shrinking"] * own.bool("optimized_shrink_resources")
        if profile:
            options += profile
            needed.append(profile[1])
            outs.append(profile[2])
            values["outR8ArtProfile"] = profile[2]
        options.append("--store-store-fence-constructor-inlining")
        for name in ("exclude", "include"):
            for path in self.files([own.string(name)]) if own.string(name) else []:
                options += [f"--{name}", path]
                needed.append(path)
        depfile = self.out("dex_depfile_verifier", f"{self.jar_name}.d")
        self.add("r8", outs + [depfile], [jar], {
            **values, "r8Flags": " ".join(options), "outDict": outs[1], "outUsageZip": outs[2], "outConfig": outs[3],
            "outUsageDir": self.out("proguard_usage"), "outDepfile": depfile,
            "outUsage": self.out("proguard_usage", self.module.namespace, self.module.name, "unused.txt")}, needed)

    @property
    def shrinks_resources(self) -> bool:
        own = self.properties.group("optimize")
        default = own.bool("shrink_resources", bool(self.java.release_flag("RELEASE_R8_SHRINK_RESOURCES_BY_DEFAULT")))
        return self.optimized and own.bool("optimized_shrink_resources", default)

    @property
    def shrinks_optimized(self) -> bool:
        return self.shrinks_resources and self.properties.group("optimize").bool(
            "optimized_shrink_resources", bool(self.java.release_flag("RELEASE_USE_OPTIMIZED_RESOURCE_SHRINKING_BY_DEFAULT")))

    def collect_proguard(self, files: Iterable[str] = (), included: Iterable[str] = (), export: bool = False) -> Proguard:
        """The rules of a module and of its libraries: see collectProguardSpecInfo()."""
        rules, more, exported, more_exported = [], [], [], []
        for kind, _, _, info, _ in self.deps:
            if info is None:
                continue
            exported.append(info.proguard.exported)
            more_exported.append(info.proguard.exported_included)
            rules.append(info.proguard.exported)
            more.append(info.proguard.exported_included)
            if kind == "static lib":
                rules.append(info.proguard.files)
                more.append(info.proguard.included)
        return Proguard(DepSet(files, rules, last=True), DepSet(included, more, last=True),
                        DepSet(files if export else (), rules if export else exported, last=True),
                        DepSet(included if export else (), more if export else more_exported, last=True))

    @property
    def is_installable(self) -> bool:
        return self.properties.bool(
            "installable", self.is_app or self.module.type in BINARY_TYPES | {"android_app_import"})

    def _uncompressed(self) -> bool:
        """See shouldUncompressDex()."""
        default = bool(self.variant.apex) or self.module.name in self.java.boot_jars or self.java.is_preopted(
            self.module, self.properties)
        return self.properties.bool("uncompress_dex", default)

    def encode_dex(self, jar: str, uncompressed: bool) -> str:
        """Puts into a jar of the boot class path who may use what: see hiddenAPIEncodeDex()."""
        info = self.info
        info.boot_dex_jar, info.uncompressed_dex = jar, uncompressed
        info.classes_jars = info.jars[:1] + [
            p for kind, _, _, other, _ in self.deps if kind == "hidden api annotations" and other for p in other.jars]
        apex = self.java.apex_of_boot_jar.get(self.module.name.removesuffix(".impl"))
        if apex is None or (apex == "platform") == bool(self.variant.apex):
            return jar
        output = self.out("hiddenapi", os.path.basename(jar))
        encoded = self.out("hiddenapi", "unaligned", os.path.basename(jar)) if uncompressed else output
        self.add("hiddenAPIEncodeDex", encoded, [jar], {
            "flagsCsv": HIDDEN_API_FLAGS, "tmpDir": f"{output}-tmp", "hiddenapiFlags": "",
            "soongZipFlags": "-L 0" if uncompressed else ""}, [HIDDEN_API_FLAGS])
        return self.add("zipalign", output, [encoded]) if uncompressed else output
