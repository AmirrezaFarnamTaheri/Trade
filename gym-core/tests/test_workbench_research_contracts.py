"""CLI boundaries preserve exact source bytes, journal truth and immutable receipts."""
import json
from hashlib import sha256
from pathlib import Path

import pytest

from gym.cli import main
from gym.commands.common import _strict_offline_json
from tests.claim_support import request as claim_request
from tests.test_claim_dependency_sources import prepare_journals
from tests.test_workbench_cli import ROOT, write


def test_statement_cli_reads_explicit_document_and_retains_disputed_adjustment(tmp_path, capsys):
    source = ROOT / "financial-statements"
    original = {name: sha256((source / name).read_bytes()).hexdigest()
                for name in ("example-request.json", "example.xml")}
    assert main(["workbench", "statements", str(source / "example-request.json"),
                 "--document", str(source / "example.xml")]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "UNRESOLVED_ADJUSTMENTS"
    assert result["all_reported_checks_exact"]
    assert result["reported"]["earnings"]["value"] == result["normalized"]["earnings"]["value"]
    assert result["document"]["sha256"] == original["example.xml"]
    assert result["unresolved_adjustment_ids"] == ["adjust-sbc"]
    assert not result["accounting_review_verified"] and not result["funded_authority"]
    assert original == {name: sha256((source / name).read_bytes()).hexdigest() for name in original}
    assert list(tmp_path.iterdir()) == []


def test_statement_cli_rejects_ambiguous_document_source(tmp_path, capsys):
    source = ROOT / "financial-statements"
    body = json.loads((source / "example-request.json").read_text())
    body["xml"] = (source / "example.xml").read_text()
    path = write(tmp_path / "request.json", body)
    assert main(["workbench", "statements", path, "--document", str(source / "example.xml")]) == 2
    assert "never both" in capsys.readouterr().err
    assert main(["workbench", "statements", path]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "UNRESOLVED_ADJUSTMENTS"


@pytest.mark.parametrize("raw", [b"", b"x" * 2_000_001, b"\xff"])
def test_statement_cli_bounds_bytes_and_rejects_invalid_utf8(tmp_path, capsys, raw):
    document = tmp_path / "source.xml"
    document.write_bytes(raw)
    request = ROOT / "financial-statements/example-request.json"
    assert main(["workbench", "statements", str(request), "--document", str(document)]) == 2
    assert capsys.readouterr().err
    assert document.read_bytes() == raw


def test_statement_cli_does_not_open_a_path_nominated_inside_json(tmp_path, capsys):
    body = json.loads((ROOT / "financial-statements/example-request.json").read_text())
    body["document_path"] = str(ROOT / "financial-statements/example.xml")
    path = write(tmp_path / "request.json", body)
    assert main(["workbench", "statements", path]) == 2
    assert "fields" in capsys.readouterr().err


def test_claim_fixture_cli_retains_unverified_balance_and_authority(tmp_path, capsys):
    assert main(["workbench", "claim-exposure", str(ROOT / "claim-dependencies/fixture.json")]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["new_exposure_blocked"] and not result["funded_authority"]
    assert result["legal_approval"] is None and result["ownership_adjudication"] is None
    assert list(tmp_path.iterdir()) == []


def test_claim_journals_cli_uses_existing_balances_without_mutation(tmp_path, capsys):
    body = claim_request()
    store, _, evidence_path = prepare_journals(tmp_path, body)
    bindings = [{key: row[key] for key in ("quantity_scale", "claim", "valuation", "ownership_evidence_id")}
                for row in body["holdings"]]
    body["holdings"] = []
    request = write(tmp_path / "claims.json", body)
    binding_path = write(tmp_path / "bindings.json", {"bindings": bindings})
    before = store.verify()
    evidence_before = sha256(evidence_path.read_bytes()).hexdigest()
    args = ["workbench", "claim-journals", request, "--financial-journal", str(store.path),
            "--evidence-journal", str(evidence_path), "--bindings", binding_path]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["new_exposure_blocked"] and not result["funded_authority"]
    assert len(result["holdings"]) == 3
    assert store.verify() == before
    assert sha256(evidence_path.read_bytes()).hexdigest() == evidence_before
    body["holdings"] = claim_request()["holdings"]
    write(tmp_path / "claims.json", body)
    assert main(args) == 2
    assert "empty holdings" in capsys.readouterr().err
    assert store.verify() == before


def test_claim_journals_cli_refuses_to_initialize_missing_journals(tmp_path, capsys):
    body = claim_request()
    body["holdings"] = []
    request = write(tmp_path / "claims.json", body)
    bindings = write(tmp_path / "bindings.json", {"bindings": []})
    assert main(["workbench", "claim-journals", request, "--financial-journal", str(tmp_path / "missing.db"),
                 "--evidence-journal", str(tmp_path / "missing-evidence.db"), "--bindings", bindings]) == 2
    assert capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["bindings.json", "claims.json"]


def test_model_cli_retries_native_receipt_and_refuses_operation_redefinition(tmp_path, capsys):
    body = json.loads((ROOT / "model-provenance/example-register-model.json").read_text())
    request = write(tmp_path / "model.json", body)
    root = tmp_path / "registry"
    args = ["workbench", "model-provenance", str(root), request]
    assert main(args) == 0
    first = json.loads(capsys.readouterr().out)
    assert not first["idempotent"] and not first["funded_authority"]
    assert main(args) == 0
    repeated = json.loads(capsys.readouterr().out)
    assert repeated["idempotent"] and first["event"] == repeated["event"]
    body["model"]["version_tag"] = "attempted-redefinition"
    write(tmp_path / "model.json", body)
    assert main(args) == 2
    assert "immutable request" in capsys.readouterr().err


def test_offline_json_actual_read_is_bounded_even_if_file_grows(tmp_path, monkeypatch):
    from io import BytesIO

    source = tmp_path / "source.json"
    source.write_text("{}")
    read_sizes = []

    class GrowingSource(BytesIO):
        def read(self, size=-1):
            read_sizes.append(size)
            return super().read(size)

    original = Path.open
    monkeypatch.setattr(Path, "open", lambda path, *args, **kwargs:
                        GrowingSource(b" " * 100) if path == source else original(path, *args, **kwargs))
    with pytest.raises(ValueError, match="bounded"):
        _strict_offline_json(str(source), max_bytes=8)
    assert read_sizes == [9]
