"""The files that the build of a Java module makes, with the commands for them.

This follows Module.compile() in build/soong/java/base.go. The variables of an action have the names that they have
in Soong, so that check_java.py can compare them.
"""

import base64
import functools
import os
import re
import struct
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Set, Tuple

from .cc_actions import unique
from .cc_deps import CcVariant
from .cc_flags import Source, shell_escape
from .generators import HOST_OUT, JDK, Unsupported
from .java_deps import BINARY_TYPES, KOTLIN
from .java_preopt import Dexpreopt
from .java_module import (
    FUTURE, LAMBDA_STUBS, DepSet, JavaFlags, JavaInfo, JavaModule, Proguard, SystemModules, base_of, join_paths,
    match_escape, replace_extension, shards)
from .tree import TreeModule

JDK8 = "prebuilts/jdk/jdk8/linux-x86"
# Command lines get too long beyond these
TURBINE_LIMIT = 32 * 1024
# What never counts as a resource, though only among the files that a pattern matches
NO_RESOURCE = re.compile(r"\.java$|(^|/)(package\.html|overview\.html|\.[^/]*\.swp|\.DS_Store|[^/]*~)$")
OVERRIDABLE_PREFIX = "com.android.internal.hidden_from_bootclasspath"
ERROR_PRONE_HEAP = "-J-Xmx8192M"
ATOM_PROTOS = [":libprotobuf-internal-descriptor-proto", ":libstats_atom_options_protos"]
ACONFIG_CLASSES = ("Flags", "FeatureFlags", "FeatureFlagsImpl", "CustomFeatureFlags", "FakeFeatureFlagsImpl")

# With which kind of dependency the names of classes to rename come along: see collectDirectDepsProviders()
RENAMING = {"sdk lib", "lib", "instrumentation for", "static lib", "plugin", "errorprone plugin", "exported plugin",
            "kotlin plugin"}
NOT_RENAMING = {"jni", "certificate", "proguard"}


@dataclass
class Collected:
    """See deps in base.go."""

    aidl_preprocess: str = ""
    aidl_include_dirs: List[str] = field(default_factory=list)
    static_headers: List[DepSet] = field(default_factory=list)
    static_repackaged: List[DepSet] = field(default_factory=list)
    static_jars: List[DepSet] = field(default_factory=list)
    static_resources: List[DepSet] = field(default_factory=list)
    aconfig_files: List[str] = field(default_factory=list)
    exported_headers: List[str] = field(default_factory=list)
    header_override: str = ""
    header_override_before: str = ""


def encode_flags(options: List[Tuple[str, str]]) -> str:
    """Options in the form that kapt expects, a serialized object: see kaptEncodeFlags()."""
    content = struct.pack(">I", len(options)) + b"".join(
        struct.pack(">H", len(text)) + text.encode() for option in options for text in option)
    header = b"\xac\xed\x00\x05" + (struct.pack(">BB", 0x77, len(content)) if len(content) < 256
                                    else struct.pack(">BI", 0x7a, len(content)))
    return base64.b64encode(header + content).decode()


class Compile(JavaModule):
    """A module with sources."""

    # What apps and Android libraries add: the classes of R, with the numbers of resources, and other files
    extra_classpath: List[str] = []
    extra_combined: List[str] = []
    extra_source_jars: List[str] = []
    extra_resources: List[str] = []
    r_jar = ""
    resources_to_shrink = ""
    default_installable = False

    def run(self) -> JavaInfo:
        own, info = self.properties, self.info
        info.local_r_jars = [self.r_jar] if self.r_jar else []
        # Soong doesn't note it for libraries made from source, so the kind of dependency decides. See _renames().
        info.is_stub = False if self.module.type == "java_aconfig_library" else None
        self.manifest = self.jar_manifest()
        optimize = own.group("optimize")
        info.proguard = self.collect_proguard(
            self.files(optimize.strings("proguard_flags_files")),
            self.files(optimize.strings("included_proguard_flags_files")), optimize.bool("export_proguard_flags_files"))
        self._wrapper()
        generated = self._generated_source()
        info.generated = generated
        self.rules = self._renames()
        info.aidl_include_dirs = self.directories(own.group("aidl").strings("export_include_dirs"))
        collected, flags = self._collect()
        names = own.strings("srcs") + (own.group("openjdk9").strings("srcs") if flags.uses_modules else [])
        sources = self.files(names, own.strings("exclude_srcs"))
        extensions = {os.path.splitext(p)[1] for p in sources}
        sources = self._generate(sources, collected, extensions)
        self._room(flags)
        flags.javac = self._javac_flags(flags, sources)
        flags.classpath = self.extra_classpath + flags.classpath
        source_jars = [p for p in sources if p.endswith(".srcjar")] + self.extra_source_jars + generated
        sources = [p for p in sources if not p.endswith(".srcjar")]
        java = unique(p for p in sources if p.endswith(".java"))
        kotlin = unique(p for p in sources if p.endswith(".kt"))
        info.sources = java + kotlin
        self.compile_data = self.files(own.strings("compile_data"))
        self.jarjar_rules = next(iter(self.files([own.string("jarjar_rules")])), "") if own.string("jarjar_rules") else ""
        info.aconfig_files = unique(collected.aconfig_files + self.aconfig_files)
        if own.bool("headers_only"):
            return self._headers_only(java, source_jars, collected, flags)
        local, header_jars, source_jars = self._kotlin(java, kotlin, source_jars, flags) if kotlin else ([], [], source_jars)
        info.kotlin_header_jars = header_jars
        annotations: List[str] = []
        local_headers: List[str] = []
        sharding: List[str] = []
        static_headers = list(collected.static_headers)
        shard_size = own.integer("javac_shard_size") if self.device else 0
        if self.device:
            source_jars_turbine = list(source_jars)
            if not shard_size and flags.processor_path:
                jar, resources = self._turbine_apt(java, source_jars, flags)
                source_jars_turbine.append(jar)
                if not own.group("errorprone").bool("enabled"):
                    annotations.append(jar)
                    local.append(resources)
                    flags.processor_path, flags.processors = [], []
            local_headers, sharding, combined = self._header(java, source_jars_turbine, collected, flags,
                                                          header_jars + self.extra_combined)
            info.unrenamed_header_jar = combined
            header, renamed = self._jarjar(combined, "turbine", False)
            if renamed:
                local_headers, static_headers = [header], []
            info.repackaged_header_jars = [self._repackage(header, self.jar_name, "turbine")]
            info.local_repackaged_header_jars = [
                self._repackage(jar, f"{self.stem}.{i}.jar", "repackage-turbine") for i, jar in enumerate(local_headers)]
            info.header_jars = [header]
        if java or source_jars:
            local += self._classes(java, source_jars, flags, sharding, shard_size, annotations)
        local += self.extra_combined
        self._finish(local, collected, flags, local_headers, static_headers, sources)
        return info

    def jar_manifest(self) -> str:
        name = self.properties.string("manifest")
        return next(iter(self.files([name])), "") if name else ""

    # ---- Dependencies ------------------------------------------------------------

    def _collect(self) -> Tuple[Collected, JavaFlags]:
        """See collectDeps() and collectBuilderFlags()."""
        result, flags = Collected(), JavaFlags(version=self.java_version())
        boot, classpath, java9 = [], [], []
        r8_libs: Tuple[list, list] = ([], [])
        r8_static: Tuple[list, list] = ([], [])
        plain: List[str] = []  # deps.classpath
        for kind, found, variant, info, paths in self.deps:
            if info is None:
                files = DepSet(paths)
                if kind in ("sdk lib", "lib", "static lib"):
                    plain += paths
                if kind in ("sdk lib", "lib") and paths:
                    classpath.append(files)
                    flags.dex_classpath = plain + paths  # as in Soong
                elif kind == "static lib" and paths:
                    for group in (classpath, result.static_headers, result.static_repackaged, result.static_jars):
                        group.append(files)
                continue
            if kind in ("lib", "uses library", "compat library"):
                r8_libs[0].extend(info.header_jars)
            elif kind == "static lib":
                r8_static[0].extend(info.header_jars)
            if kind in ("lib", "uses library", "compat library", "static lib"):
                r8_libs[1].append(info.r8_libs)
                r8_static[1].append(info.r8_static_libs)
            info = self._public_sysprop(found) or info
            if kind == "bootclasspath":
                boot.append(info.static_header_jars)
            elif kind in ("sdk lib", "lib", "instrumentation for"):
                repackaged = (kind == "sdk lib" and info.repackaged_header_jars
                              and self.module.name not in self.java.unrepackaged)
                flags.direct_classpath += (info.local_repackaged_header_jars if repackaged else info.local_header_jars)
                flags.direct_classpath += info.exported_header_jars + info.local_r_jars
                plain += info.repackaged_header_jars if repackaged else info.header_jars
                flags.dex_classpath += info.header_jars
                if len(info.repackaged_header_jars) == 1 and info.repackaged_header_jars[0] not in info.header_jars:
                    plain += info.repackaged_header_jars
                    flags.dex_classpath += info.repackaged_header_jars
                classpath.append(info.static_repackaged_header_jars if repackaged else info.static_header_jars)
                result.aidl_include_dirs += info.aidl_include_dirs
                flags.processor_path += info.plugins
                flags.processors += info.plugin_classes
            elif kind == "header jar":
                result.header_override = info.header_jars[0]
                result.header_override_before = info.unrenamed_header_jar
                flags.direct_classpath += info.local_header_jars
            elif kind == "java 9 lib":
                java9.append(info.static_header_jars)
            elif kind == "exported lib":
                result.exported_headers += (
                    info.local_header_jars + info.local_repackaged_header_jars + info.exported_header_jars)
            elif kind == "static lib":
                plain += info.header_jars
                flags.direct_classpath += info.local_header_jars + info.exported_header_jars + info.local_r_jars
                result.aidl_include_dirs += info.aidl_include_dirs
                flags.processor_path += info.plugins
                flags.processors += info.plugin_classes
                result.aconfig_files += info.aconfig_files
                classpath.append(info.static_header_jars)
                result.static_headers.append(info.static_header_jars)
                result.static_repackaged.append(info.static_repackaged_header_jars)
                result.static_jars.append(info.static_jars)
                result.static_resources.append(info.static_resource_jars)
            elif kind in ("plugin", "exported plugin"):
                names = [self.resolver.properties(found, variant.target).string("processor_class")]
                jars, classes = (flags.processor_path, flags.processors) if kind == "plugin" else (
                    self.info.plugins, self.info.plugin_classes)
                jars += info.jars_with_resources
                classes += [n for n in names if n]
                if kind == "plugin":
                    flags.plugin_outputs += self.resolver.properties(found, variant.target).strings("plugin_outputs")
            elif kind == "kotlin plugin":
                flags.kotlin_plugins += info.jars_with_resources
            elif kind == "compose plugin":
                flags.compose_plugin = info.jars_with_resources[0]
            elif kind == "system modules":
                flags.system_modules = info.system_modules
        flags.classpath, flags.boot_classpath, flags.java9_classpath = (
            DepSet(transitive=sets).to_list() for sets in (classpath, boot, java9))
        flags.processors = unique(flags.processors)
        flags.strict_processors = list(flags.processors)
        self.info.r8_libs = DepSet(*r8_libs, last=True)
        self.info.r8_static_libs = DepSet(*r8_static, last=True)
        self.info.exported_header_jars = unique(result.exported_headers)
        if self.device:
            result.aidl_preprocess = self.preprocessed_aidl()
            if self.sdk_version[0] not in ("private", "none", "core_platform") and not self.sdk().from_modules:
                jars = [f"{self.prebuilt_sdk()}/android.jar", LAMBDA_STUBS]
                flags.classpath = jars + flags.classpath
                flags.dex_classpath = jars + flags.dex_classpath
                flags.direct_classpath += jars
        elif not flags.boot_classpath and not flags.uses_modules:
            flags.boot_classpath = [f"{JDK8}/jre/lib/jce.jar", f"{JDK8}/jre/lib/rt.jar"]
            if self.properties.bool("use_tools_jar"):
                flags.boot_classpath.append(f"{JDK8}/lib/tools.jar")
        self._allow_direct(flags)
        return result, flags

    def _public_sysprop(self, library: TreeModule) -> Optional[JavaInfo]:
        """What a module that doesn't use the platform's own API gets instead of a library of a sysprop_library."""
        if self.sdk_version[0] in ("private", "none", "core_platform", "test"):
            return None
        variant = CcVariant(self.variant.target)  # also in an APEX
        stub = self.resolver.properties(library, variant.target).string("sysprop_public_stub")
        return self.java.info(self.resolver.find(stub, library), variant) if stub else None

    def _allow_direct(self, flags: JavaFlags):
        """See computeAllowedDirectDeps()."""
        self.strict = self.properties.string("strict_deps")
        if self.strict not in ("warn", "error"):
            self.strict = ""
            return
        other = "/linux_glibc_common/" if self.device else "/android_common/"
        flags.allowed_deps = list(flags.direct_classpath) + [self.r_jar] * bool(self.r_jar)
        flags.allowed_deps += [p for p in flags.classpath for n in KOTLIN if f"/{n}.jar" in p and other in p]
        flags.allowed_deps += flags.boot_classpath
        if flags.system_modules:
            flags.allowed_deps += flags.system_modules.files
        flags.allowed_deps += [JDK, f"{JDK}/lib/modules"]

    def _renames(self) -> str:
        """Which classes get other names: see collectJarJarRules(). Returns the file with the rules, if any."""
        result: Dict[str, str] = {}
        if self.sdk_version[0] == "test":
            return ""
        from_files = self.device and not self.sdk().from_modules and self.sdk_version[0] not in ("none", "private")
        for kind, _, _, info, _ in self.deps:
            if info is None or from_files or kind in NOT_RENAMING or info.is_stub:
                continue
            if info.is_stub is None and kind not in RENAMING:
                continue
            for name, renamed in info.renames.items():
                before = result.get(name, "")
                if not before or renamed and before != renamed and before.startswith(OVERRIDABLE_PREFIX):
                    result[name] = renamed
        for library in self._grouped_libraries() if not from_files else []:
            for name, renamed in self.java.info(library, self.variant).renames.items():
                result.setdefault(name, renamed)
        for name in self.own_renames + self.properties.strings("jarjar_rename"):
            result[name] = ""
        prefix = self.properties.string("jarjar_prefix")
        if prefix:
            result = {name: renamed or f"{prefix}.{name}" for name, renamed in result.items()}
        self.info.renames = result
        text = "".join(f"rule {name} {renamed}\n" for name, renamed in sorted(result.items()) if renamed)
        return self.write(self.out("repackaged-jarjar", "repackaging.txt"), text) if text else ""

    def _grouped_libraries(self) -> List[TreeModule]:
        """The libraries for flags whose sources come from an aconfig_declarations_group."""
        names = [m[1] for m in (re.match(r":([^:{}]+)", n) for n in self.properties.strings("srcs")) if m]
        groups = [self.resolver.find(n, self.module) for n in names]
        return [library for group in groups if group and group.type == "aconfig_declarations_group"
                for library in self.java.aconfig_libraries(group)]

    # ---- Sources -----------------------------------------------------------------

    def _wrapper(self):
        """What a program has besides its classes: see Binary.GenerateAndroidBuildActions()."""
        if self.module.type not in BINARY_TYPES:
            return
        main = self.properties.string("main_class")
        if self.device and not self.properties.string("wrapper"):
            partition = "vendor" if self.in_vendor else "product" if self.properties.bool("product_specific") else \
                "system_ext" if self.properties.bool("system_ext_specific") else "system"
            self.write(self.out(f"{self.module.name}.sh"),
                       f"#!/system/bin/sh\nexport CLASSPATH=/system/framework/{self.jar_name}\n"
                       f"exec app_process /{partition}/bin {main} \"$@\"\n")
        if main:
            self.manifest = self.write(self.out("manifest.txt"), f"Main-Class: {main}\n")

    def _generated_source(self) -> List[str]:
        """The sources of modules that only have generated ones."""
        self.own_renames: List[str] = []
        self.aconfig_files: List[str] = []
        kind, own = self.module.type, self.properties
        if kind == "java_aconfig_library":
            declarations = self.resolver.find(own.string("aconfig_declarations"), self.module)
            theirs = self.resolver.properties(declarations, self.variant.target)
            package = theirs.string("package")
            cache = self.java.aconfig_cache(declarations)
            self.own_renames = [f"{package}.{name}" for name in ACONFIG_CLASSES]
            self.aconfig_files = [cache]
            return [self.add("java_aconfig_library", self.gen(f"{self.module.name}.srcjar"), [cache], {
                "mode": own.string("mode", "production"), "package": package,
                "allow_impl_interface_removal": str(not own.bool("preserve_legacy_impl_interface")).lower()})]
        return [self._atoms()] if kind == "java_atomslog_library" else []

    def _atoms(self) -> str:
        """See atomsapigen/java_atomslog_library.go."""
        own, output = self.properties, self.gen(f"{self.module.name}.srcjar")
        atoms, work = own.string("atoms_module"), f"{output}.tmp"
        name = own.string("class_name") or "".join(w[:1].upper() + w[1:] for w in atoms.split("_")) + "StatsLog"
        options = [f"--java {work}/{name}.java", f"--javaClass {name}", f"--javaPackage {own.string('package_name')}",
                   f"--module {atoms}", "--omitExtraSrcs"]
        if self.effective(self.min_sdk_version) != FUTURE:
            options.append(f"--minApiLevel {self.effective(self.min_sdk_version)}")
        options += ["--nonStatic"] * own.bool("omit_static_modifier") + ["--worksource"] * own.bool("worksource_support")
        if own.string("interface"):
            options.append(f"--interface {own.string('interface')}")
        protos = self.files(own.strings("proto_srcs") + ATOM_PROTOS) if own.strings("proto_srcs") else []
        options += [f"--proto {' '.join(protos)}"] * bool(protos)
        options += ["--type-safe"] * (own.string("gen_type") == "typesafe")
        extra = self.files([":stats-log-api-gen-java-srcs"])
        return self.add("atomslog_java_generation", output, [], {"command": (
            f"rm -rf {work} && mkdir -p {work} && {HOST_OUT}/bin/stats-log-api-gen {' '.join(options)} && "
            f"cp {' '.join(extra)} {work} && {HOST_OUT}/bin/soong_zip -srcjar -o {output} -C {work} -D {work}")},
            protos + extra)

    def _generate(self, sources: List[Source], collected: Collected, extensions: Set[str]) -> List[Source]:
        """See genSources()."""
        result, protos, interfaces = [], [], []
        for path in sources:
            extension = os.path.splitext(path)[1]
            if extension == ".aidl":
                interfaces.append(path)
            elif extension == ".proto":
                protos.append(path)
            elif extension == ".logtags":
                result.append(self.logtags(path))
            else:
                result.append(path)
        result += self._proto(protos) if protos else []
        result += self._aidl(interfaces, collected) if interfaces else []
        return result

    def _aidl(self, paths: List[Source], collected: Collected) -> List[Source]:
        """See aidlFlags() and genAidl()."""
        own = self.properties.group("aidl")
        options, needed = own.strings("flags"), []
        dirs: List[str] = []
        if collected.aidl_preprocess:
            options.append(f"-p{collected.aidl_preprocess}")
            needed.append(collected.aidl_preprocess)
        else:
            dirs += collected.aidl_include_dirs
        exported = self.info.aidl_include_dirs
        dirs += exported + self.directories(own.strings("local_include_dirs")) + exported
        dirs += [os.path.normpath(d) for d in own.strings("include_dirs")] + [self.module.path]
        if self.flags.glob(f"{self.module.path}/src/**/*"):
            dirs.append(f"{self.module.path}/src")
        options.append(" ".join(f"-I{d}" for d in dirs))
        bases = [b for b in unique(map(base_of, paths)) if b not in dirs]
        options.append(" ".join(f" -I{b}" for b in bases))
        kind = self.sdk_version[0]
        if own.bool("generate_traces", kind in ("system-server", "core", "core_platform", "module-lib", "system")):
            options.append("-t")
        if own.bool("generate_get_transaction_name"):
            options.append("--transaction_names")
        level = self.min_sdk_version
        if self.in_vendor and self.effective(level) > 34:
            level = "34"
        options.append(f"--min_sdk_version={level}")
        allowed = set(self.files(own.strings("enforce_permissions_exceptions"))) if own.bool("enforce_permissions") else None
        return self.aidl(paths, options, needed, dirs + bases, allowed)

    def _proto(self, paths: List[Source]) -> List[Source]:
        """See genProto() and protoFlags()."""
        own = self.properties.group("proto")
        plugin, kind = own.string("plugin"), own.string("type")
        parameters: List[str] = []
        includes = self.directories(own.strings("local_include_dirs")) + own.strings("include_dirs")
        options = [" ".join(f"-I{d}" for d in group) for group in (
            self.directories(own.strings("local_include_dirs")), own.strings("include_dirs")) if group]
        needed = self.files(own.strings("additional_deps"))
        needed += [p for d in includes if d != "." for p in self.flags.glob(f"{d}/**/*.proto")]
        tools: List[str] = []
        if plugin:
            output = f"--{plugin}_out"
            tools.append(f"protoc-gen-{plugin}")
            options.append(f"--plugin=protoc-gen-{plugin}={HOST_OUT}/bin/protoc-gen-{plugin}")
        elif kind in ("stream", "micro", "nano"):
            output = f"--java{kind}_out"
            tools.append(f"protoc-gen-java{kind}")
            options.append(f"--plugin=protoc-gen-java{kind}={HOST_OUT}/bin/protoc-gen-java{kind}")
        else:
            output = "--kotlin_out" if kind.startswith("kotlin") else "--java_out"
            parameters += ["lite"] if kind in ("", "lite", "kotlin-lite") else []
        parameters += own.strings("output_params")
        result = []
        for index, shard in enumerate(shards(paths, 50)):
            jar, work = self.gen("proto", f"proto{index}.srcjar"), self.gen("proto", f"proto{index}.tmp")
            command = f"rm -rf {work} && mkdir -p {work} && "
            for path in shard:
                base = "." if own.bool("canonical_path_from_root", True) else path.removesuffix(path.relative)
                depfile = f"{os.path.dirname(jar)}/{path}.d"
                target = f"{','.join(parameters)}:{work}"
                command += (f"mkdir -p {os.path.dirname(depfile)} && {HOST_OUT}/bin/aprotoc {output}={target} "
                            + (f"--java_out={target} " if output == "--kotlin_out" else "")
                            + f"--dependency_out={depfile} -I {base} {' '.join(options)} {path} && "
                            f"{HOST_OUT}/bin/dep_fixer {depfile} && ")
            command += (f"{HOST_OUT}/bin/soong_zip -srcjar -write_if_changed -o {jar} -C {work} -D {work} && "
                        f"rm -rf {work}")
            self.add("protoc" if len(paths) <= 50 else f"protoc_{index}", jar, shard,
                     {"command": command, "tools": " ".join(tools)}, needed + paths)
            result.append(Source(jar, os.path.basename(jar)))
        return result

    def _room(self, flags: JavaFlags):
        """The descriptions of databases, for the annotation processor of Room: see setupRoomSchemaProcessing()."""
        own, directory = self.properties, self.out("room_schemas")
        self.processor_options = own.strings("annotation_processor_flags")
        source = own.string("room_schema_dir")
        if source or own.bool("export_room_schema"):
            self.processor_options.append(f"room.schemaLocation={directory}")
        for path in self.flags.glob(f"{self.module.path}/{source}/**/*.json") if source else []:
            copy = self.add("Cp", f"{directory}/{os.path.relpath(path, f'{self.module.path}/{source}')}", [path])
            flags.processor_path.append(copy)
            flags.javac_files.append(copy)

    def _javac_flags(self, flags: JavaFlags, sources: List[str]) -> str:
        """See collectJavacFlags()."""
        own = self.properties
        options = own.strings("javacflags")
        if self.device and self.java.settings.minimize_java_debug_info and not any(o.startswith("-g") for o in options):
            options.append("-g:source,lines")
        options.append("-Xlint:-dep-ann")
        if flags.uses_modules:
            options += own.group("openjdk9").strings("javacflags")
            if own.string("patch_module"):
                places = unique([self.out()] + [os.path.dirname(p) for p in sources]) + flags.classpath
                path = self.write(self.out("javac", "patch_module_paths"),
                                  f"--patch-module={own.string('patch_module')}={':'.join(places)}")
                options.append(f"@{path}")
                flags.javac_files.append(path)
        if not any(p.endswith(".kt") for p in sources) or not own.bool("enable_ksp"):
            options += [f"-A{o}" for o in self.processor_options]
        return " ".join(options)

    # ---- Kotlin ------------------------------------------------------------------

    def _kotlin(self, java: List[str], kotlin: List[str], source_jars: List[str], flags: JavaFlags
                ) -> Tuple[List[str], List[str], List[str]]:
        """Compiles the Kotlin sources. Returns the jars with classes and with headers, and the .srcjar files."""
        own = self.properties
        options = own.strings("kotlincflags")
        version = own.string("kotlin_lang_version") or self.java.release_flag("RELEASE_KOTLIN_LANG_VERSION") or "2"
        options += ["-language-version 1.9"] if str(version) == "1.9" else [
            "-Xsuppress-version-warnings", "-Xconsistent-data-class-copy-visibility"]
        options += ["-Xsam-conversions=class", "-no-stdlib"] + ["-no-jdk"] * self.device
        options.sort(key=lambda o: not o.startswith("-J"))
        if own.bool("kotlin_incremental", self.java.settings.incremental_kotlin):
            raise Unsupported("incremental Kotlin")
        common = self.files(own.strings("common_srcs"), own.strings("exclude_common_srcs"))
        classpath = flags.boot_classpath + flags.classpath
        friends = [jar for _, found, _, info, _ in self.deps if found.name in own.strings("associates") and info
                   for jar in info.kotlin_header_jars]
        plugins = flags.kotlin_plugins + ([flags.compose_plugin] if flags.compose_plugin else [])
        values = {
            "kotlincFlags": " ".join(options), "friendPathsArg": join_paths(" -Xfriend-paths=", friends, ","),
            "name": os.path.normpath(os.path.join(
                self.module.namespace, self.module.name, self.variant.name)).replace("/", "__")}
        needed = list(common)
        if common:
            path = self.write(self.out("kotlinc_common_srcs.list"), " ".join(common))
            needed.append(path)
            values["commonSrcFilesArg"] = f"--common_srcs {path}"
        more_jars, kotlin_jars = [], source_jars
        if flags.processor_path:
            process = self._ksp if own.bool("enable_ksp") else self._kapt
            source_jars, kotlin_jars, more_jars = process(
                java + kotlin, source_jars, classpath, plugins + needed, dict(values), friends, common, flags)
            flags.classpath = flags.classpath + more_jars[:1]
            flags.processor_path, flags.processors = [], []
        classpath = friends + classpath
        response = self.write(self.out("kotlinc", "classpath.rsp"), " ".join(classpath))
        needed += classpath + plugins + [response] + kotlin_jars
        if self.strict:
            self._kotlin_strict(options, needed, flags)
        if self.manifest:
            needed.append(self.manifest)
            values["jarArgs"] = f"-m {self.manifest}"
        jar, header = self.out("kotlin", self.jar_name), self.out("kotlin_headers", self.jar_name)
        self.add("kotlinc", [jar, header, replace_extension(jar, "pc_state")], java + kotlin, {
            **values, "classpath": response, "kotlincFlags": " ".join(options), "srcJars": " ".join(kotlin_jars),
            "kotlincPluginFlags": " ".join(f"-Xplugin={p}" for p in flags.kotlin_plugins),
            "composePluginFlag": f"-Xplugin={flags.compose_plugin}" if flags.compose_plugin else "",
            "classesDir": self.out("kotlinc", "classes"), "headerClassesDir": self.out("kotlinc", "header_classes"),
            "headerJar": header, "srcJarDir": self.out("kotlinc", "srcJars"),
            "kotlinBuildFile": self.out("kotlinc-build.xml"), "emptyDir": self.out("kotlinc", "empty"),
            "kotlinJvmTarget": {"1.9": "9"}.get(flags.version, flags.version),
            "newStateFile": replace_extension(jar, "pc_state.new"),
            "priorStateFile": replace_extension(jar, "pc_state"),
            "sourceDeltaFile": replace_extension(jar, "source_diff")}, needed)
        flags.classpath = [header] + flags.classpath
        flags.allowed_deps.append(header)
        return more_jars + [self._repackage(jar, self.jar_name, "kotlinc")], [header], source_jars

    def _kotlin_strict(self, options: List[str], needed: List[str], flags: JavaFlags):
        """A plugin that reports the use of classes from indirect dependencies."""
        plugins = self._strict_plugins("kotlin")
        response = self.write(self.out("strict_deps.rsp"), "\n".join(flags.allowed_deps + plugins))
        exempt = self.write(self.out("strict_deps.exemptions.rsp"), "\n".join(flags.strict_processors))
        options += [f"-Xplugin={p}" for p in plugins] + [f"-P plugin:com.android.strictdeps:{key}={value}" for key, value in (
            ("rsp", response), ("level", self.strict), ("exempt", exempt))]
        needed += [response, exempt, *plugins]

    def _ksp(self, sources: List[str], source_jars: List[str], classpath: List[str], needed: List[str],
             values: Dict[str, str], friends: List[str], common: List[str], flags: JavaFlags
             ) -> Tuple[List[str], List[str], List[str]]:
        """Annotation processors that know Kotlin. Returns the .srcjar files for Java and for Kotlin, and jars."""
        response = self.write(self.out("ksp", "classpath.rsp"), "\n".join(classpath))
        java, kotlin, resources, classes = outs = [
            self.out("ksp", f"ksp-{n}") for n in ("java-sources.srcjar", "kotlin-sources.srcjar", "res.jar", "classes.jar")]
        self.add("ksp", outs, sources + source_jars, {
            **values, "name": f"{values['name']}__ksp", "classpath": response, "fcp": ":".join(classpath),
            "friendArg": ":".join(friends), "commonSrcRootArg": ":".join(common), "friendPathsArg": "",
            "kotlinJvmTarget": {"1.9": "9"}.get(flags.version, flags.version), "srcJars": " ".join(source_jars),
            "srcJarDir": self.out("ksp", "srcJars"), "kspDir": self.out("ksp"),
            "processorOptions": ":".join(self.processor_options),
            "kspProcessorPath": " ".join(flags.processor_path), "kotlinSrcJarOutputFile": kotlin,
            "resJarOutputFile": resources, "classJarOutputFile": classes},
            needed + classpath + source_jars + flags.processor_path + [response])
        return source_jars + [java], source_jars + [java, kotlin], [resources, classes]

    def _kapt(self, sources: List[str], source_jars: List[str], classpath: List[str], needed: List[str],
              values: Dict[str, str], friends: List[str], common: List[str], flags: JavaFlags
              ) -> Tuple[List[str], List[str], List[str]]:
        """Annotation processors for Java, which get stubs of the Kotlin classes."""
        response = self.write(self.out("kapt", "classpath.rsp"), "\n".join(classpath))
        stubs, generated, resources = (self.out("kapt", n) for n in ("stubs.jar", "kapt-sources.jar", "kapt-res.jar"))
        option = "-P plugin:org.jetbrains.kotlin.kapt3:"
        self.add("kaptStubs", stubs, sources, {
            **values, "friendPathsArg": "", "classpath": response, "srcJars": " ".join(source_jars),
            "srcJarDir": self.out("kapt", "srcJars"), "kotlinBuildFile": self.out("kapt", "build.xml"),
            "kaptProcessorPath": " ".join(f"{option}apclasspath={p}" for p in flags.processor_path),
            "kaptProcessor": " ".join(f"{option}processors={p}" for p in flags.processors),
            "kaptDir": self.out("kapt", "gen"), "classesJarOut": resources,
            "encodedJavacFlags": encode_flags([("-source", flags.version), ("-target", flags.version)])},
            needed + classpath + source_jars + flags.processor_path + [response])
        self._turbine_apt([p for p in sources if p.endswith(".java")], [stubs] + source_jars, flags, [generated, resources])
        return source_jars + [generated], source_jars + [generated], [resources]

    # ---- Headers -----------------------------------------------------------------

    def _turbine_flags(self, flags: JavaFlags, directory: str, source_jars: List[str]) -> Tuple[str, List[str]]:
        needed, classpath = list(source_jars), flags.classpath
        jars = " ".join(source_jars)
        if len(jars) > TURBINE_LIMIT:
            path = self.write(self.out("turbine", "srcjars.rsp"), "\n".join(source_jars))
            jars = f"@{path}"
            needed.append(path)
        if flags.uses_modules:
            if flags.system_modules:
                boot = f"--system {flags.system_modules.directory}"
                needed += flags.system_modules.files
            else:
                boot = '--bootclasspath ""' if self.device else f"--system {JDK}"
            classpath = flags.java9_classpath + classpath
        else:
            needed += flags.boot_classpath
            boot = '--bootclasspath ""' if self.device and not flags.boot_classpath else join_paths(
                "--bootclasspath ", flags.boot_classpath, " ")
        text = " ".join(classpath)
        needed += classpath
        if len(text) > TURBINE_LIMIT:
            path = self.write(self.out(directory, "classpath.rsp"), "\n".join(classpath))
            text = f"@{path}"
            needed.append(path)
        return f"--source_jars {jars} {boot} --classpath {text}", needed + flags.javac_files

    def _turbine_apt(self, java: List[str], source_jars: List[str], flags: JavaFlags, outs: List[str] = ()
                     ) -> Tuple[str, str]:
        """Runs the annotation processors."""
        options, needed = self._turbine_flags(flags, "turbine-apt", source_jars)
        options += f" {join_paths('--processorpath ', flags.processor_path, ' ')} --processors {' '.join(flags.processors)}"
        outs = list(outs) or [self.out("turbine-apt", f"turbine-apt-{n}.jar") for n in ("sources", "res")]
        self.add("turbine", outs, java, {
            "javacFlags": flags.javac, "javaVersion": flags.version, "turbineFlags": options, "outputs": " ".join(outs),
            "outputFlags": f"--gensrc_output {outs[0]}.tmp --resource_output {outs[1]}.tmp"}, needed + flags.processor_path)
        return outs[0], outs[1]

    def _header(self, java: List[str], source_jars: List[str], collected: Collected, flags: JavaFlags,
                extra: List[str]) -> Tuple[List[str], List[str], str]:
        """A jar without the code of methods, for others to compile against: see compileJavaHeader()."""
        if collected.header_override:
            before = collected.header_override_before or collected.header_override
            return [collected.header_override] + extra, [before] + extra, collected.header_override
        local = []
        if java or source_jars:
            options, needed = self._turbine_flags(flags, "turbine", source_jars)
            output = self.out("turbine", self.jar_name)
            local.append(self.add("turbine", output, java, {
                "javacFlags": flags.javac, "javaVersion": flags.version, "turbineFlags": options,
                "outputFlags": f"--output {output}.tmp", "outputs": output}, needed + self.compile_data))
        local += extra
        jars = DepSet(local, collected.static_headers).to_list()
        return list(local), list(local), self.combine(
            self.out("turbine-combined", self.jar_name), jars, self.manifest, directories=["META-INF/TRANSITIVE"])

    def _headers_only(self, java, source_jars, collected: Collected, flags: JavaFlags) -> JavaInfo:
        info, static = self.info, list(collected.static_headers)
        local, _, before = self._header(java, source_jars, collected, flags, [])
        combined, renamed = self._jarjar(before, "turbine", False)
        combined = self._repackage(combined, self.jar_name, "repackage-turbine")
        if renamed:
            local, static = [combined], []
        else:
            local = [self._repackage(jar, f"{self.stem}.{i}.jar", "repackage-turbine") for i, jar in enumerate(local)]
        info.unrenamed_header_jar, info.local_header_jars = before, local
        info.header_jars = [collected.header_override or combined]
        info.static_header_jars = DepSet(local, static)
        info.output = combined
        return info

    # ---- Classes -----------------------------------------------------------------

    def _repackage(self, jar: str, name: str, directory: str) -> str:
        if not self.rules:
            return jar
        return self.jarjar(self.out("repackaged-jarjar", directory, name), jar, self.rules)

    def _jarjar(self, jar: str, directory: str, sharded: bool) -> Tuple[str, bool]:
        """See jarjarIfNecessary()."""
        if not self.jarjar_rules:
            return jar, False
        output = self.out("jarjar", directory, self.jar_name)
        total = int(self.properties.string("jarjar_shards", "1")) if sharded else 1
        if total == 1:
            return self.jarjar(output, jar, self.jarjar_rules), True
        parts = [self.jarjar(replace_extension(output, f"-{i}.jar"), jar, self.jarjar_rules, total, i)
                 for i in range(total)]
        return self.add("combineJar", output, parts, {"jarArgs": ""}), True

    def _error_prone(self, flags: JavaFlags) -> JavaFlags:
        """See enableErrorproneFlags()."""
        options, found = self.java.error_prone, self.properties.group("errorprone").strings("javacflags")
        checks = ["-Xplugin:ErrorProne"] + [
            o for name in ("ChecksOff", "ChecksError", "ChecksWarning", "ChecksDefaultDisabled") for o in options.get(name, [])]
        checks += [o for o in found if o.startswith("-Xep")]
        plugins = [jar for kind, _, _, info, _ in self.deps if kind == "errorprone plugin" for jar in info.jars_with_resources]
        return replace(flags, processor_path=plugins + flags.processor_path, javac=" ".join([
            ERROR_PRONE_HEAP, flags.javac, *options["Flags"], f"'{' '.join(checks)}'",
            *(o for o in found if not o.startswith("-Xep"))]))

    def _classes(self, java, source_jars, flags: JavaFlags, headers: List[str], size: int, annotations) -> List[str]:
        """The jars with the classes of the Java sources. Some modules are compiled in several parts."""
        if self.properties.group("errorprone").bool("enabled"):
            flags = self._error_prone(flags)
        if not size:
            return [self._repackage(self._javac(-1, java, source_jars, flags, annotations), self.jar_name, "javac")]
        flags.classpath = headers + flags.classpath
        parts = [(p, []) for p in shards(java, size)]
        jars = shards(source_jars, size // 5)
        count = self.properties.integer("javac_srcjar_shards")
        if source_jars and count:
            outs = [self.out("javac", f"srcjars{len(parts) + i}.jar") for i in range(count)]
            self.add("javac-split-srcJars", outs, source_jars, {"rspFile": self.out("javac", "srcjars.rsp")})
            jars = [[o] for o in outs]
        parts += [([], j) for j in jars]
        return [self._repackage(self._javac(i, sources, jars, flags, []), self.jar_name, f"javac-{i}")
                for i, (sources, jars) in enumerate(parts)]

    def _javac(self, index: int, java: List[str], source_jars: List[str], flags: JavaFlags, annotations: List[str]) -> str:
        number = str(index) if index >= 0 else ""
        place = f"shard{number}" if number else ""
        if self.strict:
            allowed = self.write(self.out("javac", place, "strict_deps.rsp"), "\n".join(flags.allowed_deps))
            exempt = self.write(self.out("javac", place, "strict_deps.exemptions.rsp"), "\n".join(flags.strict_processors))
            options = f' -Xplugin:"JavaStrictDeps rsp={allowed} level={self.strict} exemptions={exempt}"' + "".join(
                f" -J--add-exports=jdk.compiler/com.sun.tools.javac.{n}=ALL-UNNAMED" for n in ("api", "tree", "code"))
            flags = replace(flags, processor_path=flags.processor_path + self._strict_plugins("java"),
                            javac=flags.javac + options,
                            javac_files=flags.javac_files + [allowed, exempt])
        more = [self.out("javac", f"plugin_outputs{number}", name) for name in flags.plugin_outputs]
        for path in more:
            self.info.tagged.setdefault(f".plugin_outputs_{os.path.basename(path)}", []).append(path)
        return self.javac(self.out("javac", self.jar_name + number), self.out(
            "javac", f"anno{'-' + number if number else ''}.srcjar"), place, java, source_jars, flags, annotations,
            self.compile_data, more)

    def _strict_plugins(self, language: str) -> List[str]:
        return [jar for kind, _, _, info, _ in self.deps if kind == f"{language} strict plugin"
                for jar in info.jars_with_resources]

    # ---- Resources and the result ------------------------------------------------

    @staticmethod
    def _resource_arguments(files: List[Source]) -> List[str]:
        result, last = [], None
        for path in files:
            base = base_of(path)
            if base != last:
                result += ["-C", base]
            result += ["-f", match_escape(path)]
            last = base
        return result

    def _resource_files(self, names: List[str], excluded: List[str]) -> List[Source]:
        result = []
        left_out = set(self.files(excluded))
        for name in names:
            has_pattern = ":" not in name and re.search(r"[*?\[]", name)
            result += [p for p in self.files([name])
                       if p not in left_out and not (has_pattern and NO_RESOURCE.search(p))]
        return result

    def _resource_dirs(self) -> List[Tuple[str, List[str]]]:
        """See ResourceDirsToFiles()."""
        own = self.properties
        left_out = set(self.files(own.strings("exclude_java_resources")))
        excluded = tuple(f"{d}/" for d in self.directories(own.strings("exclude_java_resource_dirs")))
        result = []
        for name in own.strings("java_resource_dirs"):
            directory = os.path.normpath(os.path.join(self.module.path, name))
            groups: Dict[str, List[str]] = {}
            depth = directory.count("/") + 1
            for path in self.flags.glob(f"{directory}/**/*"):
                if path not in left_out and not NO_RESOURCE.search(path) and not path.startswith(excluded or ("//",)):
                    groups.setdefault("/".join(path.split("/")[:depth]) if directory != "." else ".", []).append(path)
            result += sorted(groups.items())
        return result

    def _resources(self) -> List[str]:
        own, arguments, files = self.properties, [], []
        for directory, paths in self._resource_dirs():
            arguments += ["-C", directory] + [a for p in paths for a in ("-f", match_escape(p))]
            files += paths
        for name, excluded in (("java_resources", own.strings("exclude_java_resources")),
                               ("device_common_java_resources", []), ("device_first_java_resources", [])):
            found = self._resource_files(own.strings(name), excluded)
            arguments += self._resource_arguments(found)
            files += found
        for path in self.extra_resources:
            arguments += ["-C", os.path.dirname(path), "-f", path]
            files.append(path)
        result = []
        if arguments:
            result.append(self.add("jar", self.out("res", self.jar_name), [], {
                "jarArgs": " ".join(map(shell_escape, arguments))}, files))
        return result

    def _finish(self, local: List[str], collected: Collected, flags: JavaFlags, local_headers: List[str],
                static_headers: List[DepSet], sources: List[Source]):
        """From the classes to the jar for the device: the second half of Module.compile()."""
        own, info = self.properties, self.info
        resources = self._resources()
        if own.bool("include_srcs"):
            resources.append(self.add("jar", self.out(f"{self.module.name}.srcjar"), [], {
                "jarArgs": " ".join(map(shell_escape, self._resource_arguments(sources)))}, sources))
        services = self.files(own.strings("services"))
        if services:
            arguments = [a for p in services for a in ("-C", os.path.dirname(p), "-f", p)]
            resources.append(self.add("zip", self.out("services", self.jar_name), [], {
                "jarArgs": f"-P META-INF/services/ {' '.join(map(shell_escape, arguments))}"}, services))
        all_resources = DepSet(resources, collected.static_resources)
        jars = all_resources.to_list()
        resource_jar = "" if not jars else jars[0] if len(jars) == 1 else self.combine(
            self.out("res-combined", self.jar_name), jars)

        complete = DepSet(local, collected.static_jars)
        jars = complete.to_list()
        whole = False  # whether the jar has those of static libraries in it
        if len(jars) == 1 and not self.manifest:
            output = jars[0]
            if own.string("stub_contributing_api"):
                output = self.add("Cp", self.out("combined", self.jar_name), [output])
                complete = DepSet([output])
        else:
            output = self.combine(self.out("combined", self.jar_name), jars, self.manifest)

        def replaced(path: str) -> str:
            nonlocal local, complete, whole
            local, complete, whole = [path], DepSet([path]), True
            return path

        renamed, changed = self._jarjar(output, "", True)
        if changed:
            output = replaced(renamed)
        if resource_jar:
            resource_jar, changed = self._jarjar(resource_jar, "resource", False)
            if changed:
                all_resources = DepSet([resource_jar])
        if own.group("ravenizer").bool("enabled"):
            raise Unsupported("ravenizer")
        if own.strings("permitted_packages"):
            jar = output
            output = replaced(self.add("Cp", self.out("package-check", self.jar_name), [jar]))
            self.add("packageCheck", self.out("package-check.stamp"), [output], {
                "packages": " ".join(own.strings("permitted_packages"))})
        info.jars = [output]
        if not info.header_jars:
            header = self.add("convertImplementationJarToHeaderJar", self.out("javac-header", self.jar_name), [output])
            info.header_jars = [header]
            if len(local) == 1:
                header = self.add("convertImplementationJarToHeaderJar", self.out("local-javac-header", self.jar_name), local)
            local_headers = local_headers + [header]
            if whole:
                static_headers = []
        if collected.header_override:
            info.header_jars = [collected.header_override]
        jars = all_resources.to_list()
        if jars:
            output = self.combine(self.out("withres", self.jar_name), jars + complete.to_list(), self.manifest)
        info.jars_with_resources = [output]
        info.resource_jars = [resource_jar] if resource_jar else []
        info.local_header_jars = local_headers
        info.static_header_jars = DepSet(local_headers, static_headers)
        info.static_repackaged_header_jars = DepSet(info.local_repackaged_header_jars, collected.static_repackaged)
        info.static_jars, info.static_resource_jars = complete, all_resources
        info.manifest = self.manifest
        info.output = output
        if self.device and (own.bool("compile_dex") or own.bool("installable", self.default_installable)):
            if self.has_code:
                info.dex_jar = info.output = self._install_dex(output, flags, jars)
            else:
                info.dex_jar = resource_jar

    @functools.cached_property
    def has_code(self) -> bool:
        own = self.properties
        return bool(any(kind == "static lib" for kind, *_ in self.deps)
                    or self.files(own.strings("srcs"), own.strings("exclude_srcs")))

    def dex_rules(self) -> List[str]:
        """The rules for R8 besides those of the module itself."""
        return self.info.proguard.files.to_list()

    def _install_dex(self, jar: str, flags: JavaFlags, resources: List[str]) -> str:
        uncompressed = self._uncompressed()
        output = self.dex(jar, flags.boot_classpath + flags.dex_classpath, uncompressed,
                          self.dex_rules(), self.resources_to_shrink)
        if resources:
            output = self.combine(self.out("dex-withres", self.jar_name), [output] + resources)
            if uncompressed:
                output = self.add("zipalign", self.out("dex-withres-aligned", self.jar_name), [output])
        output = self.encode_dex(output, uncompressed)
        self.preopt(output, uncompressed)
        return output

    def preopt(self, jar: str, uncompressed: bool):
        """Compile it ahead of time."""
        own, preopt, name = self.properties, self.java.preopt, self.module.name
        if own.string("sdk_library"):
            name = name.removesuffix(".impl")
        apex = preopt.apex_server_jars.get(name)
        location = preopt.location(apex, name) if apex else f"/{self.java.partition(own)}/framework/{self.jar_name}"
        self.info.installs += Dexpreopt(self, name, jar, location, uncompressed, profile=self.rewritten_profile).run()

    @property
    def rewritten_profile(self) -> str:
        """That for the classes under the names that R8 gave them."""
        own = self.properties.group("dex_preopt")
        return self.out("profile.prof.txt") if own.bool("enable_profile_rewriting") else ""


class Import(JavaModule):
    """A module with jars that were built elsewhere."""

    def run(self) -> JavaInfo:
        own, info = self.properties, self.info
        headers, jars, resources, static_resources = [], [], [], []
        same = True
        r8 = {"lib": ([], []), "static lib": ([], [])}
        for kind, _, _, other, _ in self.deps:
            if other is None or kind not in ("lib", "sdk lib", "static lib"):
                continue
            if kind in r8:
                r8[kind][0].extend(other.header_jars)
                r8["lib"][1].append(other.r8_libs)
                r8["static lib"][1].append(other.r8_static_libs)
            if kind == "static lib":
                headers.append(other.static_header_jars)
                jars.append(other.static_jars)
                resources += other.resource_jars
                static_resources.append(other.static_resource_jars)
                same = same and other.jars == other.header_jars
        info.r8_libs = DepSet(*r8["lib"], last=True)
        info.r8_static_libs = DepSet(*r8["static lib"], last=True)
        excluded = {"files": own.strings("exclude_files"), "directories": own.strings("exclude_dirs")}
        local = [self.combine(self.out("local-combined", self.jar_name), self.files(own.strings("jars")), **excluded)]
        info.static_header_jars, info.static_jars = DepSet(local, headers), DepSet(local, jars)
        info.static_repackaged_header_jars = info.static_header_jars
        info.static_resource_jars = DepSet((), static_resources)
        output = self.combine(self.out("combined", self.jar_name), info.static_jars.to_list(), **excluded)
        resource = "" if not resources else resources[0] if len(resources) == 1 else self.combine(
            self.out("res-combined", self.jar_name), resources)
        header = output if same else self.combine(
            self.out("turbine-combined", self.jar_name), info.static_header_jars.to_list(), **excluded)
        if own.bool("jetifier"):
            output = self.add("jetifier", self.out("jetifier", self.jar_name), [output])
            header = output if same else self.add("jetifier", self.out("jetifier-headers", self.jar_name), [header])
            info.static_header_jars, info.static_jars = DepSet([header]), DepSet([output])
            info.static_repackaged_header_jars = info.static_header_jars
        info.header_jars, info.jars = [header], [output]
        info.local_header_jars = local
        info.unrenamed_header_jar = header
        info.resource_jars = [resource] if resource else []
        if resource:
            output = self.combine(self.out("withres", self.jar_name), [resource, output])
        info.proguard = self.collect_proguard([self.add("extractR8Rules", self.out("proguard_flags"), [output])])
        info.jars_with_resources, info.output = [output], output
        info.aidl_include_dirs = self.directories(own.group("aidl").strings("export_include_dirs"))
        if self.device and own.bool("compile_dex"):
            info.dex_jar = self._dex_jar(output)
        return info

    def _dex_jar(self, jar: str) -> str:
        boot, libraries = [], []
        for kind, _, _, other, _ in self.deps:
            if other is not None and kind in ("bootclasspath", "lib", "sdk lib"):
                (boot if kind == "bootclasspath" else libraries).extend(other.header_jars)
        uncompressed = self._uncompressed()
        output = self.encode_dex(self.dex(jar, boot + libraries, uncompressed), uncompressed)
        location = f"/{self.java.partition(self.properties)}/framework/{self.jar_name}"
        self.info.installs += Dexpreopt(self, self.module.name, output, location, uncompressed).run()
        return output


class GenruleCombiner(JavaModule):
    """Jars that a genrule has changed, with the headers from before: see genrule_combiner.go."""

    def run(self) -> JavaInfo:
        info = self.info
        headers = [i for kind, _, _, i, _ in self.deps if kind == "lib" and i]
        libraries = [(i, paths) for kind, _, _, i, paths in self.deps if kind == "static lib"]
        jars = [j for i, paths in libraries for j in (i.jars_with_resources if i else paths)]
        output = jars[0] if len(jars) == 1 else self.combine(self.out("combined", f"{self.module.name}.jar"), jars)
        jars = [j for i in headers for j in i.header_jars]
        header = jars[0] if len(jars) == 1 else self.combine(
            self.out("turbine-combined", f"{self.module.name}.jar"), jars, directories=["META-INF/TRANSITIVE"])
        info.header_jars = info.local_header_jars = [header]
        info.unrenamed_header_jar = header
        info.static_header_jars = DepSet([header], [i.static_header_jars for i in headers])
        info.static_repackaged_header_jars = DepSet([header], [i.static_repackaged_header_jars for i in headers])
        info.jars = info.jars_with_resources = info.generated = [output]
        info.output = output
        static = [i for i, _ in libraries if i]
        info.static_jars = DepSet([output], [i.static_jars for i in static])
        info.static_resource_jars = DepSet((), [i.static_resource_jars for i in static])
        info.resource_jars = [j for i in static for j in i.resource_jars]
        info.aconfig_files = unique(p for i in headers + static for p in i.aconfig_files)
        info.is_stub = headers[0].is_stub if len(static) == len(libraries) else False
        groups = [i.proguard for i in headers + static]
        info.proguard = Proguard(*(DepSet((), [getattr(g, name) for g in groups], last=True)
                                   for name in ("files", "included", "exported", "exported_included")))
        return info


class SystemModulesBuild(JavaModule):
    """The classes of java.lang and others in the form of the JDK: see system_modules.go."""

    def run(self) -> JavaInfo:
        jars, headers = [], []
        for _, _, _, info, _ in self.deps:
            if info is not None:
                jars += info.header_jars
                headers.append(info.static_header_jars)
        base, work = self.out("jarsToSystemModulesOut"), self.out("modules")
        directory = f"{base}/system"
        files = [f"{directory}/{n}" for n in ("lib/modules", "lib/jrt-fs.jar", "release")]
        self.add("jarsTosystemModules", files + [f"{base}/stamp.txt", f"{work}/stamp.txt"], jars, {
            "classpath": ":".join(jars), "workDir": work, "workDirStamp": f"{work}/stamp.txt", "outDir": directory,
            "baseOutDir": base, "baseOutDirStamp": f"{base}/stamp.txt"})
        self.info.system_modules = SystemModules(directory, files)
        self.info.header_jars, self.info.static_header_jars = jars, DepSet((), headers)
        self.info.static_repackaged_header_jars = self.info.static_header_jars
        return self.info


class Converter(JavaModule):
    """Makes libraries for the device usable on the build machine, or the other way round."""

    def run(self) -> JavaInfo:
        info, others = self.info, [i for kind, _, _, i, _ in self.deps if kind == "converted" and i]
        for name in ("header_jars", "local_header_jars", "jars", "jars_with_resources", "resource_jars"):
            setattr(info, name, [jar for other in others for jar in getattr(other, name)])
        for name in ("static_header_jars", "static_jars", "static_resource_jars"):
            setattr(info, name, DepSet((), [getattr(other, name) for other in others]))
        info.is_stub = False
        info.output = info.jars_with_resources[0] if info.jars_with_resources else ""
        name = f"{self.module.name}.jar"
        if len(info.jars_with_resources) > 1:
            info.output = self.combine(self.out("combined", name), info.jars_with_resources)
        if len(info.header_jars) > 1:
            self.combine(self.out("turbine-combined", name), info.header_jars, directories=["META-INF/TRANSITIVE"])
        return info
