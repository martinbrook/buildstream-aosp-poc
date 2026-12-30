import unittest
from dataclasses import replace

from tools.bp2bst.cc_actions import CcActions, Order
from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.cc_flags import CcFlags
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.other_deps import OtherResolver
from tools.bp2bst.parser import parse_string
from tools.bp2bst.tests.test_cc_flags import DEVICE, HOST, NoDefaults
from tools.bp2bst.tree import Tree

PLAIN = 'stl: "none", system_shared_libs: [], no_libcrt: true, nocrt: true, lto: { never: true }'


class CcActionsTest(unittest.TestCase):
    def _build(self, text, variant, name="x"):
        tree = Tree()
        tree.add_files({"d": parse_string(text.replace("PLAIN", PLAIN))})
        resolver = OtherResolver(tree, BuildConfig(), Settings(), [HOST, DEVICE])
        return CcActions(CcFlags(resolver, NoDefaults())).build(tree.find(name), variant)

    def _actions(self, *arguments, **named):
        def short(path):
            return path.replace("out/soong/.intermediates/d/", "")

        return {short(a.outs[0]): (a.rule, [short(p) for p in a.ins], {k: short(v) for k, v in a.vars.items()})
                for a in self._build(*arguments, **named).actions}

    def test_static_library(self):
        actions = self._actions("""
            cc_library_static { name: "x", srcs: ["a.c", "b.y"], static: { srcs: ["s.c"] }, whole_static_libs: ["w"], PLAIN }
            cc_library_static { name: "w", srcs: ["w.c"], PLAIN }""", CcVariant(DEVICE, link="static"))
        obj = "x/android_x86_64_static/obj"
        self.assertEqual(actions[f"{obj}/d/a.o"][:2], ("cc", ["d/a.c"]))
        generated = f"{obj}/.intermediates/d/x/android_x86_64_static/gen/yacc/d/b.o"
        self.assertEqual(actions["x/android_x86_64_static/x.a"][:2], ("ar", [
            "w/android_x86_64_static/obj/d/w.o", f"{obj}/d/a.o", generated, f"{obj}/static_library/d/s.o"]))

    def test_shared_library_reuses_objects(self):
        text = """cc_library { name: "x", srcs: ["a.c"], shared: { srcs: ["s.c"] }, static_libs: ["l", "m"], PLAIN }
            cc_library_static { name: "l", srcs: ["l.c"], PLAIN }
            cc_library_static { name: "m", static_libs: ["l"], srcs: ["m.c"], PLAIN }"""
        actions = self._actions(text, CcVariant(DEVICE, link="shared"))
        rule, objects, variables = actions["x/android_x86_64_shared/unstripped/x.so"]
        self.assertEqual((rule, objects), ("ld", [
            "x/android_x86_64_static/obj/d/a.o", "x/android_x86_64_shared/obj/shared_library/d/s.o"]))
        # m uses l
        self.assertEqual([w.split("/")[-1] for w in variables["libFlags"].split()], ["m.a", "l.a"])
        self.assertEqual(actions["x/android_x86_64_shared/before_final_validations/x.so"][0], "strip")

    def test_stubs(self):
        actions = self._actions("""cc_library { name: "x", srcs: ["a.c"], shared_libs: ["y"],
            stubs: { symbol_file: "x.map.txt", versions: ["30"] }, PLAIN }""", CcVariant(DEVICE, link="shared", version="30"))
        rule, objects, variables = actions["x/android_x86_64_shared_30/before_final_validations/x.so"]
        self.assertEqual(rule, "ld")
        self.assertEqual([o.split("/")[-1] for o in objects], ["stub.o"])
        self.assertEqual(variables["libFlags"], "")

    def test_host_binary_is_not_stripped(self):
        actions = self._actions("""cc_binary { name: "x", host_supported: true, srcs: ["a.c"], PLAIN }""", CcVariant(HOST))
        self.assertEqual(actions["x/linux_glibc_x86_64/x"][0], "ld")

    def test_static_binary(self):
        """The C library is there on its own and in the group. What is for a system goes first."""
        libraries = "\n".join(f'cc_library_static {{ name: "{n}", srcs: ["{n}.c"], PLAIN }}'
                              for n in ("l", "m", "libc", "libm", "libunwind", "libc++_static", "libc++demangle"))
        actions = self._actions("""cc_binary { name: "x", static_executable: true, srcs: ["a.c"], static_libs: ["l"],
            target: { android: { static_libs: ["m"] } }, system_shared_libs: ["libc", "libm"], no_libcrt: true, nocrt: true,
            lto: { never: true } }""" + libraries, CcVariant(DEVICE))
        flags = actions["x/android_x86_64/unstripped/x"][2]["libFlags"]
        self.assertEqual([w.split("/")[-1] for w in flags.split()], [
            "m.a", "l.a", "libc++_static.a", "libc++demangle.a", "libm.a", "libc.a", "libunwind.a",
            "-Wl,--start-group", "libc.a", "-Wl,--end-group"])

    def test_sandbox(self):
        text = """cc_library_static { name: "x", lfi_libs: ["b"], PLAIN }
            cc_binary { name: "b", srcs: ["b.c"], static_executable: true, version_script: "b.map", PLAIN }"""
        actions = self._actions(text, CcVariant(DEVICE, link="static"))
        made = "b/android_lfi_x86_64_lfi_stores_and_loads/gen/lfi_bind_gendir"
        self.assertEqual([a[1] for a in actions.values() if a[0] == "cc"], [[f"{made}/init.c"], [f"{made}/trampolines.S"]])
        actions = self._actions(text, CcVariant(replace(DEVICE, lfi=True)), name="b")
        program = "b/android_lfi_x86_64_lfi_stores_and_loads/unstripped/b"
        self.assertEqual(actions[f"{made}/lfi_verify.stamp"][:2], ("lfiVerify", [program]))
        self.assertEqual(actions[f"{made}/init.c"], ("lfiBind", [program], {"name": "b_box"}))

    def test_prebuilt(self):
        build = self._build("""cc_prebuilt_library_static { name: "x", srcs: ["x.a"], PLAIN }""",
                            CcVariant(DEVICE, link="static"))
        self.assertEqual((build.output, build.actions), ("d/x.a", []))

    def test_order(self):
        c = Order(["c"], [])
        a, b = Order(["a"], [c]), Order(["b"], [c])
        self.assertEqual(Order([], [a, b]).flatten(), ["a", "b", "c"])
        self.assertEqual(Order([], [c, a]).flatten(), ["a", "c"])


if __name__ == "__main__":
    unittest.main()
