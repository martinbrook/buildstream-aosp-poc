import unittest

from tools.bp2bst.cc_deps import CcVariant
from tools.bp2bst.evaluator import BuildConfig
from tools.bp2bst.generate import Settings
from tools.bp2bst.graph import Graph, walk
from tools.bp2bst.java_deps import common
from tools.bp2bst.other_deps import OtherResolver
from tools.bp2bst.parser import parse_string
from tools.bp2bst.tree import Tree
from tools.bp2bst.variants import Target


class GraphTest(unittest.TestCase):
    def test_walk(self):
        tree = Tree()
        tree.add_files({"": parse_string('phony { name: "x", required: ["y"] } phony { name: "y", required: ["z"] }')})
        device = Target("android", "x86_64")
        resolver = OtherResolver(tree, BuildConfig(), Settings(), [Target("linux_glibc", "x86_64"), device])
        graph = walk(resolver, [(tree.find("x"), CcVariant(common(device)))])
        names = {node[0].rpartition(":")[2]: [d[0].rpartition(":")[2] for d in deps] for node, deps in graph.deps.items()}
        self.assertEqual(names, {"x": ["y"], "y": []})
        self.assertEqual([n.rpartition(":")[2] for n in graph.missing], ["z"])
        self.assertEqual(graph.cycle(), [])

    def test_cycle(self):
        a, b, c = ("a", ""), ("b", ""), ("c", "")
        self.assertEqual(Graph({a: [b], b: [c], c: [b]}).cycle(), [b, c, b])
        self.assertEqual(Graph({a: [b, c], b: [c], c: []}).cycle(), [])


if __name__ == "__main__":
    unittest.main()
