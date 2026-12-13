"""Each `--json` report must keep the shape its schema promises (issue #39).

The check reads the same JSON Schema the repository publishes and walks it, so it
needs no third-party validator and runs in CI like every other test.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"


def run_json(home, *args):
    result = subprocess.run(
        [sys.executable, "-m", "tokenscope", *args, "--json", "--home", str(home)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return json.loads(result.stdout[result.stdout.index("{") :])


TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def is_type(value, name):
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, TYPES[name])


def errors(value, schema, root, path="$"):
    """The places where `value` breaks `schema`, each as "path: why"."""
    if "$ref" in schema:
        node = root
        for part in schema["$ref"].lstrip("#/").split("/"):
            node = node[part]
        return errors(value, node, root, path)

    out = []
    kinds = schema.get("type")
    if kinds is not None:
        kinds = [kinds] if isinstance(kinds, str) else kinds
        if not any(is_type(value, k) for k in kinds):
            return [f"{path}: expected {' or '.join(kinds)}, got {type(value).__name__}"]

    if "minimum" in schema and isinstance(value, (int, float)) and value < schema["minimum"]:
        out.append(f"{path}: {value} is under {schema['minimum']}")

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                out.append(f"{path}.{key}: missing")
        props = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        for key, item in value.items():
            if key in props:
                out += errors(item, props[key], root, f"{path}.{key}")
            elif extra is False:
                out.append(f"{path}.{key}: not in the schema")
            elif isinstance(extra, dict):
                out += errors(item, extra, root, f"{path}.{key}")

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            out.append(f"{path}: {len(value)} items, at least {schema['minItems']} wanted")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            out.append(f"{path}: {len(value)} items, at most {schema['maxItems']} wanted")
        prefix = schema.get("prefixItems", [])
        for i, item_schema in enumerate(prefix[: len(value)]):
            out += errors(value[i], item_schema, root, f"{path}[{i}]")
        item_schema = schema.get("items")
        if item_schema is not None:
            for i in range(len(prefix), len(value)):
                out += errors(value[i], item_schema, root, f"{path}[{i}]")
    return out


def check(schema_path, report):
    schema = json.loads(Path(schema_path).read_text())
    return errors(report, schema, schema)


def test_today_report_matches_its_schema(tmp_path):
    report = run_json(tmp_path, "today")
    assert not check(SCHEMAS / "today.json", report), "\n".join(check(SCHEMAS / "today.json", report))


def test_today_report_on_demo_data_matches_its_schema(tmp_path):
    home = tmp_path / "home"
    subprocess.run(
        [sys.executable, "-m", "tokenscope", "demo", "--out", str(home), "--seed", "7"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    report = run_json(home, "today")
    # A populated report is the case the schema has to describe: the empty one
    # leaves every array empty.
    assert report["calls"] > 0
    problems = check(SCHEMAS / "today.json", report)
    assert not problems, "\n".join(problems)
