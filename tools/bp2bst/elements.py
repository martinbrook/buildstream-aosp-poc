"""Writes the BuildStream elements that build modules as Soong does, one for each variant.

An element runs Soong's commands from the top of an Android tree, by way of a ninja file, so that its files can be
compared with those of a Soong build byte by byte. What it depends on follows from the paths in those commands: what is
below out/ comes from the element of another variant, directories with headers have an element each, and other files
are sources.
"""

import bisect
import functools
import hashlib
import json
import os
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .apex import Apexes
from .cc_actions import Action, unique
from .cc_deps import BINARY_TYPES, CC_TYPES, CcVariant, Dep, _is_llndk, _is_public_stub, native_api_level
from .cc_flags import BPF_TYPES, INTERMEDIATES, CcFlags, Source, shell_escape
from .filesystems import LOG_TAGS, Filesystems
from .generators import (
    BUILD_TOOLS, HOST_OUT, JDK, RUST_TOOLCHAIN, SBOX_OUT, Generators, Recipe, Step, Unsupported, in_sbox,
    one_line)
from .git_tree import GitTree
from .images import Images
from .installs import Installs
from .java_actions import JavaActions
from .java_classpath import HIDDEN_API_FILES
from .java_deps import BINARY_TYPES as JAVA_BINARY_TYPES, JAVA_TYPES
from .java_module import FRAMEWORK_AIDL, HIDDEN_API_FLAGS, NON_UPDATABLE_FRAMEWORK_AIDL
from .licenses import Licenses
from .java_preopt import ASSUMED, COLLECTOR, EMPTY, KERNEL, OPTIONS, PROFILE_CODE, SERVER_JARS
from .java_steps import UNUSED, step_of, tools_of
from .notices import Notices
from .other_deps import FILESYSTEM_TYPES, GENRULE_TYPES
from .properties import Properties
from .rust_actions import Actions
from .rust_deps import BINARY_TYPES as RUST_BINARY_TYPES, RUST_TYPES, SOURCE_TYPES
from .sepolicy import POLICY_TYPES, SePolicy
from .small_files import BUILD_INFO, BUILD_NUMBER, SCRIPT_TYPES, SmallFiles
from .tree import TreeModule

PYTHON = "prebuilts/build-tools/linux-x86/bin/py3-cmd"
# With the arguments NAME SOURCE OUTPUT, see python/scripts/precompile_python.py in build/soong
PY_COMPILE = ("import py_compile, sys; name, source, output = sys.argv[1:]; "
              "py_compile.compile(source, output, name, doraise=True, "
              "invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)")
# With the arguments MODULE PROGRAM [ARGUMENT]..., see python/scripts/main.py there. The first item of sys.path is the
# current directory
PY_RUN = ("import runpy, sys; del sys.path[0], sys.argv[0]; main = sys.argv.pop(0); "
          "runpy._run_module_as_main(main, alter_argv=False)")
API_LEVELS = "out/soong/api_levels.json"
NDK_SYSROOT = "out/soong/ndk/sysroot"  # an element of its own has the headers in it
FRAMEWORK_AIDL_FILES = {
    FRAMEWORK_AIDL: ["android_stubs_current", "android_test_stubs_current", "android_system_stubs_current"],
    NON_UPDATABLE_FRAMEWORK_AIDL: ["android_module_lib_stubs_current"]}
# The parts of a module that need the lists of the hidden API, or the compiled boot class path
LATE, PREOPT = "with-hidden-api", "dexpreopt"
R8_RULES = "extractR8Rules"
# Libraries that others only compile against. The compiler does not accept their source, and Soong never gives it to it.
HEADERS_ONLY = {"framework-telecom-pre-jarjar", "http_engine_java_classes_stub"}

UNZIP = "prebuilts/build-tools/path/linux-x86/unzip"

# What the elements written by hand contain
PROVIDED = {
    UNZIP: "android-tools/unzip.bst",
    "prebuilts/clang/host/linux-x86/clang-r596125/lib/libclang.so": "android-tools/libclang.bst",
    "prebuilts/clang/host/linux-x86/METADATA": "android-tools/clang-metadata.bst",
    "prebuilts/clang/host/linux-x86/": "android-tools/clang.bst",
    "prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8/": "android-tools/host-sysroot.bst",
    "prebuilts/build-tools/common/flex/": "android-tools/flex-headers.bst",
    "prebuilts/build-tools/common/py3-headers/": "android-tools/python-headers.bst",
    "prebuilts/build-tools/": "android-tools/base.bst",
    "build/soong/scripts/": "android-tools/base.bst",
    "build/soong/cc/config/": "android-tools/base.bst",
    **{f"{HOST_OUT}/bin/{name}": "android-tools/go-tools.bst" for name in (
        "bindgen_postprocess", "bssl_inject_hash", "rustc_linker", "rustc_wrapper", "soong_env", "soong_strip",
        "symbol_inject")},
    **{f"{HOST_OUT}/bin/{name}": "android-tools/zip-tools.bst" for name in (
        "extract_jar_packages", "merge_zips", "package_check", "soong_zip", "split_zips", "zip2zip", "zipsync")},
    f"{HOST_OUT}/bin/lfi-bind": "android-tools/lfi-bind.bst",
    f"{HOST_OUT}/bin/kernel_modules_builder": "android-tools/packaging-tools.bst",
    **{f"{HOST_OUT}/bin/{name}": "android-tools/licence-tools.bst" for name in ("build_license_metadata", "htmlnotice")},
    f"{HOST_OUT}/bin/textnotice": "android-tools/textnotice.bst",
    "/bin/": "android-tools/apexer-commands.bst",
    API_LEVELS: "android-tools/base.bst",
    BUILD_NUMBER: "android-tools/base.bst",
    f"{JDK}/": "android-tools/jdk.bst",
    f"{HOST_OUT}/bin/xsdc": "android-tools/xsdc.bst",
    f"{HOST_OUT}/bin/jdwpgen": "android-tools/jdwpgen.bst",
    # The rest of this project is sources and prebuilts for other versions
    **{f"{RUST_TOOLCHAIN}/{name}/": "android-tools/rust.bst" for name in (
        "bin", "lib64", "lib/rustlib/x86_64-unknown-linux-gnu", "lib/rustlib/i686-unknown-linux-gnu")},
}
# Libraries that are run with "java -jar"
JAVA_TOOLS = {"jarjar", "turbine"}
# Tools that make names from their arguments. For these, generated files have "./" in front, as in Soong's sandbox. That
# makes no difference for others, but would build nearly everything again.
USES_ARGUMENTS = {"protologtool"}
WRITES_NEXT_TO_INPUT = {"remote-color-resources-arsc-zip"}
MAX_COMMAND = 100000  # Linux allows 128 KB
JAR_WRAPPER = "build/soong/scripts/jar-wrapper.sh"
MAX_NAME = 220
BASE = "android-tools/base.bst"
CLANG = "android-tools/clang.bst"
LLVM_HEADERS = "android-tools/llvm-headers.bst"
GO_TOOLS = "android-tools/go-tools.bst"

# Types of modules with data for programs, and where it goes
HOST_DATA = {"prebuilt_etc_host": "etc", "prebuilt_usr_share_host": "usr/share", "prebuilt_root_host": "."}

# What the aosp_tree source takes for headers
HEADER = re.compile(r"(^|/)[^/.]+$|\.(h|hh|hpp|hxx|h\+\+|H|inc|inl|def|ipp|tcc|td|in|x|macros|modulemap)$")

INCLUDED = re.compile(r"\.(c|cc|cpp|cxx|C|S|s|asm)$")

# What files in a directory include by way of "../"
with open(os.path.join(os.path.dirname(__file__), "extra_includes.json"), encoding="utf-8") as extra_includes:
    EXTRA_INCLUDES = json.load(extra_includes)
EXTRA_NAMES = sorted(EXTRA_INCLUDES)

# Files with other names than headers that are included, below a directory with headers
OTHER_INCLUDES = {
    "external/XMP-Toolkit-SDK": ["external/XMP-Toolkit-SDK/**/*.incl_cpp"],
    "external/XMP-Toolkit-SDK/public/include": ["external/XMP-Toolkit-SDK/public/include/**/*.incl_cpp"],
    # Only for arm
    "external/aac/cpp/libAACdec/src": ["external/aac/cpp/libAACdec/src/arm/*.cpp"],
    "external/aac/cpp/libFDK/src": ["external/aac/cpp/libFDK/src/arm/*.cpp"],
    "external/angle/third_party/spirv-headers/src/include": ["external/angle/third_party/spirv-headers/src/include/**/*.hpp11"],
    "external/eigen/blas": ["external/eigen/Eigen/**/*"],
    "external/eigen/lapack": ["external/eigen/Eigen/**/*"],
    "external/flac/src/libFLAC": ["external/flac/src/libFLAC/deduplication/*.c"],
    "external/libaom": ["external/libaom/**/*.asm"],
    "external/lfi/lfi-verifier/src/arm64": ["external/lfi/lfi-verifier/src/arm64/*.instrs"],
    "external/lfi/lfi-verifier/src/x64": ["external/lfi/lfi-verifier/src/x64/*.instrs"],
    "external/mksh/src": ["external/mksh/src/*.gen"],
    "external/strace/linux/aarch64": ["external/strace/linux/arm/*.c"],
    "external/strace/linux/x86_64": ["external/strace/linux/i386/*.c"],
    "external/swiftshader/third_party/SPIRV-Headers/include": [
        "external/swiftshader/third_party/SPIRV-Headers/include/**/*.hpp11"],
    "frameworks/av/media/module/codecs/amrwb/enc/inc": ["frameworks/av/media/module/codecs/amrwb/enc/inc/*.tab"],
    "libcore/ojluni/src/main/native": ["external/fdlibm/fdlibm.h"],
    "external/libvpx": ["external/libvpx/third_party/x86inc/*.asm"],
    "external/skia": ["external/skia/src/sksl/generated/*.sksl"],
    "hardware/interfaces/biometrics/common/config/include": ["hardware/interfaces/biometrics/common/util/include/util/Util.h"],
    "packages/modules/Virtualization/libs/libcompos_common/external/cpp_wrapper/src": [
        "packages/modules/Virtualization/libs/libcompos_common/external/cpp_wrapper/src/*.symbols"],
    "system/memory/libmeminfo/libsmapinfo/include": ["system/memory/libmeminfo/meminfo_private.h"],
    "frameworks/base/services/core": ["frameworks/base/services/core/java/com/android/server/media/metrics/Allowlist.java"],
}


def ninja_escape(text: str) -> str:
    return text.replace("$", "$$").replace("\n", " ")


def printf_escape(text: str) -> str:
    """Text as an argument for %b of printf, which understands octal escapes."""
    return re.sub(r"[^\w /=#{}:.-]", lambda m: "".join(f"\\0{b:03o}" for b in m[0].encode()), text)


def response_escape(options: str) -> str:
    """Options for a shell as options for a response file, where LLVM reads backslashes inside single quotes too."""
    return re.sub(r"""\\.|'[^']*'|"(?:[^"\\]|\\.)*\"""",
                  lambda m: m[0].replace("\\", "\\\\") if m[0][0] == "'" else m[0], options)


def ninja_path(path: str) -> str:
    return path.replace("$", "$$").replace(":", "$:").replace(" ", "$ ")


def parents(path: str) -> Iterable[str]:
    """The directories that a path is in."""
    while "/" in path:
        path = path.rpartition("/")[0]
        yield path


class Elements:
    """Works out the elements for modules, and writes them."""

    def __init__(self, actions: Actions, java: JavaActions, files: GitTree, clang_dir: str, group: str = "android",
                 patches: Optional[Dict[str, List[str]]] = None):
        self.actions, self.java = actions, java
        self.group = group  # the directory for the elements
        self.flags: CcFlags = actions.flags
        self.resolver = actions.resolver
        self.files = files
        # Changes to the sources: the files that each one is for, by its path and git project
        self._patches = {(project, path): patched_files(project, path) for project, paths in (patches or {}).items() for path in paths}
        self.generators = Generators(self.flags, self._tool)
        self.sepolicy = SePolicy(self.flags, self._tool)
        self.small_files = SmallFiles(self.flags, self._tool)
        self.licenses = Licenses(self.flags, files, self._tool)
        self.apexes = Apexes(self.flags, java, actions.build, self._tool, self.licenses, self._java_step)
        installs = Installs(self.flags, java, self.small_files, self.apexes, self.licenses)
        self.filesystems = Filesystems(self.flags, installs, self.apexes, self.small_files, self._tool)
        self.notices = Notices(self.flags, self.filesystems, java, actions, self.licenses, self._tool)
        self.images = Images(self.flags, self.filesystems, self.small_files, self._tool)
        self.flags.file_types.update(dict.fromkeys(BINARY_TYPES | RUST_BINARY_TYPES, self._program))
        self.clang = f"{clang_dir}/bin"
        self._owners: Dict[str, Tuple[Optional[TreeModule], CcVariant]] = {}
        self._elsewhere: Dict[str, str] = {}  # files outside of the directory of what makes them
        self._watch_directories()
        self._late: Dict[str, Recipe] = {}
        self._others = {NDK_SYSROOT: self.generators.ndk_headers}  # what no module makes
        for path, libraries in FRAMEWORK_AIDL_FILES.items():
            self._elsewhere[path] = os.path.splitext(path)[0]
            self._others[self._elsewhere[path]] = functools.partial(self._framework_aidl, path, libraries)
        for name, apex in self.java.preopt.server_classpath.items():
            self._elsewhere[f"{SERVER_JARS}/{name}.jar"] = f"{SERVER_JARS}/{name}"
            self._others[f"{SERVER_JARS}/{name}"] = functools.partial(self._server_jar, apex, name)
        self._others[self.java.preopt.boot.top] = self._boot_images
        self._others[OPTIONS] = self._preopt_options
        self._others[BUILD_INFO] = self.small_files.build_info
        self._elsewhere[LOG_TAGS] = os.path.splitext(LOG_TAGS)[0]
        self._others[self._elsewhere[LOG_TAGS]] = self.filesystems.log_tags
        boot = self.resolver.tree.find("platform-bootclasspath")
        if boot is not None:
            directory = self.flags.out_dir(boot, self.flags.device_common)
            self._elsewhere.update(dict.fromkeys(HIDDEN_API_FILES, directory))
        self.recipes: Dict[str, Recipe] = {}
        self._headers: Dict[str, List[str]] = {}
        self._crates: Dict[str, Dict[str, None]] = {}  # the sources that each element for a crate has
        self.unsupported: Dict[str, str] = {}
        self.missing: Dict[str, Set[str]] = {}
        self._places: Dict[str, Tuple[Set[str], Set[str]]] = {}  # the files each element makes, and their directories

    def _watch_directories(self):
        """Note which variant each directory below out/ is of."""
        original = self.flags.out_dir

        def out_dir(module: TreeModule, variant: CcVariant, *parts: str) -> str:
            self._owners.setdefault(original(module, variant), (module, variant))
            return original(module, variant, *parts)

        self.flags.out_dir = out_dir
        ndk_file = self.flags.ndk_file

        def owned_ndk_file(module: TreeModule, variant: CcVariant, name: str) -> str:
            path = ndk_file(module, variant, name)
            self._owners.setdefault(original(module, variant), (module, variant))
            self._elsewhere[path] = original(module, variant)
            return path

        self.flags.ndk_file = owned_ndk_file
        xsd_srcjar = self.flags.xsd_srcjar

        def owned_xsd_srcjar(module: TreeModule) -> Source:
            path = xsd_srcjar(module)
            self._others[os.path.dirname(path)] = functools.partial(self.generators.xsd_java, module)
            return path

        self.flags.xsd_srcjar = owned_xsd_srcjar
        aconfig_dump = self.java.aconfig_dump

        def owned_aconfig_dump(declarations: TreeModule) -> str:
            path = aconfig_dump(declarations)
            self._elsewhere[path] = os.path.splitext(path)[0]
            self._others[self._elsewhere[path]] = functools.partial(self.generators.aconfig_dump, declarations, path)
            return path

        self.java.aconfig_dump = owned_aconfig_dump

    def _owner(self, path: str) -> Optional[str]:
        if path.endswith("/proguard_flags") and path not in self._elsewhere:
            directory = os.path.dirname(path)
            if directory in self._owners and not self._owners[directory][1].target.is_device:
                self._elsewhere[path] = f"{directory}/r8"
                self._others[f"{directory}/r8"] = functools.partial(self._r8_rules, directory)
        path = self._elsewhere.get(path, path)
        while path and path not in self._owners and path not in self._others:
            path = path.rpartition("/")[0]
        return path or None

    # ---- Going through the tree ----------------------------------------------

    def add(self, module: TreeModule, variant: CcVariant):
        """Work out how to build a variant, and all that it needs."""
        pending = [self.flags.out_dir(module, variant)]
        while pending:
            directory = pending.pop()
            if directory in self.recipes or directory in self.unsupported:
                continue
            try:
                recipe = (self._others[directory]() if directory in self._others else
                          self._late[directory] if directory in self._late else self._recipe(*self._owners[directory]))
            except Unsupported as error:
                self.unsupported[directory] = str(error)
                continue
            self.recipes[directory] = recipe
            pending += self._needed(directory, recipe)
            pending += [f"{directory}/{part}" for part in (LATE, PREOPT) if f"{directory}/{part}" in self._late]

    def _needed(self, directory: str, recipe: Recipe) -> List[str]:
        paths = [p for s in recipe.steps for p in s.ins] + recipe.uses + recipe.include_dirs + recipe.runtime
        owners = [self._owner(p) for p in unique(paths) if p.startswith("out/")]
        return [o for o in unique(owners) if o and o != directory]

    def _recipe(self, module: TreeModule, variant: CcVariant) -> Recipe:
        properties = self.resolver.properties(module, variant.target)
        if module.type in CC_TYPES | {"ndk_library"}:
            return self._native(module, properties, variant)
        if module.type in JAVA_TYPES:
            return self._java(module, properties, variant)
        if module.type in RUST_TYPES:
            return self._rust(module, properties, variant)
        if module.type in GENRULE_TYPES - {"gensrcs"}:
            return self._genrule(module, properties, variant)
        if module.type in BPF_TYPES:
            return self.generators.bpf(module, properties, variant)
        if module.type in POLICY_TYPES:
            return self.sepolicy.recipe(module, variant)
        if module.type in self.small_files.makers:
            recipe = self.small_files.recipe(module, variant)
            if module.type in SCRIPT_TYPES and not variant.target.is_device:
                recipe.installs.update({f"{HOST_OUT}/bin/{os.path.basename(p)}": p for s in recipe.steps for p in s.outs})
            return recipe
        if module.type in ("apex", "apex_vndk"):
            return self.apexes.recipe(module, variant)
        if module.type in FILESYSTEM_TYPES:
            return self.filesystems.recipe(module, variant)
        if module.type == "notice_xml":
            return self.notices.recipe(module, variant)
        if module.type in self.images.makers:
            return self.images.recipe(module, variant)
        if module.type == "gensrcs":
            return self.generators.gensrcs(module, properties, variant, lambda srcs, outs: self._command(
                module, properties, variant, srcs, outs))
        if module.type == "aconfig_declarations":
            return self.generators.aconfig_declarations(module, properties, variant)
        if module.type == "target_fs_config_gen_filegroup":
            return Recipe(texts={p: "" for p in self.flags.outputs(module, variant) if p.startswith("out/")})
        simple = {"aidl_interfaces_metadata": self.generators.aidl_metadata,
                  "aidl_interface": self.generators.aidl_interface, "aidl_gen_rule": self.generators.aidl_gen_rule,
                  "hidl_gen_rule": self.generators.hidl_gen_rule, "xsd_config": self.generators.xsd_config,
                  "sysprop_java_gen_rule": self.generators.sysprop_java,
                  "java_system_features_srcs": self.generators.system_features,
                  "gen_notice": lambda m: Recipe([self.licenses.text(m, self.flags.outputs(m, variant)[0])]),
                  "llvm_tblgen": self.generators.tblgen, "clang_tblgen": self.generators.tblgen}
        if module.type in simple:
            return simple[module.type](module)
        if module.type == "python_binary_host":
            return self._python(module, properties, variant)
        if module.type in ("prebuilt_build_tool", "llvm_prebuilt_build_tool"):
            return self._prebuilt_tool(module, properties, variant)
        if module.type == "aconfig_declarations_group":
            return self.generators.aconfig_group(module, self.java.outputs(module, variant, ""),
                                                 self.java.outputs(module, variant, ".combined_proto")[0])
        if module.type == "cc_preprocess_no_configuration":
            return self.generators.preprocess(module, properties, variant, self.clang)
        if module.type == "cc_defaults":
            return Recipe()  # some modules list one as a library, which has no effect
        raise Unsupported(module.type)

    # ---- C and C++ -----------------------------------------------------------

    def _native(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Recipe:
        recipe = Recipe()
        build = self.actions.build(module, variant)
        flags = self.flags.flags(module, variant)
        for action in build.actions:
            if action.rule in ("cc", "ccNoDeps"):
                language = action.vars["language"]
                if language not in recipe.flags:
                    recipe.flags[language] = " ".join(flags.compile(language))
                    self._add_options(recipe, flags.compile(language))
                recipe.steps.append(Step("", action.outs, action.ins, language))
                continue
            if action.rule == "writeFile":
                recipe.texts[action.outs[0]] = action.vars["content"] + "\n"
                continue
            if action.rule == "yasm":
                options, (out,) = flags.compile("yasm"), action.outs
                command = f"{BUILD_TOOLS}/yasm {' '.join(options)}"
                recipe.steps.append(Step(f"{command} -o {out} {action.ins[0]}", [out], action.ins))
                self._add_options(recipe, options)
                continue
            if action.rule in ("lfiBind", "lfiVerify"):
                recipe.steps.append(self._sandbox_step(module, action))
                continue
            step = self._step(action)
            if action.rule in ("ld", "partialLd"):
                step.command += " " + " ".join(flags.link() + flags.extra_libs)
                self._add_options(recipe, flags.link())
            recipe.steps.append(step)
        self._generated_sources(module, properties, variant, recipe)
        if build.output in self._elsewhere:
            # That is a place outside of the output directory, so make it there and copy it
            made = self.flags.out_dir(module, variant, "ndk", os.path.basename(build.output))
            for step in recipe.steps:
                step.command = step.command.replace(build.output, made)
                step.outs = [made if o == build.output else o for o in step.outs]
            recipe.installs[build.output] = made
        if not variant.target.is_device and build.output and not variant.target.runs_arm:
            self._install(module, properties, variant, build.output, recipe)
        return recipe

    def _sandbox_step(self, module: TreeModule, action: Action) -> Step:
        """Check the program for a sandbox of LFI, and make sources of it that start and call it."""
        program, out = action.ins[0], action.outs[0]
        name = "lfi-verify" if action.rule == "lfiVerify" else "lfi-bind"
        tool = self._tool(name, module)
        if name == "lfi-verify":
            # It finds its libraries from there
            return Step(f"{HOST_OUT}/bin/{name} {program} && touch {out}", action.outs, [program, tool])
        directory, header = os.path.dirname(out), action.outs[-1]
        name = action.vars["name"]
        return Step(
            f"{tool} -verbose -no-constructor -no-sigaltstack -embed -gen-trampolines {directory}/trampolines.S "
            f"-gen-init {directory}/init.c -lib {name} -symbols-all {program} && mv {directory}/{name}.h {header}",
            action.outs, [program, tool])

    def _install(self, module, properties: Properties, variant: CcVariant, output: str, recipe: Recipe):
        """Programs for the build machine are used by others, with their libraries."""
        if module.type in BINARY_TYPES | RUST_BINARY_TYPES:
            directory = "bin"
        elif variant.link == "shared":
            directory = "lib64" if variant.target.is_64_bit else "lib"
        else:
            return
        recipe.installs[os.path.join(HOST_OUT, directory, os.path.basename(output))] = output
        if properties.bool("symlink_preferred_arch") and variant.target.is_64_bit:
            recipe.installs[os.path.join(HOST_OUT, directory, properties.string("stem") or module.name)] = output
        for edge in self.flags.edges(module, variant):
            if edge.dep.kind == "shared":
                recipe.runtime.append(self.actions.build(edge.module, edge.variant).output)
        for dep in self.resolver.deps(module, variant):
            if dep.kind not in ("runtime", "required"):
                continue
            found, resolved = self.resolver.resolve(module, variant, dep)
            if found is None:
                continue
            if dep.kind == "runtime":
                recipe.runtime.append(self.actions.build(found, resolved).output)
            elif found.type in HOST_DATA:
                self._install_data(found, variant, os.path.dirname(output), recipe)

    def _install_data(self, module: TreeModule, variant: CcVariant, out_dir: str, recipe: Recipe):
        """Files that a program for the build machine reads. Some expect them where Soong's sandbox has them."""
        properties = self.resolver.properties(module, variant.target)
        directory = os.path.join(HOST_DATA[module.type], properties.string("sub_dir")
                                 or properties.string("relative_install_path"))
        for path in self.flags.expand(module, variant, properties.strings("srcs") or [properties.string("src")], []):
            name = f"{directory}/{properties.string('filename') or os.path.basename(path)}"
            recipe.steps.append(Step(f"cp {path} {out_dir}/{name}", [f"{out_dir}/{name}"], [path]))
            for top in (HOST_OUT, "tools/out"):
                recipe.installs[f"{top}/{name}"] = f"{out_dir}/{name}"

    def _step(self, action: Action) -> Step:
        out, ins, values = action.outs[0], action.ins, action.vars
        clang, quoted = self.clang, " ".join(map(shell_escape, action.ins))
        rule = action.rule
        if rule == "rustc":
            return self._rustc(action)
        if rule == "cp":
            directory = os.path.dirname(out)
            return Step(f"cp {quoted} {directory}", action.outs, ins)
        if rule == "ld":
            words = values["libFlags"].split()
            crt = values["crtBegin"].split() + values["crtEnd"].split()
            return Step(f"{clang}/clang++ {values['crtBegin']} @{out}.rsp {values['crtEnd']} -o {out}", [out],
                        ins + [w for w in words if not w.startswith("-")] + crt, response=f"{quoted} {values['libFlags']}")
        commands = {
            "partialLd": f"{clang}/clang++ -fuse-ld=lld -nostdlib -no-pie -Wl,-r {quoted} -o {out}",
            "noAddrSig": f"rm -f {out} && {clang}/llvm-objcopy --remove-section=.llvm_addrsig {quoted} {out}",
            "prefixSymbols": f"{clang}/llvm-objcopy --prefix-symbols={values.get('prefix')} {quoted} {out}",
            "strip": f"XZ={BUILD_TOOLS}/xz CREATE_MINIDEBUGINFO={BUILD_TOOLS}/create_minidebuginfo CLANG_BIN={clang} "
                     f"{HOST_OUT}/bin/soong_strip {values.get('args')} -i {quoted} -o {out}",
            "toc": f"CLANG_BIN={clang} build/soong/scripts/toc.sh --elf -i {quoted} -o {out}",
            "Cp": f"rm -f {out} && cp {quoted} {out}",
            "CpExecutable": f"rm -f {out} && cp -L {quoted} {out} && chmod +x {out}",
            "injectCryptoHash": f"{HOST_OUT}/bin/bssl_inject_hash -in-object {quoted} -o {out}",
            "injectVersionSymbol": f"{HOST_OUT}/bin/symbol_inject -i {quoted} -o {out} -s soong_build_number "
                                   f"-from 'SOONG BUILD NUMBER PLACEHOLDER' -v $(cat {BUILD_NUMBER})",
        }
        if rule == "ar":
            return Step(f"rm -f {out} && {clang}/llvm-ar crsPD --format=gnu {out} @{out}.rsp", [out], ins, response=quoted)
        if rule == "arWithLibs":
            archives = values["arLibs"].split()
            objects = " ".join(map(shell_escape, ins[:len(ins) - len(archives)]))
            return Step(f"rm -f {out} && {clang}/llvm-ar crsPD --format=gnu {out} @{out}.rsp && "
                        f"{clang}/llvm-ar cqsL --format=gnu {out} {values['arLibs']}", [out], ins, response=objects)
        tools = {"injectCryptoHash": [f"{HOST_OUT}/bin/bssl_inject_hash"],
                 "injectVersionSymbol": [f"{HOST_OUT}/bin/symbol_inject", BUILD_NUMBER]}.get(rule, [])
        return Step(commands[rule], [out], ins + tools)

    def _rustc(self, action: Action) -> Step:
        out, values, tools = action.outs[0], action.vars, f"{HOST_OUT}/bin"
        # Soong leaves the profile out of the inputs that Ninja knows of
        profiles = re.findall(r"-Zprofile-sample-use=(\S+)", values["rustcFlags"])
        link = f"{values['crtBegin']} {values['earlyLinkFlags']} {values['linkFlags']} {values['crtEnd']}"
        programs = [f"{tools}/{n}" for n in ("soong_env", "rustc_wrapper", "rustc_linker")] + [f"{self.actions.rust.toolchain}/bin/rustc"]
        return Step(
            f"PWD=/proc/self/cwd {programs[0]} -i --allow PWD --allow TMPDIR {values['envVars']} {programs[1]} {programs[3]} "
            f"-C linker={programs[2]} -C link-args=\"--android-clang-bin={self.clang}/clang++ {values['linkerScriptFlags']}\" "
            f"-C link-args=@{out}.clang.rsp --emit {values['emitType']} -o {out} --emit dep-info={out}.d.raw {action.ins[0]} "
            f"{values['libFlags']} {values['rustcFlags']}",
            [out], action.ins + action.implicits + profiles + programs, response=link, suffix=".clang.rsp")

    def _rust(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Recipe:
        recipe = Recipe()
        if variant.rust == "source":
            return self.generators.rust_source(module, properties, variant)
        build = self.actions.build(module, variant)
        for action in build.actions:
            if action.rule == "writeFile":
                recipe.texts[action.outs[0]] = action.vars["content"] + "\n"
            elif action.rule == "rustStub":
                self._rust_stub(module, properties, variant, action, recipe)
            else:
                recipe.steps.append(self._step(action))
                self._add_options(recipe, action.vars.get("linkFlags", "").split())
        if module.type not in SOURCE_TYPES:
            names = ["**/*.md", "**/*.rs", "**/*.h"] if properties.bool("use_expansive_default_srcs", True) else []
            names += [f"{self.actions.rust.version}/{n}" for n in properties.strings("toolchain_srcs")]
            recipe.uses += self.flags.expand(module, variant, names + properties.strings("srcs"), [])
        if not variant.target.is_device and module.type in RUST_BINARY_TYPES:
            self._install(module, properties, variant, build.output, recipe)
        compiled = [a.ins[0] for a in build.actions if a.rule == "rustc"]
        if compiled:
            name = f"{self.group}/crates/{module.path}/{module.name}.bst"
            recipe.crate = [name, *unique(compiled + recipe.uses)]
        return recipe

    def _rust_stub(self, module, properties: Properties, variant: CcVariant, action: Action, recipe: Recipe):
        """See BuildRustStubs()."""
        (out,), (source,) = action.outs, action.ins
        flags = self.flags.rust_stub(module, variant, os.path.basename(out))
        compiled = self.flags.out_dir(module, variant, "obj", os.path.splitext(source)[0] + ".o")
        recipe.flags["c"] = " ".join(flags.compile("c"))
        recipe.steps += [
            self._stub_source(module, properties, variant, recipe), Step("", [compiled], [source], "c"),
            Step(f"{self.clang}/clang++ {compiled} -o {out} {' '.join(flags.link())}", [out], [compiled])]

    def _add_options(self, recipe: Recipe, options: List[str]):
        """Find what options refer to."""
        for option in options:
            match = re.match(r"(?:-I|-isystem |-iquote |-idirafter )(.+)", option)
            if match:
                recipe.include_dirs.append(match[1].strip("'"))
                continue
            for word in re.split(r"[=, ]", option):
                if "/" in word and not word.startswith(("/", "-", "\\", "'", "$")):
                    recipe.uses.append(word)

    # ---- Java ----------------------------------------------------------------

    def _java(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Recipe:
        recipe, info = Recipe(), self.java.info(module, variant)
        needed, unused = set(), set()
        for action in reversed(info.actions):
            if action.rule in UNUSED and not needed.intersection(action.outs):
                unused.update(action.outs)
            else:
                needed.update(action.ins, action.implicits)
        for action in info.actions:
            if action.rule == "writeFile":
                recipe.texts[action.outs[0]] = action.vars["content"] + "\n"
            elif not unused.intersection(action.outs) and (action.rule != R8_RULES or variant.target.is_device):
                recipe.steps.append(self._java_step(action, module))
        if not variant.target.is_device and (module.type in JAVA_BINARY_TYPES or module.name in JAVA_TOOLS):
            self._install_java(module, properties, variant, info.output, recipe)
        if module.name in HEADERS_ONLY:
            needed = {o for s in recipe.steps for o in s.outs if "/turbine-combined/" in o}
            for step in reversed(recipe.steps):
                needed.update(step.ins if needed.intersection(step.outs) else ())
            recipe.steps = [s for s in recipe.steps if needed.intersection(s.outs)]
        if module.name != "platform-bootclasspath":
            self._split(self.flags.out_dir(module, variant), recipe)
        return recipe

    def _java_step(self, action: Action, module: TreeModule) -> Step:
        step = step_of(action)
        programs, files = tools_of(step.command)
        step.ins = unique(step.ins + [self._tool(name, module) for name in programs] + files)
        if f"{JDK}/bin:$PATH" not in step.command and any(self._is_java(name, module) for name in programs):
            step.command = f"export PATH={JDK}/bin:$PATH && {step.command}"
        return step

    def _is_java(self, name: str, module: TreeModule) -> bool:
        """Whether a program is a script that looks for Java."""
        found = self.resolver.find(name, module)
        return found is not None and found.type in JAVA_BINARY_TYPES

    def _split(self, directory: str, recipe: Recipe):
        """Have elements of their own for what needs others that are made from this one.

        These are the lists of the hidden API, and the compiled boot class path.
        """
        late, parts, images = {HIDDEN_API_FLAGS}, {}, self.java.preopt.boot.top
        if any(o.startswith(f"{images}/") for s in recipe.steps for o in s.outs):
            # The profile for the images needs the same jars
            self._late[images] = Recipe(recipe.steps)
            self._elsewhere.update((o, images) for s in recipe.steps for o in s.outs)
            recipe.steps = []
        for step in list(recipe.steps):
            if step.outs[0].startswith(f"{directory}/{PREOPT}/"):
                owner = f"{directory}/{PREOPT}"
            elif late.intersection(step.ins):
                owner = f"{directory}/{LATE}"
                late.update(step.outs)
                self._elsewhere.update(dict.fromkeys(step.outs, owner))
            else:
                continue
            parts.setdefault(owner, Recipe()).steps.append(step)
            recipe.steps.remove(step)
        for path in [p for p in recipe.texts if p.startswith(f"{directory}/{PREOPT}/")]:
            parts[f"{directory}/{PREOPT}"].texts[path] = recipe.texts.pop(path)
        self._late.update(parts)
        for owner in parts:
            self._owners[owner] = self._owners[directory]

    def _r8_rules(self, directory: str) -> Recipe:
        """The rules for R8 in a library for the build machine.

        Few of them are used, for libraries that are also part of apps. The program that finds the rules is made of
        such libraries itself, so they are not in the element of the library.
        """
        module, variant = self._owners[directory]
        return Recipe([self._java_step(a, module) for a in self.java.info(module, variant).actions if a.rule == R8_RULES])

    def _boot_images(self) -> Recipe:
        module = self.resolver.tree.find("dex_bootjars")
        if module is None:
            raise Unsupported("dex_bootjars")
        self._recipe(module, self.flags.device_common)
        return self._late[self.java.preopt.boot.top]

    def _server_jar(self, apex: str, name: str) -> Recipe:
        jar = self.java.preopt.jar_of(apex, name)
        return Recipe([Step(f"cp {jar} {SERVER_JARS}/{name}.jar", [f"{SERVER_JARS}/{name}.jar"], [jar])])

    def _preopt_options(self) -> Recipe:
        """Options for dex2oat, which depend on the version of the kernel. See dexpreopt/config.go."""
        root, collector = self.resolver.tree.find("dex_bootjars"), self.java.settings.variables.get("EnableUffdGc") or "default"
        level = self.java.settings.platform_sdk_version_full.partition(".")[0]
        extract, lz4, construct, dex2oat = (
            self._tool(n, root) for n in ("extract_kernel", "lz4", "construct_uffd_gc_flag", "dex2oatd"))
        programs = f"{HOST_OUT}/bin"
        value = f"--assume-value=Landroid/os/Build$VERSION;->SDK_INT:{level}"
        assumed = Step(f"{programs}/dex2oatd --help 2>&1 | grep -q -- --assume-value && echo -n '{value}' > {ASSUMED}",
                       [ASSUMED], [dex2oat])
        if collector != "default":
            option = "--runtime-arg -Xgc:CMC" if collector == "true" else ""
            return Recipe([assumed], texts={COLLECTOR: option, PROFILE_CODE: ""})
        kernel = self.java.preopt.kernel
        return Recipe([
            Step(f"{programs}/extract_kernel --tools lz4:{programs}/lz4 --input {kernel} --output-release {KERNEL}",
                 [KERNEL], [kernel, extract, lz4]),
            Step(f"{programs}/construct_uffd_gc_flag {KERNEL} {COLLECTOR}", [COLLECTOR], [KERNEL, construct]),
            assumed], texts={PROFILE_CODE: ""})

    def _framework_aidl(self, output: str, libraries: List[str]) -> Recipe:
        """The parcelables in the API, for modules with AIDL files. See createFrameworkAidl() in java/sdk.go."""
        recipe, parts = Recipe(), []
        for name in libraries:
            module = self.resolver.tree.find(name)
            if module is None:
                raise Unsupported(f"library {name}")
            tool = self._tool("sdkparcelables", module)
            for jar in self.java.info(module, self.flags.device_common).header_jars:
                part = f"out/soong/aidl/{os.path.splitext(os.path.basename(jar))[0]}.aidl"
                recipe.steps.append(Step(f"PATH={JDK}/bin:$PATH {HOST_OUT}/bin/sdkparcelables {jar} {part} "
                                         "--guarantee_stable", [part], [jar, tool, f"{JDK}/bin/java"]))
                parts.append(part)
        recipe.steps.append(Step(f"cat {' '.join(parts)} | sort -u > {output}", [output], parts))
        return recipe

    def _install_java(self, module, properties: Properties, variant: CcVariant, output: str, recipe: Recipe):
        """Programs for the build machine are an archive, and a script that runs it."""
        stem = properties.string("stem") or module.name
        recipe.installs[f"{HOST_OUT}/framework/{stem}.jar"] = output
        recipe.runtime.append(f"{JDK}/bin/java")
        if module.type in JAVA_BINARY_TYPES:
            wrapper = properties.string("wrapper")
            source = self.flags._expand_name(module, variant, wrapper)[0] if wrapper else JAR_WRAPPER
            script = self.flags.out_dir(module, variant, module.name)
            recipe.steps.append(Step(f"cp {source} {script} && chmod +x {script}", [script], [source]))
            recipe.installs[f"{HOST_OUT}/bin/{module.name}"] = script
        for dep in self.resolver.deps(module, variant):
            if dep.kind == "jni":
                found, resolved = self.resolver.resolve(module, variant, dep)
                if found is not None:
                    recipe.runtime.append(self.actions.build(found, resolved).output)

    # ---- Generated sources ---------------------------------------------------

    def _generated_sources(self, module, properties: Properties, variant: CcVariant, recipe: Recipe):
        actions = self.actions
        if actions._is_stub(module, properties, variant):
            recipe.steps.insert(0, self._stub_source(module, properties, variant, recipe))
            return
        if self.flags._reuses(module, variant):
            return
        if module.type == "artless_denylist" and properties.string("symbol_file"):
            recipe.steps.insert(0, self._denylist_source(module, properties, variant, recipe))
        if module.type == "cc_aconfig_library":
            recipe.steps.append(self.generators.aconfig_library(module, properties, variant))
        elif module.type.startswith("cc_atomslog"):
            recipe.steps.append(self.generators.atoms_library(module, properties, variant))
        aidl = [p for p in unique(self.flags.sources(module, variant)) if p.endswith(".aidl")]
        if aidl or properties.group("aidl").strings("libs"):
            recipe.steps += self.generators.aidl(module, properties, variant, aidl)
        for path in unique(self.flags.sources(module, variant)):
            extension = os.path.splitext(path)[1]
            generated = actions._generated(module, properties, variant, path)
            if generated == path:
                continue
            if extension == ".proto":
                recipe.steps.append(self._proto(module, properties, variant, path, generated, recipe))
            elif extension == ".sysprop":
                recipe.steps.append(self.generators.sysprop(module, variant, path, generated))
            elif extension == ".aidl":
                continue
            elif extension in (".l", ".ll"):
                options = " ".join(properties.group("lex").strings("flags"))
                recipe.steps.append(Step(
                    f"M4={BUILD_TOOLS}/m4 {BUILD_TOOLS}/flex {options} -o{generated} {path}", [generated], [path]))
            elif extension in (".y", ".yy"):
                recipe.steps.append(self._yacc(properties, path, generated))
            else:
                raise Unsupported(f"{extension} files")

    def _stub_source(self, module, properties: Properties, variant: CcVariant, recipe: Recipe) -> Step:
        """See ParseNativeAbiDefinition() and those that call it."""
        level = variant.version
        if module.type == "ndk_library":
            symbols, options = properties.string("symbol_file"), ""
        elif _is_llndk(properties, variant):
            symbols, options = properties.group("llndk").string("symbol_file"), "--llndk"
            if module.name == "libbinder_ndk" and variant.image == "product":
                options = "--systemapi"
            level = self.resolver.settings.platform_sdk_version_full.partition(".")[0]
        elif _is_public_stub(properties, variant):
            symbols, options, level = properties.group("vendor_public_library").string("symbol_file"), "", "current"
        else:
            symbols = properties.group("stubs").string("symbol_file")
            available = properties.strings("apex_available")
            in_platform = not available or "//apex_available:platform" in available
            options = "--systemapi" if in_platform else "--apex"
            if module.name not in self.resolver.ndk_libraries and "libclang_rt" not in module.name:
                options += " --no-ndk"
            if module.name in ("libc", "libm", "libdl", "libdl_android", "linker"):
                options = "--apex"
        if level.isdigit():
            level = native_api_level(level)
        path = next(iter(self.flags._expand_name(module, variant, symbols)), "") if symbols else ""
        if not path:
            raise Unsupported("stubs without a symbol file")
        gen_dir = self.flags.gen_dir(module, variant)
        outs = [os.path.join(gen_dir, name) for name in ("stub.c", "stub.map", "abi_symbol_list.txt")]
        tool = f"{HOST_OUT}/bin/ndkstubgen"
        recipe.uses.append(API_LEVELS)
        return Step(f"{tool} --arch {variant.target.arch} --api {level or 'current'} --api-map {API_LEVELS} {options} "
                    f"{path} {' '.join(outs)}", outs, [path, self._tool("ndkstubgen", module)])

    def _denylist_source(self, module, properties: Properties, variant: CcVariant, recipe: Recipe) -> Step:
        """See genNativeStubs() in cc/artless_denylist.go."""
        path = next(iter(self.flags._expand_name(module, variant, properties.string("symbol_file"))))
        gen_dir = self.flags.gen_dir(module, variant)
        outs = [os.path.join(gen_dir, name) for name in ("stub.c", "stub.map", "artless_blocked_symbol_list.txt")]
        recipe.uses.append(API_LEVELS)
        return Step(f"{HOST_OUT}/bin/ndkstubgen --arch {variant.target.arch} --api current --api-map {API_LEVELS} "
                    f"--artless-denylist --library-name {module.name.removesuffix('_denylist')}  {path} {' '.join(outs)}",
                    outs, [path, self._tool("ndkstubgen", module)])

    def _proto(self, module, properties: Properties, variant: CcVariant, path: Source, generated: str,
               recipe: Recipe) -> Step:
        proto = properties.group("proto")
        kind, plugin = proto.string("type"), proto.string("plugin")
        directory = self.flags.gen_dir(module, variant, "proto")
        options, ins = [], [path, self._tool("aprotoc", module)]
        if plugin:
            tool = self._tool(plugin if plugin.startswith("protoc-gen") else f"protoc-gen-{plugin}", module)
            output = f"--{plugin}_out=:{directory}"
            options.append(f"--plugin=protoc-gen-{plugin}={HOST_OUT}/bin/{os.path.basename(tool)}")
            ins.append(tool)
        elif kind.startswith("nanopb"):
            output = f"--nanopb_out=-T:{directory}"
            options.append(f"--plugin={HOST_OUT}/bin/protoc-gen-nanopb")
            ins += [self._tool("protoc-gen-nanopb", module), f"{os.path.splitext(path)[0]}.options"]
        else:
            output = f"--cpp_out={'lite' if kind == 'lite' else ''}:{directory}"
        includes = [os.path.normpath(os.path.join(module.path, d)) for d in proto.strings("local_include_dirs")]
        includes += proto.strings("include_dirs")
        base = "." if proto.bool("canonical_path_from_root", True) else path.removesuffix(path.relative).rstrip("/")
        for include in includes:
            ins += self.files.find(f"{include}/**/*.proto")
        ins += [p for p in self.flags.sources(module, variant) if p.endswith(".proto")]
        ins += self.flags.expand(module, variant, proto.strings("additional_deps"), [])
        header = os.path.splitext(generated)[0] + ".h"
        return Step(f"{HOST_OUT}/bin/aprotoc {output} -I {base} {' '.join(f'-I{i}' for i in includes)} "
                    f"{' '.join(options)} {path}", [generated, header], unique(ins))

    def _yacc(self, properties: Properties, path: str, generated: str) -> Step:
        yacc = properties.group("yacc")
        base = os.path.splitext(generated)[0]
        directory = os.path.dirname(generated)
        outs = [generated, f"{base}.h"] + [f"{directory}/{n}.hh" for n in ("location", "position")
                                          if yacc.bool(f"gen_{n}_hh")]
        # Soong replaces the name of the directory in #line, but not in include guards
        top = generated[:generated.index("/gen/yacc/") + len("/gen/yacc")]
        command = in_sbox(f"BISON_PKGDATADIR=prebuilts/build-tools/common/bison M4={BUILD_TOOLS}/m4 {BUILD_TOOLS}/bison -d "
                          f"{' '.join(yacc.strings('flags'))} --defines={base}.h -o {generated} {path}", top, outs)
        return Step(f"{command} && sed -i 's#{SBOX_OUT}#{top}#' {' '.join(outs)}", outs, [path])

    # ---- Other modules -------------------------------------------------------

    def _tool(self, name: str, module: TreeModule) -> str:
        """The output of a program for the build machine."""
        if f"{HOST_OUT}/bin/{name}" in PROVIDED:
            return f"{HOST_OUT}/bin/{name}"
        found = self.resolver.find(name, module)
        if found is None:
            raise Unsupported(f"tool {name}")
        if found.type in JAVA_TYPES:
            return self.java.info(found, CcVariant(self.resolver.common_target(device=False))).output
        target = next(t for t in self.resolver.targets if not t.is_device and t.is_64_bit)
        if self.resolver.properties(found, target).bool("symlink_preferred_arch"):  # this name is a link, see _install()
            return self.actions.build(found, CcVariant(target)).output
        return self.flags.out_dir(found, CcVariant(target), name)

    def _program(self, module: TreeModule, variant: CcVariant, tag: str) -> List[Source]:
        """A program as a source of another module."""
        output = self.apexes.output(module, variant)
        return [Source(output, os.path.basename(output))]

    def _genrule(self, module, properties: Properties, variant: CcVariant) -> Recipe:
        if properties.strings("common_os_srcs"):
            raise Unsupported("genrule with common_os_srcs")
        srcs = self._genrule_sources(module, properties, variant, properties.strings("srcs"))
        srcs += self._genrule_sources(module, properties, self.flags.device_first, properties.strings("device_first_srcs"))
        srcs += self._genrule_sources(module, properties, self.flags.device_common, properties.strings("device_common_srcs"))
        outs = self.flags.outputs(module, variant)
        command, tools = self._command(module, properties, variant, srcs, outs)
        if module.type == "cc_genrule" and "CC_" in command:
            # See genruleCmdModifier() in cc/genrule.go
            target = variant.target
            command = (f"CC_ARCH={target.arch} CC_NATIVE_BRIDGE= CC_MULTILIB={'lib64' if target.is_64_bit else 'lib32'} "
                       f"CC_OS={target.os} && {command}")
        # Many write the name of the output into it, and some write files that they do not list
        copied = [p for p in srcs if p.startswith("out/soong/")] if module.name in WRITES_NEXT_TO_INPUT else []
        command = in_sbox(f"{{ {one_line(command.rstrip('; '))}; }}", self.flags.gen_dir(module, variant),
                          list(map(str, outs)), copied)
        if re.search(r"(^|[\s;&|])unzip ", command):
            tools = tools + [UNZIP]
        if any(t.endswith(".jar") for t in tools):
            command = f'export PATH="$PWD/{JDK}/bin:$PATH" && {command}'
        if properties.bool("uses_order_only_build_number_file"):
            command = f"export OUT_DIR=out && {command}"
            tools = tools + [BUILD_NUMBER]
        return Recipe([Step(command, list(outs), unique(srcs + tools))])

    def _genrule_sources(self, module: TreeModule, properties: Properties, variant: CcVariant, names: List[str]) -> List[str]:
        """These can be libraries, too."""
        result = []
        for name in names:
            paths = self.flags.expand(module, variant, [name], properties.strings("exclude_srcs"))
            if not paths and name.startswith(":"):
                found, resolved = self.resolver.resolve(module, variant, Dep("source", name[1:]))
                if found is not None and found.type in CC_TYPES:
                    paths = [self.actions.build(found, resolved).output]
                elif found is not None and found.type not in GENRULE_TYPES | {"filegroup", "cc_preprocess_no_configuration"} | self.flags.file_types.keys():
                    raise Unsupported(f"genrule with {name}, of type {found.type}")
            result += paths
        return result

    def _command(self, module: TreeModule, properties: Properties, variant: CcVariant, srcs: List[str],
                 outs: List[Source]) -> Tuple[str, List[str]]:
        """That of a genrule, and the tools that it needs."""
        labels: Dict[str, List[str]] = {}
        first = ""
        tools = []
        for name in properties.strings("tools"):
            label = name.removeprefix(":")
            tool = label.partition("{")[0].rpartition(":")[2]
            path = self._tool(tool, module)
            tools.append(path)
            if path.endswith(".jar"):
                binary = self.resolver.find(tool, module).type in JAVA_BINARY_TYPES
                path = f"bin/{tool}" if binary else f"framework/{os.path.basename(path)}"
            else:
                path = f"bin/{os.path.basename(path)}"
            labels[label] = labels[f":{label}"] = [f"{HOST_OUT}/{path}"]
            first = first or label
        for name in properties.strings("tool_files"):
            labels[name] = self.flags._expand_name(module, variant, name)
            tools += labels[name]
            first = first or name
        for name in properties.strings("srcs"):
            labels[name] = self._genrule_sources(module, properties, variant, [name])
        for name in properties.strings("device_first_srcs"):
            labels[name] = self._genrule_sources(module, properties, self.flags.device_first, [name])
        for name in properties.strings("device_common_srcs"):
            labels[name] = self._genrule_sources(module, properties, self.flags.device_common, [name])
        for path in outs:
            labels[path.relative] = [path]
        prefixed = USES_ARGUMENTS.intersection(properties.strings("tools"))

        def input_path(path: str) -> str:
            return f"./{path}" if prefixed and path.startswith("out/soong/") and path not in outs else path

        gen_dir = self.flags.gen_dir(module, variant, *(["gensrcs"] if module.type == "gensrcs" else []))

        def replacement(match):
            name = match[1] or match[2]
            if match[0] == "$$":
                return "$"
            kind, _, label = name.partition(" ")
            if kind in ("location", "locations"):
                paths = labels.get(label.strip() or first)
                if paths is None:
                    raise Unsupported(f"genrule with label {label}")
                return " ".join(shell_escape(input_path(p)) for p in paths)
            values = {"in": list(map(input_path, srcs)), "out": outs, "genDir": [gen_dir]}
            if kind not in values:
                raise Unsupported(f"genrule with $({name})")
            return " ".join(map(shell_escape, values[kind]))

        return re.sub(r"\$\$|\$\(([^)]*)\)|\$\{([^}]*)\}", replacement, properties.string("cmd")), tools

    def _python(self, module, properties: Properties, variant: CcVariant) -> Recipe:
        """Instead of an archive with an interpreter, this makes a script that runs the files.

        They are compiled as in Soong, since many of these programs write their own name into their output.
        """
        recipe = Recipe()
        root = f"{HOST_OUT}/python/{module.name}"
        out_dir = self.flags.out_dir(module, variant, "python")
        seen: Set[int] = set()
        libraries = []
        host = next(t for t in self.resolver.targets if not t.is_device and t.is_64_bit)

        def add(library: TreeModule):
            if id(library) in seen:
                return
            seen.add(id(library))
            own = self.resolver.properties(library, variant.target)
            for name in own.strings("shared_libs"):
                found = self.resolver.find(name, library)
                if found is None:
                    raise Unsupported(f"Python extension {name}")
                output = self.actions.build(found, CcVariant(host, link="shared")).output
                target = os.path.normpath(os.path.join(own.string("pkg_path"), os.path.basename(output)))
                recipe.steps.append(Step(f"cp {output} {out_dir}/{target}", [f"{out_dir}/{target}"], [output]))
                recipe.installs[f"{root}/{target}"] = f"{out_dir}/{target}"
                recipe.runtime.append(output)  # brings the libraries that it needs
                libraries.append(output)
            files = self.flags.expand(library, variant, own.strings("srcs") + own.strings("data"),
                                      own.strings("exclude_srcs"))
            for path in files:
                target, source = os.path.normpath(os.path.join(own.string("pkg_path"), path.relative)), path
                if path.endswith(".proto"):
                    target, step = self._python_proto(library, own, path, target, out_dir)
                    recipe.steps.append(step)
                    source = step.outs[0]
                command = f"cp {source}"
                if target.endswith(".py"):
                    command, target = f"{PYTHON} -c '{PY_COMPILE}' {target} {source}", f"{target}c"
                recipe.steps.append(Step(f"{command} {out_dir}/{target}", [f"{out_dir}/{target}"], [source]))
                recipe.installs[f"{root}/{target}"] = f"{out_dir}/{target}"
            protos = library.name != "libprotobuf-python" and any(p.endswith(".proto") for p in files)
            for name in own.strings("libs") + ["libprotobuf-python"] * protos:
                found = self.resolver.find(name, library)
                if found is None:
                    raise Unsupported(f"Python library {name}")
                add(found)

        add(module)
        main = os.path.normpath(os.path.join(
            properties.string("pkg_path"), properties.string("main") or f"{module.name}.py"))
        script = self.flags.out_dir(module, variant, module.name)
        main = os.path.splitext(main)[0].replace("/", ".")
        # The extensions are not next to their libraries
        path = f"export LD_LIBRARY_PATH={HOST_OUT}/lib64\n" if libraries else ""
        recipe.texts[script] = (f"#!/bin/sh\n{path}PYTHONPATH={root}${{PYTHONPATH:+:$PYTHONPATH}} "
                                f"exec {PYTHON} -s -c '{PY_RUN}' {main} \"$0\" \"$@\"\n")
        recipe.installs[f"{HOST_OUT}/bin/{module.name}"] = script
        return recipe

    def _python_proto(self, module, properties: Properties, path: Source, target: str, out_dir: str) -> Tuple[str, Step]:
        """See genProto() in python/proto.go."""
        includes = properties.group("proto").strings("include_dirs")
        base = path.removesuffix(path.relative).rstrip("/")
        target = os.path.splitext(target)[0] + "_pb2.py"
        directory = os.path.join(out_dir, properties.string("pkg_path")).rstrip("/")
        ins = [path, self._tool("aprotoc", module), *self.files.find(f"{base}/**/*.proto")]
        for include in includes:
            ins += self.files.find(f"{include}/**/*.proto")
        return target, Step(f"{HOST_OUT}/bin/aprotoc --python_out=:{directory} -I {base} "
                            f"{' '.join(f'-I{i}' for i in includes)} {path}", [f"{out_dir}/{target}"], unique(ins))

    def _prebuilt_tool(self, module: TreeModule, properties: Properties, variant: CcVariant) -> Recipe:
        """Programs find their other files next to them, so this makes a script that runs the original."""
        if module.type == "llvm_prebuilt_build_tool":
            source, deps = f"{self.clang}/{module.name}", []
        else:
            source = self.flags._expand_name(module, variant, properties.string("src"))[0]
            deps = self.flags.expand(module, variant, properties.strings("deps"), [])
        script = self.flags.out_dir(module, variant, module.name)
        installs = {f"{HOST_OUT}/bin/{module.name}": script}
        # Those that nothing provides come along with the script
        installs.update({p: p for p in (source, *deps) if self._provider(p) is None})
        java = "java" in properties.strings("runtime_host_tool_deps")
        path = f'export PATH="$PWD/{JDK}/bin:$PATH"\n' if java else ""
        deps += [f"{JDK}/bin/java"] * java
        return Recipe(texts={script: f'#!/bin/sh\n{path}exec {source} "$@"\n'}, uses=[source, *deps],
                      # All have the base
                      runtime=[p for p in (source, *deps) if self._provider(p) not in (None, BASE)],
                      installs=installs)

    # ---- Writing -------------------------------------------------------------

    @functools.lru_cache(maxsize=None)
    def element_name(self, directory: str) -> str:
        """For a directory below out/, or a file that has an element of its own."""
        name = f"{self.group}/modules/" + os.path.relpath(directory, INTERMEDIATES)
        if len(name) > MAX_NAME:
            # BuildStream makes one directory name of it, which file systems limit to 255 bytes
            name = f"{name[:MAX_NAME - 9].rstrip('/')}-{hashlib.sha256(name.encode()).hexdigest()[:8]}"
        return name + ".bst"

    def headers_name(self, directory: str) -> str:
        return f"{self.group}/headers/{directory}.bst"

    def write(self, root: str):
        """Write all elements below a directory of a BuildStream project."""
        include_dirs = {d for r in self.recipes.values() for d in r.include_dirs + self._source_dirs(r)
                        if not d.startswith("out/") and not self._provider(d)}
        links: Dict[str, List[str]] = {}
        pending = [self.files.real_path(d) for d in include_dirs]
        while pending:
            directory = pending.pop()
            if directory not in links and self.files.is_directory(directory):
                links[directory] = self._linked(directory)
                pending += links[directory]
        nested: Dict[str, List[str]] = {d: [] for d in sorted(links)}
        for directory in nested:
            parent = os.path.dirname(directory)
            while parent and parent not in links:
                parent = os.path.dirname(parent)
            if parent:
                nested[parent].append(directory)
        for directory, inner in nested.items():
            self._write_headers(root, directory, inner)
        # Links can lead back and forth, so what they lead to can't be dependencies of the elements with the headers
        self._headers = {d: self._reached(d, links, nested) for d in links}
        for directory, recipe in self.recipes.items():
            self._write_recipe(root, directory, recipe)
        for name, files in self._crates.items():
            lines = ["kind: import", "", "sources:", "- kind: aosp_tree", "  directory: aosp", "  files:"]
            self._write(root, name, "\n".join(lines + [f"  - {_quote(p)}" for p in files]) + "\n")

    @functools.lru_cache(maxsize=None)
    def _crate_sources(self, directory: str) -> List[str]:
        """The elements with the sources of a crate: one for its files, and those that make others."""
        crate = self.recipes[directory].crate
        if not crate:
            return []
        name, *paths = crate
        # rust.bst has those of the standard library
        own = [p for p in paths if not p.startswith(("out/", "prebuilts/rust-toolchain/")) and self.files.is_file(p)]
        if own:
            self._crates.setdefault(name, {}).update(dict.fromkeys(own))
        owners = unique(self._owner(p) for p in paths if p.startswith("out/"))
        return [name] * bool(own) + [self.element_name(o) for o in owners if o in self.recipes and o != directory]

    def write_group(self, root: str, name: str, directories: Iterable[str]):
        """An element to build many others at once, with the elements that were split off from these."""
        names = sorted({self.element_name(os.path.join(d, part).rstrip("/"))
                        for d in directories for part in ("", LATE, PREOPT)
                        if os.path.join(d, part).rstrip("/") in self.recipes})
        self._write(root, name, "\n".join(["kind: stack", "", "depends:"] + [f"- {_quote(n)}" for n in names]) + "\n")

    @staticmethod
    def _reached(directory: str, links: Dict[str, List[str]], nested: Dict[str, List[str]]) -> List[str]:
        """A directory and all those that links in it lead to."""
        result, seen, pending = [directory], {directory}, [directory]
        while pending:
            current = pending.pop()
            for other in links[current] + nested[current]:
                if other not in seen:
                    seen.add(other)
                    pending.append(other)
                    if other not in nested[current]:
                        result.append(other)
        return result

    def _linked(self, directory: str) -> List[str]:
        """The other directories that symbolic links below a directory lead to."""
        result = []
        for link, target in self.files.links_below(directory).items():
            target = self.files.real_path(target)
            if not self.files.is_directory(target):
                if not HEADER.search(link):
                    continue
                target = os.path.dirname(target)
            if self._provider(target):
                continue
            inside = os.path.join(target, "").startswith(os.path.join(directory, ""))
            if not inside and self.files.is_directory(target):
                result.append(target)
        return unique(result)

    @staticmethod
    def _source_dirs(recipe: Recipe) -> List[str]:
        """Files can include those next to them."""
        return [os.path.dirname(p) for s in recipe.steps if s.language for p in s.ins if not p.startswith("out/")]

    @functools.lru_cache(maxsize=None)
    def _staged(self, path: str) -> Optional[Tuple[List[str], List[str]]]:
        """For a source file, what to have of the tree, and what else that leads to. None if there is no such file."""
        real = self.files.real_path(path)
        if self.files.is_file(path) or self.files.is_directory(path):
            return [path], [real] if real != path else []
        link = self.files.link_in(path)
        return ([], [link, real]) if link else None

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def _provider(path: str) -> Optional[str]:
        for prefix, element in PROVIDED.items():
            if path.startswith(prefix) or path + "/" == prefix:
                return element
        return None

    @staticmethod
    def _write(root: str, name: str, text: str):
        path = os.path.join(root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def _write_headers(self, root: str, directory: str, nested: List[str]):
        local = self.files.local_path(directory)
        if local:
            self._write(root, self.headers_name(directory), "\n".join([
                "kind: import", "", *(["runtime-depends:"] + [f"- {_quote(self.headers_name(d))}" for d in nested] + [""] if nested else []),
                "sources:"] + [line for path in self.files.below(directory) if not path.startswith(tuple(d + "/" for d in nested))
                               for line in ("- kind: local", f"  path: {_quote(self.files.local_path(path))}",
                                            f"  directory: {_quote(os.path.join('aosp', os.path.dirname(path)))}")]) + "\n")
            return
        projects = self.files.projects_below(directory)
        own = [directory] if self.files.project_of(directory) else []
        covered = tuple(os.path.join(d, "") for d in nested)
        places = own + [p for p in projects if p != directory and not os.path.join(p, "").startswith(covered)]
        lines = ["kind: import", ""]
        if nested:
            lines += ["runtime-depends:" if places else "depends:"]
            lines += [f"- {_quote(self.headers_name(d))}" for d in nested] + [""]
        if places:
            lines += ["sources:", "- kind: aosp_tree", "  directory: aosp", "  headers:"]
            lines += [f"  - {_quote(d)}" for d in places]
            if nested:
                lines += ["  except:"] + [f"  - {_quote(d)}" for d in nested]
        else:
            lines[0] = "kind: stack"
        self._write(root, self.headers_name(directory), "\n".join(lines) + "\n")

    def _makes(self, owner: str, path: str) -> bool:
        """If an element has a file, or a directory with files or in one."""
        if owner not in self._places:
            recipe = self.recipes[owner]
            files = {p for s in recipe.steps for p in s.outs} | set(recipe.texts) | set(recipe.installs)
            self._places[owner] = files, {d for p in files for d in parents(p)}
        files, directories = self._places[owner]
        return path in files or path in directories or any(d in files for d in parents(path))

    def _write_recipe(self, root: str, directory: str, recipe: Recipe):
        name = self.element_name(directory)
        ninja = os.path.splitext(name)[0] + ".ninja"
        depends: Dict[str, None] = {BASE: None}
        runtime: Dict[str, None] = {}
        files: Dict[str, None] = {}
        made = {p for s in recipe.steps for p in s.outs} | set(recipe.texts)
        if any(s.language or self.clang in s.command for s in recipe.steps):
            depends[CLANG] = None
        if any("soong_strip" in s.command for s in recipe.steps):
            depends[GO_TOOLS] = None

        def need(path: str, where: Dict[str, None]):
            if path in made:
                return
            provider = self._provider(path)
            if provider:
                where[provider] = None
            elif path.startswith("out/"):
                owner = self._owner(path)
                if owner in self.recipes:
                    if owner != directory:
                        where[self.element_name(owner)] = None
                else:
                    self.missing.setdefault(name, set()).add(path)
            elif self._staged(path) is not None:
                own, others = self._staged(path)
                files.update(dict.fromkeys(own))
                for other in others:
                    need(other, where)
            else:
                self.missing.setdefault(name, set()).add(path)

        for step in recipe.steps:
            for path in step.ins:
                need(path, depends)
                owner = self._owner(path) if path.startswith("out/") else None
                if owner in self.recipes and not self._makes(owner, path):
                    self.missing.setdefault(name, set()).add(path)
        for path in recipe.uses:
            need(path, depends)
        if recipe.crate:
            # The compiler reads the sources of other crates, if it finds them, when their macros are used
            for owner in unique(self._owner(p) for s in recipe.steps for p in s.ins if p.startswith("out/")):
                if owner in self.recipes and owner != directory:
                    depends.update(dict.fromkeys(self._crate_sources(owner)))
        for directory_ in unique(self._source_dirs(recipe) + recipe.include_dirs):
            # Sources can include others as well. What a link leads to has an element of its own.
            if directory_.startswith("out/") or self._provider(directory_) or self.files.link_in(directory_):
                continue
            for path in self.files.find(f"{directory_}/*"):
                if INCLUDED.search(path):
                    need(path, depends)
        has_asm = any(p.endswith(".asm") for s in recipe.steps for p in s.ins)
        for path in unique(recipe.include_dirs + self._source_dirs(recipe)):
            if path == os.path.join(os.path.dirname(self.clang), "include"):
                depends[LLVM_HEADERS] = None
            if path.startswith("out/") or self._provider(path):
                need(path, depends)
                continue
            if self.files.link_in(path):
                files[self.files.link_in(path)] = None
            reached = self._headers.get(self.files.real_path(path), [])
            for other in reached:
                depends[self.headers_name(other)] = None
            staged = tuple(d + "/" for d in reached)
            for other in reached:
                others = [p for pattern in OTHER_INCLUDES.get(other, []) for p in self.files.find(pattern)
                          if has_asm or not p.endswith(".asm")]
                for extra in self._extra_includes(other) + others:
                    if not extra.startswith(staged) or not HEADER.search(extra):
                        need(extra, depends)
        for path in recipe.runtime:
            need(path, runtime)

        lines = ["kind: aosp_ninja", "", "build-depends:"] + [f"- {_quote(d)}" for d in depends]
        if runtime:
            lines += ["", "runtime-depends:"] + [f"- {_quote(d)}" for d in runtime]
        lines += ["", "sources:", "- kind: local", f"  path: {_quote(os.path.join('elements', ninja))}"]
        for path in [p for p in files if self.files.local_path(p)]:
            lines += ["- kind: local", f"  path: {_quote(self.files.local_path(path))}",
                      f"  directory: {_quote(os.path.dirname(path))}"]
            del files[path]
        if files:
            lines += ["- kind: aosp_tree", "  files:"] + [f"  - {_quote(p)}" for p in files]
        for (project, patch), changed in self._patches.items():
            if not files.keys().isdisjoint(changed):
                lines += ["- kind: aosp_patch", f"  path: {_quote(patch)}", f"  directory: {_quote(project)}"]
        lines += ["", "config:", f"  ninja-file: {_quote(os.path.basename(ninja))}", f"  output: {_quote(directory)}"]
        more = [EMPTY] * any(f" {EMPTY}" in s.command for s in recipe.steps) + [d for s in recipe.steps for d in s.directories]
        if more:
            lines += ["  directories:"] + [f"  - {_quote(d)}" for d in unique(more)]
        elsewhere = {p: p for p in made if not p.startswith(directory + "/")}
        if elsewhere.keys() - recipe.installs.keys():
            recipe.installs.update(sorted(elsewhere.items()))
        if recipe.installs:
            lines += ["  installs:"] + [f"    {_quote(k)}: {_quote(v)}" for k, v in recipe.installs.items()]
        self._write(root, name, "\n".join(lines) + "\n")
        self._write(root, ninja, self._ninja(recipe))

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def _extra_includes(directory: str) -> List[str]:
        """What the files in a directory, and below it, include from elsewhere."""
        result = list(EXTRA_INCLUDES.get(directory, []))
        for name in EXTRA_NAMES[bisect.bisect_left(EXTRA_NAMES, directory + "/"):]:
            if not name.startswith(directory + "/"):
                break
            result += EXTRA_INCLUDES[name]
        return unique(result)

    def _ninja(self, recipe: Recipe) -> str:
        lines = ["builddir = /tmp/ninja", "", "rule run", "  command = $cmd", "  description = $out", "",
                 "rule run_rsp", "  command = $cmd", "  description = $out", "  rspfile = $out$suffix",
                 "  rspfile_content = $response", "",
                 # The options can be too many for a command line
                 "rule cc", f"  command = PWD=/proc/self/cwd {self.clang}/$compiler -c @$out.flags -o $out $in",
                 "  description = $in", "  rspfile = $out.flags", "  rspfile_content = $flags", ""]
        for language, options in recipe.flags.items():
            lines += [f"flags_{language.replace('+', 'x')} = {ninja_escape(response_escape(options))}"]
        # What is made of the linked program for a sandbox comes last instead
        generated = [p for s in recipe.steps if not s.language for p in s.outs if "/gen/" in p and "/gen/lfi_bind_" not in p]
        generated += [p for p in recipe.texts if "/gen/" in p]
        for path, text in recipe.texts.items():
            content = printf_escape(text)
            command, response = f"printf %b '{content}' > {path} && chmod +x {path}", []
            if len(content) > MAX_COMMAND:
                command = f'printf %b "$(cat {path}.rsp)" > {path} && chmod +x {path}'
                response = [f"  response = {ninja_escape(content)}", "  suffix = .rsp"]
            lines += ["", f"build {ninja_path(path)}: {'run_rsp' if response else 'run'}",
                      f"  cmd = {ninja_escape(command)}", *response]
        for step in recipe.steps:
            outs, ins = " ".join(map(ninja_path, step.outs)), " ".join(map(ninja_path, unique(step.ins)))
            if step.language:
                compiler = "clang++" if step.language == "c++" else "clang"
                order = " || " + " ".join(map(ninja_path, generated)) if generated else ""
                lines += ["", f"build {outs}: cc {ins}{order}", f"  compiler = {compiler}",
                          f"  flags = $flags_{step.language.replace('+', 'x')}"]
                continue
            if step.response is not None and len(step.outs) > 1:
                outs = outs.replace(" ", " | ", 1)  # the name of the response file comes from the first
            command, response, file = step.command, step.response, step.response_file
            if response and "\n" in response:
                # Ninja has no line breaks in variables
                path = file or f"{step.outs[0]}{step.suffix}"
                command = f'printf %b "$(cat {path}.escaped)" > {path} && {command}'
                response, file = printf_escape(response), f"{path}.escaped"
            lines += ["", f"build {outs}: {'run' if response is None else 'run_rsp'} {ins}", f"  cmd = {ninja_escape(command)}"]
            if response is not None:
                lines += [f"  response = {ninja_escape(response)}", f"  suffix = {step.suffix}"]
                if file:
                    lines.append(f"  rspfile = {ninja_escape(file)}")
        return "\n".join(lines) + "\n"


def patched_files(project: str, path: str) -> List[str]:
    """What a patch in the format of git changes, by path in the tree."""
    with open(path, encoding="utf-8") as f:
        return [os.path.join(project, name) for name in re.findall(r"^\+\+\+ b/(\S+)", f.read(), re.M)]


def _quote(text: str) -> str:
    return text if re.fullmatch(r"[A-Za-z][\w/.+-]*", text) else json.dumps(text)


def load_api_levels(android_dir: str) -> Dict[str, int]:
    """The numbers of the releases, for API_LEVELS: see getApiLevelsMapReleasedVersions()."""
    with open(os.path.join(android_dir, "api_levels.go"), encoding="utf-8") as f:
        source = f.read()
    body = re.search(r"func getApiLevelsMapReleasedVersions.*?\{\n(.*?)\n\t\}, nil", source, re.S)[1]
    return {name: int(level) for name, level in re.findall(r'"([^"]+)":\s*(\d+)', body)}
