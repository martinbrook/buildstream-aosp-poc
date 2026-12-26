"""Android resources: the manifest, the files below res/ and assets/, and the class R.

This follows buildActions() in build/soong/java/aar.go, and aapt2.go.
"""

import functools
import hashlib
import os
import re
from dataclasses import dataclass, field
from typing import Iterable, List, NamedTuple, Optional, Tuple

from .cc_actions import unique
from .class_loader import Context, without
from .generators import HOST_OUT
from .java_module import FUTURE, LAMBDA_STUBS, DepSet, JavaModule, shards

SHARD_SIZE = 100
FLAG = re.compile(r"flag\(!?([a-zA-Z_-]+\.)*[a-zA-Z0-9_-]+\)")
COMPILE_ONLY = ("--legacy", "--png-compression-level")
TEST_KEYS = "build/make/target/product/security"


class Node(NamedTuple):
    """What the resources of one library are in."""

    package: str
    manifest: str
    r_txt: str
    r_jar: str  # empty if there are only sources for the class R
    assets: str


class OverlayDir(NamedTuple):
    path: str
    in_product: bool


@dataclass
class Resources:
    """What others use of the resources of a module: AndroidLibraryDependencyInfo in Soong."""

    package: str = ""
    manifest: str = ""
    merged_manifest: str = ""
    r_txt: str = ""
    r_jar: str = ""
    source_jar: str = ""
    r_jars: List[str] = field(default_factory=list)  # with those of the libraries
    proguard: str = ""
    splits: List[Tuple[str, str]] = field(default_factory=list)
    nodes: DepSet = field(default_factory=lambda: DepSet(topological=True))
    manifests: DepSet = field(default_factory=lambda: DepSet(topological=True))
    overlays: DepSet = field(default_factory=lambda: DepSet(topological=True))


@dataclass
class Libraries:
    """The resources of the modules that one uses: see aaptLibs()."""

    static: DepSet
    shared: DepSet
    overlays: DepSet
    manifests: DepSet
    packages: List[str]

    @property
    def flags(self) -> List[str]:
        return ["--auto-add-overlay"] * bool(self.static.to_list()) + [f"-I {p}" for p in self.packages]


def is_value(path: str) -> bool:
    return os.path.basename(os.path.dirname(path)).startswith("values")


class ResourceModule(JavaModule):
    """A module with Android resources."""

    is_library = False
    has_no_code = False

    # ---- Versions ----------------------------------------------------------------

    def version_string(self, level: str) -> str:
        """A level as a number: see EffectiveVersionString()."""
        if self.effective(level) == FUTURE:
            return self.java.settings.platform_sdk_version_full.partition(".")[0]
        return level

    @property
    def sdk_level(self) -> str:
        """That of the API, for a vendor's module the one that it can rely on."""
        kind, level = self.sdk_version
        return "34" if self.in_vendor and kind in ("public", "system") and level == "current" else level

    # ---- The manifest ------------------------------------------------------------

    def fix_manifest(self, manifest: str, contexts: Optional[List[Context]] = None, pcc: bool = False) -> str:
        """See ManifestFixer()."""
        own, options = self.properties, []
        if pcc:
            return self.add("manifestFixer", self.out("manifest_fixer", "AndroidManifest-pcc.xml"), [manifest],
                            {"args": "--pcc"})
        if self.is_library:
            options.append("--library")
        elif self.effective(self.min_sdk_version) >= 23:
            options.append(f"--extract-native-libs={'false' if self.embeds_native else 'true'}")
        options += ["--uses-non-sdk-api"] * self.uses_platform_api
        options += ["--use-embedded-dex"] * own.bool("use_embedded_dex")
        for option, optional in (("--uses-library", False), ("--optional-uses-library", True)):
            options += [f"{option} {c.name}" for c in contexts or [] if c.optional == optional]
        options += ["--has-no-code"] * self.has_no_code
        if not self.is_library and own.string("logging_parent"):
            options.append(f"--logging-parent {own.string('logging_parent')}")
        placeholder = own.string("replace_max_sdk_version_placeholder")
        options += [
            f"--targetSdkVersion {self.version_string(own.string('target_sdk_version') or self.sdk_version[1])}",
            f"--minSdkVersion {self.version_string(self.min_sdk_version)}",
            f"--replaceMaxSdkVersionPlaceholder {self.version_string(placeholder)}", "--raise-min-sdk-version"]
        if not self.is_library and own.bool("updatable"):
            options.append(f"--override-placeholder-version "
                           f"{self.java.release_flag('RELEASE_DEFAULT_UPDATABLE_MODULE_VERSION')}")
        return self.add("manifestFixer", self.out("manifest_fixer", "AndroidManifest.xml"), [manifest],
                        {"args": " ".join(options)})

    embeds_native = False
    uses_platform_api = False

    def source_manifest(self) -> str:
        own = self.properties
        package = own.string("package_name")
        if self.is_library and package and not own.string("manifest") and not own.strings("additional_manifests"):
            return self.write(self.out("GeneratedManifest.xml"), (
                '<?xml version="1.0" encoding="utf-8"?>\n<!-- Automatically generated by Soong. -->\n'
                '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="' + package + '" />\n'))
        return self.files([own.string("manifest", "AndroidManifest.xml")])[0]

    def merge_manifests(self, manifest: str, others: List[str]) -> str:
        options = ["--remove-tools-declarations"] * (not self.is_library)
        application = self.properties.group("manifest_values").string("applicationId")
        options += [f"--property PACKAGE={application}"] if application else []
        return self.add("manifestMerger", self.out("manifest_merger", "AndroidManifest.xml"), [manifest], {
            "args": " ".join(options), "libs": " ".join(f"--libs {p}" for p in others)}, others)

    # ---- What it uses ------------------------------------------------------------

    def libraries(self) -> Libraries:
        static, shared, overlays, manifests, packages = [], [], [], [], []
        if self.sdk_version[0] != "none" and not self.sdk().from_modules:
            packages += [f"{self.prebuilt_sdk()}/android.jar", LAMBDA_STUBS]
        for kind, _, _, info, _ in self.deps:
            found = info.resources if info else None
            if found is None or not found.package:
                continue
            if kind in ("sdk lib", "lib", "overlaid"):
                shared.append(found.nodes)
            if kind in ("sdk lib", "lib", "overlaid", "framework resources"):
                packages.append(found.package)
            elif kind == "static lib":
                static.append(found.nodes)
                overlays.append(found.overlays)
                manifests.append(found.manifests)
        # Those that come first here have the lowest priority. The order is reversed again later.
        return Libraries(
            *(DepSet((), nodes[::-1], topological=True) for nodes in (static, shared)),
            *(DepSet((), nodes, topological=True) for nodes in (overlays, manifests)), packages)

    def flag_files(self) -> List[str]:
        """The states of the feature flags that resources depend on: see getAconfigFilePaths()."""
        result = []
        for kind, found, _, info, _ in self.deps:
            if kind in ("static lib", "overlaid") and info:
                result += info.flag_files
            elif kind == "aconfig":
                result.append(self.java.aconfig_dump(found))
        return unique(result)

    # ---- Resources ---------------------------------------------------------------

    @functools.cached_property
    def uses_busybox(self) -> bool:
        """Whether a tool of Bazel makes the class R, instead of aapt2 its source."""
        own = self.properties
        return own.bool("use_resource_processor", True) and "--shared-lib" not in own.strings("aaptflags")

    def _optional_dirs(self, name: str, default: str) -> List[str]:
        if self.properties.map.get(name) is not None:  # also an empty list
            return self.directories(self.properties.strings(name))
        path = os.path.normpath(os.path.join(self.module.path, default))
        return [path] if self._below(path) else []

    def _below(self, directory: str) -> List[str]:
        """The resources in a directory, see androidResourceGlobInternal().

        That includes what is in links to directories. Links to files are left out.
        """
        links, result = self.java.settings.links_below(directory), []
        for path in self.flags.glob(f"{directory}/**/*"):
            if path in links:
                result += [path + p.removeprefix(links[path]) for p in self._below(links[path])]
            else:
                result.append(path)
        return result

    def _overlay_dirs(self, directory: str) -> Tuple[List[str], List[OverlayDir]]:
        """Where the product changes resources: in the module itself, or in packages of their own."""
        settings, own, other = self.java.settings, [], []
        enforced = "*" in settings.enforce_rro_targets or self.module.name in settings.enforce_rro_targets
        for path, in_product in self.java.overlays_of(directory):
            if enforced and not path.startswith(tuple(settings.enforce_rro_excluded) or ("//",)):
                other.append(OverlayDir(path, in_product))
            else:
                own.append(path)
        return own, other

    def compile_resources(self, directory: str, flags: List[str], flag_files: List[str]) -> List[str]:
        """See aapt2Compile()."""
        paths, product = self._below(directory), self.properties.string("filter_product")
        if product not in ("", "default"):
            paths = [p for p in paths if is_value(p)]
            flags = [f"--filter-product {product}"] + flags
        flags = flags + [f"--feature-flags @{p}" for p in sorted(set(flag_files))]
        result = []
        for shard in shards(paths, SHARD_SIZE):
            outs = [self._compiled(p) for p in shard]
            self.add("aapt2Compile", outs, shard, {
                "outDir": self.out("aapt2", directory), "cFlags": " ".join(flags)}, flag_files)
            result += outs
        return sorted(result)

    def _compiled(self, path: str) -> str:
        """See pathToAapt2Path()."""
        name, extension = os.path.splitext(os.path.basename(path))
        if is_value(path):
            extension = ".arsc"
        directory, last = os.path.split(os.path.dirname(path))
        flag = ""
        if FLAG.search(last):
            flag = "." + last.removeprefix("flag")
            directory, last = os.path.split(directory)
        elif FLAG.search(os.path.basename(directory)):
            directory, flag = os.path.split(directory)
            flag = "." + flag.removeprefix("flag")
        return self.out("aapt2", directory, f"{last}_{name}{flag}{extension}.flat")

    def compile_archive(self, output: str, archive: str, prefix: str, flags: List[str]) -> str:
        return self.add("aapt2CompileZip", output, [archive], {
            "cFlags": " ".join(flags), "resZipDir": self.out("aapt2", "reszip", os.path.basename(output)),
            "zipSyncFlags": f"--zip-prefix {prefix}" if prefix else ""})

    def _asset_flags(self, implicit: bool) -> Tuple[List[str], List[str]]:
        """The options for files that apps read by name, and these files."""
        own = self.properties
        flags, needed, digest = [], [], hashlib.sha256()
        for directory in self._optional_dirs("asset_dirs", "assets") if implicit else self.directories(
                own.strings("asset_dirs")):
            paths = self._below(directory)
            if paths:
                flags.append(f"-A {directory}")
                needed += paths
                digest.update("".join(paths).encode())
        if own.bool("embed_notices"):
            flags.append(f"-A {self.out('NOTICE')}")
            needed.append(self.out("NOTICE", "NOTICE.html.gz"))
        assets = self.files(own.strings("assets"))
        if assets:
            directory = self.out("tmp_asset_dir")
            outs = [os.path.join(directory, p.relative) for p in assets]
            self.add("tmp_asset_dir", outs, assets, {"command": " && ".join(
                [f"rm -rf {directory} && mkdir -p {directory}"]
                + [c for p, o in zip(assets, outs) for c in (f"mkdir -p {os.path.dirname(o)}", f"cp {p} {o}")])})
            flags.append(f"-A {directory}")
            needed += outs
        return flags + [f"$(: {digest.hexdigest()})"], needed

    def link_flags(self, assets: bool) -> Tuple[List[str], List[str], List[str]]:
        """See aapt2Flags(): the options for compiling and for linking, and files for the latter."""
        own, settings = self.properties, self.java.settings
        given = own.strings("aaptflags")
        flags = given + ["--enable-compact-entries", "--enable-sparse-encoding"]
        flags += ["--no-compress-fonts"] * bool(self.java.release_flag("RELEASE_SOONG_UNCOMPRESSED_FONTS"))
        more, needed = self._asset_flags(assets)
        flags += more
        level = self.version_string(self.sdk_level if self.min_sdk_version in ("", "current") else self.min_sdk_version)
        flags += [f"--min-sdk-version {level}", f"--target-sdk-version {level}"]
        if not any(f.startswith("--version-code") for f in given):
            flags.append(f"--version-code {settings.platform_sdk_version_full.partition('.')[0]}")
        if not any(f.startswith("--version-name") for f in given):
            name = settings.platform_version_name if self.module.name == "framework-res" else settings.apps_version_name
            flags.append(f"--version-name {name}")
        return ([f for f in flags if f.startswith(COMPILE_ONLY)] + ["--pseudo-localize"],
                [f for f in flags if not f.startswith(COMPILE_ONLY)], needed)

    def link(self, output: str, flags: List[str], needed: List[str], compiled: List[str], overlays: List[str],
             assets: Iterable[str] = (), flag_files: Iterable[str] = (), splits: Iterable[str] = (),
             variant: str = "", emit_ids: bool = False) -> Tuple[str, str]:
        """See aapt2Link(). Returns the rules for R8 and the list of all resources."""
        name = os.path.basename(output)
        prefix = "" if name == "package-res.apk" else f"{name}_"
        options, needed = [], list(needed)
        for option, paths, kind in (("", compiled, "res"), ("-R ", overlays, "overlay")):
            if paths:
                listing = self.write(self.out("aapt2", f"{prefix}{kind}.list"), "\n".join(paths))
                options.append(f"{option}@{listing}")
                needed += paths + [listing]
        for path in flag_files:
            options.append(f"--feature-flags @{path}")
            needed.append(path)
        rules, r_txt = self.gen(f"proguard{variant}.options"), self.out(f"R{variant}.txt")
        outs, assets = [output, *splits, rules, r_txt], list(assets)
        if assets:
            outs[0] = self.out("aapt2", name)
            self.add("mergeAssets", output, [outs[0], *assets])
        values = {"flags": " ".join(flags), "inFlags": " ".join(options), "proguardOptions": rules, "rTxt": r_txt}
        if emit_ids:
            outs.append(self.out("res-ids.txt"))
            values["flags"] += f" --emit-ids {outs[-1]}"
            self.info.tagged[".res-ids.txt"] = [outs[-1]]
        rule = "aapt2Link"
        if not self.uses_busybox and not variant:
            rule, values["aapt2GenJar"] = "aapt2LinkAndGen", self.gen("android", "R.srcjar")
            values["aapt2GenDir"] = self.gen("aapt2", "R")
            outs.append(values["aapt2GenJar"])
        self.add(rule, outs, [], values, needed)
        return rules, r_txt

    def make_r_jar(self, r_txt: str, manifest: str, nodes: List[Node], final: bool = True) -> str:
        """See resourceProcessorBusyBoxGenerateBinaryR()."""
        options, needed = [], []
        if self.is_library:
            options.append("--finalFields=false")
        else:
            for node in nodes:
                options.append(f"--library={node.r_txt},{node.manifest}")
                needed += [node.r_txt, node.manifest]
            options += ["--finalFields=false"] * (not final)
        flags = " ".join(self.properties.strings("aaptflags")).split()
        options += [f"--packageForR {flags[i + 1]}" for i, f in enumerate(flags) if f == "--custom-package"]
        return self.add("resourceProcessorBusyBox", self.out("busybox", "R.jar"), [], {
            "rTxt": r_txt, "manifest": manifest, "args": " ".join(options)}, needed + [r_txt, manifest])

    def build_resources(
            self, extra: Iterable[str] = (), manifest: str = "", contexts: Optional[List[Context]] = None,
            overlay_dirs: Optional[List[str]] = None, final: bool = True) -> Resources:
        """See buildActions(). For a package with only the changes of a product, "overlay_dirs" has these."""
        own, result, used = self.properties, Resources(), self.libraries()
        self.info.resources = result
        self.info.flag_files = flag_files = self.flag_files()
        contexts = None if contexts is None else without(contexts, own.strings("exclude_uses_libs"))
        fixed = self.fix_manifest(manifest or self.source_manifest(), contexts)
        static, shared = used.static.to_list(), used.shared.to_list()
        more_manifests = self.files(own.strings("additional_manifests"))
        others = more_manifests + used.manifests.to_list()
        merged = self.merge_manifests(fixed, others) if others and not own.bool("dont_merge_manifests") else fixed
        result.merged_manifest = merged
        result.manifest = fixed if self.is_library else merged

        compile_flags, flags, needed = self.link_flags(overlay_dirs is None)
        packages = [node.package for node in static]
        has_assets = any(f.startswith("-A ") for f in flags)
        flags += used.flags + list(extra)
        needed += used.packages + packages
        flags += ["--static-lib"] * self.is_library + ["--non-final-ids"] * (not final) + ["--no-static-lib-packages"]
        flags += ["--merge-only"] * self.is_library

        directories = self._optional_dirs("resource_dirs", "res")
        groups = [self.compile_resources(d, compile_flags, flag_files) for d in directories]
        overlays, own_overlays = [], []
        for directory in directories:
            inside, outside = self._overlay_dirs(directory)
            own_overlays += inside
            overlays += outside
        result.overlays = DepSet(overlays, [used.overlays], topological=True)
        groups += [[self.compile_archive(self.out(f"reszip.{i}.flata"), p, "", compile_flags)]
                   for i, p in enumerate(self.files(own.strings("resource_zips")))]

        compiled, changes, r_jars = [], [], []
        if self.is_library and self.uses_busybox:
            r_jars = [node.r_jar for node in shared if node.r_jar] + [node.r_jar for node in static if node.r_jar]
            flags += [f"-I {p}" for p in packages]
        else:
            changes += packages[::-1]
        if packages:
            changes += [p for group in groups for p in group]
        elif self.is_library:
            compiled = [p for group in groups for p in group]
        else:
            compiled = [p for group in groups[:1] for p in group]
            changes += [p for group in groups[1:] for p in group]
        output, assets = self.out("package-res.apk"), []
        if overlay_dirs is not None:
            compiled, changes = [], []
            for index, directory in enumerate(overlay_dirs):
                (changes if index else compiled).extend(self.compile_resources(directory, compile_flags, flag_files))
            if not compiled:
                return result
        else:
            for directory in own_overlays:
                changes += self.compile_resources(directory, compile_flags, flag_files)
            if not self.is_library:
                assets = [node.assets for node in static if node.assets][::-1]
        for name in own.strings("package_splits"):
            result.splits.append((name.replace(",", "_"), self.out(f"package_{name.replace(',', '_')}.apk")))
            flags.append(f"--split {result.splits[-1][1]}:{name}")
        result.proguard, result.r_txt = self.link(
            output, flags + [f"--manifest {result.manifest}"], [result.manifest] + needed, compiled, changes, assets,
            flag_files, [path for _, path in result.splits], emit_ids=own.bool("emit_res_ids"))
        result.package = output
        if own.bool("create_pcc_variant"):
            pcc = self.fix_manifest(merged, pcc=True)
            self.pcc_package = self.out("package-res-pcc.apk")
            self.link(self.pcc_package, flags + [f"--manifest {pcc}"], [pcc] + needed, compiled, changes, assets,
                      flag_files, variant="-pcc")
        archive = self.add("extractAssets", self.out("assets.zip"), [output]) if has_assets else ""
        if self.uses_busybox:
            result.r_jar = self.make_r_jar(result.r_txt, merged, static, final)
            r_jars.append(result.r_jar)
        else:
            result.source_jar = self.gen("android", "R.srcjar")
        self.add("aapt2ExtractExtraPackages", self.out("extra_packages"), [result.r_jar or result.source_jar])
        self.write(self.out("transitive-res-packages"), "\n".join(p for p in packages if p != output))
        result.r_jars = r_jars[::-1]
        result.nodes = DepSet([Node(output, result.manifest, result.r_txt, result.r_jar, archive)], [used.static],
                              topological=True)
        result.manifests = DepSet([result.manifest] + more_manifests, [used.manifests], topological=True)
        return result

    pcc_package = ""

    # ---- Signing -----------------------------------------------------------------

    def certificates(self, name: str, additional: Iterable[str] = ()) -> List[str]:
        """The certificates and keys that an app is signed with, the main one first."""
        result = []
        for label in [name, *additional]:
            if label.startswith((":", "//")):
                module = self.resolver.find(label.removeprefix(":"), self.module)
                own = self.resolver.properties(module, self.variant.target)
                base = os.path.join(module.path, own.string("certificate"))
            else:
                default = self.java.settings.app_certificate or f"{TEST_KEYS}/testkey"
                base = os.path.join(os.path.dirname(default), label) if label else default
            result += [f"{base}.x509.pem", f"{base}.pk8"]
        return result

    def sign(self, output: str, unsigned: str, certificates: List[str]) -> str:
        """See SignAppPackage()."""
        own, outs, options, needed = self.properties, [output], [], list(certificates)
        if own.bool("v4_signature") and self.module.type != "runtime_resource_overlay":
            outs.append(f"{output}.idsig")
            options.append("--enable-v4")
        lineage = self.files([own.string("lineage")]) if own.string("lineage") else []
        for path in lineage:
            options.append(f"--lineage {path}")
            needed.append(path)
        if own.string("rotationMinSdkVersion"):
            options.append(f"--rotation-min-sdk-version {own.string('rotationMinSdkVersion')}")
        options += ["--disable-v1"] * (self.effective(self.min_sdk_version) >= 24)
        return self.add("signapk", outs, [unsigned], {
            "certificates": " ".join(certificates), "flags": " ".join(options)}, needed)

    def product_flags(self, characteristics: bool = True) -> List[str]:
        """Which resources a product keeps."""
        settings, own = self.java.settings, self.properties
        result = [f"--product {settings.aapt_characteristics}"] * characteristics
        if not own.bool("aapt_include_all_resources"):
            result += [f"-c {c}" for c in settings.aapt_config]
            if settings.aapt_preferred_config:
                result.append(f"--preferred-density {settings.aapt_preferred_config}")
        return result

    def has_flag(self, prefix: str) -> bool:
        return any(f.startswith(prefix) for f in self.properties.strings("aaptflags"))

    def package_flags(self, rename_resources: bool) -> List[str]:
        """Gives the app the name that the product or the module wants."""
        name = self.java.override(self.java.settings.manifest_package_names, self.module.name) \
            or self.properties.string("package_name")
        if not name:
            return []
        return [f"--rename-manifest-package {name}"] + [f"--rename-resources-package {name}"] * rename_resources

    @staticmethod
    def tool(name: str) -> str:
        return f"{HOST_OUT}/bin/{name}"
