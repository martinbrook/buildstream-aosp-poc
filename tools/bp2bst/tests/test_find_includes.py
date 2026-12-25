import json
import subprocess
import sys

from tools.bp2bst import find_includes


def test_finds_files_and_what_they_include(tmp_path, monkeypatch):
    aosp = tmp_path / "aosp"
    for name, text in {
        "x/y/a.cpp": '#include "../b.h"\n#include "../missing.h"\n#include <../z.h>\n',
        "x/b.h": '#include "c.h"\n#include "y/own.h"\n',
        "x/c.h": "",
        "x/y/own.h": "",
        "x/y/sub/d.h": '  # include "../own.h"\n',
    }.items():
        path = aosp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    subprocess.run(["git", "init", "--quiet", str(aosp / "x")], check=True)
    subprocess.run(["git", "-C", str(aosp / "x"), "add", "."], check=True)
    manifest, output = tmp_path / "manifest.json", tmp_path / "out.json"
    manifest.write_text(json.dumps({"x": ["platform/x", "0"]}))
    monkeypatch.setattr(sys, "argv", ["", str(aosp), "--manifest", str(manifest), "--output", str(output)])
    assert find_includes.main() == 0
    assert json.loads(output.read_text()) == {"x/y": ["x/b.h", "x/c.h"], "x/y/sub": ["x/y/own.h"]}
