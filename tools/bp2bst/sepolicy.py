"""The SELinux policy, and the lists with the labels of files, properties and services.

This follows system/sepolicy/build/soong.
"""

import os
from typing import Dict, List, Optional

from .cc_actions import unique
from .cc_deps import CcVariant
from .cc_flags import CcFlags, Source, shell_escape
from .generators import BUILD_TOOLS, HOST_OUT, Recipe, Step, Unsupported
from .java_actions import JavaActions
from .properties import Properties
from .tree import TreeModule

BIN = f"{HOST_OUT}/bin"
MLS_CATEGORIES = 1024
POLICY_VERSION = 30
# checkpolicy needs its input in this order
CONF_ORDER = [
    "flagging_macros", "security_classes", "initial_sids", "access_vectors", "global_macros", "neverallow_macros",
    "mls_macros", "mls_decl", "mls", "policy_capabilities", "te_macros", "ioctl_defines", "ioctl_macros",
    "nlmsg_defines", "nlmsg_macros", "attributes", "roles_decl", "roles", "users", "initial_sid_contexts", "fs_use",
    "genfs_contexts", "port_contexts"]
PLATFORM_KEYS = ["platform", "sdk_sandbox", "media", "networkstack", "shared", "testkey", "bluetooth", "nfc"]
PROPERTY_PREFIXES = [
    "ctl.odm.", "ctl.vendor.", "ctl.start$odm.", "ctl.start$vendor.", "ctl.stop$odm.", "ctl.stop$vendor.",
    "init.svc.odm.", "init.svc.vendor.", "ro.boot.", "ro.hardware.", "ro.odm.", "ro.vendor.", "odm.", "persist.odm.",
    "persist.vendor.", "vendor."]
# Whether comments are removed by default
CONTEXTS_TYPES = {
    "file_contexts": True, "hwservice_contexts": True, "service_contexts": True, "property_contexts": False,
    "keystore2_key_contexts": False, "seapp_contexts": False, "vndservice_contexts": False,
    "tee_service_contexts": False}
# The program that checks the lists, with its options
TEST_TYPES = {
    "file_contexts_test": "checkfc", "property_contexts_test": "property_info_checker",
    "service_contexts_test": "checkfc -s", "hwservice_contexts_test": "checkfc -e -l",
    "vndservice_contexts_test": "checkfc -e -v"}
POLICY_TYPES = {
    "se_build_files", "se_policy_conf", "se_policy_cil", "se_policy_binary", "se_versioned_policy", "se_compat_cil",
    "se_cil_compat_map", "se_bug_map", "sepolicy_vers", "mac_permissions", "se_neverallow_test", "se_compat_test",
    *CONTEXTS_TYPES, *TEST_TYPES}


def conf_order(path: str) -> int:
    name = os.path.basename(path)
    name = "attributes" if name.endswith(".te") else name
    return CONF_ORDER.index(name) if name in CONF_ORDER else len(CONF_ORDER)


def secilc(sources: List[str], options: str) -> str:
    return f"{BIN}/secilc -m -M true -G {options}-c {POLICY_VERSION} {' '.join(sources)}"


class SePolicy:
    def __init__(self, flags: CcFlags, tool):
        self.flags, self.resolver, self._tool = flags, flags.resolver, tool
        self.settings = flags.resolver.settings
        self.variables = self.settings.variables
        flags.file_types.update(dict.fromkeys(POLICY_TYPES, self.outputs))

    # ---- Names -------------------------------------------------------------------

    def _properties(self, module: TreeModule, variant: CcVariant) -> Properties:
        return self.resolver.properties(module, variant.target)

    def _place(self, module: TreeModule, variant: CcVariant, *parts: str) -> str:
        """See pathForModuleOut() in selinux.go."""
        own = self._properties(module, variant)
        platform = JavaActions.partition(own) == "system" and not self._in_root(own, variant)
        return self.flags.out_dir(module, variant, *([] if platform else [self.variables["DeviceName"]]), *parts)

    @staticmethod
    def _in_root(own: Properties, variant: CcVariant) -> bool:
        return bool(variant.image) or own.bool("recovery") or own.bool("ota_recovery_ramdisk")

    def _version(self, name: str) -> str:
        return {"vendor": self.settings.board_sepolicy_version}.get(name, name)

    def outputs(self, module: TreeModule, variant: CcVariant, tag: str) -> List[Source]:
        own, kind = self._properties(module, variant), module.type
        if kind == "se_build_files":
            return [Source(p, p) for p in self._build_files(own, tag)]
        stem = own.string("stem") or module.name
        if kind in ("se_compat_cil", "se_cil_compat_map") and own.string("version") == self.platform_version:
            return []
        if kind in ("se_compat_cil", "se_bug_map"):
            path = self.flags.gen_dir(module, variant, module.name)
        elif kind == "se_cil_compat_map":
            path = self.flags.gen_dir(module, variant, module.name if self._top_half(module, own) else "bottom_half")
        elif kind == "sepolicy_vers":
            path = self.flags.gen_dir(module, variant, stem)
        elif kind == "mac_permissions":
            path = self.flags.out_dir(module, variant, stem)
        elif kind in TEST_TYPES or kind == "se_neverallow_test":
            path = self._place(module, variant, "timestamp")
        elif kind == "se_compat_test":
            path = self.flags.out_dir(module, variant, "timestamp")
        elif kind == "se_versioned_policy":
            if own.bool("mapping") and not own.string("stem"):
                stem = f"{self._policy_version(own)}.cil"
            path = self._place(module, variant, stem)
        else:
            path = self._place(module, self._core(module, variant), stem)
        return [Source(path, os.path.basename(path))]

    @property
    def platform_version(self) -> str:
        return self.variables["PlatformSepolicyVersion"]

    def _policy_version(self, own: Properties) -> str:
        version = own.string("version") or "current"
        return self.platform_version if version == "current" else self._version(version)

    def _core(self, module: TreeModule, variant: CcVariant) -> CcVariant:
        """Lists in recovery are those of the system, unless they are only for recovery."""
        own = self._properties(module, variant)
        only = own.bool("recovery") or own.bool("ota_recovery_ramdisk")
        return variant if module.type not in CONTEXTS_TYPES or not variant.image or only else CcVariant(variant.target)

    def _build_files(self, own: Properties, tag: str) -> List[str]:
        """The sources of the policy by the part of the system: see build_files.go."""
        version = ""
        part = tag.removeprefix(".")
        for scope in ("public", "private"):
            if f"_{scope}_" in part:
                part, _, version = part.partition(f"_{scope}_")
                part = f"{part}_{scope}"
        prebuilt = f"prebuilts/api/{version}/" if version else ""
        name, _, scope = part.rpartition("_")
        device = self.variables.get
        if part == "reqd_mask" or part == "plat_vendor":
            directories = [f"system/sepolicy/{part.removeprefix('plat_')}"]
        elif name == "plat":
            directories = [f"system/sepolicy/{prebuilt}{scope}"]
        elif part == "vendor":
            directories = device("BoardVendorSepolicyDirs") or []
        elif part == "odm":
            directories = device("BoardOdmSepolicyDirs") or []
        elif version:
            directories = [f"{d}/{prebuilt}{scope}" for d in device(
                {"system_ext": "SystemExtSepolicyPrebuiltApiDirs", "product": "ProductSepolicyPrebuiltApiDirs"}[name]) or []]
        else:
            directories = device({
                "system_ext_public": "SystemExtPublicSepolicyDirs", "system_ext_private": "SystemExtPrivateSepolicyDirs",
                "product_public": "ProductPublicSepolicyDirs", "product_private": "ProductPrivateSepolicyDirs"}[part]) or []
        return [p for name in own.strings("srcs") for d in directories for p in self.settings.files(
            os.path.normpath(os.path.join(d, name)))]

    # ---- Commands ------------------------------------------------------------------

    def _files(self, module: TreeModule, variant: CcVariant, names: List[str]) -> List[str]:
        return self.flags.expand(module, variant, [n for n in names if n], [])

    def _build_flags(self, module: TreeModule, own: Properties) -> str:
        """Those of the release, as macros of m4: see flags.go."""
        names = set()
        for collector in own.strings("build_flags"):
            for other in self.resolver.tree.all_modules():
                if other.type == "se_flags":
                    theirs = self.resolver.properties(other, self.resolver.common_target(device=True))
                    names.update(theirs.strings("flags") if collector in theirs.strings("export_to") else [])
        values = {n: self.resolver.config.release_flags.get(n) for n in sorted(names)}
        return " ".join(f"-D target_flag_{n}={'true' if v is True else v or ''}" for n, v in values.items())

    def _api_level(self, own: Properties) -> str:
        level = own.string("board_api_level") or "current"
        return f"-D target_board_api_level={self.settings.vendor_api_level if level == 'current' else level}"

    def _macros(self, option: str) -> str:
        return " ".join(f"{option}{m}" for m in self.variables.get("BoardSepolicyM4Defs") or [])

    def _conf(self, module: TreeModule, own: Properties, variant: CcVariant, stem: str) -> Step:
        """See transformPolicyToConf()."""
        out, newline = self._place(module, variant, stem), self.flags.out_dir(module, variant, "newline")
        sources = sorted(self._files(module, variant, own.strings("srcs")), key=conf_order)
        recovery = own.bool("target_recovery") or variant.image == "ota_recovery_ramdisk"
        variables = self.variables

        def yes(value) -> str:
            return "true" if value else "false"

        product = self.resolver.config.product_variables
        kind = own.string("build_variant") or (
            "eng" if product.get("eng") else "userdebug" if product.get("debuggable") else "user")
        values = {
            "mls_num_sens": 1, "mls_num_cats": own.integer("mls_cats", MLS_CATEGORIES),
            "target_arch": self.resolver.config.arch,
            "target_with_asan": yes(own.bool("with_asan", "address" in self.settings.sanitize_device)),
            "target_with_dexpreopt": yes(variables.get("WithDexpreopt")),
            "target_with_native_coverage": yes(variables.get("ClangCoverage") or variables.get("GcovCoverage")),
            "target_build_variant": kind, "is_cts": yes(own.bool("cts")), "target_full_treble": yes(not recovery),
            "target_compatible_property": yes(not recovery),
            "target_treble_sysprop_neverallow": yes(
                not recovery and not variables.get("BuildBrokenTrebleSyspropNeverallow")),
            "target_enforce_sysprop_owner": yes(not recovery and not variables.get("BuildBrokenEnforceSyspropOwner")),
            "target_exclude_build_test": yes(own.bool("exclude_build_test")),
            "target_requires_insecure_execmem_for_swiftshader": yes(
                variables.get("RequiresInsecureExecmemForSwiftshader")),
            "target_enforce_debugfs_restriction": yes(variables.get("BuildDebugfsRestrictionsEnabled")),
            "target_recovery": yes(recovery), "target_restricts_ashmem_usage": yes(variables.get("RestrictsAshmemUsage")),
        }
        options = [self._macros("-D "), *(f"-D {n}={v}" for n, v in values.items()), self._api_level(own),
                   self._build_flags(module, own)]
        command = (f"echo > {newline} && {BUILD_TOOLS}/m4 --fatal-warnings {' '.join(filter(None, options))} -s "
                   f"{' '.join(f'{p} {newline}' for p in sources)} > {out}")
        tools = []
        if own.bool("only_neverallow_rules"):
            command += f" && {BIN}/sepolicy_filter_neverallow {out} {out}"
            tools = [self._tool("sepolicy_filter_neverallow", module)]
        return Step(command, [out], sources + self._files(module, variant, own.strings("compile_data")) + tools)

    def _policy_conf(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        return [self._conf(module, own, variant, own.string("stem") or module.name)]

    def _ignores_neverallow(self, own: Properties) -> bool:
        return own.bool("ignore_neverallow", bool(self.resolver.config.product_variables.get("selinux_ignore_neverallows")))

    def _policy_cil(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        """See compileConfToCil()."""
        out, = self.outputs(module, variant, "")
        conf = self._conf(module, own, variant, f"{os.path.basename(out)}.conf")
        rename = own.group("rename_typeattr")
        first = f"{out}.unprocessed" if rename.string("prefix") else out
        filtered = self._files(module, variant, own.strings("filter_out"))
        bases = self._files(module, variant, rename.strings("base_cils"))
        appended = self._files(module, variant, own.strings("append_cils"))
        tools = ["checkpolicy"]
        commands = [f"{BIN}/checkpolicy -C -M -L -c {POLICY_VERSION} -o {first} {conf.outs[0]}"]
        if filtered:
            commands.append(self._filter_out(filtered, out))
            tools.append("build_sepolicy")
        if rename.string("prefix"):
            commands.append(f"{BIN}/rename_base_typeattr --input {first} --output {out} "
                            f"--prefix {rename.string('prefix')} {' '.join(f'--base {p}' for p in bases)}")
            tools.append("rename_base_typeattr")
        if appended:
            commands.append(f"cat {' '.join(appended)} >> {out}")
        if own.bool("secilc_check", True):
            commands.append(secilc([*filtered, *bases, out], "") + " -o /dev/null -f /dev/null -v"
                            + " -N" * self._ignores_neverallow(own))
            tools.append("secilc")
        return [conf, Step(" && ".join(commands), unique([first, out]),
                           [*conf.outs, *filtered, *bases, *appended, *(self._tool(t, module) for t in tools)])]

    @staticmethod
    def _filter_out(paths: List[str], target: str) -> str:
        return f"{BIN}/build_sepolicy filter_out -f {' '.join(paths)} -t {target}"

    def _policy_binary(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        out, = self.outputs(module, variant, "")
        sources = self._files(module, variant, own.strings("srcs"))
        if not self.resolver.config.product_variables.get("debuggable"):
            raise Unsupported("policy for user builds")  # which look for permissive domains
        command = secilc(sources, "-O ") + f" -o {out} -f /dev/null" + " -N" * self._ignores_neverallow(own)
        return [Step(command, [out], sources + [self._tool("secilc", module)])]

    def _versioned_policy(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        out, = self.outputs(module, variant, "")
        base, = self._files(module, variant, [own.string("base")])
        target = self._files(module, variant, [own.string("target_policy")])
        filtered = self._files(module, variant, own.strings("filter_out"))
        others = self._files(module, variant, own.strings("dependent_cils"))
        version = f"{BIN}/version_policy -b {base} -n {self._policy_version(own)}"
        tools = ["version_policy"] + ["build_sepolicy"] * bool(filtered or target) + ["secilc"] * bool(others)
        if own.bool("mapping"):
            commands = [f"{version} -o {out} -m"]
        else:
            mapping, own_policy = f"{out}.mapping.cil", f"{out}.attributized.cil"
            commands = [f"{version} -o {mapping} -m", f"{version} -t {target[0]} -o {own_policy}",
                        self._filter_out([mapping], own_policy), f"cat {mapping} {own_policy} > {out}",
                        f"rm {mapping} {own_policy}"]
        commands += [self._filter_out(filtered, out)] if filtered else []
        commands += [secilc([], "-N ").rstrip() + f" {' '.join(others)} {out} -o /dev/null -f /dev/null -v"] if others else []
        return [Step(" && ".join(commands), [out],
                     [base, *target, *filtered, *others, *(self._tool(t, module) for t in tools)])]

    # ---- Policy of earlier versions --------------------------------------------------

    @staticmethod
    def _cat(sources: List[str], out: str) -> Step:
        return Step(f"cat {' '.join(sources)} > {out}" if sources else f": > {out}", [out], sources)

    def _joined(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        return [self._cat(self._files(module, variant, own.strings("srcs")), out)
                for out in self.outputs(module, variant, "")]

    def _top_half(self, module: TreeModule, own: Properties) -> Optional[TreeModule]:
        """The map for the next version, unless there is none."""
        name = own.string("top_half")
        found = self.resolver.find(name.lstrip(":"), module) if name else None
        return found if found is not None and self.outputs(found, self.flags.device_common, "") else None

    def _compat_map(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        outs = self.outputs(module, variant, "")
        if not outs:
            return []
        bottom, top = self.flags.gen_dir(module, variant, "bottom_half"), self._top_half(module, own)
        steps = [self._cat(self._files(module, variant, own.strings("bottom_half")), bottom)]
        if top:
            theirs, = self.outputs(top, variant, "")
            steps.append(Step(f"{BIN}/combine_maps -t {theirs} -b {bottom} -o {outs[0]}", outs,
                              [theirs, bottom, self._tool("combine_maps", module)]))
        return steps

    def _policy_vers(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        out, = self.outputs(module, variant, "")
        version = {"platform": self.platform_version, "vendor": self.settings.board_sepolicy_version}[own.string("version")]
        return [Step(f"echo {version} > {out}", [out], [])]

    # ---- Labels ----------------------------------------------------------------------

    def _general(self, module: TreeModule, own: Properties, variant: CcVariant) -> Step:
        """See buildGeneralContexts()."""
        place = self._place(module, variant)
        newline, out = f"{place}/newline", f"{place}/{module.name}_m4out"
        sources, tools = self._files(module, variant, own.strings("srcs")), []
        options = " ".join(filter(None, [self._macros("-D"), self._api_level(own), self._build_flags(module, own)]))
        commands = [f"echo > {newline}", f"{BUILD_TOOLS}/m4 --fatal-warnings -s {options} "
                    f"{' '.join(f'{p} {newline}' for p in sources)} > {out}"]
        temporary = [newline]
        if own.bool("remove_comment", CONTEXTS_TYPES[module.type]):
            temporary, before, out = [*temporary, out], out, f"{place}/{module.name}_remove_comment"
            commands.append(f"sed -e 's/#.*$//' -e '/^$/d' {before} > {out}")
        if own.bool("fc_sort"):
            temporary, before, out = [*temporary, out], out, f"{place}/{module.name}_sorted"
            commands.append(f"{BIN}/fc_sort -i {before} -o {out}")
            tools.append(self._tool("fc_sort", module))
        return Step(" && ".join([*commands, f"rm {' '.join(temporary)}"]), [out], sources + tools)

    def _contexts(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        if self._core(module, variant) != variant:
            return []
        steps, place = [self._general(module, own, variant)], self._place(module, variant)
        if module.type == "property_contexts" and JavaActions.partition(own) in ("vendor", "odm"):
            steps.append(self._checked_names(module, steps[-1].outs[0], f"{place}/{module.name}_namespace_checked"))
        if module.type == "seapp_contexts":
            steps.append(self._checked_apps(module, own, variant, steps[-1].outs[0]))
        out, = self.outputs(module, variant, "")
        return steps + [Step(f"cp {steps[-1].outs[0]} {out}", [out], steps[-1].outs)]

    def _checked_names(self, module: TreeModule, source: str, out: str) -> Step:
        """See checkVendorPropertyNamespace()."""
        if int(self.resolver.config.product_variables["shipping_api_level"]) <= 30:
            raise Unsupported("properties of devices from before Android 12")
        options = [f"--allowed-property-prefix {shell_escape(p)}" for p in PROPERTY_PREFIXES]
        options += [f"--allowed-context-prefix {p}_" for p in ("vendor", "odm")]
        options += [] if self.variables.get("BuildBrokenVendorPropertyNamespace") else ["--strict"]
        return Step(f"{BIN}/check_prop_prefix --property-contexts {source} {' '.join(options)} && cp -f {source} {out}",
                    [out], [source, self._tool("check_prop_prefix", module)])

    def _checked_apps(self, module: TreeModule, own: Properties, variant: CcVariant, source: str) -> Step:
        """See buildSeappContexts()."""
        place = self._place(module, variant)
        rules, out = f"{place}/neverallow", f"{place}/checkseapp/{own.string('stem') or module.name}"
        files = self._files(module, variant, own.strings("neverallow_files"))
        policy, = self._files(module, variant, [own.string("sepolicy")])
        options = " ".join(filter(None, [self._macros("-D"), self._build_flags(module, own)]))
        checks_domain = JavaActions.partition(own) in ("vendor", "odm") and self.variables.get("CheckVendorSeappViolations")
        return Step(f"{BUILD_TOOLS}/m4 --fatal-warnings {options} {' '.join(files)} > {rules}.m4out && "
                    f"( grep -ihe '^neverallow' {rules}.m4out > {rules} || true ) && "
                    f"{BIN}/checkseapp -p {policy} -o {out} {source} {rules}{' -c' * bool(checks_domain)} && "
                    f"rm {rules} {rules}.m4out", [out], [source, policy, *files, self._tool("checkseapp", module)])

    def _permissions(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        """The certificates of apps with rights of their own: see mac_permissions.go."""
        out, = self.outputs(module, variant, "")
        keys, sources = (self._files(module, variant, own.strings(n)) for n in ("keys", "srcs"))
        joined = self.flags.gen_dir(module, variant, "mac_perms_keys.tmp")
        default = os.path.dirname(self.settings.app_certificate) or "build/make/target/product/security"
        directories = {
            "DEFAULT_SYSTEM_DEV_CERTIFICATE": default,
            **{f"MAINLINE_{name.upper()}SEPOLICY_DEV_CERTIFICATES": self.variables.get(
                f"Mainline{name.title().rstrip('_')}SepolicyDevCertificates", default).rstrip("/")
               for name in ("", "bluetooth_", "nfc_")}}
        certificates = [p for d in unique(directories.values()) for k in PLATFORM_KEYS
                        for p in self.settings.files(f"{d}/{k}.x509.pe[m]")]
        product = self.resolver.config.product_variables
        kind = "eng" if product.get("eng") else "userdebug" if product.get("debuggable") else "user"
        macros = self._macros("-D")
        return [Step(f"{BUILD_TOOLS}/m4 --fatal-warnings -s {macros} {' '.join(keys)} > {joined} && "
                     f"{' '.join(f'{k}={v}' for k, v in directories.items())} {BIN}/insertkeys -t {kind} {joined} "
                     f"-o {out} {' '.join(sources)}", [joined, out],
                     [*keys, *sources, *certificates, self._tool("insertkeys", module)])]

    # ---- Checks ----------------------------------------------------------------------

    def _contexts_test(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        out, = self.outputs(module, variant, "")
        place, tool = self._place(module, variant), TEST_TYPES[module.type]
        sources = files = self._files(module, variant, own.strings("srcs"))
        policy = self._files(module, variant, [own.string("sepolicy")])
        data = [] if policy else self._files(module, variant, [own.string("test_data")])
        commands = []
        if module.type == "file_contexts_test":
            newline, joined = f"{place}/newline", f"{place}/{module.name}_m4out"
            commands = [f"echo > {newline}", f"{BUILD_TOOLS}/m4 --fatal-warnings -s {self._macros('-D')} "
                        f"{' '.join(f'{p} {newline}' for p in sources)} > {joined}"]
            files = [joined]
            tool += "" if policy else " -t"
        commands.append(f"{BIN}/{tool} {' '.join([*policy, *files, *data])}")
        return [Step(" && ".join([*commands, f"touch {out}"]), [out],
                     [*sources, *policy, *data, self._tool(tool.partition(" ")[0], module)])]

    def _neverallow_test(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        out, = self.outputs(module, variant, "")
        with_test, without = (self.outputs(self.resolver.find(f"{module.name}.{n}.conf", module), variant, "")[0]
                              for n in ("checkpolicy", "sepolicy_analyze"))
        policy = self._place(module, variant, "policy")
        return [Step(f"{BIN}/checkpolicy -M -c {POLICY_VERSION} -o {policy} {with_test}", [policy],
                     [with_test, self._tool("checkpolicy", module)]),
                Step(f"{BIN}/sepolicy-analyze {policy} neverallow -w -f {without} && touch {out}", [out],
                     [policy, without, self._tool("sepolicy-analyze", module)])]

    def _compat_test(self, module: TreeModule, own: Properties, variant: CcVariant) -> List[Step]:
        out, = self.outputs(module, variant, "")
        names = [f"{v}_compat_test" for v in self.settings.sepolicy_compat_versions]
        return [Step(f"touch {out}", [out], [
            p for n in names for p in self.outputs(self.resolver.find(n, module), variant, "")])]

    def recipe(self, module: TreeModule, variant: CcVariant) -> Recipe:
        functions: Dict[str, object] = {
            "se_build_files": lambda *_: [], "se_policy_conf": self._policy_conf, "se_policy_cil": self._policy_cil,
            "se_policy_binary": self._policy_binary, "se_versioned_policy": self._versioned_policy,
            "se_compat_cil": self._joined, "se_bug_map": self._joined, "se_cil_compat_map": self._compat_map,
            "sepolicy_vers": self._policy_vers, "mac_permissions": self._permissions,
            "se_neverallow_test": self._neverallow_test, "se_compat_test": self._compat_test,
            **dict.fromkeys(CONTEXTS_TYPES, self._contexts), **dict.fromkeys(TEST_TYPES, self._contexts_test)}
        return Recipe(functions[module.type](module, self._properties(module, variant), variant))
