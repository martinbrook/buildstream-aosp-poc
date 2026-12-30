"""The notices with the licences of a partition, NOTICE.xml.gz.

Soong writes what it knows of all modules into a database, see build/soong/android/compliance_metadata.go, and
gen_notice_xml reads that. Here every partition has a database of its own, with the modules that have a part in it.
"""

import csv
import io
import os
from typing import Callable, Dict, Iterable, List, Tuple

from .cc_actions import unique
from .cc_deps import CC_TYPES
from .cc_flags import NO_VARIANT, CcFlags, Source
from .filesystems import PREINSTALLED, Filesystems
from .generators import HOST_OUT, Recipe, Step, Unsupported
from .images import ODEX_MARKER
from .installs import Node
from .java_actions import JavaActions
from .java_deps import JAVA_TYPES
from .licenses import Licenses
from .other_deps import FILESYSTEM_TYPES, OtherResolver
from .properties import Properties
from .rust_actions import PREBUILT_TYPES, Actions, RustBuild
from .rust_deps import RUST_TYPES
from .tree import PRODUCT_DIRECTORY, TreeModule

BIN = f"{HOST_OUT}/bin"
OWN_LICENCE = "build/soong/licenses/LICENSE"  # of what the build makes itself
# The partitions where the notices name the static libraries too
WITH_LIBRARIES = {"vendor", "product", "system_ext"}
MODULES = ["id", "name", "package", "module_type", "base_module_type", "built_files", "installed_files", "static_dep_files",
           "whole_static_dep_files", "licenses", "pkg_default_applicable_licenses", "lic_license_text", "cipd_src",
           "prebuilt_src_file"]
CONVERTERS = {"java_device_for_host", "java_host_for_device"}  # these pass on the files of another module
FILES = ["installed_file", "module_path", "is_soong_module", "is_prebuilt_make_module", "product_copy_files",
         "kernel_module_copy_files", "is_platform_generated", "static_libs", "whole_static_libs", "license_text"]


class _Table:
    def __init__(self, columns: List[str]):
        self.columns, self._text = columns, io.StringIO()
        self._writer = csv.writer(self._text, lineterminator="\n")
        self._writer.writerow(columns)
        self.length = 0

    def add(self, **values: str):
        self._writer.writerow([self.length if c == "id" else values.get(c, "") for c in self.columns])
        self.length += 1

    def __str__(self) -> str:
        return self._text.getvalue()


class Notices:
    def __init__(self, flags: CcFlags, filesystems: Filesystems, java: JavaActions, actions: Actions, licenses: Licenses,
                 tool: Callable[[str, TreeModule], str]):
        self.flags, self.filesystems, self.licenses, self._tool = flags, filesystems, licenses, tool
        self.java, self.actions = java, actions
        self.resolver: OtherResolver = flags.resolver
        flags.file_types["notice_xml"] = self.outputs
        self._nodes: Dict[str, Node] = {}  # what makes the libraries

    def outputs(self, module: TreeModule, variant, tag: str) -> List[Source]:
        return [Source(self.flags.out_dir(module, variant, "NOTICE.xml.gz"), "NOTICE.xml.gz")]

    def recipe(self, module: TreeModule, variant) -> Recipe:
        partition = self.resolver.properties(module, variant.target).string("partition_name")
        top = f"out/target/product/{self.resolver.settings.variables['DeviceName']}"
        files, owners, generated = self._files(partition)
        installed: Dict[Tuple[int, object], List[str]] = {}
        for path, node in owners.items():
            installed.setdefault((id(node[0]), node[1]), []).append(f"{top}/{path}")
        nodes = {(id(m), v): (m, v) for m, v in owners.values()}
        libraries: Dict[str, Node] = {}
        modules, listing, texts = _Table(MODULES), _Table(FILES), set()
        todo, packages, named = list(nodes.values()), {}, {}
        while todo:
            node = todo.pop(0)
            key = (id(node[0]), node[1])
            static, whole = self._static(*node) if partition in WITH_LIBRARIES else ([], [])
            for path in [*static, *whole]:
                other = self._nodes.get(path)
                if other is not None and path not in libraries:
                    libraries[path] = other
                    if (id(other[0]), other[1]) not in nodes:
                        nodes[id(other[0]), other[1]] = other
                        todo.append(other)
            place = node[0].path if node[0].path != PRODUCT_DIRECTORY else "."
            licences = self.resolver.properties(node[0], node[1].target).strings("licenses")
            modules.add(name=node[0].name, package=place, module_type=node[0].type, licenses=" ".join(licences),
                        built_files=" ".join(self._built(*node)), installed_files=" ".join(installed.get(key, [])),
                        static_dep_files=" ".join(static), whole_static_dep_files=" ".join(whole))
            defaults = self.resolver.tree.default_licenses.get(node[0].path, [])
            packages[f"//{place}"] = defaults
            named.update({n: node[0] for n in [*licences, *defaults]})
        for package, licences in sorted(packages.items()):
            modules.add(name=package, module_type="package", pkg_default_applicable_licenses=" ".join(licences))
        for name, user in sorted(named.items()):
            licence = self.resolver.find(name, user)
            if licence is None or licence.type != "license":
                continue
            own = self.resolver.properties(licence, self.flags.device_common.target)
            single = [own.string("license_text")] if own.string("license_text") else []
            paths = sorted(set(self.flags.expand(licence, NO_VARIANT, own.strings("license_text") or single, [])))
            texts.update(paths)
            modules.add(name=name, package=licence.path, module_type="license", lic_license_text=" ".join(paths))
        for path in sorted(files):
            if path in generated:
                texts.add(OWN_LICENCE)
                listing.add(installed_file=f"{top}/{path}", is_platform_generated="Y", license_text=OWN_LICENCE)
            else:
                listing.add(installed_file=f"{top}/{path}", is_soong_module="Y")
        texts.update(self._metadata(m.path for m, _ in nodes.values()))

        database, output = (self.flags.out_dir(module, variant, n) for n in ("compliance-metadata.db", "NOTICE.xml.gz"))
        tables = {self.flags.out_dir(module, variant, f"{n}.csv"): (n, t) for n, t in (
            ("modules", modules), ("make_metadata", listing))}
        commands = [f"rm -f {database}", *(f'{BIN}/sqlite3_noicu {database} ".import --csv {path} {name}"'
                                           for path, (name, _) in tables.items())]
        commands.append(f"{BIN}/gen_notice_xml --output_file {output} --metadata {database} --partition {partition} "
                        f"--product_out {top} --soong_out out/soong")
        return Recipe([Step(" && ".join(commands), [output], [
            *tables, *sorted(texts), self._tool("sqlite3_noicu", module), self._tool("gen_notice_xml", module)])],
            texts={path: str(table) for path, (_, table) in tables.items()})

    # ---- What is on the partition ----------------------------------------------------

    def _files(self, partition: str) -> Tuple[List[str], Dict[str, Node], List[str]]:
        """All files on a partition, the modules of those that are from one, and those that are made for the image."""
        image, theirs = self._image(partition), self.flags.device_common
        contents = self.filesystems.contents(image, theirs)
        sources = [(contents, partition)]
        generated = self.filesystems.generated(image, theirs)
        if partition == "system":
            for name in self._others():
                sources.append((self.filesystems.contents(self.resolver.find(name, image), theirs, other=True), "system_other"))
                generated = [*generated, f"system_other/{ODEX_MARKER}"]
        files: List[str] = []
        owners: Dict[str, Node] = {}
        for found, place in sources:
            for path, file in found.files.items():
                node = found.makers[path]
                # Soong knows no licence for the lists of kernel modules, and leaves out what is merged
                if node[0].type == "prebuilt_kernel_modules" or PREINSTALLED.fullmatch(path):
                    continue
                full = f"{'root' if file.partition == 'root' else place}/{path}"
                files.append(full)
                owners[full] = node
        # The image makes the manifests of interfaces again, but they still belong to the modules
        manifests = {f"{partition}/{p}": n for p, n in self.filesystems.manifests(contents).items()}
        owners.update({p: n for p, n in manifests.items() if p in generated})
        return unique([*files, *generated]), owners, generated

    def _images(self) -> Iterable[TreeModule]:
        return (m for m in self.resolver.tree.all_modules() if m.type in FILESYSTEM_TYPES and self.resolver._in_product(m))

    def _image(self, partition: str) -> TreeModule:
        found = [m for m in self._images() if self._properties(m).string("partition_type", "system") == partition
                 and (m.name.endswith(f"_{partition}_image"))]
        found = [m for m in found if m.path == PRODUCT_DIRECTORY] or found  # else one that all products share
        if len(found) != 1:
            raise Unsupported(f"{len(found)} images for the partition {partition}")
        return found[0]

    def _others(self) -> List[str]:
        """The images whose apps have code on system_other."""
        return [n for m in self.resolver.tree.all_modules() if m.type == "android_system_other_image"
                and self.resolver._in_product(m) for n in self._properties(m).strings("preinstall_dexpreopt_files_from")]

    def _properties(self, module: TreeModule) -> Properties:
        return self.resolver.properties(module, self.flags.device_common.target)

    def _metadata(self, directories: Iterable[str]) -> List[str]:
        """The files that say what a project is, for the directories of modules: see get_metadata_file_path()."""
        found = set()
        for path in set(directories):
            while path and not self.licenses.files.is_file(f"{path}/METADATA"):
                path = os.path.dirname(path)
            if path:
                found.add(f"{path}/METADATA")
        return sorted(found)

    # ---- Static libraries --------------------------------------------------------------

    def _static(self, module: TreeModule, variant) -> Tuple[List[str], List[str]]:
        """The files of the static libraries in a module: see buildComplianceMetadataInfo() and buildComplianceMetadata()."""
        if module.type in CONVERTERS:
            return [], []
        if module.type in JAVA_TYPES:
            return self._java(module, variant), []
        if module.type not in CC_TYPES | RUST_TYPES or module.type in PREBUILT_TYPES:
            return [], []
        if module.type in RUST_TYPES:
            crates = []
            for dep in self.resolver.deps(module, variant):
                if dep.kind not in ("rustlib", "std", "static", "whole static"):
                    continue
                found, theirs = self.resolver.resolve(module, variant, dep)
                if found is None:
                    continue
                made = self.actions.build(found, theirs)
                self._add(found, theirs)
                if isinstance(made, RustBuild) and theirs.rust == "rlib":
                    crates.append(made.output)
            own = self.resolver.properties(module, variant.target)
            inputs = self.actions._rust_inputs(module, own, variant)
            return unique([*inputs.static_libs, *crates]), []
        for edge in self.flags.edges(module, variant):
            if edge.dep.kind in ("static", "whole static", "runtime static"):
                self._add(edge.module, edge.variant)
        for dep in self.resolver.deps(module, variant):
            if dep.kind == "crt":
                found, theirs = self.resolver.resolve(module, variant, dep)
                if found is not None:
                    self._add(found, theirs)
        inputs = self.actions._inputs(module, variant)
        # Soong leaves out what the compiler itself needs, but not for Rust
        late = [p for p in inputs.late_static if not os.path.basename(p).startswith("libclang_rt.builtins")]
        return unique([*inputs.static, *late, *inputs.crt_begin, *inputs.crt_end]), unique(inputs.whole_static)

    def _add(self, module: TreeModule, variant):
        if module.type in CONVERTERS:
            for dep in self.resolver.deps(module, variant):
                found, theirs = self.resolver.resolve(module, variant, dep)
                if found is not None and found.type in JAVA_TYPES:
                    self._add(found, theirs)
            return
        self._nodes.update(dict.fromkeys(self._built(module, variant), (module, variant)))

    def _built(self, module: TreeModule, variant) -> List[str]:
        """The files that others can refer to a module by."""
        if module.type in JAVA_TYPES:
            if module.type in CONVERTERS:
                return []
            info = self.java.info(module, variant)
            headers = [] if module.type.endswith("_import") else info.header_jars
            return unique(p for p in (info.output, *info.jars_with_resources, *headers) if p)
        if module.type in CC_TYPES | RUST_TYPES:
            made = self.actions.build(module, variant)
            return unique(p for p in (made.output, made.final, getattr(made, "file", "")) if p)
        return []

    def _java(self, module: TreeModule, variant) -> List[str]:
        files = set()
        for dep in self.resolver.deps(module, variant):
            if dep.kind != "static lib":
                continue
            found, theirs = self.resolver.resolve(module, variant, dep)
            if found is not None and found.type in JAVA_TYPES:
                info = self.java.info(found, theirs)
                files.update([*info.jars, *info.header_jars, *info.resource_jars])
                self._add(found, theirs)
        return sorted(files)
