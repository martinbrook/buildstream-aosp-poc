"""The libraries that an app or another module gets through <uses-library>: see class_loader_context.go."""

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

from .cc_deps import CcVariant
from .java_deps import BINARY_TYPES, JAVA_TYPES, OPTIONAL_COMPAT_LIBRARIES, is_shared_library
from .tree import TreeModule

if TYPE_CHECKING:
    from .java_actions import JavaActions

SDK_LIBRARY_TYPES = {"java_sdk_library", "java_sdk_library_import"}
# Their dependencies tell nothing about the libraries of those that use them
OTHER_TYPES = {"java_api_library", "java_api_contribution", "java_api_contribution_import", "java_system_modules",
               "java_system_modules_import", "droidstubs", "droiddoc", "javadoc", "prebuilt_stubs_sources",
               "java_genrule_combiner", "sdk_library_xml", "platform_compat_config", "bootclasspath_fragment",
               "systemserverclasspath_fragment", "platform_bootclasspath"}


@dataclass
class Context:
    """A library and those that it needs itself."""

    name: str
    optional: bool
    module: TreeModule
    variant: CcVariant
    libraries: List["Context"] = field(default_factory=list)


class ClassLoaderContexts:
    """The libraries of each module. Those for apps made for earlier versions of Android are not among them."""

    def __init__(self, java: "JavaActions"):
        self.java, self.resolver = java, java.resolver
        self._contexts: Dict[Tuple[int, CcVariant], List[Context]] = {}
        self._missing: Dict[Tuple[int, CcVariant], List[str]] = {}

    def of(self, module: TreeModule, variant: CcVariant) -> List[Context]:
        key = (id(module), variant)
        if key not in self._contexts:
            self._contexts[key] = self._find(module, variant)
        return self._contexts[key]

    def _find(self, module: TreeModule, variant: CcVariant) -> List[Context]:
        if module.type not in (JAVA_TYPES - OTHER_TYPES) | {"sdk_library_xml"} or not variant.target.is_device:
            return []
        own = self.resolver.properties(module, variant.target)
        required, optional = own.strings("uses_libs"), own.strings("optional_uses_libs")
        result: List[Context] = []

        def add(name: str, is_optional: bool, found: TreeModule, found_variant: CcVariant):
            if name in self.java.boot_jars:
                return
            for context in result:
                if context.name == name:
                    context.optional = context.optional and is_optional
                    return
            result.append(Context(name, is_optional, found, found_variant, self.of(found, found_variant)))

        deps = [(d, *self.resolver.resolve(module, variant, d)) for d in self.resolver.deps(module, variant)
                if d.kind in ("uses library", "lib", "static lib")]
        deps = [d for d in deps if d[1] is not None and d[1].type in JAVA_TYPES - OTHER_TYPES]
        for dep, found, other in deps:
            if dep.kind != "uses library" or self._implemented_by(found) not in ("", found.name):
                continue
            may_miss = found.name not in required and (
                found.name in optional or found.name in OPTIONAL_COMPAT_LIBRARIES)
            if may_miss and found.type in SDK_LIBRARY_TYPES and self._properties(found).bool("api_only"):
                continue
            add(self._properties(found).string("provides_uses_lib") or found.name, may_miss, found, other)
        if module.type in SDK_LIBRARY_TYPES:
            return result
        for dep, found, other in deps:
            library = self._library(found)
            if library and dep.kind != "static lib":
                add(library, library in optional, found, other)
            elif not library and all(c.name != found.name for c in result):
                names = {c.name for c in result}
                result += [replace(c) for c in self.of(found, other) if c.name not in names]
        return result

    def _properties(self, module: TreeModule, variant: Optional[CcVariant] = None):
        return self.resolver.properties(
            module, variant.target if variant else self.resolver.common_target(device=True))

    def _implemented_by(self, module: TreeModule) -> str:
        """The shared library that a module is a part of, such as its stubs."""
        if module.type in SDK_LIBRARY_TYPES:
            return module.name if is_shared_library(self._properties(module)) else ""
        name = self._properties(module).string("sdk_library")
        owner = self.resolver.find(name, module) if name else None
        return name if owner is not None and is_shared_library(self._properties(owner)) else ""

    def _library(self, module: TreeModule) -> str:
        """The name in <uses-library> of what is a library of that kind."""
        library = self._implemented_by(module)
        if library and module.name in (library, f"{library}.impl"):
            return library
        return self._properties(module).string("provides_uses_lib")

    def missing(self, module: TreeModule, variant: CcVariant) -> List[str]:
        """The optional libraries of a module, and of those that it uses, that are not in the source tree."""
        key = (id(module), variant)
        if key not in self._missing:
            self._missing[key] = []  # in case of a circle
            result = [n for n in self._properties(module, variant).strings("optional_uses_libs")
                      if self.resolver.find(n, module) is None]
            for dep in self.resolver.deps(module, variant) if module.type not in SDK_LIBRARY_TYPES else ():
                found, other = self.resolver.resolve(module, variant, dep)
                if found is not None and found.type in JAVA_TYPES - BINARY_TYPES - OTHER_TYPES and dep.kind != "source":
                    result += self.missing(found, other)
            self._missing[key] = list(dict.fromkeys(result))
        return self._missing[key]


def without(contexts: List[Context], excluded: List[str]) -> List[Context]:
    return [replace(c, libraries=without(c.libraries, excluded)) for c in contexts if c.name not in excluded]
