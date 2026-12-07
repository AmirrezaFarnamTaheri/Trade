"""The run-store reachability pass reports real reference edges and never invents them from digests."""
import importlib.util
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("run_store_reachability",
                                             SCRIPTS / "run_store_reachability.py")
rsr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rsr)

A, B, C = (f"{n:016x}" for n in range(1, 4))


def payload(self_id, **extra):
    """A run payload shaped like the real store: digests everywhere, references only in `extra`."""
    body = {"run_id": self_id, "mode": "PAPER", "numeraire": "USDT-equivalent",
            "inputs": {"engine": "paper-session/8", "symbol": "AEROTMN"},
            "outputs_digest": "3802ee9b517c6063",
            "result": {"decisions": [{"snapshot": "bfe7bab556c8f116", "features": "3f4e790e00af7cd7",
                                      "equity": "0.9876543210987654"}]}}
    body.update(extra)
    return body


def write_run(runs_dir, run_id, **extra):
    path = Path(runs_dir) / f"{run_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload(run_id, **extra)), encoding="utf-8")
    return path


def report(tmp_path, roots=(), limit=None, name="runs"):
    return rsr.analyse(tmp_path / name, list(roots), limit)


def test_a_run_cited_by_another_run_is_referenced_and_the_citing_run_is_not(tmp_path):
    write_run(tmp_path / "runs", A)
    write_run(tmp_path / "runs", B, baselines={"hold A": {"run": A}})
    data = report(tmp_path)
    assert data["total_runs"] == 2 and data["id_universe"] == 2
    assert data["edges"] == {"citing_runs": 1, "count": 1, "cited_ids_sample": [A]}
    assert data["referenced_by_other_runs"]["count"] == 1
    assert data["referenced_by_other_runs"]["sample"] == [A]
    assert data["unreferenced"]["count"] == 1 and data["unreferenced"]["sample"] == [B]


def test_an_isolated_run_is_reported_unreferenced(tmp_path):
    write_run(tmp_path / "runs", A)
    write_run(tmp_path / "runs", B, ranking={"active": [{"name": "hold BTC"}]})
    data = report(tmp_path)
    assert data["referenced_by_other_runs"]["count"] == 0
    assert data["unreferenced"] == {"count": 2, "sample": [A, B]}


def test_a_run_cited_only_from_a_root_file_is_reachable_but_not_cited_by_a_run(tmp_path):
    write_run(tmp_path / "runs", A)
    write_run(tmp_path / "runs", B)
    root = tmp_path / "evidence"
    root.mkdir()
    (root / "summary.json").write_text(json.dumps({"runs": [A]}), encoding="utf-8")
    data = report(tmp_path, roots=[root])
    assert data["roots_count"] == 1 and data["roots"]["in_universe"] == 1
    assert data["ids_reachable_from_roots"] == {"count": 1, "sample": [A]}
    assert data["referenced_by_other_runs"]["count"] == 0
    assert data["unreferenced"] == {"count": 1, "sample": [B]}


def test_a_mutual_citation_cycle_terminates_and_counts_both_are_referenced(tmp_path):
    write_run(tmp_path / "runs", A, baselines={"hold B": {"run": B}})
    write_run(tmp_path / "runs", B, baselines={"hold A": {"run": A}})
    root = tmp_path / "evidence"
    root.mkdir()
    (root / "note.md").write_text(f"see {A}", encoding="utf-8")
    data = report(tmp_path, roots=[root])
    assert data["edges"]["count"] == 2
    assert data["referenced_by_other_runs"] == {"count": 2, "sample": [A, B], "max_in_degree": 1}
    assert data["ids_reachable_from_roots"]["count"] == 2
    assert data["unreferenced"] == {"count": 0, "sample": []}


def test_one_truncated_json_file_is_reported_and_does_not_stop_the_scan(tmp_path):
    runs = tmp_path / "runs"
    write_run(runs, A)
    write_run(runs, B, baselines={"hold A": {"run": A}})
    (runs / f"{C}.json").write_text('{"run_id": "' + C + '", "result": {"deci', encoding="utf-8")
    data = report(tmp_path)
    assert data["total_files"] == 3 and data["total_runs"] == 2
    assert data["unparseable"] == {"count": 1, "sample": [f"{C}.json"]}
    assert data["referenced_by_other_runs"]["sample"] == [A]
    assert data["unreferenced"]["sample"] == [B]


def test_limit_scans_only_the_first_n_run_files_in_sorted_order(tmp_path):
    runs = tmp_path / "runs"
    write_run(runs, A)
    write_run(runs, B, baselines={"hold A": {"run": A}})
    write_run(runs, C)
    out = tmp_path / "report.json"
    assert rsr.main(["--runs-dir", str(runs), "--limit", "2", "--out", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["limit"] == 2 and data["total_files"] == 2 and data["id_universe"] == 2
    assert data["total_runs"] == 2
    assert data["unreferenced"] == {"count": 1, "sample": [B]}
    assert C not in data["unreferenced"]["sample"]


def test_git_like_payload_of_digests_creates_no_edges_and_no_ambiguous_tokens(tmp_path):
    """The real store is mostly hashes: a digest that only looks like a run id is not a reference."""
    digest_shaped = payload(A)
    write_run(tmp_path / "runs", A, result={"decisions": [
        {"snapshot": "1111111111111111", "features": "2222222222222222",
         "equity": "1234567890123456", "mark": "-0.9876543210987654"}]},
              outputs_digest="3333333333333333")
    write_run(tmp_path / "runs", B, baselines={"hold A": {"end": {"equity": "4444444444444444"}}},
              outputs_digest=digest_shaped["outputs_digest"])
    data = report(tmp_path)
    assert data["edges"] == {"citing_runs": 0, "count": 0, "cited_ids_sample": []}
    assert data["referenced_by_other_runs"]["count"] == 0
    assert data["ambiguous_tokens"] == {"count": 0, "sample": []}
    assert data["unreferenced"] == {"count": 2, "sample": [A, B]}


def test_ambiguous_tokens_separate_a_run_id_in_a_digest_from_an_identifier_that_is_no_run(tmp_path):
    write_run(tmp_path / "runs", A)
    write_run(tmp_path / "runs", B, outputs_digest=A,
              selection={"comparison_id": "e1c9338f4442ccad", "run_ids": [A]})
    data = report(tmp_path)
    assert data["ambiguous_tokens"] == {
        "count": 2,
        "sample": [{"token": A, "reasons": ["run_id_in_digest_field"]},
                   {"token": "e1c9338f4442ccad", "reasons": ["identifier_not_run_id"]}]}
    # the collision still counts as a run reference, so B is not silently blamed for a phantom edge
    assert data["referenced_by_other_runs"]["sample"] == [A]


def test_duplicate_stems_and_own_id_are_handled(tmp_path):
    runs = tmp_path / "runs"
    write_run(runs, A)
    write_run(runs, B, baselines={"hold A": {"run": A}})
    write_run(runs / "portfolio", A)          # same stem in a subdirectory
    (runs / "not-a-run.json").write_text("{}", encoding="utf-8")
    data = report(tmp_path)
    assert data["total_files"] == 4
    assert data["duplicate_stems"] == {"count": 1, "sample": [A]}
    assert data["id_universe"] == 2           # the stem set, not the file count
    assert data["unreferenced"] == {"count": 1, "sample": [B]}


def test_the_report_is_deterministic_and_a_dry_run(tmp_path):
    write_run(tmp_path / "runs", A)
    write_run(tmp_path / "runs", B, baselines={"hold A": {"run": A}})
    write_run(tmp_path / "runs", C)
    first = json.dumps(rsr.analyse(tmp_path / "runs"), sort_keys=True)
    second = json.dumps(rsr.analyse(tmp_path / "runs"), sort_keys=True)
    assert first == second
    data = json.loads(first)
    assert data["dry_run"] is True
    assert not [key for key in data if "delete" in key or "remov" in key]
    assert sorted(p.name for p in (tmp_path / "runs").iterdir()) == [f"{A}.json", f"{B}.json",
                                                                     f"{C}.json"]
