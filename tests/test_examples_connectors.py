from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from datathor.cli import app
from datathor.importers import import_entities
from datathor.spec import FieldType, load

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "connectors"
ARTIFACT = EXAMPLE / "ledger-entities.json"
FINISHED = EXAMPLE / "ledger.json"
SKELETON = Path(__file__).resolve().parent / "importers" / "fixtures" / "ledger_skeleton.json"

runner = CliRunner()


def test_the_golden_skeleton_is_what_the_command_writes() -> None:
    result = runner.invoke(app, ["import", str(ARTIFACT), "--name", "ledger"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == json.loads(SKELETON.read_text(encoding="utf-8"))
    assert "gap entities.invoice" in result.stderr
    assert "suggested endpoints" in result.stderr


def test_the_skeleton_leaves_routes_and_auth_for_the_author() -> None:
    body = json.loads(SKELETON.read_text(encoding="utf-8"))
    assert body["endpoints"] == []
    assert "auth" not in body


def test_the_finished_spec_expands_the_imported_entities() -> None:
    skeleton = load(SKELETON)
    finished = load(FINISHED)
    assert finished.warnings == ()
    assert {entity.name for entity in skeleton.entities} < {entity.name for entity in finished.entities}

    invoice = skeleton.entity("invoice")
    assert invoice.fields["payerEntityId"].type is FieldType.STRING
    assert invoice.fields["updatedDate"].type is FieldType.ISO_DATE

    fields = finished.entity("invoice").fields
    assert fields["updatedDate"].type is FieldType.ISO_DATETIME
    assert fields["payerEntityId"].ref == "payer_entity.id"
    assert fields["lines"].embed == "invoice_line"
    assert fields["totalAmount"].kind == "object"
    assert fields["status"].kind == "enum"


def test_the_readme_names_every_gap_kind_the_importer_reports() -> None:
    readme = (EXAMPLE / "README.md").read_text(encoding="utf-8")
    for what in {gap.what for gap in import_entities(ARTIFACT).gaps}:
        assert f"| `{what}` |" in readme, what


@pytest.mark.parametrize(
    "content",
    [
        b'{"entities": "not a list"}',
        b"\xff",
        b'{"entities":[{"source_type":"item","fields":1}]}',
        b'{"entities":[{"source_type":"item","fields":[{"name":"id"}]},{"source_type":"item","fields":[{"name":"id"}]}]}',
        b'{"entities":[{"name":"item","fields":[{"name":"id"},{"name":"id"}]}]}',
    ],
)
def test_import_rejects_bad_files_without_writing_output(tmp_path: Path, content: bytes) -> None:
    target = tmp_path / "broken.json"
    target.write_bytes(content)
    output = tmp_path / "out.json"
    result = runner.invoke(app, ["import", str(target), "--out", str(output)])

    assert result.exit_code == 1
    assert "broken.json" in result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout == ""
    assert not output.exists()


def test_the_import_command_writes_a_file_and_keeps_the_gaps_off_it(tmp_path: Path) -> None:
    target = tmp_path / "out.json"
    result = runner.invoke(app, ["import", str(ARTIFACT), "--name", "custom", "--out", str(target)])

    assert result.exit_code == 0
    assert load(target).name == "custom"
    assert "gap entities.invoice" in result.stderr
