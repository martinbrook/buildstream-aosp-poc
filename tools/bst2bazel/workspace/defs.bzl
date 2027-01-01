"""Rules that run the commands of Android's modules, one Bazel action for each.

The Android tree is an external repository, so its directory has the layout that the commands expect. Each action runs
from there, with Bazel's output directory linked in as "out". What an action leaves behind goes away with its sandbox.
"""

# What is not below out/ in Android, but made by a command, is in this directory of the output
OVERLAY = "overlay/"

# The links in path/ are files in the sandbox, from where bash and diff don't find their libraries. So the
# directory with the programs is the first
_PROLOGUE = """set -e
top=$PWD
cd {tree}
export PATH=$PWD/prebuilts/build-tools/linux-x86/bin:$PWD/prebuilts/build-tools/path/linux-x86 LC_ALL=C TZ=UTC TMPDIR=/tmp
[ -e out ] || ln -s $top/{bin}/out out
"""

# The compiler writes which files it read to $depfile. All other headers are reported as unused, so that changes to
# these don't compile anything again
_UNUSED = """
tr -s ' \\\\\\n' '\\n' < $depfile | sort -u > $depfile.used
{real}sed 's,^{tree}/,,;s,^{bin}/,,' $top/{headers} | sort -u | comm -23 - $depfile.used | sed 's,^out/,{bin}/out/,;t;s,^,{tree}/,' > $top/{unused}
"""

# The compiler names files as it found them, which can be by way of a link to a directory
_REAL = """xargs realpath < $depfile.used | sed "s,^$PWD/,,;s,^$top/{bin}/,," | sort -u - $depfile.used > $depfile.real
mv $depfile.real $depfile.used
"""

def _prologue(ctx, overlays = []):
    script = _PROLOGUE.format(tree = ctx.file._tree.dirname, bin = ctx.bin_dir.path)
    for path in overlays:
        script += "mkdir -p $(dirname {path}); ln -s $top/{bin}/{overlay}{path} {path}\n".format(
            path = path,
            bin = ctx.bin_dir.path,
            overlay = OVERLAY,
        )
    return script

def _quote(text):
    return "'" + text.replace("'", "'\\''") + "'"

_COMMON = {
    "_tree": attr.label(default = "@aosp//:BUILD.bazel", allow_single_file = True),
}

def _variant_impl(ctx):
    tree, bin = ctx.file._tree.dirname, ctx.bin_dir.path
    sources, outs = ctx.files.srcs, ctx.outputs.outs
    if len(sources) != len(ctx.attr.srcs):
        fail("each source has to be one file")
    prologue = _prologue(ctx, ctx.attr.overlays)
    for path, target in ctx.attr.links.items():
        prologue += "mkdir -p {directory}; ln -s {target} {path}\n".format(
            directory = _quote(path.rpartition("/")[0]),
            target = _quote(target),
            path = _quote(path),
        )
    real = _REAL.format(bin = bin) if ctx.attr.links else ""
    tools = depset(transitive = [d.files for d in ctx.attr.tools])
    compiler = depset(transitive = [d.files for d in ctx.attr.compiler])
    groups = [d.files for d in ctx.attr.headers]
    headers = depset([sources[i] for i in ctx.attr.included], transitive = groups)
    listing = None
    for number, text in enumerate(ctx.attr.steps):
        step = json.decode(text)
        made = [outs[i] for i in step["o"]]
        inputs = [sources[i] for i in step.get("i", [])] + [outs[i] for i in step.get("m", [])]
        script = prologue
        if step.get("d"):
            script += "mkdir -p " + " ".join([_quote(d) for d in step["d"]]) + "\n"
        response = ctx.attr.flags[step["l"]] if "l" in step else step.get("r")
        if response != None:
            file = ctx.actions.declare_file("%s.steps/%d.rsp" % (ctx.label.name, number))
            ctx.actions.write(file, response)
            inputs.append(file)
        if "l" in step:
            if not listing:
                listing = ctx.actions.declare_file("%s.steps/headers" % ctx.label.name)
                lines = ctx.actions.args()
                lines.set_param_file_format("multiline")
                lines.add_all(headers)
                ctx.actions.write(listing, lines)
            unused = ctx.actions.declare_file("%s.steps/%d.unused" % (ctx.label.name, number))
            # As the ninja file does it, where the options are at the name of the output
            script += "cp $top/{rsp} {out}.flags\ndepfile=/tmp/depfile\nPWD=/proc/self/cwd {compiler} -c @{out}.flags -MD -MF $depfile -o {out} {ins}\n".format(
                rsp = file.path,
                out = _quote(step["p"]),
                compiler = step["c"],
                ins = " ".join([_quote(p) for p in step["s"]]),
            )
            script += _UNUSED.format(real = real, tree = tree, bin = bin, unused = unused.path, headers = listing.path)
            inputs.append(listing)
            ctx.actions.run(
                executable = "/bin/bash",
                arguments = ["-c", script],
                inputs = depset(inputs, transitive = [headers, compiler]),
                outputs = made + [unused],
                unused_inputs_list = unused,
                mnemonic = "AndroidCompile",
                progress_message = "Compiling " + step["p"],
            )
            continue
        if response != None:
            script += "mkdir -p $(dirname {path}); cp $top/{rsp} {path}\n".format(rsp = file.path, path = _quote(step["p"]))
        script += step["c"] + "\n"

        # Files at other places than those of this module, which Bazel wants below its directory
        for path, index in step.get("e", {}).items():
            script += "mv %s $top/%s\n" % (_quote(path), _quote(outs[index].path))
        command = ctx.actions.declare_file("%s.steps/%d.sh" % (ctx.label.name, number))
        ctx.actions.write(command, script)
        ctx.actions.run(
            executable = "/bin/bash",
            arguments = [command.path],
            inputs = depset(inputs + [command], transitive = [tools, compiler] + (
                [headers] if step.get("h") == True else [groups[i] for i in step.get("h", [])]
            )),
            outputs = made,
            mnemonic = "AndroidStep",
            progress_message = "Making " + (made[0].short_path),
        )
    return [DefaultInfo(files = depset(outs))]

variant = rule(
    doc = "A variant of a module, by the commands of an aosp_ninja element.",
    implementation = _variant_impl,
    attrs = _COMMON | {
        "steps": attr.string_list(doc = "As JSON, see convert.py"),
        "flags": attr.string_dict(doc = "Options of the compiler for each language"),
        "outs": attr.output_list(),
        "srcs": attr.label_list(allow_files = True),
        "included": attr.int_list(doc = "Which of srcs the sources can include"),
        "headers": attr.label_list(allow_files = True, doc = "Groups of headers"),
        "tools": attr.label_list(allow_files = True, doc = "What all commands need but those of the compiler"),
        "compiler": attr.label_list(allow_files = True, doc = "What all commands need"),
        "overlays": attr.string_list(doc = "Paths outside of out/ that are not sources"),
        "links": attr.string_dict(doc = "Links to directories in the tree, with what they lead to"),
    },
)

def _place_impl(ctx):
    ctx.actions.run(
        executable = "/bin/bash",
        # Programs find their libraries by way of their own path, so this can't be a link
        arguments = ["-c", "%s\n$top/%s/prebuilts/build-tools/path/linux-x86/cp $top/$0 $top/$1" % (_prologue(ctx), ctx.file._tree.dirname), ctx.file.src.path, ctx.outputs.out.path],
        inputs = depset([ctx.file.src], transitive = [ctx.attr._base.files]),
        outputs = [ctx.outputs.out],
        mnemonic = "AndroidPlace",
    )
    return [DefaultInfo(files = depset([ctx.outputs.out]))]

place = rule(
    doc = "A copy of a file at another place.",
    implementation = _place_impl,
    attrs = _COMMON | {
        "src": attr.label(allow_single_file = True),
        "out": attr.output(),
        "_base": attr.label(default = "//tools:base"),
    },
)

def _text_impl(ctx):
    ctx.actions.write(ctx.outputs.out, ctx.attr.content)

text = rule(implementation = _text_impl, attrs = {"content": attr.string(), "out": attr.output()})

def _script_impl(ctx):
    outs = list(ctx.outputs.outs)
    copies = ["cp $install/aosp/%s $top/%s" % (p, f.path) for p, f in zip(ctx.attr.paths, outs)]
    for path in ctx.attr.directories:
        directory = ctx.actions.declare_directory(path)
        outs.append(directory)
        copies.append("cp -a $install/aosp/%s/. $top/%s/" % (path, directory.path))
    script = _prologue(ctx, ctx.attr.overlays) + "aosp=$PWD\ninstall=$(mktemp -d)\n(\n" + ctx.attr.script + "\n)\n" + "\n".join(copies) + "\n"
    command = ctx.actions.declare_file(ctx.label.name + ".sh")
    ctx.actions.write(command, script)
    ctx.actions.run(
        executable = "/bin/bash",
        arguments = [command.path],
        inputs = depset([command], transitive = [d.files for d in ctx.attr.srcs]),
        outputs = outs,
        mnemonic = "AndroidTool",
    )
    return [DefaultInfo(files = depset(outs))]

script = rule(
    doc = "A script element, for tools that no Android.bp file describes.",
    implementation = _script_impl,
    attrs = _COMMON | {
        "script": attr.string(),
        "srcs": attr.label_list(allow_files = True),
        "outs": attr.output_list(),
        "paths": attr.string_list(doc = "Those of outs in the Android tree"),
        "directories": attr.string_list(),
        "overlays": attr.string_list(),
    },
)
