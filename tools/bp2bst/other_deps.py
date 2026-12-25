"""What the modules that are not code need: files, generated sources, policies, APEXes and images.

This continues java_deps.py for all other types. Most of them only name other modules in the
properties that take files, and in a few lists that are given in NAMES. The rest follows the
DepsMutator() functions in build/soong.
"""

from dataclasses import replace
from typing import Callable, Dict, List, Optional, Set, Tuple

from . import ast
from .cc_deps import CC_TYPES, SYSTEM_LIBRARIES, VERSION_SUFFIX, CcVariant, Dep, _unique
from .evaluator import merge
from .java_deps import JAVA_TYPES, JavaResolver, common
from .properties import Properties
from .rust_deps import RUST_TYPES
from .tree import PRODUCT_DIRECTORY, TreeModule
from .variants import COMMON, MODULE_TYPES, Target, base_variants, choose_targets

GENRULE_TYPES = {"genrule", "gensrcs", "cc_genrule", "java_genrule", "java_genrule_host"}
PYTHON_TYPES = {
    "python_binary_host", "python_library", "python_library_host", "python_test", "python_test_host"}
APEX_TYPES = {"apex", "apex_test", "override_apex", "apex_vndk"}
FILESYSTEM_TYPES = {"android_filesystem", "android_system_image"}

# Properties with the names of modules, which are not files
NAMES: Dict[str, Tuple[str, ...]] = {
    "aconfig_declarations": ("group_declarations",),
    "aconfig_declarations_group": (
        "aconfig_declarations_groups", "java_aconfig_libraries", "cc_aconfig_libraries", "rust_aconfig_libraries"),
    "android_system_other_image": ("system_image", "preinstall_dexpreopt_files_from"),
    "bootimg": ("ramdisk_module", "ramdisk_fragment_modules"),
    "build_flags_json": ("deps",),
    "prebuilt_apex": ("exported_bootclasspath_fragments", "exported_systemserverclasspath_fragments"),
    "se_cil_compat_map": ("top_half",),
    "vbmeta": ("partitions", "chained_partitions"),
    "vintf_compatibility_matrix": ("kernel_configs",),
}
# What all modules of a type need
ALWAYS: Dict[str, Tuple[str, ...]] = {
    "libbpf_prog": ("libbpf_headers",),
    "llvm_tblgen": ("soong-llvm-tblgen-include-deps",),
    "vintf_compatibility_matrix": ("compatibility_matrix_schema",),
}

# The lists of native code of an APEX, and how it is linked
APEX_NATIVE = {
    "native_shared_libs": "shared", "jni_libs": "shared", "rust_dyn_libs": "dylib", "binaries": "", "tests": "",
    "libbpf_progs": "", "filesystems": "", "prebuilts": "", "kernel_modules": "",
}
# The libraries that create stubs for apps without ART, and how they are linked
DENYLISTS = {"artless_denylist": "static", "all_artless_denylists": "shared"}
SANITIZER_LIBRARIES = [
    f"libclang_rt.{name}" for name in ("asan", "hwasan", "scudo", "tsan", "ubsan_standalone")]
SYSTEM_DEPS = [Dep("shared", n, "shared") for n in SYSTEM_LIBRARIES] + [
    Dep("static", "libclang_rt.builtins", "static")]
PYTHON_LAUNCHER_LIBRARIES = ["libsqlite"]


class OtherResolver(JavaResolver):
    """The dependencies between all modules of a tree."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._sanitized: Dict[int, bool] = {}

    def deps(self, module: TreeModule, variant: CcVariant) -> List[Dep]:
        if module.type in CC_TYPES | RUST_TYPES | JAVA_TYPES | {"ndk_library"}:
            return super().deps(module, variant)
        if module.type in ("se_compat_test", "se_neverallow_test"):
            return self._sepolicy_test(module)
        target = variant.target if variant.target.os else self.common_target(device=True)
        properties = self.properties(module, target)
        if not properties.bool("enabled", True):
            return []
        result = [Dep("name", n.lstrip(":")) for p in NAMES.get(module.type, ()) for n in _names(properties, p)]
        result += [Dep("name", n) for n in ALWAYS.get(module.type, ())]
        if properties.strings("build_flags") and module.type != "se_flags":
            result += [Dep("flags", n) for n in properties.strings("build_flags")]
        result += self._function(module.type)(module, properties, variant)
        result += self._paths(module, properties)
        result += [Dep("required", n) for n in properties.strings("required")
                   + properties.strings("vintf_fragment_modules")]
        host = self.first_target(device=False)
        result += [Dep("required", n, target=host) for n in properties.strings("host_required")]
        return _unique(result)

    def _function(self, kind: str) -> Callable:
        for types, function in ((GENRULE_TYPES, self._genrule), (PYTHON_TYPES, self._python),
                                (APEX_TYPES, self._apex_bundle), (FILESYSTEM_TYPES, self._filesystem)):
            if kind in types:
                return function
        return {
            "aconfig_declarations": self._aconfig_declarations,
            "android_app_import": self._android_app_import,
            "libbpf_prog": self._libbpf_prog,
            "llndk_libraries_txt": self._llndk_libraries,
            "prebuilt_bootclasspath_fragment": self._bootclasspath_fragment,
            "prebuilt_systemserverclasspath_fragment": self._systemserver_fragment,
            "se_flags_collector": self._sepolicy_flags,
            "sanitizer_libraries_txt": self._sanitizer_libraries,
            "aidl_gen_rule": self._aidl_gen_rule,
            "hidl_gen_rule": self._hidl_gen_rule,
            "aidl_interfaces_metadata": self._all_interfaces,
            "hidl_interfaces_metadata": self._all_interfaces,
            "artless_denylist": self._denylist,
            "android_device": self._device,
            "super_image": self._super_image,
            "all_artless_denylists": self._all_denylists,
            "prebuilt_apex": self._prebuilt_apex,
        }.get(kind, lambda *_: [])

    # ---- Generated files -----------------------------------------------------------

    def _genrule(self, module, properties, variant) -> List[Dep]:
        host = self.first_target(device=False)
        return [Dep("tool", n.lstrip(":"), target=host) for n in properties.strings("tools")]

    def _aconfig_declarations(self, module, properties, variant) -> List[Dep]:
        return [Dep("values", n) for n in self.settings.aconfig_value_sets]

    def _libbpf_prog(self, module, properties, variant) -> List[Dep]:
        return [Dep("header", n) for n in properties.strings("header_libs")]

    def _llndk_libraries(self, module, properties, variant) -> List[Dep]:
        return [Dep("llndk", n, "shared") for n in properties.strings("deps")]

    def _sepolicy_test(self, module: TreeModule) -> List[Dep]:
        """These leave their properties to the modules that they create."""
        if module.type == "se_neverallow_test":
            own = Properties.of(self.tree.own_properties(module, self.config))
            return [Dep("test", f"{module.name}.{tool}.conf") for tool in ("checkpolicy", "sepolicy_analyze")] + \
                self._paths(module, own)
        return [Dep("test", f"{version}_compat_test") for version in self.settings.sepolicy_compat_versions]

    def _sepolicy_flags(self, module, properties, variant) -> List[Dep]:
        target = self.common_target(device=True)
        return [Dep("flags", m.name) for m in self.tree.all_modules() if m.type == "se_flags"
                and module.name in self.properties(m, target).strings("export_to")]

    def _sanitizer_libraries(self, module, properties, variant) -> List[Dep]:
        result = []
        for target in self.targets:
            for name in SANITIZER_LIBRARIES if target.is_device else ():
                found = self.find(name, module)
                if found is not None and any(
                        v.os == target.os and v.arch == target.variation
                        for v in base_variants(self.tree, found, self.targets, self.config)):
                    result.append(Dep("sanitizer", name, "shared", target=target))
        return result

    @staticmethod
    def _aidl_gen_rule(module, properties, variant) -> List[Dep]:
        names = [properties.string("base_name")] + [
            VERSION_SUFFIX.sub("", n) for n in properties.strings("imports")]
        return [Dep("interface", f"{n}_interface") for n in names] + [
            Dep("headers", n) for n in properties.strings("headers")]

    @staticmethod
    def _hidl_gen_rule(module, properties, variant) -> List[Dep]:
        names = [properties.string("fq_name")] + properties.strings("interfaces")
        return [Dep("interface", f"{n}_interface") for n in names] + [Dep("root", properties.string("root"))]

    def _all_interfaces(self, module, properties, variant) -> List[Dep]:
        language = module.type[:4]
        return [Dep("interface", f"//{m.namespace}:{self.tree.unique_name(m)}") for m in self.tree.all_modules()
                if m.type in (f"{language}_interface", f"{language}_gen_rule", f"prebuilt_{language}_interfaces")]

    # ---- Stubs for apps without ART -----------------------------------------------------

    @staticmethod
    def _denylist(module, properties, variant) -> List[Dep]:
        """See build/soong/cc/artless_denylist.go."""
        headers = [Dep("header", "liblog_headers")] if properties.string("symbol_file") else []
        return headers + SYSTEM_DEPS

    def _all_denylists(self, module, properties, variant) -> List[Dep]:
        return ([Dep("whole static", m.name, "static") for m in self.tree.all_modules() if m.type == "artless_denylist"]
                + [Dep("shared", "liblog", "shared")] + SYSTEM_DEPS
                + [Dep("crt", n) for n in ("crtbegin_so", "crtend_so", "crt_pad_segment")])

    # ---- Python ----------------------------------------------------------------------

    def _python(self, module, properties, variant) -> List[Dep]:
        host = self.first_target(device=False)
        result = [Dep("python", n) for n in properties.strings("libs")]
        if module.name != "libprotobuf-python" and any(s.endswith(".proto") for s in properties.strings("srcs")):
            result.append(Dep("python", "libprotobuf-python"))
        result += [Dep("data", n, target=common(variant.target)) for n in properties.strings("java_data")]
        result += [Dep("shared", n, "shared", target=host) for n in properties.strings("shared_libs")]
        result += self._python_launcher(module, host, False)
        if properties.bool("enable_mypy"):
            result.append(Dep("types", "mypy_typeshed_zip"))
        if not module.type.startswith("python_library") and properties.bool("embedded_launcher", True):
            result += self._python_launcher(module, variant.target, properties.bool("autorun", True))
        return result

    @staticmethod
    def _python_launcher(module: TreeModule, target: Target, autorun: bool) -> List[Dep]:
        library = "py3-stdlib" if target.is_device else "py3-stdlib-prebuilt"
        libraries = PYTHON_LAUNCHER_LIBRARIES + (["libc", "libdl", "libm", "liblog"] if target.is_device else [])
        result = [Dep("python", library, target=target)] if module.name != library else []
        result.append(Dep("launcher", "py3-launcher-autorun" if autorun else "py3-launcher", target=target))
        return result + [Dep("shared", n, "shared", target=target) for n in libraries]

    # ---- APEXes and images ---------------------------------------------------------------

    def _packaging(self, module: TreeModule, target: Target) -> Properties:
        """The properties of a module that itself chooses which of arch and multilib apply, for each architecture."""
        evaluated = self.tree.evaluate(module, replace(self.config, os=target.os, arch=target.arch))
        android = Properties(evaluated, target).target("android")
        return Properties.of(merge(ast.MapExpr(evaluated.properties), android.map))

    def _multi_targets(self, properties: Properties, default: str) -> List[Target]:
        """The architectures that something for all of them has native code for."""
        multilib = properties.string("compile_multilib") or default
        targets = [t for t in self.targets if t.is_device
                   and (not t.native_bridge or properties.bool("native_bridge_supported"))]
        return choose_targets("first" if multilib == COMMON else multilib, targets, False)

    def apex_variant(self, module: TreeModule, target: Target) -> CcVariant:
        """An APEX is sanitized if anything in it is."""
        if module.type not in APEX_TYPES:
            return CcVariant(target, apex=f"prebuilt_{module.name}")
        if id(module) not in self._sanitized:
            variant = CcVariant(target, apex=module.name)
            deps = self._apex_bundle(module, self.properties(module, target), variant)
            self._sanitized[id(module)] = any(self.resolve(module, variant, dep)[1].cfi for dep in deps)
        return CcVariant(target, cfi=self._sanitized[id(module)], apex=module.name)

    @staticmethod
    def _prebuilt_apex(module, properties, variant) -> List[Dep]:
        return [Dep("content", n) for n in properties.strings("apps")]

    def _apex_bundle(self, module, properties, variant) -> List[Dep]:
        properties = self._packaging(module, variant.target)
        result = [Dep("key", properties.string("key"))]
        for index, target in enumerate(self._multi_targets(properties, "both")):
            multilib = properties.group("multilib")
            groups = [multilib.group("both"), multilib.group("lib64" if target.is_64_bit else "lib32"),
                      properties.group("arch").group(target.arch)]
            if index == 0:
                groups.append(multilib.group("first"))
            if index == 0 or not target.is_64_bit:
                groups.append(multilib.group("prefer32"))
            excluded = {n for g in groups for p in APEX_NATIVE for n in g.strings(f"exclude_{p}")}
            for kind, link in APEX_NATIVE.items():
                names = [n for g in groups for n in g.strings(kind)]
                if index == 0 or kind in ("native_shared_libs", "jni_libs", "rust_dyn_libs", "tests"):
                    names += properties.strings(kind) if kind != "filesystems" else []
                rust = {"rust": link} if link == "dylib" else {"link": link}
                result += [Dep("content", n, target=target, **rust) for n in names if n not in excluded]
            if index == 0:
                result += [Dep("content", n, target=target) for n in properties.strings("sh_binaries")]
        for kind in ("bootclasspath_fragments", "systemserverclasspath_fragments", "java_libs", "filesystems",
                     "compat_configs", "apps", "bpfs", "rros"):
            result += [Dep("content", n) for n in properties.strings(kind)]
        if properties.string("vndk_version"):
            result += self._vndk(module, properties)
        return result

    def _vndk(self, module: TreeModule, properties: Properties) -> List[Dep]:
        version = properties.string("vndk_version")
        result = [Dep("list", f"{name}.libraries.{version}.txt")
                  for name in ("llndk", "vndkcore", "vndkprivate", "vndksp", "vndkproduct")]
        arch = self.first_target(device=True).arch
        for found in self.tree.all_modules():
            name = self.tree.unique_name(found) if found.type == "vndk_prebuilt_shared" else ""
            if not name.endswith(f".vndk.{version}.{arch}"):
                continue
            for target in self._multi_targets(properties, "both"):
                theirs = self.properties(found, target)
                if theirs.bool("enabled", True) and theirs.strings("srcs") and theirs.group("vndk").bool("enabled"):
                    result.append(Dep("vndk", name, "shared", version, target=target))
        return result

    def _filesystem(self, module, properties, variant) -> List[Dep]:
        properties = self._packaging(module, variant.target)
        partitions = properties.group("android_filesystem_deps")
        result = [Dep("partition", partitions.string(p)) for p in ("system", "system_ext", "product")]
        result += [Dep("partition", n) for n in properties.strings("include_files_of")
                   + _names(properties, "prebuilt_module_name")]
        result += [Dep("source", n.lstrip(":").partition("{")[0]) for n in properties.group("fsverity").strings("libs")]
        if self._in_product(module) and properties.string("partition_type") in ("vendor", "product"):
            result += self._overlays(properties)
        return result + self._filesystem_deps(properties)

    def _filesystem_deps(self, properties: Properties) -> List[Dep]:
        result: List[Dep] = []
        multilib = properties.group("multilib")
        targets = self._multi_targets(properties, COMMON)
        for index, target in enumerate([common(targets[0])] + targets if targets else []):
            if target.arch == COMMON:
                groups = [multilib.group(COMMON)]
            else:
                groups = [multilib.group("lib64" if target.is_64_bit else "lib32"), multilib.group("both"),
                          multilib.group("prefer32"), properties.group("arch").group(target.arch)]
                groups += [properties] if index == 1 else []
            overridden = {n for g in groups for n in g.strings("overridden_deps")}
            names = [n for g in groups for p in ("deps", "high_priority_deps") for n in g.strings(p)]
            result += [Dep("file", n, target=target) for n in names if n not in overridden]
            result += [Dep("overridden file", n, target=target) for n in overridden]
        return result

    def _overlays(self, properties: Properties) -> List[Dep]:
        """The overlays made for the apps on an image and those under it: see addAutogeneratedRroDeps()."""
        partition = properties.string("partition_type")
        suffixes = [f"__auto_generated_rro_{partition}"]
        if partition == "product":
            suffixes.append("__auto_generated_characteristics_rro")
        installed = self._installed(properties)
        target = self.first_target(device=True)
        return [Dep("overlay", f"//{m.namespace}:{m.name}", target=target) for m in self.tree.all_modules()
                if m.name.endswith(tuple(suffixes)) and m.name.partition("__")[0] in installed]

    def _installed(self, properties: Properties) -> Set[str]:
        """The names of what an image needs to be installed, directly or indirectly."""
        partitions = properties.group("android_filesystem_deps")
        todo = [("", partitions.string(p)) for p in ("system", "system_ext", "product")]
        todo += [("", d.name) for d in self._filesystem_deps(properties) if d.kind == "file"]
        found: Set[str] = set()
        target = self.common_target(device=True)
        while todo:
            namespace, name = todo.pop()
            module = self.tree.find(name, namespace) if name else None
            if module is None or module.name in found:
                continue
            found.add(module.name)
            if module.type in FILESYSTEM_TYPES:
                needed = [d.name for d in self._filesystem_deps(self._packaging(module, target)) if d.kind == "file"]
            else:
                needed = self.properties(module, target).strings("required")
            todo += [(module.namespace, n) for n in needed]
        return found

    @staticmethod
    def _in_product(module: TreeModule) -> bool:
        return module.path == PRODUCT_DIRECTORY or module.name == "aosp_shared_system_image"

    @staticmethod
    def _super_image(module, properties, variant) -> List[Dep]:
        return [Dep("partition", properties.string(n)) for n in properties.names() if n.endswith("_partition")]

    def _device(self, module, properties, variant) -> List[Dep]:
        names = [n for p in properties.names() if p.endswith("_partition_name") for n in _names(properties, p)]
        names += properties.strings("vbmeta_partitions") + properties.strings("custom_partitions")
        names += [properties.string("android_info"), properties.group("pvmfw").string("binary_name")]
        names += ["system-build.prop", "file_contexts_bin_gen", "plat_property_contexts", "passwd_system"]
        for partition in ("system_ext", "vendor", "odm", "product"):
            names += [f"passwd_{partition}", f"{partition}_property_contexts"]
        return [Dep("partition", n) for n in names] + [
            Dep("shared", "liblz4", "shared", target=self.first_target(device=False))]

    # ---- Variants ----------------------------------------------------------------------

    def resolve(self, module: TreeModule, variant: CcVariant, dep: Dep) -> Tuple[Optional[TreeModule], CcVariant]:
        if module.type in CC_TYPES | RUST_TYPES | JAVA_TYPES | {"ndk_library"}:
            return super().resolve(module, variant, dep)
        found = self.find(dep.name, module)
        if found is None:
            return None, variant
        if not variant.target.os and dep.target is None:
            # Something that is the same for all architectures takes the first variant there is
            dep = replace(dep, target=self._any_target(found))
        native = found.type in CC_TYPES | RUST_TYPES
        if native and dep.kind == "file" and found.type in RUST_TYPES:
            kinds = self.library_kinds(found, self.properties(found, dep.target), CcVariant(dep.target))
            if "shared" in kinds:
                dep = replace(dep, link="shared")
            elif "dylib" in kinds:
                dep = replace(dep, rust="dylib")
        elif dep.kind in ("file", "whole static") and found.type in DENYLISTS:
            return found, CcVariant(dep.target or variant.target, link=DENYLISTS[found.type])
        found, result = super().resolve(module, variant, dep)
        if dep.kind == "llndk":
            result = replace(result, image="vendor", cfi=False)
        elif dep.kind == "vndk":
            result = CcVariant(dep.target, f"vendor.{dep.version}", dep.link)
        if native and dep.kind == "source" and variant.apex:
            result = replace(result, apex=self.shared_apex_variation(module, variant.apex))
        if dep.kind == "content" and module.type in APEX_TYPES:
            if native:
                result = replace(result, apex=self.shared_apex_variation(module, module.name))
        return found, result

    def _any_target(self, found: TreeModule) -> Target:
        kind = MODULE_TYPES.get(found.type)
        device = kind is None or kind.device
        return self.common_target(device) if kind and kind.multilib == COMMON else self.first_target(device)


def _names(properties: Properties, name: str) -> List[str]:
    """A property that is a name or a list of them."""
    single = properties.string(name)
    return [single] if single else properties.strings(name)
