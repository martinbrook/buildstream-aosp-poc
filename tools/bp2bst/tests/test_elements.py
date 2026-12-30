import json
import os
import re
import subprocess
import tempfile
import unittest

import yaml

from tools.bp2bst.cc_actions import Action
from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.cc_flags import CcFlags
from tools.bp2bst.elements import Elements, response_escape
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.generators import Recipe, Step, in_sbox, one_line
from tools.bp2bst.git_tree import GitTree
from tools.bp2bst.java_actions import JavaActions
from tools.bp2bst.java_module import JavaInfo
from tools.bp2bst.other_deps import OtherResolver
from tools.bp2bst.parser import parse_string
from tools.bp2bst.tests.test_cc_actions import PLAIN
from tools.bp2bst.tests.test_cc_flags import DEVICE, HOST, NoDefaults
from tools.bp2bst.rust_actions import Actions
from tools.bp2bst.tree import Tree


def git(directory, *arguments):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", directory, *arguments],
                          check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


class ProjectsTest(unittest.TestCase):
    """With two git projects: d, and e/f with a link to d."""

    FILES = {
        "d": {"a.c": "", "inc/a.h": "", "inc/more/b.h": "", ".hidden/c.c": "", "link": "->inc", "gen.sh": ""},
        "e/f": {"x.y": "", "all/d": "->../../../d/inc", "all/.style": "->../../../d/gen.sh"},
    }

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = temporary.name
        manifest = {}
        for number, (project, files) in enumerate(self.FILES.items()):
            repo = os.path.join(self.root, "git", str(number))
            for name, content in files.items():
                path = os.path.join(repo, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                if content.startswith("->"):
                    os.symlink(content[2:], path)
                else:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(content)
            git(repo, "init", "--quiet")
            git(repo, "config", "uploadpack.allowAnySHA1InWant", "true")
            git(repo, "config", "uploadpack.allowFilter", "true")
            git(repo, "add", "--all")
            git(repo, "commit", "--quiet", "--message=x")
            manifest[project] = [str(number), git(repo, "rev-parse", "HEAD")]
        path = os.path.join(self.root, "manifest.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(manifest, f)
        self.files = GitTree(path, os.path.join(self.root, "cache"), f"file://{self.root}/git/")


class GitTreeTest(ProjectsTest):
    def test_files(self):
        self.assertEqual(self.files.project_of("e/f/x.y"), "e/f")
        self.assertIsNone(self.files.project_of("e/x"))
        self.assertTrue(self.files.is_file("d/inc/a.h"))
        self.assertFalse(self.files.is_file("d/inc"))
        self.assertTrue(self.files.is_directory("d/inc"))
        self.assertTrue(self.files.is_directory("e"))
        self.assertFalse(self.files.is_directory("d/in"))
        self.assertEqual(self.files.below("d/inc"), ["d/inc/a.h", "d/inc/more/b.h"])

    def test_local(self):
        self.files.add_local("own", os.path.join(self.root, "somewhere"))
        self.assertIsNone(self.files.local_path("d/a.c"))
        os.makedirs(os.path.join(self.root, "else", "sub"))
        with open(os.path.join(self.root, "else", "sub", "x.c"), "w", encoding="utf-8"):
            pass
        self.files.add_local("other", os.path.join(self.root, "else"))
        self.assertEqual(self.files.find("other/**/*.c"), ["other/sub/x.c"])
        self.assertEqual(self.files.local_path("other/sub/x.c"), os.path.join(self.root, "else/sub/x.c"))

    def test_find(self):
        self.assertEqual(self.files.find("d/**/*.h"), ["d/inc/a.h", "d/inc/more/b.h"])
        self.assertEqual(self.files.find("d/*/*.h"), ["d/inc/a.h"])
        self.assertEqual(self.files.find("d/**/*.c"), ["d/a.c"])

    def test_find_in_link(self):
        self.assertEqual(["e/f/all/d/a.h", "e/f/all/d/more/b.h"], self.files.find("e/f/all/d/**/*.h"))
        self.assertEqual([], self.files.find("e/f/all/**/*.h"))

    def test_hidden_files(self):
        for pattern, expected in (("**/*", False), ("*", False), ("?style", False), (".s*", True), (".style", True)):
            with self.subTest(pattern=pattern):
                self.assertEqual(expected, "e/f/all/.style" in self.files.find(f"e/f/all/{pattern}"))

    def test_links(self):
        self.assertEqual(self.files.links_below("e/f/all"), {"e/f/all/d": "d/inc", "e/f/all/.style": "d/gen.sh"})
        self.assertEqual(self.files.real_path("e/f/all/d/a.h"), "d/inc/a.h")
        self.assertEqual(self.files.link_in("d/link/a.h"), "d/link")
        self.assertEqual(self.files.real_path("d/a.c"), "d/a.c")


class ElementsTest(ProjectsTest):
    def _write(self, text, variant, patches=None):
        tree = Tree()
        tree.add_files({"d": parse_string(text.replace("PLAIN", PLAIN))})
        settings = Settings(find=self.files.find, variables={"DeviceName": "phone"})
        resolver = OtherResolver(tree, BuildConfig(), settings, [HOST, DEVICE])
        flags = CcFlags(resolver, NoDefaults())
        elements = Elements(Actions(flags, ""), JavaActions(flags, ""), self.files, "clang", patches=patches)
        elements.add(tree.find("x"), variant)
        elements.write(self.root)
        self.assertEqual((elements.missing, elements.unsupported), ({}, {}))
        return elements

    def _element(self, name):
        with open(os.path.join(self.root, name), encoding="utf-8") as f:
            return yaml.safe_load(f)

    def test_patch(self):
        """Elements with a file that a patch changes have that as well, and others do not."""
        patch = os.path.join(self.root, "x.patch")
        with open(patch, "w", encoding="utf-8") as f:
            f.write("--- a/a.c\n+++ b/a.c\n@@ -0,0 +1 @@\n+int a;\n")
        text = """
            cc_library_static { name: "x", srcs: ["a.c"], PLAIN }"""
        self._write(text, CcVariant(DEVICE, link="static"), {"d": [patch]})
        sources = self._element("android/modules/d/x/android_x86_64_static.bst")["sources"]
        self.assertEqual({"kind": "aosp_patch", "path": patch, "directory": "d"}, sources[-1])
        self._write(text, CcVariant(DEVICE, link="static"), {"e/f": [patch]})
        sources = self._element("android/modules/d/x/android_x86_64_static.bst")["sources"]
        self.assertNotIn("aosp_patch", [s["kind"] for s in sources])

    def test_long_name(self):
        prefix = "out/soong/.intermediates/"
        elements = self._write('cc_library { name: "x", srcs: ["a.c"], PLAIN }', CcVariant(DEVICE, link="static"))
        self.assertEqual(elements.element_name(prefix + "a/b"), "android/modules/a/b.bst")
        first, second = (elements.element_name(f"{prefix}{'a/' * 150}{n}") for n in "xy")
        self.assertLess(len(first), 230)
        self.assertNotEqual(first, second)

    def test_prebuilt_tool(self):
        """The files that a script runs come along with it, and so does Java."""
        self._write("""prebuilt_build_tool { name: "x", src: "gen.sh", deps: ["a.c"], runtime_host_tool_deps: ["java"] }""",
                    CcVariant(HOST))
        element = self._element("android/modules/d/x/linux_glibc_x86_64.bst")
        self.assertEqual({"out/host/linux-x86/bin/x", "d/gen.sh", "d/a.c"}, set(element["config"]["installs"]))
        self.assertEqual(["android-tools/jdk.bst"], element["runtime-depends"])

    def test_python_extension(self):
        """It is a file next to the others, and its libraries come along."""
        elements = self._write("""
            python_binary_host { name: "x", srcs: ["gen.sh"], libs: ["y"] }
            python_library_host { name: "y", pkg_path: "p/q", shared_libs: ["z"] }
            cc_library_host_shared { name: "z", srcs: ["a.c"], PLAIN }""", CcVariant(HOST))
        element = self._element("android/modules/d/x/linux_glibc_x86_64.bst")
        self.assertIn("out/host/linux-x86/python/x/p/q/z.so", element["config"]["installs"])
        self.assertEqual(["android/modules/d/z/linux_glibc_x86_64_shared.bst"], element["runtime-depends"])
        recipe, = (r for r in elements.recipes.values() if any("/python/x/" in p for p in r.installs))
        self.assertIn("LD_LIBRARY_PATH=out/host/linux-x86/lib64", "".join(recipe.texts.values()))

    def test_response_escape(self):
        options = r"""'-DA="\"/x\""' -Wl,\$O "a\"b'c" 'x' \'d"""
        self.assertEqual(response_escape(options), r"""'-DA="\\"/x\\""' -Wl,\$O "a\"b'c" 'x' \'d""")

    def test_library(self):
        self._write("""
            cc_library_static { name: "x", srcs: ["a.c"], static_libs: ["l"], include_dirs: ["e/f/all"], PLAIN }
            cc_library_static { name: "l", srcs: ["a.c"], export_include_dirs: ["inc/more"], PLAIN }""",
                    CcVariant(DEVICE, link="static"))
        element = self._element("android/modules/d/x/android_x86_64_static.bst")
        self.assertEqual(element["kind"], "aosp_ninja")
        # The files next to the source, the directory with a link, what the link leads to and that of the other library
        self.assertEqual({d for d in element["build-depends"] if d.startswith("android/headers/")}, {
            "android/headers/d.bst", "android/headers/e/f/all.bst", "android/headers/d/inc.bst",
            "android/headers/d/inc/more.bst"})
        self.assertEqual(element["sources"][1], {"kind": "aosp_tree", "files": ["d/a.c"]})
        headers = self._element("android/headers/d/inc.bst")
        self.assertEqual(headers["runtime-depends"], ["android/headers/d/inc/more.bst"])
        self.assertEqual(headers["sources"][0]["except"], ["d/inc/more"])

    def test_crate_sources(self):
        elements = self._write('cc_library { name: "x", srcs: ["a.c"], PLAIN }', CcVariant(DEVICE, link="static"))
        directory, other = "out/soong/.intermediates/d/y", "out/soong/.intermediates/d/z"
        elements._owners.update({directory: None, other: None})
        crate = ["android/crates/d/y.bst", "d/a.c", f"{directory}/gen/own.rs", f"{other}/gen/made.rs"]
        elements.recipes.update({directory: Recipe(crate=crate), other: Recipe()})
        self.assertEqual(elements._crate_sources(directory), ["android/crates/d/y.bst", "android/modules/d/z.bst"])
        self.assertEqual(list(elements._crates["android/crates/d/y.bst"]), ["d/a.c"])

    def test_genrule(self):
        elements = self._write("""genrule { name: "x", srcs: ["inc/a.h"], tool_files: ["gen.sh"], out: ["o.h"],
            cmd: "$(location) $$HOME < $(in) > $(out)" }""", CcVariant(HOST))
        recipe, = elements.recipes.values()
        gen = "out/soong/.intermediates/d/x/linux_glibc_x86_64/gen"
        self.assertIn("{ d/gen.sh $HOME < d/inc/a.h > ./out/o.h; }", recipe.steps[0].command)
        self.assertIn(f"mv $T/./out/o.h {gen}/o.h", recipe.steps[0].command)
        self.assertEqual(recipe.steps[0].ins, ["d/inc/a.h", "d/gen.sh"])

    def test_bpf(self):
        elements = self._write('bpf { name: "x", srcs: ["a.c"], cflags: ["-DX"], include_dirs: ["d/inc"] }', CcVariant(DEVICE))
        recipe, = elements.recipes.values()
        obj = "out/soong/.intermediates/d/x/android_x86_64/obj"
        self.assertIn("-I d -I d/inc -DX -g ", recipe.steps[0].command)
        self.assertEqual([s.outs for s in recipe.steps], [[f"{obj}/unstripped/d/a.o"], [f"{obj}/d/a.o"]])

    def test_cc_genrule(self):
        elements = self._write('cc_genrule { name: "x", out: ["o"], cmd: "$$CC_ARCH > $(out)" }', CcVariant(DEVICE))
        recipe, = elements.recipes.values()
        self.assertIn("{ CC_ARCH=x86_64 CC_NATIVE_BRIDGE= CC_MULTILIB=lib64 CC_OS=android && $CC_ARCH > ./out/o; }",
                      recipe.steps[0].command)

    def test_makes(self):
        elements = self._write('cc_library { name: "x", srcs: ["a.c"], PLAIN }', CcVariant(DEVICE, link="static"))
        elements.recipes["out/y"] = Recipe([Step("", ["out/y/gen/a", "out/y/made"], [])], texts={"out/y/b": ""})
        for path, expected in (("a", False), ("gen/a", True), ("gen", True), ("b", True), ("made/in/it", True),
                               ("gen/c", False)):
            self.assertEqual(elements._makes("out/y", f"out/y/{path}"), expected, path)

    def test_made_for_java(self):
        """The Java files of an xsd_config and the text of feature flags, which other modules don't need."""
        elements = self._write("""
            genrule { name: "x", out: ["o"], cmd: "touch $(out)" }
            genrule { name: "xsdc", out: ["xsdc"], cmd: "" }
            genrule { name: "soong_zip", out: ["soong_zip"], cmd: "" }
            genrule { name: "aconfig", out: ["aconfig"], cmd: "" }
            aconfig_declarations { name: "f", package: "p.f", srcs: ["a.c"] }
            java_library { name: "j", srcs: [":s"] }
            xsd_config { name: "s", srcs: ["a.xsd"], package_name: "p.q", root_elements: ["r"] }""", CcVariant(HOST))
        top, tree = "out/soong/.intermediates/d", elements.resolver.tree
        java = elements.flags.expand(tree.find("j"), elements.flags.device_common, [":s"], [])
        self.assertEqual(java, [f"{top}/s/gen/java/p_q_xsdcgen.srcjar"])
        directory = elements._owner(java[0])
        self.assertEqual(directory, f"{top}/s/gen/java")
        step, = elements._others[directory]().steps
        self.assertEqual(step.outs, java)
        self.assertIn(f"-p p.q -o {directory}/xsdc -j -r r && ", step.command)
        text = elements.java.aconfig_dump(tree.find("f"))
        self.assertEqual(text, f"{top}/f/aconfig-flags.txt")
        self.assertEqual(elements._owner(text), f"{top}/f/aconfig-flags")
        step, = elements._others[f"{top}/f/aconfig-flags"]().steps
        self.assertEqual((step.outs, step.ins[0]), ([text], f"{top}/f/f.aconfig.pb"))

    def test_notice(self):
        elements = self._write("""
            license { name: "l", license_text: ["LICENSE", "NOTICE"] }
            genrule { name: "x", out: ["o"], cmd: "touch $(out)" }
            java_library { name: "j", srcs: ["A.java"], static_libs: ["k"], libs: ["m"], hostdex: true, licenses: ["l"] }
            java_library { name: "k", srcs: ["K.java"], licenses: ["l2"] }
            java_library { name: "m", srcs: ["M.java"], licenses: ["l3"] }
            license { name: "l2", license_text: ["K"] } license { name: "l3", license_text: ["M"] }
            gen_notice { name: "n", for: ["j"], stem: "N", suffix: ".txt" }""", CcVariant(HOST))
        step, = elements._recipe(elements.resolver.tree.find("n"), elements.flags.device_common).steps
        self.assertEqual(step.outs, ["out/soong/.intermediates/d/n/android_common/N.txt"])
        self.assertEqual([p for p in step.ins if p.startswith("d/")], ["d/K", "d/LICENSE", "d/NOTICE"])
        self.assertIn("-i out/host/linux-x86/framework/j-hostdex.jar -i out/target/product/phone/", step.response)
        self.assertEqual(step.directories, ("d/.git",))

    def test_unzip(self):
        elements = self._write("""
            genrule { name: "x", srcs: ["a.c"], out: ["o"], cmd: "unzip -p $(in) b > $(out)" }
            genrule { name: "y", out: ["o"], cmd: "touch $(out)" }""", CcVariant(HOST))
        for name, expected in (("x", True), ("y", False)):
            module = elements.resolver.tree.find(name)
            step, = elements._genrule(module, elements.resolver.properties(module, HOST), CcVariant(HOST)).steps
            self.assertEqual(expected, "prebuilts/build-tools/path/linux-x86/unzip" in step.ins)
        self.assertEqual("android-tools/unzip.bst", elements._provider("prebuilts/build-tools/path/linux-x86/unzip"))

    def test_other_directories(self):
        """Commands can only write to the directories that an element names."""
        for command, expected in (("mkdir -p out/empty && ", ["out/empty"]), ("", None)):
            self._write(f'genrule {{ name: "x", out: ["o"], cmd: "{command}touch $(out)" }}', CcVariant(HOST))
            element = self._element("android/modules/d/x/linux_glibc_x86_64.bst")
            self.assertEqual(expected, element["config"].get("directories"))

    def test_sandbox_without_other_output(self):
        """When all of the output directory goes into an archive, nothing else may be in it."""
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "out", "host"))
            os.makedirs(os.path.join(root, "out", "x"))
            with open(os.path.join(root, "out", "host", "input"), "w", encoding="utf-8") as f:
                f.write("text")
            for option, expected in (("-D out/x", "host.txt o "), ("-D out/x/sub", "host host.txt o x ")):
                command = f"cat out/host/input > out/x/host.txt && touch out/x/o && : {option} && " \
                          "ls out/x | tr '\\n' ' ' > $R"
                subprocess.run(["sh", "-ec", in_sbox(command, "out/x", ["out/x/o"])], cwd=root, check=True,
                               env={**os.environ, "R": os.path.join(root, "names")})
                with open(os.path.join(root, "names"), encoding="utf-8") as f:
                    self.assertEqual(expected, f.read())

    def test_names_from_arguments(self):
        for tool, prefix in (("protologtool", "./"), ("other", "")):
            elements = self._write("""
                genrule { name: "x", out: ["o"], cmd: "touch $(out)" }
                genrule { name: "z", srcs: [":y", "a.c"], tools: ["TOOL"], out: ["o"], cmd: "$(location) $(in) $(location :y)" }
                genrule { name: "y", out: ["g"], cmd: "touch $(out)" }
                genrule { name: "TOOL", out: ["TOOL"], cmd: "touch $(out)" }""".replace("TOOL", tool), CcVariant(HOST))
            module, variant = elements.resolver.tree.find("z"), CcVariant(HOST)
            command, _ = elements._command(module, elements.resolver.properties(module, HOST), variant, [
                "out/soong/g", "d/a.c"], elements.flags.outputs(module, variant))
            self.assertIn(f" {prefix}out/soong/g d/a.c {prefix}out/soong/.intermediates/d/y/", command)

    def test_unused_steps(self):
        """These are only made when another step of the module reads their files."""
        elements = self._write("""
            genrule { name: "x", out: ["o"], cmd: "touch $(out)" }
            java_library { name: "j", srcs: ["A.java"], sdk_version: "none", system_modules: "none" }""", CcVariant(HOST))
        module, used = elements.resolver.tree.find("j"), Action("Cp", ["out/b"], ["out/a"])
        for actions, expected in (([], []), ([used], ["out/a", "out/b"])):
            info = JavaInfo()
            info.actions = [Action("aapt2Convert", ["out/a"], ["d/a.c"], {"format": "proto", "flags": ""})] + actions
            elements.java.info = lambda *_, info=info: info
            elements._tool = lambda *_: "tool"
            steps = elements._java(module, elements.resolver.properties(module, HOST), CcVariant(DEVICE)).steps
            self.assertEqual(expected, [o for s in steps for o in s.outs])

    def test_library_with_only_headers(self):
        for name, expected in (("j", True), ("http_engine_java_classes_stub", False)):
            elements = self._write("""
                genrule { name: "x", out: ["o"], cmd: "touch $(out)" }
                java_library { name: "NAME", srcs: ["A.java", "I.aidl"], sdk_version: "none", system_modules: "none" }
                """.replace("NAME", name), CcVariant(HOST))
            variant = elements.flags.device_common
            module = elements.resolver.tree.find(name)
            elements._tool = lambda *_: "tool"
            made = {os.path.basename(os.path.dirname(o)) for step in elements._java(
                module, elements.resolver.properties(module, variant.target), variant).steps for o in step.outs}
            with self.subTest(name=name):
                self.assertLessEqual({"turbine", "turbine-combined", "aidl"}, made)
                self.assertEqual("javac" in made, expected)

    def test_response_with_lines(self):
        """Ninja can't write these itself, so this runs the result. Other responses are as they were."""
        elements = self._write('genrule { name: "x", out: ["o"], cmd: "touch $(out)" }', CcVariant(HOST))
        text = "a=b  c\n--x='$y' \\\\\n"
        for file in ("", "own.txt"):
            step = Step(f"cp {file or 'o.rsp'} o", ["o"], [], response=text, response_file=file)
            ninja = elements._ninja(Recipe([step]))
            _, _, build = ninja.partition("build o: run_rsp")
            values = dict(re.findall(r"^  (\w+) = (.*)$", build, re.M))
            with tempfile.TemporaryDirectory() as directory:
                with open(os.path.join(directory, values["rspfile"]), "w", encoding="utf-8") as f:
                    f.write(values["response"].replace("$$", "$"))
                subprocess.run(["sh", "-c", values["cmd"].replace("$$", "$")], check=True, cwd=directory)
                with open(os.path.join(directory, "o"), encoding="utf-8") as f:
                    self.assertEqual(text, f.read())
        self.assertIn("  response = a b\n", elements._ninja(Recipe([Step("cp o.rsp o", ["o"], [], response="a b")])))

    def test_one_line(self):
        command = "printf '%s\\n' a | tr -d '\n' && echo \"$0\""
        self.assertEqual(one_line("a b"), "a b")
        self.assertNotIn("\n", one_line(command))
        self.assertEqual(subprocess.run(["bash", "-c", one_line(command)], stdout=subprocess.PIPE, check=True).stdout,
                         subprocess.run(["bash", "-c", command], stdout=subprocess.PIPE, check=True).stdout)


if __name__ == "__main__":
    unittest.main()
