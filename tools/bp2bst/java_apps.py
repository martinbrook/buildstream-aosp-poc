"""Apps, libraries with Android resources, and overlays: see app.go, aar.go and rro.go in build/soong/java."""

import os
from typing import List, Tuple

from .cc_actions import unique
from .cc_deps import CcVariant
from .cc_flags import shell_escape
from .generators import Unsupported
from .java_compile import Compile
from .java_preopt import Dexpreopt
from .java_module import DepSet, JavaInfo, Proguard
from .java_resources import Node, ResourceModule, Resources
from .rust_deps import RUST_TYPES
from .tree import TreeModule

ABIS = {"x86_64": "x86_64", "x86": "x86", "arm64": "arm64-v8a", "arm": "armeabi-v7a", "riscv64": "riscv64"}


class AndroidLibrary(ResourceModule, Compile):
    """An android_library."""

    is_library = True

    def jar_manifest(self) -> str:
        return ""  # it is that of the app

    def run(self) -> JavaInfo:
        contexts = self.java.contexts.of(self.module, self.variant)
        resources = self.build_resources(contexts=contexts)
        self.extra_classpath = resources.r_jars if self.uses_busybox else []
        self.extra_source_jars = [resources.source_jar] if resources.source_jar else []
        self.r_jar = resources.r_jar
        info = super().run()
        self.add("writeCombinedProguardFlagsFileRule", self.out("export_proguard_flags"), info.proguard.files.to_list())
        archive = self.out(f"{self.module.name}.aar")
        self.add("buildAAR", archive, [], {
            "manifest": resources.manifest, "classesJar": info.output, "rTxt": resources.r_txt,
            "outDir": self.out("aar")}, [resources.manifest, resources.r_txt, info.output])
        info.tagged[".aar"] = [archive]
        info.jni_packages = unique(p for _, _, _, other, _ in self.deps if other for p in other.jni_packages)
        return info

    def dex_rules(self) -> List[str]:
        return super().dex_rules() + [self.info.resources.proguard]


class LibraryImport(ResourceModule):
    """A library with resources that was built elsewhere: see AARImport."""

    is_library = True

    def run(self) -> JavaInfo:
        own, info = self.properties, self.info
        archive = self.files(own.strings("aars"))[0]
        if own.bool("jetifier"):
            archive = self.add("jetifier", self.out("jetifier", f"{self.module.name}.aar"), [archive])
        jar_name, directory = f"{self.module.name}.jar", self.out("aar")
        jar, rules, manifest, r_txt = (
            os.path.join(directory, n) for n in (jar_name, "proguard.txt", "AndroidManifest.xml", "R.txt"))
        assets = self.out("assets.zip")
        self.add("unzipAAR", [jar, rules, manifest, assets, r_txt], [archive], {
            "outDir": directory, "combinedClassesJar": jar, "assetsPackage": assets})
        if own.string("manifest"):
            manifest = self.files([own.string("manifest")])[0]
        info.proguard = self.collect_proguard([rules])
        self._resources(archive, manifest, r_txt, assets)
        self._jars(jar, jar_name)
        if own.bool("extract_jni"):
            for target in self.resolver.app_targets(self.module, own, self.variant):
                if target.arch != "riscv64":
                    abi = ABIS[target.arch]
                    info.jni_packages.append(self.add(
                        "extractJNI", self.out(f"{abi}_jni.zip"), self.files(own.strings("aars")),
                        {"outDir": self.out("aarForJni"), "archString": abi}))
        info.tagged[".aar"] = [archive]
        return info

    def _resources(self, archive: str, manifest: str, r_txt: str, assets: str):
        used, output = self.libraries(), self.out("package-res.apk")
        static = used.static.to_list()
        packages = [node.package for node in static]
        compiled = self.compile_archive(self.out("flat-res", "gen_res.flata"), archive, "res", ["--pseudo-localize"])
        flags = ["--static-lib", "--merge-only", "--auto-add-overlay", "--no-static-lib-packages",
                 f"--manifest {manifest}"] + used.flags + [f"-I {p}" for p in packages]
        rules, _ = self.link(output, flags, [manifest] + used.packages + packages, [], [compiled],
                             [node.assets for node in static if node.assets][::-1])
        r_jar = self.make_r_jar(r_txt, manifest, [])
        self.add("aapt2ExtractExtraPackages", self.out("extra_packages"), [r_jar])
        self.info.local_r_jars = [r_jar]
        self.write(self.out("transitive-res-packages"), "\n".join(p for p in packages if p != output))
        self.info.resources = Resources(
            output, manifest, manifest, r_txt, r_jar, proguard=rules,
            nodes=DepSet([Node(output, manifest, r_txt, r_jar, assets)], [used.static], topological=True),
            manifests=DepSet([manifest], [used.manifests], topological=True))

    def _jars(self, jar: str, name: str):
        info, static = self.info, []
        r8_libs, r8_static = ([], []), ([], [])
        for kind, _, _, other, _ in self.deps:
            if other is None:
                continue
            if kind in ("lib", "uses library", "compat library", "static lib"):
                (r8_static if kind == "static lib" else r8_libs)[0].extend(other.header_jars)
                r8_libs[1].append(other.r8_libs)
                r8_static[1].append(other.r8_static_libs)
            if kind == "static lib":
                static.append(other)
            elif kind == "exported lib":
                info.exported_header_jars += other.local_header_jars + other.exported_header_jars
        info.r8_libs, info.r8_static_libs = DepSet(*r8_libs, last=True), DepSet(*r8_static, last=True)
        info.static_header_jars = info.static_repackaged_header_jars = DepSet(
            [jar], [i.static_header_jars for i in static])
        info.static_jars = DepSet([jar], [i.static_jars for i in static])
        info.static_resource_jars = DepSet((), [i.static_resource_jars for i in static])

        def combined(directory: str, jars: List[str]) -> List[str]:
            return [self.combine(self.out(directory, name), jars)] if len(jars) > 1 else jars

        jars, resources = info.static_jars.to_list(), info.static_resource_jars.to_list()
        info.jars = combined("combined", jars)
        info.resource_jars = combined("res-combined", resources)
        info.jars_with_resources = combined("withres", resources + jars)
        info.header_jars = combined("turbine-combined", info.static_header_jars.to_list())
        info.local_header_jars, info.output = [jar], info.jars_with_resources[0]
        info.is_stub = False


class AppModule(ResourceModule):
    """What apps have in common, also those that are not built from sources."""

    merged_manifest = ""

    @property
    def checks_libraries(self) -> bool:
        return self.properties.bool("enforce_uses_libs", True)

    def preopt(self, jar: str, uncompressed: bool):
        own, name = self.properties, self.file_name
        location = f"/{self.java.place(own)}/{'priv-app' if own.bool('privileged') else 'app'}/{name}/{name}.apk"
        self.info.installs += Dexpreopt(
            self, self.module.name, jar, location, uncompressed, self.merged_manifest,
            self.out("enforce_uses_libraries.status") if self.checks_libraries else "",
            self.rewritten_profile).run()

    def check_manifest(self, manifest: str, output: str = "") -> str:
        """Whether the libraries in a manifest are those that the app is built with: see verifyUsesLibraries().

        This can also be an app with a manifest. Returns a copy of the manifest, if there should be one."""
        status = self.out("enforce_uses_libraries.status")
        contexts = self.java.contexts.of(self.module, self.variant)
        command = [self.tool("manifest_check"), "--enforce-uses-libraries", manifest,
                   f"--enforce-uses-libraries-status {status}", f"--aapt {self.tool('aapt2')}"]
        command += [f"-o {output}"] * bool(output)
        for option, optional in (("--uses-library", False), ("--optional-uses-library", True)):
            command += [f"{option} {c.name}" for c in contexts if c.optional == optional]
        command += [f"--missing-optional-uses-library {n}"
                    for n in self.java.contexts.missing(self.module, self.variant)]
        jars = self.java.settings.boot_jars + self.java.settings.apex_boot_jars
        command += [f"--bootclasspath-libs {jar.partition(':')[2]}" for jar in jars]
        self.add("verify_uses_libraries", [output] * bool(output) + [status], [manifest], {"command": " ".join(command)})
        return output


class App(AppModule, Compile):
    """An android_app, also under the name and with the properties of an override_android_app."""

    default_installable = True

    def jar_manifest(self) -> str:
        return ""

    def run(self) -> JavaInfo:
        own, info, settings, name = self.properties, self.info, self.java.settings, self.module.name
        if self.module.type != "android_app":
            raise Unsupported(self.module.type)
        if own.bool("embed_notices"):
            raise Unsupported("notices in an app")
        self.has_no_code = not self.has_code
        self.uses_platform_api = own.bool("platform_apis") or self.sdk_version[0] == "module-lib"
        embeds = own.bool("use_embedded_native_libs")
        self.embeds_native = embeds and self.effective(self.min_sdk_version) >= 23 or bool(self.variant.apex)
        self.file_name = self.java.override(settings.package_name_overrides, own.string("stem") or self.own_name) \
            or own.string("stem") or self.own_name
        contexts = self.java.contexts.of(self.module, self.variant)
        product = settings.aapt_characteristics not in ("", "default") and not self.has_flag("--product") \
            and not own.bool("generate_product_characteristics_rro")
        extra = self.product_flags(product) + self.package_flags(own.bool("rename_resources_package", True))
        resources = self.build_resources(
            extra, contexts=contexts, final=not (self.shrinks_optimized and self.optimized))
        self.merged_manifest = resources.merged_manifest
        needed = []
        if self.checks_libraries:
            needed.append(self.check_manifest(resources.merged_manifest, self.out("manifest_check", "AndroidManifest.xml")))

        package = resources.package
        if name != "framework-res":
            shrinks = self.shrinks_resources
            if shrinks:
                self.resources_to_shrink = self._convert(f"{package}.proto.apk", package, "proto")
            if self.uses_busybox:
                self.extra_classpath = self.extra_combined = [resources.r_jar]
                self.r_jar = resources.r_jar
            else:
                self.extra_source_jars = [resources.source_jar]
            super().run()
            if shrinks:
                package = self._convert(f"{package}.binary.out.apk", self.out("package-res-shrunken.apk"), "binary")
        embedded = embeds or own.bool("updatable")
        libraries, archives = self._native_libraries(embedded)
        native = self._pack_libraries(libraries, archives) if embedded and (libraries or archives) else ""

        certificate = self.java.override(settings.certificate_overrides, name)
        certificates = self.certificates(f":{certificate}" if certificate else own.string("certificate"),
                                         own.strings("additional_certificates"))
        packages = [(f"{self.file_name}.apk", [info.dex_jar, package, native])]
        packages += [(f"{self.file_name}-pcc.apk", [info.dex_jar, self.pcc_package, native])] * bool(self.pcc_package)
        packages += [(f"{self.file_name}_{suffix}.apk", [path]) for suffix, path in resources.splits]
        signed = []
        for file, inputs in packages:
            unsigned = self.add("MergeZips", self.out(f"{file.removesuffix('.apk')}-unsigned.apk"),
                                [p for p in inputs if p], implicits=needed)
            signed.append(self.sign(self.out(file), unsigned, certificates))
        self._bundle(resources.package, native)
        info.output = signed[0]
        info.tagged.update({
            ".aapt.proguardOptionsFile": [resources.proguard], ".aapt.srcjar": [resources.source_jar],
            ".aapt.jar": [resources.r_jar], ".apk": signed[:1], ".pcc.apk": signed[1:2],
            ".export-package.apk": [resources.package], ".manifest.xml": [resources.manifest]})
        info.proguard = Proguard()  # only libraries pass theirs on
        return info

    @property
    def own_name(self) -> str:
        return self.variant.override or self.module.name

    def _convert(self, output: str, package: str, kind: str) -> str:
        return self.add("aapt2Convert", output, [package], {
            "format": kind, "flags": "--enable-compact-entries --enable-sparse-encoding"})

    def _uncompressed(self) -> bool:
        own, settings = self.properties, self.java.settings
        if own.bool("use_embedded_dex") or own.bool("privileged") and settings.uncompress_privileged_dex:
            return own.bool("uncompress_dex", True)
        return super()._uncompressed()

    def dex_rules(self) -> List[str]:
        rules = self.collect_proguard().files.to_list()
        return rules if self.shrinks_optimized else rules + [self.info.resources.proguard]

    def collect_proguard(self, files=(), included=(), export=False) -> Proguard:
        """Those of the app itself are not among what its libraries need: see proguardBuildActions()."""
        return super().collect_proguard(files if export else (), included if export else (), export)

    # ---- Native code -------------------------------------------------------------

    def _native_libraries(self, recursive: bool) -> Tuple[List[Tuple[str, str]], List[str]]:
        """The libraries with the architecture of each, and archives with others: see collectJniDeps()."""
        found, archives, visited = {}, [], set()

        def visit(module: TreeModule, variant: CcVariant):
            if variant.version or module.type == "ndk_library" or self.resolver.find(f"{module.name}.ndk", module):
                return
            build = self.java.native.build(module, variant)
            path = build.final or build.output
            if path in visited:
                return
            visited.add(path)
            found[path] = variant.target.arch
            if recursive:
                for dep in self.resolver.deps(module, variant):
                    if dep.kind in ("shared", "sanitizer") and dep.link == "shared":
                        other, theirs = self.resolver.resolve(module, variant, dep)
                        if other is not None:  # libraries of other APEXes are not included
                            visit(other, self.flags.stubs_of(module, variant, other, theirs))

        for dep in self.resolver.deps(self.module, self.variant):
            other, variant = self.resolver.resolve(self.module, self.variant, dep)
            if other is None:
                continue
            if dep.kind == "jni" and (other.type.startswith("cc_") or other.type in RUST_TYPES):
                visit(other, variant)
        for _, _, _, info, _ in self.deps:
            archives += info.jni_packages if info else []
        return list(found.items()), unique(archives)

    def _pack_libraries(self, libraries: List[Tuple[str, str]], archives: List[str]) -> str:
        """See TransformJniLibsToJar()."""
        output, stored = self.out("jnilibs.zip"), self.embeds_native
        options = ["-j"] + ["-L", "0"] * stored
        for path, arch in libraries:
            options += ["-P", f"lib/{ABIS[arch]}", "-f", path]
        own = self.out("jniJarOutput.zip") if archives else output
        self.add("zip", own, [], {"jarArgs": " ".join(map(shell_escape, options))}, [p for p, _ in libraries])
        if archives:
            merged = self.add("mergeAssets", self.out("mergeJniJarOutput.zip") if stored else output, [*archives, own])
            if stored:
                self.add("uncompress-embedded-jni-libs", output, [merged])
        return output

    def _bundle(self, package: str, native: str):
        """The app in the form that bundletool takes: see BuildBundleModule()."""
        proto = self._convert(self.out("package-res.pb.apk"), package, "proto")
        parts = [self.add("bundleMungePackage", self.out("bundle", "apk.zip"), [proto])]
        if self.info.dex_jar:
            parts += [self.out("bundle", "dex.zip"), self.out("bundle", "res.zip")]
            self.add("bundleMungeDexJar", parts[1:], [self.info.dex_jar], {"resJar": parts[2]})
        self.add("buildBundleModule", self.out("base.zip"), parts + [native] * bool(native))


class AppImport(AppModule):
    """An android_app_import, which is an app in the source tree: see app_import.go."""

    rewritten_profile = ""
    default_installable = True

    def run(self) -> JavaInfo:
        own, info, name = self.properties, self.info, self.module.name
        for unsupported in ("preprocessed", "extract_apk", "compress_apk", "strip_unused_jni_arch"):
            if own.map.get(unsupported) is not None:
                raise Unsupported(f"android_app_import with {unsupported}")
        if self.java.release_flag("RELEASE_STRIP_UNUSED_JNI_ARCH_BY_DEFAULT"):
            raise Unsupported("android_app_import without unused native code")
        # Its properties for architectures are those for the first one of the device
        source, = self.files([self.resolver.properties(self.module, self.java.preopt.target).string("apk")])
        self.file_name, self.merged_manifest = name, self.out("jnis-uncompressed", f"{name}.apk")
        package = self.add("uncompress-embedded-jni-libs", self.merged_manifest, [source])
        if self.checks_libraries:
            self.check_manifest(source)
        uncompressed = self._uncompressed()
        self.preopt(package, uncompressed)
        if uncompressed:
            package = self.add("uncompress-dex", self.out("dex-uncompressed", f"{name}.apk"), [package])
        file_name = own.string("filename") or f"{name}.apk"
        if own.bool("presigned"):  # keeps its signature. Soong's check that it has one is left out
            info.output = self.add("zipalign", self.out("zip-aligned", file_name), [package])
        else:
            certificates = self.certificates(own.string("certificate"), own.strings("additional_certificates"))
            info.output = self.sign(self.out("signed", file_name), package, certificates)
        info.tagged[".apk"] = [info.output]
        return info

    def _uncompressed(self) -> bool:
        if self.properties.bool("privileged"):
            return self.java.settings.uncompress_privileged_dex
        return super()._uncompressed()


class Overlay(ResourceModule):
    """A runtime_resource_overlay, a package that changes the resources of others."""

    has_no_code = True

    def run(self) -> JavaInfo:
        own, info = self.properties, self.info
        extra = ["--no-resource-deduping", "--no-resource-removal"]
        extra += self.product_flags(bool(self.java.settings.aapt_characteristics) and not self.has_flag("--product"))
        extra += self.package_flags(False)
        for option, name in (("target-package", "target_package_name"), ("category", "category")):
            extra += [f"--rename-overlay-{option} {own.string(name)}"] if own.string(name) else []
        resources = self.build_resources(extra)
        name = self.variant.override or self.module.name
        info.output = self.sign(self.out("signed", f"{name}.apk"), resources.package,
                                self.certificates(own.string("certificate")))
        return info


class AutogeneratedOverlay(ResourceModule):
    """The changes that the product makes to an app, as a package of its own."""

    has_no_code = True

    def run(self) -> JavaInfo:
        info, in_product = self.info, self.properties.bool("product_specific")
        overlays = [d.path for kind, _, _, other, _ in self.deps if kind == "overlaid" and other and other.resources
                    for d in other.resources.overlays.to_list() if d.in_product == in_product]
        if not overlays:
            return info
        manifest = self.add("generate_overlay_manifest", self.gen("AndroidManifest.xml"),
                            self.files([self.properties.string("manifest")]), {
                                "partition": "product" if in_product else "vendor", "priority": str(int(in_product))})
        resources = self.build_resources(
            ["--auto-add-overlay", "--keep-raw-values", "--no-resource-deduping", "--no-resource-removal"],
            manifest=manifest, overlay_dirs=unique(overlays))
        if resources.package:
            info.output = self.sign(
                self.out("signed", f"{self.module.name}.apk"), resources.package, self.certificates(""))
        return info
