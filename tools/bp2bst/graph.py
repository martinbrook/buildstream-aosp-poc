"""Everything that a module needs, directly or indirectly."""

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Set, Tuple

from .cc_deps import CcVariant
from .evaluator import EvalError
from .other_deps import OtherResolver
from .tree import TreeModule

# A module and its variant, as in ("//art:dex2oat", "linux_glibc_x86_64")
Node = Tuple[str, str]


@dataclass
class Graph:
    # In the order in which they are found
    deps: Dict[Node, List[Node]] = field(default_factory=dict)
    # What the first is needed for by the second
    kinds: Dict[Tuple[Node, Node], str] = field(default_factory=dict)
    modules: Dict[Node, TreeModule] = field(default_factory=dict)
    variants: Dict[Node, CcVariant] = field(default_factory=dict)
    # What there is no module for, or what cannot be evaluated, and who needs it
    missing: Dict[str, str] = field(default_factory=dict)

    def cycle(self) -> List[Node]:
        """One of the cycles, empty if there is none."""
        done: Set[Node] = set()
        for start in self.deps:
            path: List[Node] = []
            on_path: Set[Node] = set()
            todo = [(start, False)]
            while todo:
                node, leave = todo.pop()
                if leave:
                    path.pop()
                    on_path.discard(node)
                    done.add(node)
                elif node in on_path:
                    return path[path.index(node):] + [node]
                elif node not in done:
                    path.append(node)
                    on_path.add(node)
                    todo.append((node, True))
                    todo += [(d, False) for d in self.deps[node]]
        return []


def walk(resolver: OtherResolver, start: Iterable[Tuple[TreeModule, CcVariant]]) -> Graph:
    graph = Graph()

    def node_of(module: TreeModule, variant: CcVariant) -> Node:
        node = f"//{module.namespace}:{resolver.tree.unique_name(module)}", variant.name
        if node not in graph.modules:
            graph.modules[node], graph.variants[node] = module, variant
            todo.append((node, variant))
        return node

    todo: List[Tuple[Node, CcVariant]] = []
    for module, variant in start:
        node_of(module, variant)
    while todo:
        node, variant = todo.pop()
        module = graph.modules[node]
        needed: List[Node] = []
        graph.deps[node] = needed
        try:
            for dep in resolver.deps(module, variant):
                found, resolved = resolver.resolve(module, variant, dep)
                if found is not None:
                    needed.append(node_of(found, resolved))
                    graph.kinds.setdefault((needed[-1], node), dep.kind)
                else:
                    graph.missing.setdefault(dep.name, f"{dep.kind} of {node[0]}")
        except EvalError as error:
            graph.missing.setdefault(node[0], str(error))
        graph.deps[node] = [n for n in dict.fromkeys(needed) if n != node]
    return graph
