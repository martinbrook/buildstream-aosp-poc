"""Write the description of the images of a product, once, from what Soong made of the product makefiles.

Usage:
    python3 -m tools.bp2bst.import_product MODULES.json PRODUCT.bp

build/soong/fsgen turns the product variables into modules for the images. MODULES.json holds these:
a list of maps with "name", "type" and "properties", where the names of properties are as in Go,
and "directory" for what Soong adds to another directory than the top.
The result has the syntax of Android.bp. From then on it is ours to edit.
"""

import json
import sys
from typing import Any, Dict, List

HEADER = """// The images of a product, and what is on them. This is no copy of a file in Android: it was
// written by tools/bp2bst/import_product.py, and is meant to be edited. Paths start at the top
// of the Android tree.
"""

# Those that Soong only uses to compare its list of files with that of another build
LEFT_OUT = ("system_filelist_diff_ref", "is_auto_generated", "unchecked_module", "visibility")


def _name(name: str) -> str:
    return name[0].lower() + name[1:]


def _is_empty(value: Any) -> bool:
    return value is None or value == "" or isinstance(value, (list, dict)) and not value


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned = {_name(k): _clean(v) for k, v in value.items()}
        return {k: v for k, v in cleaned.items() if not _is_empty(v) and k not in LEFT_OUT}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _add_directory(properties: Dict[str, Any], directory: str):
    for name in ("src", "srcs"):
        value = properties.get(name)
        if isinstance(value, str) and value[:1] not in (":", ""):
            properties[name] = f"{directory}/{value}"
        elif isinstance(value, list):
            properties[name] = [v if v.startswith(":") else f"{directory}/{v}" for v in value]


def _write(value: Any, indent: str) -> str:
    deeper = indent + "    "
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, dict):
        items = "".join(f"{deeper}{k}: {_write(v, deeper)},\n" for k, v in value.items())
        return f"{{\n{items}{indent}}}"
    if isinstance(value, list):
        if len(value) == 1 and not isinstance(value[0], dict):
            return f"[{_write(value[0], deeper)}]"
        return "[\n" + "".join(f"{deeper}{_write(v, deeper)},\n" for v in value) + f"{indent}]"
    raise ValueError(f"no such value in Android.bp: {value!r}")


def to_blueprint(modules: List[Dict[str, Any]]) -> str:
    result = [HEADER]
    for module in sorted(modules, key=lambda m: (m["type"], m["name"])):
        properties = _clean(module["properties"])
        properties.pop("name", None)
        if module.get("directory"):
            _add_directory(properties, module["directory"])
        result.append(f"\n{module['type']} {_write({'name': module['name'], **properties}, '')}\n")
    return "".join(result)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        modules = [m for m in json.load(f) if not m["name"].endswith("_system_filelist_check_image")]
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(to_blueprint(modules))


if __name__ == "__main__":
    main()
