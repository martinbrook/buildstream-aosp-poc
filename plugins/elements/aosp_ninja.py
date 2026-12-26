"""aosp_ninja - run a ninja file from the top of an Android tree

What the element depends on, and its sources, are staged at their places in the
tree, below %{aosp-root}. The only places that can be written to are the
directory for the output, as given with ``output``, and those of files made
elsewhere, as given with ``installs`` and ``directories``.

.. code:: yaml

   kind: aosp_ninja

   config:
     # The file to run, a source of this element
     ninja-file: x.ninja

     # Directory for the output, relative to the top of the tree
     output: out/soong/.intermediates/system/x/x/android_x86_64

     # Copies of files of the output, relative to the top of the tree. A file that is made elsewhere is its own copy.
     installs:
       out/host/linux-x86/bin/x: out/soong/.intermediates/system/x/x/linux_glibc_x86_64/x

     # Other directories that commands need, relative to the top of the tree. What is written there is not kept.
     directories:
     - out/empty
"""

import os
import shlex

from buildstream import Element


class AospNinjaElement(Element):

    BST_MIN_VERSION = "2.5"
    BST_FORBID_RDEPENDS = False

    def configure(self, node):
        node.validate_keys(["ninja-file", "output", "installs", "directories"])
        self.ninja_file = node.get_str("ninja-file")
        self.output = node.get_str("output")
        installs = node.get_mapping("installs", {})
        self.directories = node.get_str_list("directories", [])
        self.installs = {target: installs.get_str(target) for target in installs.keys()}

    def preflight(self):
        pass

    def get_unique_key(self):
        # Changed with the commands below
        key = {"version": 1, "ninja-file": self.ninja_file, "output": self.output, "installs": self.installs}
        if self.directories:  # not in the key of all others, which would build them again
            key["directories"] = self.directories
        return key

    def configure_sandbox(self, sandbox):
        self.root = self.get_variable("aosp-root")
        self.install_root = self.get_variable("install-root")
        sandbox.set_work_directory(self.root)
        for directory in self._writable() + self.directories:
            sandbox.mark_directory(os.path.join(self.root, directory))
        sandbox.mark_directory(self.install_root)
        sandbox.set_environment(self.get_environment())

    def _writable(self):
        """The directories with output, without those in others."""
        result = {self.output} | {os.path.dirname(name) for name, source in self.installs.items() if name == source}
        return sorted(d for d in result if not any(d.startswith(other + "/") for other in result))

    def stage(self, sandbox):
        self.stage_dependency_artifacts(sandbox)
        with sandbox.batch():
            for dependency in self.dependencies():
                dependency.integrate(sandbox)
        # Sources can only be staged in an empty directory, but these go between the files of the dependencies
        top = sandbox.get_virtual_directory()
        self.stage_sources(sandbox, "/sources")
        top.open_directory(self.root.lstrip("/"), create=True).import_files(top.open_directory("sources"))
        top.remove("sources", recursive=True)

    def assemble(self, sandbox):
        prefix = self.install_root + self.root
        output, target = shlex.quote(self.output), shlex.quote(os.path.join(prefix, self.output))
        script = [
            "set -e",
            "export TMPDIR=/tmp",
            "prebuilts/build-tools/linux-x86/bin/ninja -v -j{} -f {} > /tmp/log 2>&1 || {{ tail -c 20000 /tmp/log; exit 1; }}".format(
                self.get_variable("max-jobs"), shlex.quote(self.ninja_file)),
            "mkdir -p {} {}".format(output, target),
            "cp -a {}/. {}/".format(output, target),
            "find {} -type f \\( -name '*.rsp' -o -name '*.flags' -o -name '*.d.raw' -o -name '*.rs.d' -o -name '.ninja_*' \\) | xargs -r rm -f".format(target),
        ]
        scripts = [script]
        for name, source in sorted(self.installs.items()):
            # Linux limits the length of an argument to 128 KB
            if len(scripts[-1]) >= 200:
                scripts.append(["set -e"])
            path = shlex.quote(os.path.join(prefix, name))
            scripts[-1] += ["mkdir -p $(dirname {})".format(path), "cp -a {} {}".format(shlex.quote(source), path)]
        for script in scripts:
            with sandbox.batch(root_read_only=True, label="Running ninja"):
                sandbox.run(["sh", "-c", "\n".join(script)], root_read_only=True, label=self.ninja_file)
        return self.install_root


def setup():
    return AospNinjaElement
