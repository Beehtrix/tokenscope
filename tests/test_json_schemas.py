"""Each `--json` report must keep the shape its schema promises (issue #39)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("jsonschema")

from jsonschema import Draft202012Validator  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"


def run_json(tmp_path, *args):
    result = subprocess.run(
        [sys.executable, "-m", "tokenscope", *args, "--json", "--home", str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )
    return json.loads(result.stdout[result.stdout.index("{"):])


def test_today_report_matches_its_schema(tmp_path):
    schema = json.loads((SCHEMAS / "today.json").read_text())
    report = run_json(tmp_path, "today")
    errors = sorted(Draft202012Validator(schema).iter_errors(report), key=lambda e: list(e.path))
    assert not errors, "\n".join(f"{list(e.path)}: {e.message}" for e in errors)
