import re
import unittest

from tools.bp2bst.cc_actions import Action
from tools.bp2bst.generators import Unsupported
from tools.bp2bst.java_steps import BIN, RULES, step_of, tools_of


class StepTest(unittest.TestCase):

    def test_variables(self):
        step = step_of(Action("jarjar", ["o.jar"], ["i.jar"], {
            "rulesFile": "r.txt", "total_shards": "1", "shard_index": "0"}, ["r.txt"]))
        self.assertIn("-jar out/host/linux-x86/framework/jarjar.jar process r.txt i.jar o.jar 1 0 && [ -e o.jar ]", step.command)
        self.assertEqual(["i.jar", "r.txt"], step.ins)
        self.assertIsNone(step.response)

    def test_response(self):
        step = step_of(Action("combineJarRsp", ["o.jar"], ["a.jar", "b$c.jar"], {"jarArgs": "-x"}))
        self.assertEqual(f"{BIN}/merge_zips --ignore-duplicates -j -x o.jar @o.jar.rsp", step.command)
        self.assertEqual("a.jar 'b$c.jar'", step.response)

    def test_shell_variables(self):
        step = step_of(Action("turbine", ["o.jar"], ["A.java"], {"outputs": "o.jar", "javaVersion": "21"}))
        self.assertTrue(step.command.endswith("for o in o.jar; do mv $o.tmp $o; done"))

    def test_command(self):
        step = step_of(Action("protoc_1", ["o.srcjar"], ["a.proto"], {"command": f"x && {BIN}/dep_fixer a.d && y $z"}))
        self.assertEqual("x && y $z", step.command)

    def test_unknown_rule(self):
        with self.assertRaises(Unsupported):
            step_of(Action("other", ["o"], [], {}))

    def test_rules_have_no_leftovers(self):
        for name, (command, _) in RULES.items():
            self.assertNotRegex(command, "[{}]", name)
            self.assertEqual([], re.findall(r"%[sd(]", command.replace('" -f %s"', "")), name)


class ToolsTest(unittest.TestCase):

    def test_programs(self):
        command = step_of(Action("signapk", ["o.apk"], ["i.apk"], {})).command
        self.assertEqual((["signapk"], ["prebuilts/jdk/jdk25/linux-x86/bin/java"]), tools_of(command))

    def test_kotlin(self):
        names, files = tools_of(RULES["kotlinc"][0])
        self.assertEqual(["zipsync", "gen-kotlin-build-file", "soong_zip"], names)
        self.assertIn("external/kotlinc/lib", files)

    def test_paths_of_modules(self):
        self.assertEqual(([], []), tools_of("cp out/soong/.intermediates/external/kotlinc/x/y.jar z"))


if __name__ == "__main__":
    unittest.main()
