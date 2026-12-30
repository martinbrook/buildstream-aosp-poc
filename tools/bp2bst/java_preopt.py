"""Ahead-of-time compilation of apps and Java libraries for the device: the package dexpreopt of Soong.

The boot image has the compiled classes of the boot class path, and its extension "mainline" those that are in an APEX.
What is compiled for apps and for the other libraries depends on both.
"""

import functools
import json
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, List, Optional, Set, Tuple

from .cc_actions import unique
from .cc_deps import CcVariant, Dep
from .cc_flags import shell_escape
from .class_loader import Context
from .generators import HOST_OUT, Unsupported
from .java_deps import TEST_TYPES
from .java_module import JavaInfo, JavaModule
from .tree import TreeModule
from .variants import Target

if TYPE_CHECKING:
    from .java_actions import JavaActions

BIN = f"{HOST_OUT}/bin"
QUIET = 'ANDROID_LOG_TAGS="*:e"'
OPTIONS = "out/soong/dexpreopt"  # options for all calls of dex2oat, in files
KERNEL, COLLECTOR, ASSUMED, PROFILE_CODE = (f"{OPTIONS}/{n}.txt" for n in (
    "kernel_version_for_uffd_gc", "uffd_gc_flag", "assume_value_flags", "allow_profile_code_flag"))
SERVER_JARS = "out/soong/system_server_dexjars"
EMPTY = "out/empty"
FAILURE = """ERROR: Dex2oat failed to compile a boot image.
It is likely that the boot classpath is inconsistent.
Rebuild with ART_BOOT_IMAGE_EXTRA_ARGS="--runtime-arg -verbose:verifier" to see verification errors."""
ANY_VERSION = 10000
# The libraries that apps for earlier versions of Android get without asking for them, by the first version without that
COMPATIBILITY = {"org.apache.http.legacy": 28, "android.hidl.manager-V1.0-java": 29, "android.hidl.base-V1.0-java": 29,
                 "android.test.base": 30, "android.test.mock": 30}


def cat(path: str) -> str:
    return f"$(cat {path})"


def replace_extension(path: str, extension: str) -> str:
    return f"{os.path.splitext(path)[0]}.{extension}"


@dataclass
class BootImage:
    """See bootImageConfig."""

    name: str
    jars: List[Tuple[str, str]]  # with the APEX, or the partition, of each
    names: List[str]  # of the files, one for each jar
    locations: List[str]  # on the device
    arch: str
    compiled: List[str]  # the names of the files that come out, without their endings
    extends: Optional["BootImage"] = None

    @property
    def top(self) -> str:
        return f"out/soong/dexpreopt_{self.arch}"

    @property
    def inputs(self) -> List[str]:
        return [f"{self.top}/dex_{self.name}jars_input/{n}.jar" for n in self.names]

    def directory(self, suffix: str = "", arch: bool = True) -> str:
        return f"{self.top}/dex_{self.name}jars{suffix}/android/system/framework" + f"/{self.arch}" * arch

    @property
    def location(self) -> str:
        """The tools add the name of the architecture themselves."""
        return f"{self.directory(arch=False)}/{self.compiled[0]}.art"

    def files(self, *extensions: str) -> List[str]:
        return [f"{self.directory()}/{n}.{e}" for n in self.compiled for e in extensions]


class Preopt:
    """What all modules have in common."""

    def __init__(self, java: "JavaActions"):
        self.java, self.resolver, self.settings = java, java.resolver, java.settings

    @functools.cached_property
    def target(self) -> Target:
        return next(t for t in self.resolver.targets if t.is_device and not t.native_bridge)

    @functools.cached_property
    def boot(self) -> BootImage:
        return self._image("boot", self.settings.boot_jars)

    @functools.cached_property
    def mainline(self) -> BootImage:
        return self._image("mainline", self.settings.apex_boot_jars, self.boot)

    def _image(self, name: str, jars: List[str], extends: Optional[BootImage] = None) -> BootImage:
        pairs = [(apex, jar) for apex, _, jar in (j.partition(":") for j in jars)]
        places = [self.settings.jar_locations.get(pair, pair) for pair in pairs]
        names = [jar for _, jar in places]
        compiled = [f"boot-{names[0]}"] if extends else ["boot"] + [f"boot-{n}" for n in names[1:]]
        return BootImage(name, pairs, names, [self.location(*p) for p in places], self.target.arch, compiled, extends)

    @staticmethod
    def location(apex: str, jar: str) -> str:
        """Where a jar of the class path is on the device."""
        place = {"platform": "/system/framework", "system_ext": "/system_ext/framework"}.get(apex, f"/apex/{apex}/javalib")
        return f"{place}/{jar}.jar"

    @functools.cached_property
    def server_classpath(self) -> Dict[str, str]:
        """The jars on the class path of the system server, with the APEX of each."""
        return self._by_name(self.settings.system_server_jars + self.settings.apex_system_server_jars)

    @functools.cached_property
    def apex_server_jars(self) -> Dict[str, str]:
        return self._by_name(self.settings.apex_system_server_jars + self.settings.apex_standalone_system_server_jars)

    @functools.cached_property
    def server_jars(self) -> Dict[str, str]:
        """All that the system server loads."""
        return {**self._by_name(self.settings.system_server_jars + self.settings.standalone_system_server_jars),
                **self.apex_server_jars}

    @staticmethod
    def _by_name(jars: List[str]) -> Dict[str, str]:
        return {jar: apex for apex, _, jar in (j.partition(":") for j in jars)}

    @functools.cached_property
    def _images(self) -> List[TreeModule]:
        """The modules for the images of the product."""
        variant, found = CcVariant(self.resolver.common_target(device=True)), {}
        pending = [m for m in self.resolver.tree.all_modules() if m.type == "android_device"]
        while pending:
            module = pending.pop()
            if id(module) in found:
                continue
            found[id(module)] = module
            for dep in self.resolver.deps(module, variant):
                other = self.resolver.resolve(module, variant, dep)[0] if dep.kind == "partition" else None
                pending += [other] if other is not None else []
        return list(found.values())

    @functools.cached_property
    def packages(self) -> Set[str]:
        """What the product names for its images."""
        variant = CcVariant(self.resolver.common_target(device=True))
        return {d.name for m in self._images for d in self.resolver.deps(m, variant)}

    @functools.cached_property
    def kernel(self) -> str:
        variant = CcVariant(self.resolver.common_target(device=True))
        for module in self._images:
            name = self.resolver.properties(module, variant.target).string("kernel_prebuilt")
            if name:
                # Paths in the description of a product start at the top of the tree
                return self.java.flags.expand(module, variant, [name], [])[0].removeprefix(f"{module.path}/")
        raise Unsupported("no kernel")

    def jar_of(self, apex: str, name: str) -> str:
        """The .jar file of a library on a class path, with the variant that is in the APEX."""
        target = self.resolver.common_target(device=True)
        if apex in ("platform", "system_ext"):
            module = self.resolver.tree.find(name)
            if module is None:
                raise Unsupported(f"library {name}")
            return self.java.info(module, CcVariant(target)).dex_jar
        owner = self.resolver.tree.find(apex)
        if owner is None:
            raise Unsupported(f"APEX {apex}")
        own, variant = self.resolver.properties(owner, target), CcVariant(target, apex=apex)
        for fragment in own.strings("bootclasspath_fragments") + own.strings("systemserverclasspath_fragments"):
            module = self.resolver.find(fragment, owner)
            theirs = self.resolver.properties(module, target)
            if name not in theirs.strings("contents") + theirs.strings("standalone_contents"):
                continue
            hidden_api = self.java.info(module, variant).hidden_api
            if hidden_api:
                return hidden_api.encoded[name]
            found, other = self.resolver.resolve(module, variant, Dep("content", name))
            return self.java.info(found, other).dex_jar
        raise Unsupported(f"library {name} in {apex}")

    @functools.cached_property
    def processor(self) -> List[str]:
        # The name of the variant leaves "generic" out, so its last part can be that of the architecture instead
        variant = self.settings.variables.get("Dex2oatTargetCpuVariantRuntime") or "generic"
        return [f"--instruction-set-variant={variant}", "--instruction-set-features=default"]


class BootImages(JavaModule):
    """The module dex_bootjars, which compiles the boot class path. The image to test ART with is left out."""

    def run(self) -> JavaInfo:
        preopt = self.java.preopt
        for image in (preopt.boot, preopt.mainline):
            for (apex, name), output in zip(image.jars, image.inputs):
                self.add("Cp", output, [preopt.jar_of(apex, name)])
        self._compile(preopt.boot, [self._profile(preopt.boot)] + self._apex_profiles())
        self._compile(preopt.mainline, self._apex_profiles())
        for image in (preopt.boot, preopt.mainline):
            self.info.installs += [(p, f"/system/framework/{image.arch}/{os.path.basename(p)}")
                                   for p in image.files("art", "oat")]
            self.info.installs += [(p, f"/system/framework/{os.path.basename(p)}") for p in image.files("vdex")]
        return self.info

    def _existing(self, path: str) -> List[str]:
        return self.flags.glob(path)

    def _apex_profiles(self) -> List[str]:
        """Which classes and methods to compile in the libraries of each APEX."""
        module = self.resolver.find("platform-bootclasspath", self.module)
        variant = CcVariant(self.variant.target)
        fragments = self.java.fragments_of(module, self.resolver.properties(module, variant.target), variant)
        return [f.info.boot_profile for apex, _, f in sorted(fragments, key=lambda f: f[0]) if f.info.boot_profile]

    def _profile(self, image: BootImage) -> str:
        """See bootImageProfileRuleForFramework() and bootFrameworkProfileRule()."""
        jars = [f"--apk={p}" for p in image.inputs] + [f"--dex-location={p}" for p in image.locations]
        sources = unique(self.java.settings.boot_image_profiles
                         + self._existing("frameworks/base/boot/boot-image-profile-extra.txt"))
        text, output = self.out(image.name, "boot-image-profile.txt"), self.out(image.name, "boot.prof")
        command = (f"cat {' '.join(sources)} > {text} && {QUIET} {BIN}/profman --output-profile-type=boot "
                   f"--create-profile-from={text} {' '.join(jars)} --reference-profile-file={output}")
        needed = sources + image.inputs
        if self.java.release_flag("RELEASE_ART_NOPRELOAD_CLASSES_IN_PROFILE"):
            unwanted = "frameworks/base/config/preloaded-classes-denylist"
            command += f" --preloaded-classes-denylist={unwanted} --record-preloaded-classes-denylist"
            needed.append(unwanted)
        self.add(f"bootJarsProfile_{image.name}", [text, output], needed, {"command": command})

        source, framework = "frameworks/base/boot/boot-profile.txt", f"{image.top}/dex_{image.name}jars/boot.bprof"
        self.add("bootFrameworkProfile", framework, [source, *image.inputs], {"command": (
            f"{QUIET} {BIN}/profman --output-profile-type=bprof --create-profile-from={source} {' '.join(jars)} "
            f"--reference-profile-file={framework}")})
        self.info.installs += [(output, "/system/etc/boot-image.prof"), (framework, "/system/etc/boot-image.bprof")]
        return output

    def _compile(self, image: BootImage, profiles: List[str]):
        """See buildBootImageVariant()."""
        settings, base = self.java.settings, image.extends
        symbols, output = image.directory("_unstripped"), image.directory()
        invocation, oat = f"{output}/boot.invocation", f"{output}/boot.oat"
        # Compiled files are named after the first jar, unless it's the primary image
        needed = image.inputs + profiles + [COLLECTOR, PROFILE_CODE, ASSUMED]
        command = [f"{QUIET} {BIN}/dex2oatd --avoid-storing-invocation --write-invocation-to={invocation}",
                   "--runtime-arg -Xms64m --runtime-arg -Xmx512m", *(f"--profile-file={p}" for p in profiles)]
        for path in self._existing("frameworks/base/config/dirty-image-objects"):
            command.append(f"--dirty-image-objects={path}")
            needed.append(path)
        if base:
            command += [f"--runtime-arg -Xbootclasspath:{':'.join(base.inputs + image.inputs)}",
                        f"--runtime-arg -Xbootclasspath-locations:{':'.join(base.locations + image.locations)}",
                        f"--boot-image={base.location}"]
            needed += base.inputs + base.files("art", "oat", "vdex")
        else:
            command.append("--base=0x70000000")
            if not self.java.release_flag("RELEASE_ART_NOPRELOAD_CLASSES_IN_PROFILE"):
                for path in self._existing("frameworks/base/config/preloaded-classes"):
                    command.append(f"--preloaded-classes={path}")
                    needed.append(path)
        command += [f"--dex-file={p}" for p in image.inputs] + [f"--dex-location={p}" for p in image.locations]
        command += [
            "--generate-debug-info --generate-build-id --image-format=lz4hc", f"--oat-symbols={symbols}/boot.oat",
            f"--oat-file={oat}", f"--oat-location={image.directory(arch=False)}/boot.oat", f"--image={output}/boot.art",
            f"--instruction-set={image.arch} --android-root={EMPTY} --no-inline-from=core-oj.jar --force-determinism",
            "--abort-on-hard-verifier-error --strip --compiler-filter=speed-profile", *["--single-image"] * bool(base),
            *self.java.preopt.processor, cat(COLLECTOR), cat(PROFILE_CODE), settings.boot_image_flags, cat(ASSUMED),
            f"|| ( echo {shell_escape(FAILURE)} ; false )"]
        outs = image.files("art", "oat", "vdex") + [f"{symbols}/{n}.oat" for n in image.compiled] + [invocation]
        self.add(f"{image.name}JarsDexpreopt_android", outs, needed, {"command": (
            f"mkdir -p {symbols} {EMPTY} && {' '.join(c for c in command if c)}")})


def context_flag(contexts: Dict[int, List[Context]], module: JavaModule) -> str:
    """The libraries of an app as JSON, for construct_context."""

    def convert(context: Context) -> dict:
        jar = module.java.info(context.module, context.variant).dex_jar
        return {"Name": context.name, "Optional": context.optional,
                "Host": jar or f"implementation-jar-for-{context.name}-is-not-available.jar",
                "Device": device_path(module, context), "Subcontexts": [convert(c) for c in context.libraries]}

    result = {"any" if version == ANY_VERSION else str(version): [convert(c) for c in items]
              for version, items in contexts.items()}
    return shell_escape(json.dumps(result, separators=(",", ":"), sort_keys=False)) if result else "'{}'"


def device_path(module: JavaModule, context: Context) -> str:
    properties = module.resolver.properties(context.module, context.variant.target)
    name = properties.string("stem") or context.module.name
    return f"/{module.java.place(properties)}/framework/{name}.jar"


def flatten(contexts: List[Context]) -> List[Context]:
    return [c for context in contexts for c in [context, *flatten(context.libraries)]]


class Dexpreopt:
    """Compiles one app or library: GenerateDexpreoptRule()."""

    def __init__(self, module: JavaModule, name: str, jar: str, location: str, uncompressed: bool,
                 manifest: str = "", status: str = "", profile: str = ""):
        self.module, self.name, self.jar, self.location = module, name, jar, location
        self.uncompressed, self.manifest, self.status, self.rewritten = uncompressed, manifest, status, profile
        self.java, self.preopt, self.settings = module.java, module.java.preopt, module.java.settings
        self.own = module.properties.group("dex_preopt")
        self.scope = os.path.splitext(os.path.basename(jar))[0]
        self.command: List[str] = []
        self.needed: List[str] = [jar]
        self.outs: List[str] = []

    def out(self, *parts: str) -> str:
        return self.module.out("dexpreopt", self.scope, *parts)

    @property
    def partition(self) -> str:
        """Where the files of a library in an APEX are."""
        same = self.java.release_flag("RELEASE_INSTALL_APEX_SYSTEMSERVER_DEXPREOPT_SAME_PARTITION")
        return self.java.place(self.module.properties) if same else "system"

    @property
    def is_wanted(self) -> bool:
        """See dexpreoptDisabled()."""
        module, name = self.module, self.name
        if module.module.type in TEST_TYPES or not self.own.bool("enabled", True) or not module.is_installable:
            return False
        return bool(module.variant.apex) == (name in self.preopt.apex_server_jars)

    def run(self) -> List[Tuple[str, str]]:
        """Returns the files with their paths on the device."""
        if not self.is_wanted:
            return []
        installs, profile = [], self._profile()
        if profile:
            installs.append((profile, f"{self.location}.prof"))
        if self.name not in {jar.partition(":")[2] for jar in self.settings.boot_jars}:
            installs += self._compile(profile)
        if self.command:
            self.module.add(f"dexpreopt.{self.scope}", self.outs, unique(self.needed), {
                "command": " && ".join(self.command)})
        return installs

    def _profile(self) -> str:
        source = self.rewritten
        if not source and self.own.bool("profile_guided", True) and self.own.string("profile"):
            source, = self.module.files([self.own.string("profile")])
        if not source:
            return ""
        output = self.out("profile.prof")
        self.command.append(f"{QUIET} {BIN}/profman --create-profile-from={source} --output-profile-type=app "
                            f"--apk={self.jar} --dex-location={self.location} --reference-profile-file={output}")
        self.needed.append(source)
        self.outs.append(output)
        return output

    def _compile(self, profile: str) -> List[Tuple[str, str]]:
        """See dexpreoptCommand()."""
        arch, module, preopt = self.preopt.target.arch, self.module, self.preopt
        odex = self.out("oat", arch, "package.odex" if self.location.endswith(".apk") else "javalib.odex")
        symbols, vdex, invocation, art = (replace_extension(odex, e) for e in ("symbols.odex", "vdex", "invocation", "art"))
        self.command += [f"mkdir -p {os.path.dirname(odex)} {EMPTY}", f"rm -f {odex}", f"rm -f {symbols}"]
        if self.name in preopt.server_jars:
            self._server_context()
        else:
            self._context()
        boot, mainline = preopt.boot, preopt.mainline
        jars, locations = boot.inputs + mainline.inputs, boot.locations + mainline.locations
        self.needed += jars + boot.files("art", "oat", "vdex") + mainline.files("art", "oat", "vdex")
        self.needed += [COLLECTOR, ASSUMED, PROFILE_CODE]
        level = self._filter(profile)
        if self.status:
            self.needed.append(self.status)
            level = f"$(if test -s {self.status} ; then echo verify ; else echo {level} ; fi)"
        image = self.own.bool("app_image", bool(profile))
        command = [
            f"{QUIET} {BIN}/dex2oatd --avoid-storing-invocation --write-invocation-to={invocation}",
            "--runtime-arg -Xms64m --runtime-arg -Xmx512m", f"--runtime-arg -Xbootclasspath:{':'.join(jars)}",
            f"--runtime-arg -Xbootclasspath-locations:{':'.join(locations)}",
            "${class_loader_context_arg} ${stored_class_loader_context_arg}",
            f"--boot-image={boot.location}:{mainline.location}", f"--dex-file={self.jar}",
            f"--dex-location={self.location}", f"--oat-file={odex}", f"--android-root={EMPTY}",
            f"--instruction-set={arch}", *preopt.processor, f"--oat-symbols={symbols}",
            "--generate-debug-info --strip --generate-build-id --abort-on-hard-verifier-error --force-determinism",
            "--no-inline-from=core-oj.jar", cat(COLLECTOR), *["--copy-dex-files=false"] * self.uncompressed,
            f"--compiler-filter={level}", "--generate-mini-debug-info", "--compilation-reason=prebuilt"]
        self.outs += [odex, vdex, symbols, invocation]
        if image:
            command.append(f"--app-image-file={art} --image-format=lz4 --resolve-startup-const-strings=true")
            self.outs.append(art)
        if profile:
            command.append(f"--profile-file={profile}")
        self.command.append(" ".join(command + [cat(ASSUMED), cat(PROFILE_CODE)]))
        place = self._place(arch)
        return [(path, replace_extension(place, extension)) for path, extension in (
            (odex, "odex"), (vdex, "vdex"), *[(art, "art")] * image)]

    def _place(self, arch: str) -> str:
        """The path on the device, without the right ending. See ToOdexPath() and OdexOnSystemOtherByName()."""
        if self.location.startswith("/apex/"):
            return f"/{self.partition}/framework/oat/{arch}/{self.location[1:].replace('/', '@')}@classes.odex"
        directory, name = os.path.split(self.location)
        path = f"{directory}/oat/{arch}/{name}"
        top = self.location.removeprefix("/system/").lstrip("/")
        other = top.startswith(("app/", "priv-app/")) or top.partition("/")[0] in ("system_ext", "product") and (
            top.partition("/")[2].startswith(("app/", "priv-app/")))
        return f"/system_other{path}" if self.settings.has_system_other and other and self.name not in self.settings.system_server_apps else path

    def _filter(self, profile: str) -> str:
        if self.name in self.preopt.server_jars:
            return self.settings.server_compiler_filter or ("speed-profile" if profile else "speed")
        if self.name in self.settings.system_server_apps:
            return "speed"
        return "speed-profile" if profile else self.settings.compiler_filter or "quicken"

    def _server_context(self):
        """The jars before this one on the class path of the system server."""
        names = list(self.preopt.server_classpath)
        alone = self.name not in self.preopt.server_classpath
        names = names if alone else names[:names.index(self.name)]
        jars = [f"{SERVER_JARS}/{n}.jar" for n in names]
        places = [self.preopt.location(self.preopt.server_classpath[n], n) for n in names]
        start = "PCL[];" * alone
        self.command.append(f'class_loader_context_arg=--class-loader-context="{start}PCL[{":".join(jars)}]" '
                            f'stored_class_loader_context_arg=--stored-class-loader-context="{start}PCL[{":".join(places)}]"')
        self.needed += jars

    def _context(self):
        module = self.module
        if self.manifest:
            self.command.append(f'target_sdk_version="$( {BIN}/manifest_check --extract-target-sdk-version '
                                f'{self.manifest} --aapt {BIN}/aapt2 )"')
            self.needed.append(self.manifest)
        else:
            self.command.append(f"target_sdk_version={ANY_VERSION}")
        contexts, left_out = self._contexts()
        used = [c for items in contexts.values() for c in flatten(items)]
        # Soong lists the packages before it leaves out libraries
        names = sorted({c.name for c in used + flatten(left_out)})
        packages = module.write(self.out("product_packages.txt"),
                                "\n".join(n for n in names if n in self.preopt.packages))
        self.needed += [packages] + [module.java.info(c.module, c.variant).dex_jar for c in used]
        self.command.append(
            f'eval "$( {BIN}/construct_context --target-sdk-version ${{target_sdk_version}} '
            f'--context-json={context_flag(contexts, module)} --product-packages={packages} )"')

    def _contexts(self) -> Tuple[Dict[int, List[Context]], List[Context]]:
        """The libraries by the version of Android, and those left out.

        See classLoaderContextForUsesLibDeps() and fixClassLoaderContext().
        """
        module, result, left_out = self.module, {}, []
        always = module.java.contexts.of(module.module, module.variant)
        names = {c.name for c in always}
        for dep in module.resolver.deps(module.module, module.variant):
            if dep.kind != "compat library" or dep.name in module.java.boot_jars:
                continue
            found, variant = module.resolver.resolve(module.module, module.variant, dep)
            if found is None:
                continue
            items = result.setdefault(COMPATIBILITY[dep.name], [])
            if dep.name in names:
                continue
            needed = dep.name != "android.test.mock" or "android.test.runner" in names
            (items if needed else left_out).append(Context(
                dep.name, COMPATIBILITY[dep.name] != 29, found, variant, module.java.contexts.of(found, variant)))
        result = dict(sorted(result.items()))
        if always:
            result[ANY_VERSION] = always
        return result, left_out
