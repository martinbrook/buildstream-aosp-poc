"""What Java modules and apps depend on.

This follows build/soong/java: mostly DepsMutator() of each type. What a
module without an sdk_version or with one compiles against comes from
decodeSdkDep(). As for C and C++, tools that run during the build are not
covered, unless a module names them itself.
"""

import re
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, List, Optional, Set, Tuple

from . import ast
from .cc_deps import CC_TYPES, CcVariant, Dep, _sources, _unique
from .generate import API_SCOPES, SDK_CODENAMES, latest_api, sdk_version
from .properties import Properties
from .rust_deps import RUST_TYPES
from .rust_deps import Resolver as NativeResolver
from .tree import TreeModule
from .variants import COMMON, MODULE_TYPES, Target, choose_targets, images_of

LIBRARY_TYPES = {
    "java_library", "java_library_static", "java_library_host", "java_fuzz", "java_test", "java_test_host",
    "java_test_helper_library", "java_aconfig_library", "java_atomslog_library", "java_stats_log_library",
    "java_plugin", "kotlin_plugin", "tradefed_java_library_host", "android_robolectric_test", "android_ravenwood_test",
}
BINARY_TYPES = {"java_binary", "java_binary_host"}
# Those that only go into test suites
TEST_TYPES = {"java_test", "java_test_helper_library"}
APP_TYPES = {"android_app", "android_test", "android_test_helper_app"}
OVERRIDE_TYPES = {"override_android_app", "override_android_test", "override_runtime_resource_overlay"}
IMPORT_TYPES = {"java_import", "java_import_host", "java_test_import"}
DROIDDOC_TYPES = {"droidstubs", "droidstubs_host", "droiddoc", "droiddoc_host", "javadoc", "javadoc_host"}
JAVA_TYPES = LIBRARY_TYPES | BINARY_TYPES | APP_TYPES | OVERRIDE_TYPES | IMPORT_TYPES | DROIDDOC_TYPES | {
    "android_library", "android_library_import", "android_app_import", "java_sdk_library", "java_sdk_library_import",
    "sdk_library_xml", "java_api_library", "java_api_contribution", "java_api_contribution_import",
    "java_system_modules", "java_system_modules_import", "java_genrule_combiner", "java_device_for_host",
    "java_host_for_device", "dex_import", "bootclasspath_fragment", "systemserverclasspath_fragment",
    "platform_bootclasspath", "platform_systemserverclasspath", "platform_compat_config", "dex_bootjars",
    "runtime_resource_overlay", "autogen_runtime_resource_overlay",
    "prebuilt_stubs_sources",
}

# A module for an APEX always gets a variant of its own here, not one that several APEXes share
UNIQUE_APEX_TYPES = {
    "bootclasspath_fragment", "systemserverclasspath_fragment", "platform_systemserverclasspath", "sdk_library_xml",
}
# These have no variants for APEXes
NO_APEX_TYPES = {
    "java_api_library", "java_device_for_host", "java_host_for_device", "java_genrule_combiner", "java_system_modules",
    "java_system_modules_import", "droidstubs", "droiddoc", "javadoc", "prebuilt_stubs_sources", "java_genrule",
    "platform_compat_config", "prebuilt_platform_compat_config",
}
# What becomes part of the same APEX as the module that needs it
SAME_APEX = {"static lib", "implementation", "permissions", "jni", "content"}
# These name other modules, but not as files
NOT_PATHS = {
    "libs", "static_libs", "plugins", "kotlin_plugins", "exported_plugins", "errorprone", "lint", "api_srcs",
    "droiddoc_option_files", "tools",
}

LEGACY_CORE = ["legacy.core.platform.api.stubs", "core-lambda-stubs"]
STABLE_CORE = ["stable.core.platform.api.stubs", "core-lambda-stubs"]
FRAMEWORK = ["ext", "framework"]
KOTLIN = ["kotlin-stdlib", "kotlin-stdlib-jdk7", "kotlin-stdlib-jdk8", "kotlin-annotations"]

ANNOTATIONS = "framework-annotations-lib"
GENERATING_EXTENSIONS = (".aidl", ".proto", ".logtags")

# The libraries that were part of the framework before some API level
COMPAT_LIBRARIES = ["android.hidl.manager-V1.0-java", "android.hidl.base-V1.0-java"]
OPTIONAL_COMPAT_LIBRARIES = ["org.apache.http.legacy", "android.test.base", "android.test.mock"]

STUBS = {
    "public": "android_stubs_current", "system": "android_system_stubs_current", "test": "android_test_stubs_current",
    "test_frameworks_core": "android_test_frameworks_core_stubs_current", "core": "core.current.stubs",
    "module-lib": "android_module_lib_stubs_current", "system-server": "android_system_server_stubs_current",
}

# See java/legacy_core_platform_api_usage.go
LEGACY_CORE_PLATFORM_API = set("""
    ArcSettings BTTestApp CapCtrlInterface com.qti.location.sdk face-V1-0-javalib FloralClocks
    framework-jobscheduler framework-minus-apex framework-minus-apex-headers framework-minus-apex-intdefs
    FrameworksCoreTests HelloOslo izat.lib.glue mediatek-ims-base ModemTestMode MtkCapCtrl
    my.tests.snapdragonsdktest NetworkSetting PerformanceMode pxp-monitor QColor qcom.fmradio Qmmi QPerformance
    sam saminterfacelibrary sammanagerlibrary services.core.unboosted services.impl Settings-core SettingsGoogle
    SettingsGoogleOverlayCoral SettingsGoogleOverlayFlame SettingsLib SettingsRoboTests SimContact SimContacts
    SimSettings tcmiface telephony-common TeleService UxPerformance WfdCommon
""".split())


@dataclass(frozen=True)
class JavaSdk:
    """What a module compiles against: see decodeSdkDep()."""

    bootclasspath: List[str] = field(default_factory=list)
    java9_classpath: List[str] = field(default_factory=list)
    classpath: List[str] = field(default_factory=list)
    system_modules: str = ""
    resources: str = ""
    proguard: List[str] = field(default_factory=list)
    # Whether it comes from modules, rather than from prebuilts/sdk
    from_modules: bool = True
    standard_libraries: bool = True
    framework_libraries: bool = True


def parse_sdk_version(text: str) -> Tuple[str, str]:
    """The kind of API and its level, such as ("system", "current")."""
    if text == "":
        return "private", ""
    if text in ("none", "core_platform"):
        return text, ""
    kind, _, level = text.rpartition("_")
    kind = {"": "public", "module": "module-lib", "system_server": "system-server"}.get(kind, kind)
    return kind, str(SDK_CODENAMES.get(level, level))


class JavaResolver(NativeResolver):
    """The dependencies between the modules of a tree, with those of Java."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._source_extensions: Dict[Tuple[int, int], Set[str]] = {}

    def deps(self, module: TreeModule, variant: CcVariant) -> List[Dep]:
        if module.type not in JAVA_TYPES:
            return super().deps(module, variant)
        properties = self.properties(module, variant.target)
        if not properties.bool("enabled", True):
            return []
        result = list(self._type_deps(module)(module, properties, variant))
        result += self._paths(module, properties)
        result += [Dep("required", name) for name in
                   properties.strings("required") + properties.strings("vintf_fragment_modules")]
        # Soong uses libraries as often as they are listed
        return [d for i, d in enumerate(result) if d.name and (d.kind == "lib" or d not in result[:i])]

    def _type_deps(self, module: TreeModule) -> Callable:
        kind = module.type
        for types, function in (
            (LIBRARY_TYPES, self._library), (BINARY_TYPES, self._binary), (APP_TYPES, self._app),
            (OVERRIDE_TYPES, self._override), (IMPORT_TYPES, self._import), (DROIDDOC_TYPES, self._droiddoc),
        ):
            if kind in types:
                return function
        return {
            "android_library": self._android_library,
            "android_library_import": self._android_library_import,
            "android_app_import": self._android_app_import,
            "java_sdk_library": self._sdk_library,
            "java_sdk_library_import": self._sdk_library_import,
            "sdk_library_xml": self._sdk_library_xml,
            "java_api_library": self._api_library,
            "java_system_modules": self._system_modules,
            "java_system_modules_import": self._system_modules,
            "java_genrule_combiner": self._genrule_combiner,
            "java_device_for_host": self._converter,
            "java_host_for_device": self._converter,
            "bootclasspath_fragment": self._bootclasspath_fragment,
            "systemserverclasspath_fragment": self._systemserver_fragment,
            "platform_bootclasspath": self._platform_bootclasspath,
            "dex_bootjars": self._dex_bootjars,
            "runtime_resource_overlay": self._overlay,
            "autogen_runtime_resource_overlay": self._overlay,
        }.get(kind, lambda *_: [])

    # ---- Targets ---------------------------------------------------------------

    def common_target(self, device: bool) -> Target:
        """The one for code that does not depend on an architecture."""
        return next(common(t) for t in self.targets if t.is_device == device and not t.host_cross)

    def first_target(self, device: bool) -> Target:
        targets = [t for t in self.targets if t.is_device == device and not t.host_cross and not t.native_bridge]
        return choose_targets("first", targets, False)[0]

    def app_targets(self, module: TreeModule, properties: Properties, variant: CcVariant) -> List[Target]:
        """The architectures that an app has native code for."""
        device = variant.target.is_device
        own = properties.target("android" if device else "host").string("compile_multilib")
        multilib = own or properties.string("compile_multilib") or COMMON
        targets = [t for t in self.targets if t.is_device == device and not t.host_cross
                   and (not t.native_bridge or properties.bool("native_bridge_supported"))]
        return choose_targets("first" if multilib == COMMON else multilib, targets, False)

    # ---- What to compile against -------------------------------------------------

    def java_sdk(self, module: TreeModule, properties: Properties) -> JavaSdk:
        text = properties.string("sdk_version")
        if module.type == "sdk_library_xml":
            return JavaSdk()
        kind, level = parse_sdk_version(text)
        vendor = any(properties.bool(p) for p in ("vendor", "proprietary", "soc_specific", "device_specific"))
        if vendor and kind in ("public", "system") and level == "current":
            level = "34"
        legacy = module.name in LEGACY_CORE_PLATFORM_API
        core = LEGACY_CORE if legacy else STABLE_CORE
        core_modules = f"{'legacy' if legacy else 'stable'}-core-platform-api-stubs-system-modules"
        if kind == "private":
            product = properties.bool("product_specific")
            return JavaSdk(core, [], ["ext", "framework-minus-internal-res"] if product else FRAMEWORK, core_modules,
                           "framework-res", ["framework-private-proguard"])
        if kind == "core_platform":
            return JavaSdk(core, system_modules=core_modules, framework_libraries=False)
        if kind == "none":
            own = properties.string("system_modules")
            if own in ("", "none"):
                return JavaSdk(from_modules=False, standard_libraries=False, framework_libraries=False)
            return JavaSdk([own], system_modules=own, standard_libraries=False, framework_libraries=False)
        if level != "current" and level.partition(".")[0].isdigit():
            major = int(level.partition(".")[0])
            modules_kind = "public" if major <= 31 or kind not in ("module-lib", "system-server") else "module-lib"
            return JavaSdk(from_modules=False, system_modules=(
                f"sdk_{modules_kind}_{sdk_version(level)}_system_modules" if major >= 30 else ""))
        stubs = STUBS[kind]
        if kind == "core":
            return JavaSdk([stubs, "core-lambda-stubs"], system_modules="core-public-stubs-system-modules",
                           framework_libraries=False)
        if module.type.startswith("droidstubs") and self.settings.droidstubs_from_source:
            stubs += ".from-source"
        modules_kind = "module-lib" if kind in ("module-lib", "system-server") else "public"
        return JavaSdk([stubs, "core-lambda-stubs"], [stubs], [], f"core-{modules_kind}-stubs-system-modules",
                       "framework-res")

    @staticmethod
    def _sdk_deps(sdk: JavaSdk, properties: Properties, optimized: bool) -> List[Dep]:
        result = []
        if sdk.from_modules:
            result += [Dep("bootclasspath", n) for n in sdk.bootclasspath]
            result += [Dep("java 9 lib", n) for n in sdk.java9_classpath]
            result += [Dep("sdk lib", n) for n in sdk.classpath]
            if optimized:
                if sdk.standard_libraries:
                    result += [Dep("proguard", n) for n in LEGACY_CORE]
                if sdk.framework_libraries:
                    result += [Dep("proguard", n) for n in FRAMEWORK]
                if not properties.group("optimize").bool("protect_api_surface"):
                    result += [Dep("proguard flags", n) for n in sdk.proguard]
        return result + [Dep("system modules", sdk.system_modules)]

    # ---- Libraries -------------------------------------------------------------

    def _module(self, module: TreeModule, properties: Properties, variant: CcVariant) -> List[Dep]:
        """What everything that is compiled needs: see Module.deps()."""
        device = variant.target.is_device
        host = self.common_target(device=False)
        result: List[Dep] = []
        if device:
            if properties.group("lint").bool("enabled", True):
                checks = properties.group("lint").strings("extra_check_modules") + ["AndroidGlobalLintChecker"]
                result += [Dep("lint check", n, target=host) for n in checks]
            compiled = properties.bool("installable") or properties.bool("compile_dex")
            optimize = properties.group("optimize")
            disabled = properties.bool("is_stubs_module") or optimize.bool("force_disabled_with_source_stubs") \
                and not self.settings.build_from_text_stub
            result += self._sdk_deps(self.java_sdk(module, properties), properties, compiled and not disabled)
        libs, static_libs = properties.strings("libs"), properties.strings("static_libs")
        has_sdk = parse_sdk_version(properties.string("sdk_version"))[0] != "none"
        if module.type == "java_aconfig_library":
            result.append(Dep("aconfig", properties.string("aconfig_declarations")))
            if has_sdk:
                libs += ["aconfig-annotations-lib", "aconfig_storage_stub", "checks-sdk-int-at-least-annotation",
                         "framework-annotations-lib", "unsupportedappusage"]
        elif module.type == "java_atomslog_library":
            if properties.string("interface") == "vendor":
                static_libs.append(f"android.frameworks.stats-V{properties.integer('aidl_version', 2)}-java")
            elif has_sdk:
                libs.append("hide-annotation-lib")
            libs.append("androidx.annotation_annotation")
            result.append(Dep("source", "stats-log-api-gen-java-srcs"))
        static_libs += self._imported(module, properties)
        if device:
            result.append(Dep("public stub", properties.string("sysprop_public_stub")))
        result += [Dep("lib", n) for n in libs]
        result += [Dep("static lib", n) for n in static_libs]
        result += [Dep("exported lib", n) for n in properties.strings("exported_static_libs")]
        result += [Dep("hidden api annotations", n) for n in properties.strings("hiddenapi_additional_annotations")]
        if device:
            result += [Dep("trace references", n) for n in properties.group("optimize").strings("trace_references_from")]
        result += self._uses_library_of(module, properties, libs)
        plugins = [(kind, n) for kind, name in (("plugin", "plugins"), ("kotlin plugin", "kotlin_plugins"),
                                                ("exported plugin", "exported_plugins"))
                   for n in properties.strings(name)]
        if properties.string("strict_deps") in ("warn", "error"):
            plugins += [("java strict plugin", "soong_java_strict_deps_plugin"),
                        ("kotlin strict plugin", "soong_kotlin_strict_deps_plugin")]
        if properties.group("errorprone").bool("enabled"):
            plugins += [("errorprone plugin", n) for n in
                        ["error_prone_plugin"] + properties.group("errorprone").strings("extra_check_modules")]
        if "androidx.compose.runtime_runtime" in static_libs:
            plugins.append(("compose plugin", "kotlin-compose-compiler-plugin"))
            if properties.bool("kotlin_incremental", self.settings.incremental_kotlin) and not (
                    {"-Xmulti-platform", "-Xexpect-actual-classes"} & set(properties.strings("kotlincflags"))):
                plugins.append(("embeddable compose plugin", "kotlin-compose-compiler-embeddable-plugin"))
        result += [Dep(kind, n, target=host) for kind, n in plugins]

        srcs, proto = properties.strings("srcs"), properties.group("proto")
        if proto.string("plugin"):
            result.append(Dep("proto plugin", f"protoc-gen-{proto.string('plugin')}", target=self.first_target(False)))
        elif any(s.endswith(".proto") for s in srcs):
            kind = proto.string("type", "lite")
            kind = kind if kind.startswith("kotlin-") else f"java-{kind}"
            result += [Dep("static lib", f"libprotobuf-{kind}")] if kind != "java-stream" else []
        if any(s.endswith(".kt") for s in srcs):
            linked = "static lib" if properties.bool("static_kotlin_stdlib", True) else "lib"
            result += [Dep(linked, n) for n in KOTLIN]
        return result + self._annotations(module, properties, libs + static_libs)

    def _uses_library(self, module: TreeModule, properties: Properties, compat: bool) -> List[Dep]:
        names = properties.strings("uses_libs")
        names += [n for n in properties.strings("optional_uses_libs") if self.find(n, module) is not None]
        return [Dep("uses library", n) for n in names] + [
            Dep("compat library", n) for n in (COMPAT_LIBRARIES + OPTIONAL_COMPAT_LIBRARIES if compat else [])]

    def _uses_library_of(self, module: TreeModule, properties: Properties, libs: List[str]) -> List[Dep]:
        """The implementations of the shared libraries that a module only has the stubs of."""
        result = []
        for name in libs:
            found = self.find(name, module)
            if found is None or found.type not in JAVA_TYPES:
                continue
            theirs = self.properties(found, self.common_target(device=True))
            library = found.name if found.type.startswith("java_sdk_library") else theirs.string("sdk_library")
            owner = self.find(library, found) if library else None
            if owner is not None and is_shared_library(self.properties(owner, self.common_target(device=True))):
                result.append(Dep("uses library", library))
        return result

    def _annotations(self, module: TreeModule, properties: Properties, libs: List[str]) -> List[Dep]:
        """The annotations that generated code uses: see shouldAddFrameworkAnnotationsLib()."""
        if ANNOTATIONS in [module.name, *libs] or self.find(ANNOTATIONS, module) is None:
            return []
        extensions = self._extensions(module, properties)
        if not extensions or extensions == {".proto"} and properties.group("proto").string("type") != "stream":
            return []
        return [Dep("lib", ANNOTATIONS)]

    def _extensions(self, module: TreeModule, properties: Properties) -> Set[str]:
        """Which kinds of sources that code is generated from a module has, also through filegroups."""
        key = (id(module), id(properties))
        if key not in self._source_extensions:
            self._source_extensions[key] = set()  # for those that contain themselves
            result = {ext for s in properties.strings("srcs") if ":" not in s
                      for ext in GENERATING_EXTENSIONS if s.endswith(ext)}
            for name in _sources(properties):
                found = self.find(name, module)
                if found is not None and found.type == "filegroup":
                    result |= self._extensions(found, self.properties(found, self.common_target(device=True)))
            self._source_extensions[key] = result
        return self._source_extensions[key]

    def _library(self, module, properties, variant) -> List[Dep]:
        result = self._uses_library(module, properties, False) + self._module(module, properties, variant)
        result.append(Dep("header jar", properties.string("header_jar_override").lstrip(":")))
        if module.type == "java_test_host":
            for target in self.app_targets(module, properties, variant):
                result += [Dep("data", n, target=target) for n in properties.strings("data_native_bins")]
                result += [Dep("jni", n, "shared", target=target) for n in properties.strings("jni_libs")]
            devices = [t for t in self.targets if t.is_device and not t.native_bridge]
            for name, multilib in (("first", "first"), ("both", "both"), ("prefer32", "first_prefer32"),
                                   ("32", "32"), ("64", "64")):
                for target in choose_targets(multilib, devices, False):
                    result += [Dep("data", n, target=target) for n in properties.strings(f"data_device_bins_{name}")]
        return result

    def _binary(self, module, properties, variant) -> List[Dep]:
        target = self.first_target(variant.target.is_device)
        return self._module(module, properties, variant) + [
            Dep("jni", n, target=target) for n in properties.strings("jni_libs")]

    def _import(self, module, properties, variant) -> List[Dep]:
        result = [Dep("lib", n) for n in properties.strings("libs")]
        result += [Dep("static lib", n) for n in properties.strings("static_libs")]
        if variant.target.is_device and properties.bool("compile_dex"):
            sdk = self.java_sdk(module, properties)
            result += self._sdk_deps(sdk, properties, not properties.bool("is_stubs_module"))
        return result

    def _genrule_combiner(self, module, properties, variant) -> List[Dep]:
        return [Dep("static lib", n) for n in properties.strings("static_libs")] + [
            Dep("lib", n) for n in properties.strings("headers")]

    def _converter(self, module, properties, variant) -> List[Dep]:
        target = self.common_target(device=module.type == "java_device_for_host")
        return [Dep("converted", n, target=target) for n in properties.strings("libs")]

    @staticmethod
    def _system_modules(module, properties, variant) -> List[Dep]:
        return [Dep("system modules lib", n) for n in properties.strings("libs")]

    # ---- Apps ------------------------------------------------------------------

    @staticmethod
    def _resources(sdk: JavaSdk, properties: Properties) -> List[Dep]:
        """See aapt.deps()."""
        result = [Dep("framework resources", sdk.resources)] if sdk.framework_libraries else []
        return result + [Dep("aconfig", n) for n in properties.strings("flags_packages")]

    def _android_library(self, module, properties, variant) -> List[Dep]:
        return (self._uses_library(module, properties, False) + self._module(module, properties, variant)
                + self._resources(self.java_sdk(module, properties), properties))

    def _android_library_import(self, module, properties, variant) -> List[Dep]:
        sdk = self.java_sdk(module, properties)
        result = [Dep("framework resources", sdk.resources)] if sdk.from_modules else []
        result += [Dep("lib", n) for n in properties.strings("libs")]
        result += [Dep("exported lib", n) for n in properties.strings("exported_static_libs")]
        result += [Dep("static lib", n) for n in properties.strings("static_libs")]
        return result + self._uses_library(module, properties, False)

    def _app(self, module, properties, variant) -> List[Dep]:
        sdk = self.java_sdk(module, properties)
        result = self._uses_library(module, properties, sdk.framework_libraries)
        result += self._module(module, properties, variant) + self._resources(sdk, properties)
        kind, _ = parse_sdk_version(properties.string("sdk_version"))
        use_sdk = kind not in ("private", "core_platform")
        use_sdk = (use_sdk or properties.bool("jni_uses_sdk_apis")) and not properties.bool("jni_uses_platform_apis")
        unbundled = any(properties.bool(p) for p in (
            "vendor", "proprietary", "soc_specific", "device_specific", "product_specific"))
        embeds = self.embeds_libraries(module, properties)
        for target in self.app_targets(module, properties, variant):
            result += [Dep("jni", n, "shared", target=target, sdk=use_sdk and embeds and not unbundled)
                       for n in properties.strings("jni_libs")]
        result += [Dep("instrumentation for", properties.string("instrumentation_for"))]
        return result

    @staticmethod
    def embeds_libraries(module: TreeModule, properties: Properties) -> bool:
        """Whether an app has its native libraries in its package: see shouldEmbedJnis()."""
        return (properties.bool("use_embedded_native_libs") or properties.bool("updatable")
                or module.type != "android_app")

    @staticmethod
    def _override(module, properties, variant) -> List[Dep]:
        return [Dep("overridden", properties.string("base"))]

    def _android_app_import(self, module, properties, variant) -> List[Dep]:
        return self._uses_library(module, properties, True)

    def _overlay(self, module, properties, variant) -> List[Dep]:
        result = self._resources(self.java_sdk(module, properties), properties)
        result += [Dep("static lib", n) for n in properties.strings("static_libs")]
        result += [Dep("lib", n) for n in properties.strings("resource_libs")]
        if module.type == "autogen_runtime_resource_overlay":
            result.append(Dep("overlaid", properties.string("base")))
        return result

    # ---- APIs ------------------------------------------------------------------

    def _droiddoc(self, module, properties, variant) -> List[Dep]:
        result = []
        if variant.target.is_device:
            sdk = self.java_sdk(module, properties)
            if sdk.from_modules:
                result = self._sdk_deps(sdk, properties, False)
        result += [Dep("lib", n) for n in properties.strings("libs")]
        for name in ("merge_annotations_dirs", "merge_inclusion_annotations_dirs", "api_levels_annotations_dirs"):
            result += [Dep("directory", n) for n in properties.strings(name)]
        result += [Dep("aconfig", n) for n in properties.strings("aconfig_declarations")]
        result += [Dep("api levels", properties.string("api_levels_module"))]
        result += [Dep("directory", properties.string("custom_template"))]
        if module.type.startswith("droidstubs"):
            result.append(Dep("source", "metalava-config-files"))
        return result

    def _api_library(self, module, properties, variant) -> List[Dep]:
        result = []
        for name in properties.strings("api_contributions"):
            result.append(Dep("api contribution", name))
            if properties.bool("enable_validation", True):
                result.append(Dep("api contribution", name[:-len(".api.contribution")]))
        if variant.target.is_device:
            result += self._sdk_deps(self.java_sdk(module, properties), properties, False)
        if properties.string("system_modules", "none") != "none":
            result.append(Dep("lib", "stub-annotations"))
        else:
            result += [Dep("source", "stub-annotations-sources"), Dep("source", "stub-annotations-jarjar-rules")]
        result += [Dep("lib", n) for n in properties.strings("libs")]
        result += [Dep("static lib", n) for n in properties.strings("static_libs")]
        result += [Dep("aconfig", n) for n in properties.strings("aconfig_declarations")]
        return result + [Dep("source", "metalava-config-files")]

    def _sdk_library(self, module, properties, variant) -> List[Dep]:
        result = self._uses_library(module, properties, False)
        for scope in API_SCOPES.values():
            suffix = scope.suffix
            stubs = f"{module.name}.stubs{suffix}"
            if self.find(stubs, module) is None:
                continue
            result += [Dep("stubs", stubs), Dep("stubs", f"{module.name}.stubs.exportable{suffix}"),
                       Dep("stubs", f"{module.name}.stubs.source{suffix}")]
            names = [latest_api(module.name, properties.string("dist_stem"), scope.name, removed,
                                properties.bool("unsafe_ignore_missing_latest_api")) for removed in (False, True)]
            result += [Dep("latest api", name) for name in names if self.find(name, module) is not None]
        if not properties.bool("api_only"):
            result.append(Dep("implementation", f"{module.name}.impl"))
            if is_shared_library(properties):
                result.append(Dep("permissions", f"{module.name}.xml"))
        libs = properties.strings("libs") + properties.strings("impl_only_libs")
        result += [Dep("lib", n) for n in libs] + self._uses_library_of(module, properties, libs)
        return result + self._annotations(module, properties, libs + properties.strings("static_libs"))

    def _sdk_library_import(self, module, properties, variant) -> List[Dep]:
        result = []
        for scope in API_SCOPES.values():
            group = properties.group(scope.property)
            if group.strings("jars"):
                result.append(Dep("stubs", f"{module.name}.stubs{scope.suffix}"))
                if group.strings("stub_srcs"):
                    result.append(Dep("stubs", f"{module.name}.stubs.source{scope.suffix}"))
        names = [f"{module.name}.impl"] + [f"{module.name}.xml"] * is_shared_library(properties)
        if self.find(names[0], module) is not None:
            result += [Dep(kind, n) for kind, n in zip(("source implementation", "permissions"), names)
                       if self.find(n, module) is not None]
        return result

    def _sdk_library_xml(self, module, properties, variant) -> List[Dep]:
        libs = properties.strings("libs") + properties.strings("impl_only_libs")
        return (self._uses_library(module, properties, False) + [Dep("lib", n) for n in libs]
                + self._uses_library_of(module, properties, libs))

    # ---- The boot class path ------------------------------------------------------

    def _jars(self, jars: List[str]) -> List[Dep]:
        """Those in an APEX are reached through it."""
        result = []
        for jar in jars:
            apex, _, name = jar.partition(":")
            result.append(Dep("boot jar", name if apex in ("platform", "system_ext") else apex))
        return result

    @staticmethod
    def _fragments(properties: Properties) -> List[Dep]:
        result = []
        for item in properties.maps("fragments"):
            apex = item.string("apex", "platform")
            result.append(Dep("fragment", item.string("module") if apex == "platform" else apex))
        return result

    def _bootclasspath_fragment(self, module, properties, variant) -> List[Dep]:
        stubs = [n for group in ("api", "core_platform_api") for n in properties.group(group).strings("stub_libs")]
        for name in properties.strings("additional_stubs"):
            if name == "android-non-updatable":
                stubs += [f"{name}.stubs", f"{name}.stubs.system", f"{name}.stubs.test",
                          f"{name}.stubs.test_module_lib" if self.settings.build_from_text_stub
                          else f"{name}.stubs.module_lib"]
            else:
                stubs.append(name)
        return (self._fragments(properties) + [Dep("hidden api stubs", n) for n in stubs]
                + [Dep("content", n) for n in properties.strings("contents")])

    @staticmethod
    def _systemserver_fragment(module, properties, variant) -> List[Dep]:
        return [Dep("content", n) for n in properties.strings("contents") + properties.strings("standalone_contents")]

    def _platform_bootclasspath(self, module, properties, variant) -> List[Dep]:
        settings = self.settings
        stubs = [STUBS[kind] for kind in ("public", "system", "test")]
        core = "legacy.core.platform.api.stubs"
        if settings.release_flags.get("RELEASE_HIDDEN_API_EXPORTABLE_STUBS"):
            stubs, core = [f"{name}_exportable" for name in stubs], f"{core}.exportable"
        stubs.append(core)
        jars = settings.boot_jars + settings.apex_boot_jars
        implementations = [f"{j.partition(':')[2]}.impl" for j in jars]
        return ([Dep("hidden api stubs", n) for n in stubs]
                + self._jars(jars) + self._fragments(properties)
                + [Dep("implementation of", n) for n in implementations if self.find(n, module) is not None])

    def _dex_bootjars(self, module, properties, variant) -> List[Dep]:
        return (self._jars(self.settings.boot_jars + self.settings.apex_boot_jars + self.settings.art_test_jars)
                + [Dep("fragment", "platform-bootclasspath")])

    # ---- Files and variants --------------------------------------------------------

    def _paths(self, module: TreeModule, properties: Properties) -> List[Dep]:
        """The modules in the properties that take files."""
        result: List[Dep] = []
        others: List[Dep] = []
        for item in properties.map.properties:
            if item.name in NOT_PATHS:
                continue
            own = Properties.of(ast.MapExpr([item]))
            names = _sources(own, True)
            target: Optional[Target] = None
            for prefix, value in (("device_first_", lambda: self.first_target(True)),
                                  ("device_common_", lambda: self.common_target(True)),
                                  ("host_first_", lambda: self.first_target(False)),
                                  ("host_common_", lambda: self.common_target(False))):
                if item.name.startswith(prefix):
                    target = value()
            (others if target is None else result).extend(Dep("source", n, target=target) for n in names)
        return others + result

    def resolve(self, module: TreeModule, variant: CcVariant, dep: Dep) -> Tuple[Optional[TreeModule], CcVariant]:
        found = self.find(dep.name, module)
        if found is None:
            return None, variant
        if found.type in CC_TYPES | RUST_TYPES | {"ndk_library"}:
            if module.type in CC_TYPES | RUST_TYPES | {"ndk_library"}:
                return super().resolve(module, variant, dep)
            target = dep.target or self.first_target(variant.target.is_device)
            apex = variant.apex if dep.kind in SAME_APEX else ""
            native = CcVariant(target, variant.image, sdk=dep.sdk, apex=self.shared_apex_variation(module, apex))
            return super().resolve(module, native, dep)
        if found.type in ("apex", "apex_test", "prebuilt_apex", "apex_set"):
            return found, self.apex_variant(found, common(variant.target))
        kind = MODULE_TYPES.get(found.type)
        if kind is None:
            return found, CcVariant(Target("", ""))
        target = dep.target or variant.target
        if kind.multilib == COMMON:
            target = common(target)
        elif target.arch == COMMON:
            target = self.first_target(target.is_device)
        result = CcVariant(target)
        if target.is_device:
            images = images_of(found.type, self.properties(found, target).map)
            result = replace(result, image=variant.image if variant.image in images else images[0])
        if dep.kind == "overridden":
            result = replace(result, override=module.name)
        same_apex = dep.kind in SAME_APEX or module.type == "sdk_library_xml" and dep.kind == "lib"
        has_variants = found.type in JAVA_TYPES - NO_APEX_TYPES or found.type == "libbpf_prog"
        if found.type == "cc_genrule" and target.is_device:
            result = replace(result, apex=self.shared_apex_variation(module, variant.apex))
        elif variant.apex and same_apex and has_variants:
            unique = found.type in UNIQUE_APEX_TYPES or found.type.startswith("java_sdk_library") \
                and is_shared_library(self.properties(found, target))
            result = replace(result, apex=variant.apex if unique else self.shared_apex_variation(module, variant.apex))
        return found, result

    def apex_variant(self, module: TreeModule, target: Target) -> CcVariant:
        return CcVariant(target, apex=module.name)

    def shared_apex_variation(self, module: TreeModule, name: str) -> str:
        """What the variant of a module for an APEX is called, when others that are alike can use it as well."""
        if not name or re.match(r"apex\d+(_p)?$|prebuilt_", name):
            return name
        found = self.find(name, module)
        if found is None:
            return name
        properties = self.properties(found, self.common_target(device=True))
        level = properties.string("min_sdk_version")
        level = str(SDK_CODENAMES.get(level, level))
        suffix = "_p" if properties.bool("platform_apis") else ""
        return f"apex{level if level.isdigit() else 10000}{suffix}"


def is_shared_library(properties: Properties) -> bool:
    """Whether apps can name a java_sdk_library in <uses-library>, for which it has to have an implementation."""
    return properties.bool("shared_library", True) and not properties.bool("api_only")


def common(target: Target) -> Target:
    return Target(target.os, COMMON, target.is_64_bit, host_cross=target.host_cross)
