"""What Soong runs to build a variant of a Rust module, and for the Rust libraries inside C and C++ modules.

This follows build/soong/rust: compilerFlags() and compile() of each kind of module, depsToPaths() in rust.go and
transformSrctoCrate() in builder.go.
"""

import os
import re
from dataclasses import dataclass, field
from functools import cached_property
from typing import Dict, List, Tuple

from .cc_actions import Action, Build, CcActions, unique
from .cc_deps import CcVariant, _is_llndk
from .cc_flags import CcFlags, Defaults, Source
from .properties import Properties
from .rust_deps import BINARY_TYPES, LIBRARY_TYPES, SOURCE_TYPES, SYSROOT_TYPES
from .soong_flags import go_string_list
from .tree import TreeModule
from .variants import Target

OBJECT_TYPES = {"rust_object", "rust_object_host", "rust_toolchain_object", "rust_toolchain_object_host"}
PREBUILT_TYPES = SYSROOT_TYPES | {"rust_prebuilt_proc_macro"}
# Where the lints are not those of Android itself: see defaultLintSetForPath
LINTS = (("external", "none"), ("hardware", "vendor"), ("prebuilts", "none"), ("vendor/google", "android"),
         ("vendor", "vendor"))
TRIPLES = {
    ("android", "x86_64"): "x86_64-linux-android", ("android", "arm64"): "aarch64-linux-android",
    ("android", "x86"): "i686-linux-android", ("android", "arm"): "armv7-linux-androideabi",
    ("linux_glibc", "x86_64"): "x86_64-unknown-linux-gnu", ("linux_glibc", "x86"): "i686-unknown-linux-gnu",
}
NO_IMAGE = ("", "vendor", "product")


@dataclass
class RustBuild(Build):
    """With what a crate passes on to those that use it."""

    crate: str = ""
    file: str = ""  # what other crates use: the library before its symbols are removed
    link_dirs: List[str] = field(default_factory=list)
    static_libs: List[str] = field(default_factory=list)
    whole_static_libs: List[str] = field(default_factory=list)
    shared_libs: List[str] = field(default_factory=list)
    whole_rust: List["RustBuild"] = field(default_factory=list)  # for users of a dylib
    crate_dirs: List[str] = field(default_factory=list)  # to link this into a C library
    crate_files: List[str] = field(default_factory=list)  # those that it was built with, which rustc reads as well


@dataclass
class RustInputs:
    """The files of the dependencies: PathDeps in rust.go."""

    crates: List[str] = field(default_factory=list)  # options with the names and files
    files: List[str] = field(default_factory=list)
    crate_files: List[str] = field(default_factory=list)
    flags: List[str] = field(default_factory=list)
    link_flags: List[str] = field(default_factory=list)
    static_libs: List[str] = field(default_factory=list)
    whole_static_libs: List[str] = field(default_factory=list)
    shared_libs: List[str] = field(default_factory=list)
    link_dirs: List[str] = field(default_factory=list)
    exported_dirs: List[str] = field(default_factory=list)
    own_dirs: List[str] = field(default_factory=list)  # those of what the crate itself names
    crt_begin: List[str] = field(default_factory=list)
    crt_end: List[str] = field(default_factory=list)
    rust: List[RustBuild] = field(default_factory=list)  # libraries that come with C libraries
    passed_on: List[RustBuild] = field(default_factory=list)
    whole_passed_on: List[RustBuild] = field(default_factory=list)
    generated: List[str] = field(default_factory=list)


def directory_of(path: str) -> str:
    """See linkPathFromFilePath()."""
    return path.split(os.path.basename(path))[0]


class RustDefaults:
    """The options that are in Soong itself, read from its sources."""

    def __init__(self, defaults: Defaults, soong_dir: str):
        self._defaults = defaults
        self._directory = os.path.join(soong_dir, "rust", "config")
        source = self._read("global.go")
        self.version = re.search(r'RustDefaultVersion\s*=\s*"([^"]*)"', source)[1]
        self.edition = re.search(r'DefaultEdition\s*=\s*"([^"]*)"', source)[1]
        self.flags = {name: go_string_list(source, name) for name in (
            "GlobalRustFlags", "LinuxHostGlobalRustFlags", "LinuxHostGlobalLinkFlags", "deviceGlobalRustFlags",
            "deviceGlobalLinkFlags")}
        lints = self._read("lints.go")
        self.lints = {"android": go_string_list(lints, "defaultRustcLints"),
                      "vendor": go_string_list(lints, "defaultRustcVendorLints"),
                      "none": go_string_list(lints, "allowAllLints")}
        self.lints["desktop"] = self.lints["android"]
        self._targets: Dict[Target, Tuple[List[str], List[str]]] = {}

    @property
    def toolchain(self) -> str:
        return f"prebuilts/rust-toolchain/linux-x86/{self.version}"

    def _read(self, name: str) -> str:
        with open(os.path.join(self._directory, name), encoding="utf-8") as f:
            return f.read()

    def target(self, target: Target) -> Tuple[List[str], List[str]]:
        """The options of a toolchain for the compiler and for the linker."""
        if target not in self._targets:
            self._targets[target] = self._device(target) if target.is_device else self._host(target)
        return self._targets[target]

    def _device(self, target: Target) -> Tuple[List[str], List[str]]:
        arch = target.arch
        source = self._read(f"{arch}_device.go")
        prefix = {"arm64": "Arm64", "arm": "Arm"}.get(arch, arch)
        variant = target.arch_variation.partition(f"{arch}_")[2]
        entry = re.search(r'^\t\t"%s":\s*\[\]string\{([^}]*)\}' % re.escape(variant), source, re.MULTILINE)
        compiler = go_string_list(source, f"{prefix}RustFlags") if f"{prefix}RustFlags" in source else []
        compiler += [f for f in re.findall(r'"([^"]*)"', entry[1]) if f] if entry else []
        compiler += self.flags["deviceGlobalRustFlags"]
        linker = []
        for option in self.flags["deviceGlobalLinkFlags"]:
            if option == "${cc_config.DeviceGlobalLdflags}":
                linker += self._defaults.flags["deviceGlobalLdflags"]
            else:
                linker.append(option.replace("${cc_config.ClangBin}", f"{self._defaults.clang_dir}/bin"))
        return compiler, linker + self._defaults.target(target)["ldflags"]

    def _host(self, target: Target) -> Tuple[List[str], List[str]]:
        config = self._defaults
        root = config.glibc_root
        linker = config.host_options("linuxLdflags") + ["-m64" if target.is_64_bit else "-m32"]
        linker += [f.replace("${cc_config.ClangBin}", f"{config.clang_dir}/bin")
                   for f in go_string_list(self._read("x86_linux_host.go"), "LinuxRustLinkFlags")]
        linker += [f"--sysroot {root}/sysroot", "--rtlib=compiler-rt", "-l:libunwind.a",
                   "-Wl,--exclude-libs=libunwind.a"]
        return [f"-L{root}/sysroot/usr/lib"], linker


class Actions(CcActions):
    """Works out what to run for the modules of a tree, in C, C++ and Rust."""

    def __init__(self, flags: CcFlags, soong_dir: str):
        super().__init__(flags)
        self._soong_dir = soong_dir

    @cached_property
    def rust(self) -> RustDefaults:
        return RustDefaults(self.flags.defaults, self._soong_dir)

    # ---- Modules -------------------------------------------------------------

    def _rust_build(self, module: TreeModule, variant: CcVariant) -> RustBuild:
        properties = self.resolver.properties(module, variant.target)
        own = self.resolver._for_variant(module, properties, variant)
        build = RustBuild(crate=own.string("crate_name"))
        if module.type in PREBUILT_TYPES:
            return self._rust_prebuilt(module, own, variant, build)
        if variant.rust == "source":
            return build
        inputs = self._rust_inputs(module, properties, variant)
        kind = self._crate_type(module, variant)
        name = self._rust_name(module, own, kind)
        output = self.flags.out_dir(module, variant, name)
        build.output = build.file = build.final = output
        if kind not in ("rlib", "proc-macro", ""):
            before = len(build.actions)
            build.file = self._strip(module, properties, variant, build, output, name)
            if kind == "cdylib":  # others link with the library before it is stripped
                build.output = build.file
                build.toc = build.file + ".toc"
                build.actions.insert(before, Action("toc", [build.toc], [build.file]))
        if kind == "cdylib" and (variant.version or _is_llndk(properties, variant)):
            build.actions.append(Action("rustStub", [build.file], [self.flags.gen_dir(module, variant, "stub.c")]))
            return build
        build.actions += self._crate(module, properties, own, variant, inputs, kind, build.file)

        build.crate_files = inputs.crate_files
        build.link_dirs = unique(inputs.own_dirs)
        if kind in ("rlib", "dylib"):
            build.link_dirs = unique(build.link_dirs + inputs.link_dirs)
            build.shared_libs, build.whole_static_libs = inputs.shared_libs, inputs.whole_static_libs
        if kind == "rlib":
            build.static_libs = inputs.static_libs
            build.rust = inputs.passed_on + inputs.whole_passed_on
        elif kind == "dylib":
            build.whole_rust = inputs.whole_passed_on
        build.crate_dirs = unique(inputs.exported_dirs + inputs.link_dirs + [directory_of(output)])
        return build

    @staticmethod
    def _crate_type(module: TreeModule, variant: CcVariant) -> str:
        if module.type in OBJECT_TYPES:
            return ""
        if module.type in BINARY_TYPES:
            return "bin"
        if module.type not in LIBRARY_TYPES:
            return "proc-macro"
        return variant.rust or "cdylib"

    @staticmethod
    def _rust_name(module: TreeModule, own: Properties, kind: str) -> str:
        extension = {"rlib": ".rlib", "dylib": ".dylib.so", "cdylib": ".so", "proc-macro": ".so", "": ".o"}.get(kind, "")
        return (own.string("stem") or module.name) + own.string("suffix") + extension

    def _rust_prebuilt(self, module: TreeModule, own: Properties, variant: CcVariant, build: RustBuild) -> RustBuild:
        if module.type == "rust_stdlib_prebuilt_host":
            # See constructLibProps()
            directory = f"{module.path}/{self.rust.version}/lib/rustlib/{self._triple(variant.target)}/lib"
            name = module.name.removeprefix("prebuilt_").replace(".rust_sysroot", "").replace(".linux-x86", "")
            pattern = f"{directory}/{name}-*" + (".so" if variant.rust == "dylib" else ".rlib")
            files, directories = self.flags._files(pattern), [directory]
        else:
            files = self.flags.expand(module, variant, own.strings("srcs"), [])
            directories = self.flags._paths(module, own.strings("link_dirs"))
        build.output = build.file = build.final = next(iter(files), "")
        build.link_dirs = unique(directories)
        build.crate_dirs = [directory_of(build.output)] if build.output else []
        return build

    @staticmethod
    def _triple(target: Target) -> str:
        return TRIPLES[target.os, target.arch]

    # ---- Dependencies --------------------------------------------------------

    def _rust_inputs(self, module: TreeModule, properties: Properties, variant: CcVariant) -> RustInputs:
        """See depsToPaths()."""
        result = RustInputs()
        aliases = dict(entry.split(":", 1) for entry in properties.strings("aliases"))
        is_rlib = variant.rust == "rlib"
        is_binary = module.type in BINARY_TYPES
        crates: Dict[str, List[str]] = {"rlib": [], "dylib": [], "macro": []}
        for dep in self.resolver.deps(module, variant):
            if dep.kind not in ("rustlib", "std", "proc macro", "whole static", "static", "shared", "crt", "source"):
                continue
            if dep.kind == "source":
                self._generated_input(module, variant, dep, result)
                continue
            found, resolved = self.resolver.resolve(module, variant, dep)
            if found is None:
                continue
            if dep.kind == "shared":
                resolved = self.flags._stubs(module, properties, variant, found, resolved)
            build = self.build(found, resolved)
            if dep.kind in ("rustlib", "std", "proc macro"):
                name = aliases.get(build.crate, build.crate)
                group = "macro" if dep.kind == "proc macro" else resolved.rust
                force = "force:" if group == "dylib" else ""
                crates[group].append(f"--extern {force}{name}={build.file}")
                result.crate_files += build.crate_files + [build.file]
                result.own_dirs.append(directory_of(build.file))
                if group != "dylib":
                    result.exported_dirs.append(directory_of(build.output))
                if group == "macro":
                    continue
                result.shared_libs += build.shared_libs
                result.static_libs += build.static_libs
                result.whole_static_libs += build.whole_static_libs
                result.link_dirs += build.link_dirs
                result.whole_passed_on += build.whole_rust
                if is_rlib:
                    result.passed_on += build.rust
                else:
                    result.rust += build.rust + build.whole_rust
                continue
            path = build.output
            if dep.kind == "crt":
                (result.crt_begin if dep.name.startswith("crtbegin") else result.crt_end).append(path)
                result.files.append(path)
                continue
            if not path:
                continue
            result.files.append(path)
            result.link_dirs.append(directory_of(path))
            if dep.kind == "shared":
                result.shared_libs.append(path)
                result.own_dirs.append(directory_of(path))
                continue
            if dep.kind == "whole static":
                result.whole_static_libs.append(path)
                result.whole_passed_on += build.rust
                if is_binary:
                    result.link_flags += ["-Wl,--whole-archive", path, "-Wl,--no-whole-archive"]
                else:
                    name = os.path.splitext(os.path.basename(path))[0].removeprefix("lib")
                    result.flags.append(f"-lstatic:+whole-archive={name}")
                    result.link_flags.append(path)
            else:
                result.static_libs.append(path)
                if is_rlib:
                    result.passed_on += build.rust
            if not is_rlib:
                result.rust += build.rust
        result.crates = crates["rlib"] + crates["dylib"] + crates["macro"]
        for name in ("files", "crate_files", "flags", "link_flags", "static_libs", "whole_static_libs", "shared_libs", "link_dirs"):
            setattr(result, name, unique(getattr(result, name)))
        for name in ("rust", "passed_on", "whole_passed_on"):
            setattr(result, name, list({b.file: b for b in getattr(result, name)}.values()))
        return result

    def _generated_input(self, module: TreeModule, variant: CcVariant, dep, result: RustInputs):
        found, resolved = self.resolver.resolve(module, variant, dep)
        if found is not None:
            result.generated += [p for p in (
                self.rust_sources(found, resolved) if found.type in SOURCE_TYPES else
                self.flags.outputs(found, resolved)) if p.startswith("out/")]

    def rust_sources(self, module: TreeModule, variant: CcVariant) -> List[str]:
        """The files that a module with a "source" variant generates, the root of the crate first."""
        properties = self.resolver.properties(module, variant.target)
        kind, stem = module.type, properties.string("source_stem")
        if kind == "rust_aconfig_library":
            names = ["gen/src/lib.rs"]
        elif kind.startswith("rust_protobuf"):
            files = [self.flags.expand(module, variant, properties.strings(n), []) for n in ("protos", "grpc_protos")]
            protos, services = ([os.path.basename(p).removesuffix(".proto") for p in paths] for paths in files)
            names = [f"mod_{stem}.rs"] + [f"{n}.rs" for n in protos]
            names += [n for name in services for n in (f"{name}.rs", f"{name}_grpc.rs")]
        elif kind.startswith("rust_bindgen"):
            names = [f"{stem}.rs"] + ([f"{stem}.c"] if properties.bool("handle_static_inline") else [])
        else:
            names = [f"{stem}.rs"]
        return [Source(self.flags.out_dir(module, variant, name), name) for name in names]

    # ---- Compiling -----------------------------------------------------------

    def crate_root(self, module: TreeModule, own: Properties, variant: CcVariant) -> str:
        """The main file."""
        if module.type in SOURCE_TYPES:
            source = CcVariant(**{**variant.__dict__, "rust": "source", "std": "", "afdo": ""})
            return next(iter(self.rust_sources(module, source)), "")
        if module.type.startswith("rust_toolchain_"):
            return self.flags._paths(module, [f"{self.rust.version}/{own.string('toolchain_crate_root')}"])[0]
        if own.string("crate_root"):
            return self.flags._expand_name(module, variant, own.string("crate_root"))[0]
        return next(iter(self.flags.expand(module, variant, own.strings("srcs"), [])), "")

    def _crate(self, module: TreeModule, properties: Properties, own: Properties, variant: CcVariant,
               inputs: RustInputs, kind: str, output: str) -> List[Action]:
        actions: List[Action] = []
        compiler, linker = self._common_flags(variant.target)
        if own.group("lto").bool("thin", True):
            compiler.append("-C lto=thin")
        profile = self.flags._profile(module, variant)[0] if variant.target.is_device and (
            own.bool("afdo") or variant.afdo) else ""
        rust = [f"-Zprofile-sample-use={profile}"] if profile else []
        if not variant.target.is_device:
            rust += self.rust.flags["LinuxHostGlobalRustFlags"]
        rust += self._lints(module, own)
        rust += own.strings("flags")
        rust.append(f"--edition={own.string('edition') or self.rust.edition}")
        linker += own.strings("ld_flags")
        is_library = kind in ("rlib", "dylib", "cdylib")
        if is_library:
            rust += [f"-C metadata={module.name}",
                     f"-C metadata={self.resolver.std_linkage(module, properties, variant)}"]
            if kind == "cdylib":
                linker.append(f"-Wl,-soname={self._rust_name(module, own, kind)}")
        elif kind == "proc-macro":
            rust += ["--extern proc_macro", f"-C metadata={module.name}"]
        elif kind == "bin":
            if variant.target.is_device:
                linker += ["-Wl,--gc-sections", "-Wl,-z,nocopyreloc", "-Wl,--no-undefined-version"]
                if own.bool("static_executable"):
                    linker.append("-static")
                    rust.append("-C relocation-model=static")
        if variant.image in ("vendor", "product"):
            rust += ["--cfg 'android_vndk'", f"--cfg 'android_{variant.image}'"]
        cfgs = [f"--cfg '{name}'" for name in own.strings("cfgs")]
        rust += cfgs * (2 if is_library else 1)
        rust += [f"--cfg 'feature=\"{name}\"'" for name in own.strings("features")]
        rust += inputs.flags
        linker += inputs.link_flags + inputs.static_libs + inputs.whole_static_libs + inputs.shared_libs
        script, implicits = [], inputs.files + inputs.crate_files
        for name, option, where in (("version_script", "--android-version-script", script),
                                    ("extra_exported_symbols", "--version-script", linker)):
            if own.string(name) and (kind == "cdylib" or name == "extra_exported_symbols"):
                path = self.flags._expand_name(module, variant, own.string(name))[0]
                where.append(f"-Wl,{option}={path}")
                implicits.append(path)
        if kind == "dylib":
            rust.append("-C prefer-dynamic")
        if own.bool("bootstrap") and variant.image in NO_IMAGE and not self.resolver.config.release_flags.get(
                "RELEASE_DEPRECATE_RUNTIME_APEX"):
            linker.append("-Wl,-dynamic-linker,/system/bin/bootstrap/linker" + "64" * variant.target.is_64_bit)
        if inputs.rust:
            library = self.flags.out_dir(module, variant, "generated_rust_staticlib", "librustlibs.a")
            actions += self._rust_archive(module, variant, inputs.rust, library)
            linker.append(library)
            implicits.append(library)

        if inputs.generated:
            copies = [self.flags.out_dir(module, variant, "out", os.path.basename(p)) for p in inputs.generated]
            actions.append(Action("cp", copies, inputs.generated))
            implicits += copies
        actions.append(self._rustc(
            module, variant, output, self.crate_root(module, own, variant), own.string("crate_name"), kind, compiler + rust,
            linker, inputs.crates + [f"-L {d}" for d in inputs.link_dirs], implicits,
            self._environment(module, own, variant, bool(inputs.generated)), inputs, " ".join(script)))
        return actions

    def _common_flags(self, target: Target) -> Tuple[List[str], List[str]]:
        """The options for the compiler and the linker. See CommonDefaultFlags()."""
        compiler, linker = self.rust.target(target)
        linker = list(linker)
        if not target.is_device:
            directory = "lib64" if target.is_64_bit else "lib"
            linker += [f"-Wl,-rpath,\\$ORIGIN/{d}" for d in (
                "", directory, f"../{directory}", f"../../{directory}", f"../../../{directory}")]
            linker += self.rust.flags["LinuxHostGlobalLinkFlags"]
        return self.rust.flags["GlobalRustFlags"] + compiler, linker

    def _lints(self, module: TreeModule, own: Properties) -> List[str]:
        name = own.string("lints") or "default"
        if module.type in SOURCE_TYPES:
            name = "none"
        if name == "default":
            name = next((lints for prefix, lints in LINTS if module.path.startswith(prefix)), "android")
        return self.rust.lints[name]

    def _environment(self, module: TreeModule, own: Properties, variant: CcVariant, generated: bool) -> Dict[str, str]:
        crate = own.string("crate_name")
        result = {"ANDROID_RUST_VERSION": self.rust.version}
        product = self.resolver.config.product_variables
        result["TARGET_BUILD_VARIANT"] = "eng" if product.get("eng") else (
            "userdebug" if product.get("debuggable") else "user")
        if crate == "std":
            result["STD_ENV_ARCH"] = {"arm64": "aarch64"}.get(variant.target.arch, variant.target.arch)
        if generated:
            result["SOONG_RUST_GEN_DIR"] = self.flags.out_dir(module, variant, "out")
        if module.type in LIBRARY_TYPES and module.type.startswith("rust_toolchain_"):
            result["OUT_DIR"] = "out/"
        if own.bool("cargo_env_compat"):
            if module.type in BINARY_TYPES:
                result["CARGO_BIN_NAME"] = own.string("stem") or module.name
            result.update(CARGO_CRATE_NAME=crate, CARGO_MANIFEST_DIR=module.path, CARGO_PKG_NAME=crate)
            version = own.string("cargo_pkg_version")
            if version:
                result["CARGO_PKG_VERSION"] = version
                parts = version.split(".")
                if len(parts) == 3:
                    result.update(zip(("CARGO_PKG_VERSION_MAJOR", "CARGO_PKG_VERSION_MINOR", "CARGO_PKG_VERSION_PATCH"),
                                      parts))
        return result

    def _rustc(self, module: TreeModule, variant: CcVariant, output: str, root: str, crate: str, kind: str,
               compiler: List[str], linker: List[str], libraries: List[str], implicits: List[str],
               environment: Dict[str, str], inputs: RustInputs, script: str = "") -> Action:
        """See transformSrctoCrate()."""
        triple = self._triple(variant.target)
        flags = list(compiler)
        flags += [f"--crate-type={kind}"] if kind else []
        flags += [f"--crate-name={crate}"] if crate else []
        flags += [f"--target={triple}", "--sysroot=/dev/null", "-C codegen-units=1"]
        if not (module.path + "/").startswith(("external/", "vendor/", "hardware/", "prebuilts")):
            flags.append('-Zallow-features=""')
        return Action("rustc", [output], [root], {
            "rustcFlags": " ".join(flags), "linkerScriptFlags": script, "earlyLinkFlags": "-Wl,--as-needed",
            "linkFlags": " ".join([f"-target {triple}"] + linker), "libFlags": " ".join(libraries),
            "crtBegin": " ".join(inputs.crt_begin), "crtEnd": " ".join(inputs.crt_end),
            "emitType": "link" if kind else "obj",
            "envVars": " ".join(f"{k}={v}" for k, v in sorted(environment.items())),
        }, implicits)

    # ---- Libraries in C and C++ modules --------------------------------------

    def _rust_archive(self, module: TreeModule, variant: CcVariant, libraries: List[RustBuild],
                      output: str) -> List[Action]:
        """See GenerateRustStaticlib()."""
        root = os.path.splitext(output)[0] + ".rs"
        names = unique(b.crate for b in libraries if b.crate != "libstd")
        text = "\n".join(["// @Soong generated Source", "#![no_std]"] + [f"extern crate {n};" for n in names])
        compiler, linker = self._common_flags(variant.target)
        rust = [] if variant.target.is_device else self.rust.flags["LinuxHostGlobalRustFlags"]
        directories = unique(d for b in libraries for d in b.crate_dirs)
        product = self.resolver.config.product_variables
        environment = {"ANDROID_RUST_VERSION": self.rust.version, "TARGET_BUILD_VARIANT": "eng" if product.get(
            "eng") else "userdebug" if product.get("debuggable") else "user"}
        properties = self.resolver.properties(module, variant.target)
        if properties.bool("bootstrap") and variant.image in NO_IMAGE and not self.resolver.config.release_flags.get(
                "RELEASE_DEPRECATE_RUNTIME_APEX"):
            linker = linker + ["-Wl,-dynamic-linker,/system/bin/bootstrap/linker" + "64" * variant.target.is_64_bit]
        return [
            Action("writeFile", [root], [], {"content": text}),
            self._rustc(module, variant, output, root, "generated_rust_staticlib", "staticlib",
                        compiler + ["-C lto=thin"] + rust + [f"-C metadata={module.name}"], linker,
                        [f"--extern {b.crate}={b.output}" for b in libraries] + [f"-L {d}" for d in directories],
                        unique(f for b in libraries for f in [*b.crate_files, b.output]), environment, RustInputs()),
        ]
