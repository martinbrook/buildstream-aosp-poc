"""The boot class path and that of the system server, with the lists of who may use which part of the API.

This follows hiddenapi_modular.go, bootclasspath_fragment.go, platform_bootclasspath.go and
systemserver_classpath_fragment.go in build/soong/java.
"""

import os
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from .cc_actions import unique
from .cc_deps import CcVariant, Dep
from .cc_flags import Source, shell_escape
from .generate import API_SCOPES
from .generators import HOST_OUT, JDK
from .java_module import HIDDEN_API_FLAGS, JavaInfo, JavaModule
from .tree import TreeModule

HIDDEN_API = os.path.dirname(HIDDEN_API_FLAGS)
STUB_FLAGS = f"{HIDDEN_API}/hiddenapi-stub-flags.txt"
# What platform_bootclasspath makes outside of its own directory
HIDDEN_API_FILES = [HIDDEN_API_FLAGS, STUB_FLAGS] + [
    f"{HIDDEN_API}/hiddenapi-{n}.csv" for n in ("index", "unsupported", "flagged-apis")]
PACKAGE_CHECK = "out/soong/boot-jars-package-check/stamp"
ALLOWED_PACKAGES = "build/soong/scripts/check_boot_jars/package_allowed_list.txt"

# From the narrowest to the widest API, with the option for the tool hiddenapi
SCOPES = {"public": "--public-stub-classpath", "system": "--system-stub-classpath", "test": "--test-stub-classpath",
          "module-lib": "", "core-platform": "--core-platform-stub-classpath"}
LIBRARY_SCOPES = ("public", "system", "test", "module-lib")
# The files that change what the annotations say, with the options for them
CATEGORIES = {
    "unsupported": ("--unsupported", ""), "removed": ("--unsupported", "--ignore-conflicts --tag removed"),
    "max_target_r_low_priority": ("--max-target-r", "--tag lo-prio"), "max_target_q": ("--max-target-q", ""),
    "max_target_p": ("--max-target-p", ""),
    "max_target_o_low_priority": ("--max-target-o", "--ignore-conflicts --tag lo-prio"),
    "blocked": ("--blocked", ""), "unsupported_packages": ("--unsupported", "--packages"),
}
# Stubs with the same content as others
SAME_STUBS = {"legacy.art.module.platform.api": "art.module.public.api",
              "legacy.i18n.module.platform.api": "i18n.module.public.api",
              "conscrypt.module.platform.api": "conscrypt.module.public.api"}
NON_UPDATABLE = re.compile(r"android-non-updatable\.stubs(\.system|\.test|\.module_lib|\.test_module_lib)?$")
R = 30

Stubs = Dict[str, Dict[str, str]]  # .jar files with the API of each library, by scope
Jar = Tuple[str, str]  # the APEX or "platform", and the name


@dataclass
class HiddenApi:
    """What the boot class path as a whole needs to know of a part of it: HiddenAPIInfo."""

    files: Dict[str, List[str]] = field(default_factory=dict)  # by category
    stubs: Stubs = field(default_factory=dict)
    annotation_flags: str = ""
    metadata: str = ""
    index: str = ""
    filtered_stub_flags: str = ""
    filtered_flags: str = ""
    patterns: str = ""
    encoded: Dict[str, str] = field(default_factory=dict)


@dataclass
class Content:
    """A library of the class path."""

    module: TreeModule
    variant: CcVariant
    info: JavaInfo


def split_jars(jars: Iterable[str]) -> List[Jar]:
    return [(apex, name) for apex, _, name in (jar.partition(":") for jar in jars)]


def of_scope(stubs: Stubs, scope: str) -> List[str]:
    return [jars[scope] for _, jars in sorted(stubs.items()) if scope in jars]


def widest(stubs: Stubs) -> List[str]:
    return [jars[next(s for s in reversed(SCOPES) if s in jars)] for _, jars in sorted(stubs.items())]


class ClassPath(JavaModule):
    """What both parts have in common: a file that lists the jars for the device. See classpath_fragment.go."""

    kind = "BOOTCLASSPATH"

    def contents(self, names: List[str]) -> List[Content]:
        result = []
        for name in names:
            found, variant = self.resolver.resolve(self.module, self.variant, Dep("content", name))
            if found is not None:
                result.append(Content(found, variant, self.java.info(found, variant)))
        return result

    def _configured(self, jars: List[str], contents: List[Content]) -> List[Jar]:
        """The jars of the product that are in a part of the class path."""
        names = {c.module.name for c in contents} | {
            self.resolver.properties(c.module, c.variant.target).string("stem") or c.module.name for c in contents}
        return [jar for jar in split_jars(jars) if jar[1] in names]

    def _level_of(self, module: TreeModule) -> str:
        return self.java.level_of(module, self.variant.target)

    def _describe(self, jars: List[Tuple[Jar, str]], libraries: Iterable[TreeModule]):
        """Write the list of (jar, kind of class path)."""
        if not self.properties.bool("generate_classpaths_proto", True):
            return
        levels = {m.name: self._level_of(m) for m in libraries if m.type == "java_sdk_library"}
        overrides = self.java.settings.jar_locations
        text = ""
        for jar, kind in jars:
            apex, name = overrides.get(jar, jar)
            place = {"platform": "system/framework", "system_ext": "system_ext/framework"}.get(apex, f"apex/{apex}/javalib")
            level = levels.get(jar[1], "")
            if level == "current":
                level = self.java.settings.platform_sdk_version_full.partition(".")[0]
            text += (f'jars {{\npath: "/{place}/{name}.jar"\nclasspath: {kind}\nmin_sdk_version: "{level}"\n'
                     'max_sdk_version: ""\n}\n')
        output = self.out(f"{self.kind.lower()}.pb")
        source = self.write(f"{output}.textproto", text)
        self.info.output = self.add("classpath_fragment", output, [source], {
            "command": f"{HOST_OUT}/bin/conv_classpaths_proto encode --format=textproto --input={source} --output={output}"})


class BootClassPath(ClassPath):
    """The rules for the parts of the boot class path in an APEX, and for all of it."""

    # ---- Stubs -------------------------------------------------------------------

    @property
    def exportable(self) -> bool:
        return bool(self.java.release_flag("RELEASE_HIDDEN_API_EXPORTABLE_STUBS"))

    def _library_scopes(self, module: TreeModule, scope: str) -> Iterable[str]:
        """The names of the API that a java_sdk_library has for a scope, the closest first."""
        current: Optional[str] = scope if scope in API_SCOPES else "public"
        while current:
            yield current
            current = API_SCOPES[current].extends

    def _stub_jar(self, module: TreeModule, scope: str) -> str:
        """See hiddenAPIRetrieveDexJarBuildPath()."""
        variant = CcVariant(self.variant.target)
        if module.type not in ("java_sdk_library", "java_sdk_library_import"):
            return self.java.info(module, variant).dex_jar
        for name in self._library_scopes(module, scope):
            stubs = self.resolver.find(
                f"{module.name}.stubs{'.exportable' * self.exportable}{API_SCOPES[name].suffix}", module)
            if stubs is not None:
                return self.java.info(stubs, variant).dex_jar
        return ""

    def _removed(self, module: TreeModule, scope: str) -> List[str]:
        """The text file with the API that a java_sdk_library no longer has."""
        if module.type not in ("java_sdk_library", "java_sdk_library_import"):
            return []
        tagged = self.java.info(module, CcVariant(self.variant.target)).tagged
        prefix = ".exportable" * self.exportable
        for name in self._library_scopes(module, scope):
            if self.resolver.find(f"{module.name}.stubs{API_SCOPES[name].suffix}", module) is not None:
                return tagged.get(f"{prefix}.{name}.removed-api.txt", [])
        return []

    def _add_stubs(self, stubs: Stubs, module: TreeModule, scope: str) -> List[str]:
        """Returns the file with the API that was removed."""
        jar = self._stub_jar(module, scope)
        if jar:
            name = SAME_STUBS.get(module.name, module.name)
            stubs.setdefault("android-non-updatable" if NON_UPDATABLE.match(name) else name, {})[scope] = jar
        return self._removed(module, scope)

    def _add_libraries(self, stubs: Stubs, scope: str, names: List[str]) -> List[str]:
        found = [self.resolver.find(name, self.module) for name in names]
        return [path for module in found if module for path in self._add_stubs(stubs, module, scope)]

    # ---- Rules -------------------------------------------------------------------

    def _replace(self, output: str) -> Tuple[str, str]:
        """Soong's tools write to another file first."""
        temporary = f"{output}.tmp"
        return temporary, f" && mv {temporary} {output}"

    def _stub_flags(self, output: str, jars: List[str], known: Stubs, additional: Stubs, own: Stubs,
                    fragment: bool) -> str:
        """Which API each member of the classes belongs to: buildRuleToGenerateHiddenAPIStubFlagsFile()."""
        needed = widest(known) + widest(additional)
        temporary, move = self._replace(output)
        command = [f"{HOST_OUT}/bin/hiddenapi list", *(f"--dependency-stub-dex={p}" for p in needed),
                   *(f"--boot-dex={p}" for p in jars)] + ["--fragment"] * fragment
        for scope, option in SCOPES.items():
            paths = [p for stubs in (known, additional, own) for p in of_scope(stubs, scope)]
            if option and paths:
                command.append(f"{option}={':'.join(paths)}")
                needed += paths
        command.append(f"--out-api-flags={temporary}")
        rule = "modularHiddenAPIStubFlagsFile" if fragment else "platform-bootclasspath-monolithic-hiddenapi-stub-flags"
        return self.add(rule, output, unique(jars + needed), {"command": " ".join(command) + move})

    def _csv(self, output: str, classes: List[str], stub_flags: str, kind: str) -> str:
        return self.add("hiddenAPIGenerateCSV", output, classes, {
            "outFlag": f"--write-{kind}-csv", "stubAPIFlags": stub_flags}, [stub_flags])

    def _all_flags(self, rule: str, output: str, stub_flags: str, annotations: List[str],
                   files: Dict[str, List[str]], removed: str = "") -> str:
        """See buildRuleToGenerateHiddenApiFlags()."""
        temporary, move = self._replace(output)
        command = [f"{HOST_OUT}/bin/generate_hiddenapi_lists --csv {stub_flags}", *annotations, f"--output {temporary}"]
        changes = [(c, p) for c in CATEGORIES for p in files.get(c, [])] + [("removed", removed)] * bool(removed)
        for category, path in changes:
            option, more = CATEGORIES[category]
            command.append(f"{option} {path} {more}")
        return self.add(rule, output, [stub_flags, *annotations, *(p for _, p in changes)], {
            "command": " ".join(command).rstrip() + move})

    def _read_files(self, own) -> Dict[str, List[str]]:
        return {category: self.files(own.group("hidden_api").strings(category)) for category in CATEGORIES}


class BootFragment(BootClassPath):
    """A bootclasspath_fragment: the libraries for the boot class path in one APEX."""

    def run(self) -> JavaInfo:
        own, info = self.properties, self.info
        libraries = self.contents(own.strings("contents"))
        art = own.string("image_name") == "art"
        jars = self._configured(self.java.settings.boot_jars if art else self.java.settings.apex_boot_jars, libraries)
        if art:
            jars = [jar for jar in jars if jar[0] == "com.android.art"]
        kinds = [self.kind] + ["DEX2OATBOOTCLASSPATH"] * art
        self._describe([(jar, kind) for jar in jars for kind in kinds], [c.module for c in libraries])

        known: Stubs = {}
        for _, _, fragment in self.java.fragments_of(self.module, self.properties, self.variant):
            known.update(fragment.info.hidden_api.stubs)
        found = info.hidden_api = self._hidden_api(libraries, known)
        encoded = sorted(found.encoded.items())
        archive = self.out("encoded-jars.zip")
        self.add("zip_encoded_jars", archive, [p for _, p in encoded], {
            "command": f"{HOST_OUT}/bin/soong_zip -o {archive} -j {' '.join(f'-f {p}' for _, p in encoded)}"})
        info.tagged[".encoded_jars_zip"] = [archive]
        profile = own.group("dex_preopt").string("profile")
        if profile and self.variant.apex:
            info.boot_profile = self._profile(profile, [c.module.name for c in libraries], found.encoded)
        return info

    def _packages(self, libraries: List[Content]) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
        """The files by category, and the packages, of this module and of its libraries: gatherPropertyInfo()."""
        groups = [(self.module, self.properties)] + [
            (c.module, self.resolver.properties(c.module, c.variant.target)) for c in libraries]
        files: Dict[str, List[str]] = {c: [] for c in CATEGORIES}
        packages: Dict[str, List[str]] = {n: [] for n in ("split_packages", "package_prefixes", "single_packages")}
        for module, properties in groups:
            own = properties.group("hidden_api")
            for category in CATEGORIES:
                files[category] += self.flags.expand(module, self.variant, own.strings(category), [])
            for name, items in packages.items():
                items += own.strings(name)
        return ({c: sorted(set(paths)) for c, paths in files.items()},
                {name: sorted(set(items)) for name, items in packages.items()})

    def _hidden_api(self, libraries: List[Content], known: Stubs) -> HiddenApi:
        """See hiddenAPIFlagRulesForBootclasspathFragment()."""
        own, stubs, additional, removed = self.properties, {}, {}, []
        for library in libraries:
            if library.module.type == "java_sdk_library":
                for scope in LIBRARY_SCOPES:
                    removed += self._add_stubs(stubs, library.module, scope)
        for scope in SCOPES:
            group = "core_platform_api" if scope == "core-platform" else "api"
            removed += self._add_libraries(stubs, scope, own.group(group).strings("stub_libs"))
        for name in own.strings("additional_stubs"):
            for scope in LIBRARY_SCOPES:
                self._add_libraries(additional, scope, [self._additional(name, scope)])
        removed = sorted(set(removed))
        files, packages = self._packages(libraries)

        def place(name: str) -> str:
            return self.out("modular-hiddenapi", name)

        jars = [c.info.boot_dex_jar for c in sorted(libraries, key=lambda c: c.module.name)]
        stub_flags = self._stub_flags(place("stub-flags.csv"), jars, known, additional, stubs, True)
        classes = [p for c in libraries for p in c.info.classes_jars]
        result = HiddenApi(files, {**known, **stubs})
        result.annotation_flags = self._csv(place("annotation-flags.csv"), classes, stub_flags, "flags")
        result.metadata = self._csv(place("metadata.csv"), classes, stub_flags, "metadata")
        result.index = self.add("hiddenAPIGenerateIndex", place("index.csv"), classes)
        signatures = ""
        if removed:
            signatures = self.out("module-hiddenapi", "removed-dex-signatures.txt")
            self.add("modular-hiddenapi-removed-dex-signatures", signatures, removed, {"command": (
                f"PATH={JDK}/bin:$PATH {HOST_OUT}/bin/metalava signature-to-dex {' '.join(removed)} --out {signatures}")})
        flags = self._all_flags("modularHiddenApiAllFlags", place("all-flags.csv"), stub_flags,
                                [result.annotation_flags], files, signatures)
        result.filtered_stub_flags = self._filter("modularHiddenApiFilteredStubFlags", stub_flags,
                                                  place("filtered-stub-flags.csv"), "")
        result.filtered_flags = self._filter("modularHiddenApiFilteredFlags", flags, place("filtered-flags.csv"), ",blocked")
        result.patterns = self._patterns(flags, packages, place("signature-patterns.csv"))
        for library in libraries:
            result.encoded[library.module.name] = self._encode(library, flags)
        return result

    def _additional(self, name: str, scope: str) -> str:
        """See scopeSpecificStubModule()."""
        if name != "android-non-updatable":
            return name
        if scope == "module-lib" and self.java.settings.build_from_text_stub:
            return f"{name}.stubs.test_module_lib"
        return f"{name}.stubs{'' if scope == 'public' else '.' + scope.replace('-', '_')}"

    def _filter(self, rule: str, source: str, output: str, flags: str) -> str:
        """Leaves out the members that are not part of any API."""
        return self.add(rule, output, [source], {
            "command": f"""grep -vE "^[^,]+{flags}$" {source} > {output} || test $? -eq 1"""})

    def _patterns(self, flags: str, packages: Dict[str, List[str]], output: str) -> str:
        """Which members are in this part of the class path."""
        if not any(packages.values()):
            packages = {**packages, "split_packages": ["*"]}
        options = [f"--split-package {p}".replace("*", "\\*") for p in packages["split_packages"]]
        options += [f"--package-prefix {p}" for p in packages["package_prefixes"]]
        options += [f"--single-package {p}" for p in packages["single_packages"]]
        return self.add("hiddenAPISignaturePatterns", output, [flags], {
            "command": f"{HOST_OUT}/bin/signature_patterns --flags {flags} {' '.join(options)} --output {output}"})

    def _encode(self, library: Content, flags: str) -> str:
        """See hiddenAPIEncodeRulesForBootclasspathFragment()."""
        jar, uncompressed = library.info.boot_dex_jar, library.info.uncompressed_dex
        output = self.out("hiddenapi-modular", "encoded", os.path.basename(jar))
        target = self.out("hiddenapi-modular", "encoded", "unaligned", os.path.basename(jar)) if uncompressed else output
        old = self.effective(self._level_of(library.module)) <= R
        self.add("hiddenAPIEncodeDex", target, [jar], {
            "flagsCsv": flags, "tmpDir": f"{output}-tmp", "soongZipFlags": "-L 0" if uncompressed else "",
            "hiddenapiFlags": "--max-hiddenapi-level=max-target-r" if old else ""}, [flags])
        return self.add("zipalign", output, [target]) if uncompressed else output

    def _profile(self, source: str, names: List[str], jars: Dict[str, str]) -> str:
        """Which classes to compile ahead of time: see bootImageProfileRuleCommon()."""
        text, output = (self.out(self.module.name, n) for n in ("boot-image-profile.txt", "boot.prof"))
        paths = [jars[name] for name in names]
        command = [f"cat {source} > {text} &&", f'ANDROID_LOG_TAGS="*:e" {HOST_OUT}/bin/profman --output-profile-type=boot',
                   f"--create-profile-from={text}", *(f"--apk={p}" for p in paths),
                   *(f"--dex-location=/apex/{self.variant.apex}/javalib/{name}.jar" for name in names),
                   f"--reference-profile-file={output}"]
        unwanted = self.properties.group("dex_preopt").string("nopreload_classes")
        if not self.java.release_flag("RELEASE_ART_NOPRELOAD_CLASSES_IN_PROFILE"):
            unwanted = ""
        if unwanted:
            command.append(f"--preloaded-classes-denylist={unwanted} --record-preloaded-classes-denylist")
        self.add(f"bootJarsProfile_{self.module.name}", [text, output], [source, *paths] + [unwanted] * bool(unwanted),
                 {"command": " ".join(command)})
        return output


class PlatformBootClassPath(BootClassPath):
    """The platform_bootclasspath: the jars of the system and of all APEXes together."""

    def run(self) -> JavaInfo:
        settings, info = self.java.settings, self.info
        boot = split_jars(settings.boot_jars)
        platform = [jar for jar in boot if jar[0] != "com.android.art"]
        apex_jars = split_jars(settings.apex_boot_jars)
        fragments = {apex: (name, content) for apex, name, content in
                     self.java.fragments_of(self.module, self.properties, self.variant)}

        libraries: List[Tuple[str, Content]] = []
        for group in ([jar for jar in boot if jar[0] == "com.android.art"], platform, apex_jars):
            # Those of an APEX are found after the others
            for apex, name in sorted(group, key=lambda jar: jar[0] not in ("platform", "system_ext")):
                found = self._library(name) if apex not in fragments else self._library_in(fragments[apex][1], name)
                if found is not None:
                    libraries.append((apex, found))

        covered = {jar for _, content in fragments.values() for jar in self._described_by(content)}
        jars = platform + [jar for jar in apex_jars if jar not in covered]
        self._describe([(jar, kind) for jar in jars for kind in (self.kind, "DEX2OATBOOTCLASSPATH")],
                       [c.module for _, c in libraries])

        files = self._read_files(self.properties)
        parts = [fragments[apex] for apex in unique(a for a, _ in libraries) if apex in fragments]
        known = [content.info.hidden_api for _, content in parts]
        for part in known:
            for category, paths in part.files.items():
                files[category] = files[category] + paths
        self._hidden_api([c for _, c in libraries], [p for a, c in libraries if a not in fragments
                                                     for p in c.info.classes_jars], files, known)
        for name, path in (("flags", HIDDEN_API_FLAGS), ("index", HIDDEN_API_FILES[2]),
                           ("metadata", HIDDEN_API_FILES[3]), ("flagged-apis", HIDDEN_API_FILES[4])):
            info.tagged[f"hiddenapi-{name}.csv"] = [path]
        for (_, content) in parts:
            level = self._apex_level(content.variant.apex)
            if self.effective(level) <= R:
                self._older.append(content.info.hidden_api)
        self._check([c for _, c in libraries])
        return info

    def __init__(self, *args):
        super().__init__(*args)
        self._older: List[HiddenApi] = []  # of what also runs on versions with other rules

    def _library(self, name: str) -> Optional[Content]:
        found, variant = self.resolver.find(name, self.module), CcVariant(self.variant.target)
        return Content(found, variant, self.java.info(found, variant)) if found is not None else None

    def _library_in(self, fragment: Content, name: str) -> Optional[Content]:
        found, variant = self.resolver.resolve(fragment.module, fragment.variant, Dep("content", name))
        return Content(found, variant, self.java.info(found, variant)) if found is not None else None

    def _described_by(self, fragment: Content) -> List[Jar]:
        """The jars in the file that a fragment writes."""
        own = self.resolver.properties(fragment.module, fragment.variant.target)
        if not own.bool("generate_classpaths_proto", True):
            return []
        names = set(own.strings("contents"))
        for name in own.strings("contents"):
            module = self.resolver.find(name, fragment.module)
            names.add(self.resolver.properties(module, fragment.variant.target).string("stem") if module else "")
        return [jar for jar in split_jars(self.java.settings.apex_boot_jars) if jar[1] in names]

    def _apex_level(self, name: str) -> str:
        found = self.resolver.find(name, self.module)
        return self.resolver.properties(found, self.variant.target).string("min_sdk_version") if found else ""

    def _hidden_api(self, libraries: List[Content], classes: List[str], files: Dict[str, List[str]],
                    known: List[HiddenApi]):
        """See generateHiddenAPIBuildActions()."""
        stubs: Stubs = {}
        for dep in self.resolver.deps(self.module, self.variant):
            if dep.kind == "hidden api stubs":
                scope = ("core-platform" if dep.name.startswith("legacy.core.platform") else
                         "system" if "_system_" in dep.name else "test" if "_test_" in dep.name else "public")
                self._add_libraries(stubs, scope, [dep.name])
        jars = [c.info.boot_dex_jar for c in sorted(libraries, key=lambda c: c.module.name)]
        stub_flags = self._stub_flags(STUB_FLAGS, jars, {}, {}, stubs, False)

        def place(name: str) -> str:
            return self.out("hiddenapi-monolithic", f"{name}-from-classes.csv")

        annotations = self._csv(place("annotation-flags"), classes, stub_flags, "flags")
        self._csv(HIDDEN_API_FILES[4], [p for c in libraries for p in c.info.jars], stub_flags, "flagged-apis")
        self._all_flags("hiddenAPIFlagsFile", HIDDEN_API_FLAGS, stub_flags,
                        [annotations] + [k.annotation_flags for k in known], files)
        metadata = self._csv(place("metadata"), classes, stub_flags, "metadata")
        self._merge("monolithic hidden API metadata", HIDDEN_API_FILES[3], [metadata] + [k.metadata for k in known])
        index = self.add("hiddenAPIGenerateIndex", place("index"), classes)
        self._merge("monolithic hidden API index", HIDDEN_API_FILES[2], [index] + [k.index for k in known])

    def _merge(self, rule: str, output: str, paths: List[str]):
        self.add(rule, output, paths, {"command": (
            f"{HOST_OUT}/bin/merge_csv --key_field signature --output={output} {' '.join(paths)}")})

    def _check(self, libraries: List[Content]):
        """That the lists of the fragments agree with that of the whole, and that nobody uses others' packages."""
        for output, rule, name, option in (
                (STUB_FLAGS, "platform-bootclasspath-monolithic-hiddenapi-stub-flagsValidation", "filtered_stub_flags", ""),
                (HIDDEN_API_FLAGS, "hiddenAPIFlagsFileValidation", "filtered_flags", " --implementation-flag blocked")):
            pairs = [(getattr(part, name), part.patterns) for part in self._older]
            if pairs:
                options = " ".join(f"--module-flags {a}:{b}" for a, b in pairs)
                self.add(rule, f"{output}.valid", [output, *(p for pair in pairs for p in pair)], {"command": (
                    f"{HOST_OUT}/bin/verify_overlaps --monolithic-flags {output} {options}{option} "
                    f"&& touch {output}.valid")})
        jars = [c.info.boot_dex_jar for c in sorted(libraries, key=lambda c: c.module.name)]
        self.add("boot_jars_package_check", PACKAGE_CHECK, [ALLOWED_PACKAGES, *jars], {"command": (
            f"{HOST_OUT}/bin/check_boot_jars {HOST_OUT}/bin/dexdump {ALLOWED_PACKAGES} {' '.join(jars)} "
            f"&& touch {PACKAGE_CHECK}")})


class SystemServerClassPath(ClassPath):
    """The jars that the system server loads, of an APEX or of the system."""

    kind = "SYSTEMSERVERCLASSPATH"

    def run(self) -> JavaInfo:
        settings, own = self.java.settings, self.properties
        jars: List[Tuple[Jar, str]] = []
        libraries: List[TreeModule] = []
        platform = self.module.type == "platform_systemserverclasspath"
        for names, in_system, in_apex, kind in (
                ("contents", settings.system_server_jars, settings.apex_system_server_jars, self.kind),
                ("standalone_contents", settings.standalone_system_server_jars,
                 settings.apex_standalone_system_server_jars, "STANDALONE_SYSTEMSERVER_JARS")):
            if platform:
                found = split_jars(in_system)
            else:
                contents = self.contents(own.strings(names))
                libraries += [c.module for c in contents]
                found = self._configured(in_apex, contents)
            jars += [(jar, kind) for jar in found]
        self._describe(jars, libraries)
        return self.info


class CompatConfig(JavaModule):
    """The changes in behaviour that apps can opt out of, by their annotations: see platform_compat_config.go."""

    def run(self) -> JavaInfo:
        name = self.module.name
        jar, = self.files([self.properties.string("src")])
        config, metadata = self.out(f"{name}.xml"), self.out(f"{name}_meta.xml")
        self.add("platform_compat_config", [config, metadata], [jar], {"command": (
            f"{HOST_OUT}/bin/process-compat-config --jar {jar} --device-config {config} --merged-config {metadata}")})
        self.info.output = config
        return self.info


class LibraryPermissions(JavaModule):
    """The file that tells the device of a library that apps can use: see sdkLibraryXml in sdk_library_internal.go."""

    HEADER = """<?xml version="1.0" encoding="utf-8"?>
<!-- Copyright (C) 2018 The Android Open Source Project

    Licensed under the Apache License, Version 2.0 (the "License");
    you may not use this file except in compliance with the License.
    You may obtain a copy of the License at

        http://www.apache.org/licenses/LICENSE-2.0

    Unless required by applicable law or agreed to in writing, software
    distributed under the License is distributed on an "AS IS" BASIS,
    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
    See the License for the specific language governing permissions and
    limitations under the License.
-->
<permissions>
"""

    def run(self) -> JavaInfo:
        own = self.properties
        name = own.string("lib_name")
        partition = next((p for p, properties in (
            ("vendor", ("vendor", "proprietary", "soc_specific")), ("odm", ("device_specific",)),
            ("product", ("product_specific",)), ("system_ext", ("system_ext_specific",)))
            if any(own.bool(n) for n in properties)), "system")
        place = f"/apex/{self.variant.apex}/javalib" if self.variant.apex else f"/{partition}/framework"
        values = {"name": name, "file": f"{place}/{name}.jar"}
        for key in ("on_bootclasspath_since", "on_bootclasspath_before", "min_device_sdk", "max_device_sdk"):
            values[key.replace("_", "-")] = str(self.java.codename_level(own.string(key)))
        values["dependency"] = ":".join(c.name for c in self.java.contexts.of(self.module, self.variant))
        lines = [f'        {key}="{value}"\n' for key, value in values.items() if value]
        tag = "apex-library" if own.string("min_device_sdk") else "library"
        # The element adds the last end of line
        self.info.output = self.write(self.out(f"{name}.xml"), (
            f"{self.HEADER}    <{tag}\n{''.join(lines)}    />\n</permissions>"))
        return self.info
