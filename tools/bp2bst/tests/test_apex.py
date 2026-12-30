import unittest
from types import SimpleNamespace

from tools.bp2bst import ast
from tools.bp2bst.apex import ApexFile, Apexes, Contents
from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.cc_flags import NO_VARIANT, CcFlags
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.licenses import Licence, Licenses
from tools.bp2bst.other_deps import OtherResolver
from tools.bp2bst.parser import parse_string
from tools.bp2bst.properties import Properties
from tools.bp2bst.tests.test_cc_flags import DEVICE, HOST, NoDefaults
from tools.bp2bst.tree import Tree

LICENCES = '''
package { default_applicable_licenses: ["own"] }
license_kind { name: "BSD", conditions: ["notice"] }
license { name: "own", license_kinds: ["BSD"], license_text: ["NOTICE"] }
license { name: "named", package_name: "A b", license_kinds: ["BSD"], license_text: ["b", "a"] }
'''


class Files:
    """Every directory below external is a project."""

    @staticmethod
    def project_of(path):
        return "/".join(path.split("/")[:2]) if path.startswith("external/") else path.split("/")[0]

    @staticmethod
    def is_file(path):
        return path == "external/b/METADATA"


def make(**files):
    tree = Tree()
    tree.add_files({path.replace("_", "/"): parse_string(text) for path, text in files.items()})
    settings = Settings(find=lambda p: [p], variables={"DeviceName": "phone"})
    flags = CcFlags(OtherResolver(tree, BuildConfig(), settings, [HOST, DEVICE]), NoDefaults())
    return tree, flags, Licenses(flags, Files(), lambda tool, module: f"tool/{tool}")


class LicensesTest(unittest.TestCase):

    def test_from_the_directory_or_the_module(self):
        tree, _, licenses = make(d=LICENCES + 'filegroup { name: "x" } filegroup { name: "y", licenses: ["named"] }')
        self.assertEqual(licenses.of(tree.find("x")), Licence("", ("BSD",), ("notice",), ("d/NOTICE",)))
        self.assertEqual(licenses.of(tree.find("y")), Licence("A b", ("BSD",), ("notice",), ("d/a:A+b", "d/b:A+b")))
        self.assertEqual(licenses.of(tree.find("own")), Licence())

    def _parts(self, name, **files):
        tree, _, licenses = make(d=LICENCES, **files)
        module, variant = tree.find(name), CcVariant(DEVICE, link="shared")
        return [p.licence.texts[0] for p in licenses.parts(module, variant)]

    def test_shared_libraries_count_only_for_what_is_needed_directly(self):
        def library(name, kind, more=""):
            return (f'license {{ name: "{name}_licence", license_text: ["{name}"] }} {kind} {{ name: "{name}", '
                    f'licenses: ["{name}_licence"], system_shared_libs: [], stl: "none", nocrt: true, {more} }}')
        texts = self._parts("top", e=" ".join([
            library("top", "cc_library_shared", 'static_libs: ["part"]'),
            library("part", "cc_library_static", 'shared_libs: ["used"], whole_static_libs: ["inner"]'),
            library("inner", "cc_library_static", 'shared_libs: ["other"]'), library("used", "cc_library_shared"),
            library("other", "cc_library_shared")]))
        self.assertEqual([t for t in texts if t.startswith("e/")], ["e/inner", "e/part", "e/used"])


class ApexTest(unittest.TestCase):

    def _apexes(self, text=""):
        self.tree, flags, licenses = make(d=text)
        apexes = Apexes.__new__(Apexes)
        apexes.flags, apexes.resolver, apexes.settings, apexes.licenses = flags, flags.resolver, flags.resolver.settings, licenses
        apexes.java = SimpleNamespace(partition=lambda own: "system", place=lambda own: "system", release_flag=lambda name: None)
        return apexes

    def _links(self, apex, library):
        apexes = self._apexes('cc_library { name: "l", apex_available: [%s] }' % library)
        contents = Contents([ApexFile("o/l.so", "lib64", module=self.tree.find("l"), variant=CcVariant(DEVICE), is_transitive=t)
                             for t in (True, False)])
        apexes._link_to_system(self._own(apex), contents)
        return [f.link for f in contents.files]

    @staticmethod
    def _own(text):
        return Properties.of(ast.MapExpr(parse_string("x { %s }" % text).modules[0].properties))

    def test_libraries_that_the_system_has_are_links(self):
        self.assertEqual(self._links("updatable: false", ""), ["/system/lib64/l.so", ""])
        self.assertEqual(self._links("updatable: true", ""), ["", ""])
        self.assertEqual(self._links("updatable: false", '"com.x"'), ["", ""])

    def test_the_same_file_twice(self):
        module = SimpleNamespace(name="l")
        contents = Contents([ApexFile("o/l.so", "lib64", module=module, is_transitive=True), ApexFile("o/l.so", "lib64/"),
                             ApexFile("a", "etc")])
        self._apexes()._tidy(self._own(""), contents)
        self.assertEqual([(f.path, f.is_transitive) for f in contents.files], [("etc/a", False), ("lib64/l.so", False)])

    def test_modes(self):
        steps = []
        self._apexes()._modes(None, self._own(""), NO_VARIANT, [
            ApexFile("o/p", "bin", symlinks=["q"]), ApexFile("o/c", "etc/d"), ApexFile("o/r", ".")],
            lambda name: name, lambda *step: steps.append(step))
        command = steps[0][0]
        for line in ("/ 1000 1000 0755", "/bin/p 0 2000 0755", "/bin/q 0 2000 0755", "/etc 0 2000 0755", "/etc/d/c 1000 1000 0644",
                     "/. 0 2000 0755", "/r 1000 1000 0644"):
            self.assertIn(f"echo {line};", command)

    def test_links_of_programs(self):
        apexes, own = self._apexes(), self._own('suffix: "64", symlinks: ["a"], symlink_preferred_arch: true')
        self.assertEqual(apexes.symlinks(SimpleNamespace(name="p"), own, CcVariant(DEVICE)), ["a64", "p"])


if __name__ == "__main__":
    unittest.main()
