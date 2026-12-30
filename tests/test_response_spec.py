from __future__ import annotations

import json
import shutil
import subprocess
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import loads
from datathor.spec.infer import infer_spec
from tools.qa.publish_docs import ROOT

if TYPE_CHECKING:
    from datathor.generate.dataset import Row

INFER = """
const {inferSpec} = require("./src/datathor/server/ui/static/response-spec.js");
const {sample, options} = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
const {spec, warnings} = inferSpec(sample, options);
process.stdout.write(JSON.stringify({spec, warnings}));
"""


def compare_inference(sample: object, collection: str | None = None) -> str:
    node = shutil.which("node")
    if not node:
        pytest.skip("The browser spec generator requires Node.js for this test.")
    options = {"path": "/widgets", "count": 5}
    if collection is not None:
        options["collection"] = collection
    payload = json.dumps({"sample": sample, "options": options})
    result = subprocess.run([node, "-e", INFER], cwd=ROOT, input=payload, capture_output=True, text=True, timeout=10, check=False)  # noqa: S603
    assert result.returncode == 0, result.stderr
    spec, warnings = infer_spec(sample, path="/widgets", count=5, collection=collection)
    assert json.loads(result.stdout) == {"spec": spec, "warnings": warnings}
    return result.stdout


@pytest.mark.parametrize("collection", ["", "data.items", "other"])
def test_browser_and_cli_agree_on_explicit_collections_and_warnings(collection: str) -> None:
    sample = {
        "data": {"items": [{"at": "2026-01-01", "enabled": True}, {"at": None, "enabled": False}]},
        "other": [{"uuid": "8c58a645-8575-4d91-97d0-04912dddf5a5", "tags": []}],
    }
    compare_inference(sample, collection)


def serve_sample(sample: object, path: str = "/widgets") -> tuple[object, list[Row]]:
    result = compare_inference(sample)
    assert all(value not in result for value in ("private-", "719002", "895023", "65.7523"))
    spec = loads(json.dumps(json.loads(result)["spec"]))
    assert not spec.warnings
    data = generate(spec, seed=42)
    route = next(route for route in spec.endpoints if route.path == "/widgets")
    rows = data.of(route.entity)
    assert len(rows) == 5
    with TestClient(build_app(spec, data)) as client:
        return client.get(path).raise_for_status().json(), rows


@pytest.mark.parametrize("wrapper", [None, "items", "data"])
def test_inferred_spec_serves_the_sample_shape_with_synthetic_values(wrapper: str | None) -> None:
    record = {
        "id": 719002,
        "label": "private-widget",
        "active": True,
        "size": 895023,
        "weight": 65.7523,
        "owner": {"email": "private-owner@example.org"},
        "tags": ["private-tag"],
    }
    response, rows = serve_sample([record] if wrapper is None else {wrapper: [record]})
    assert response == (rows if wrapper is None else {wrapper: rows})
    field_types = {key: type(value) for key, value in record.items()}
    for row in rows:
        assert {key: type(value) for key, value in row.items()} == field_types
        assert isinstance(row["owner"]["email"], str)
        assert row["tags"]
        assert all(isinstance(tag, str) for tag in row["tags"])


def test_single_sample_adds_a_record_route() -> None:
    response, rows = serve_sample({"id": 719002, "label": "private-widget"}, "/widgets/1")
    assert rows[0]["id"] == 1
    assert response == rows[0]


def test_nested_collection_returns_the_generated_total_and_embedded_objects() -> None:
    record = {"id": 719002, "comments": [{"body": "private-comment", "read": False}]}
    response, rows = serve_sample({"data": {"items": [record]}, "total": 1})
    assert response == {"data": {"items": rows}, "total": 5}
    for row in rows:
        (comment,) = row["comments"]
        assert isinstance(comment["body"], str)
        assert isinstance(comment["read"], bool)
