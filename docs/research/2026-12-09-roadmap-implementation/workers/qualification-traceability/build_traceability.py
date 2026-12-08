"""Rebuild the explicit per-ID crosswalk against its pinned Git source.

This verifies enumeration, source identities and referenced path existence. It
does not run implementation tests, audit every source body or qualify a host.
"""

import ast
import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
ORIGINAL = "docs/research/2026-12-08-complete-investigation/autonomous-finance"
URL = "https://github.com/AmirrezaFarnamTaheri/Trade/blob/"


def read_at(ref, path):
    return subprocess.check_output(["git", "show", f"{ref}:{path}"], cwd=REPO)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def decisions(name, originals, groups, states):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="|"))
    assert len(rows) == len(originals), f"wrong record count in {name}"
    assert {row["id"] for row in rows} == set(originals), f"missing or unexpected IDs in {name}"
    assert len({row["id"] for row in rows}) == len(rows), f"duplicate ID in {name}"
    for row in rows:
        assert len(row) == 6 and None not in row and all(row.values()), f"incomplete row {row}"
        assert row["scope_state"] in states, row["id"]
        row["workstreams"] = row["workstreams"].split(",")
        row["evidence_groups"] = row.pop("evidence").split(",")
        assert all(key in groups for key in row["evidence_groups"]), row["id"]
        assert all(key in {f"W{i:02}" for i in range(1, 13)} for key in row["workstreams"]), row["id"]
        row["all_original_acceptance_criteria_satisfied"] = False
        row["funded_authority"] = False
    return rows


def md_cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def make_markdown(body):
    lines = [
        "# Individual recommendation and capability traceability",
        "",
        f"Local source snapshot: `{body['source_commit']}`. Exact-tree public counterpart: [{body['public_source_commit'][:12]}](https://github.com/AmirrezaFarnamTaheri/Trade/commit/{body['public_source_commit']}). User-facing date: **{body['as_of_user_date']} (Asia/Tehran)**.",
        "",
        "**All 133 original recommendation IDs and all 28 capability IDs are mapped individually. This is record coverage, not implementation completion.** Every row retains a concrete scoped delivery and an explicit remaining gate. `recommendation-traceability.json` preserves original priority text and exact source-record/field references for acceptance and verification; the original research is not duplicated wholesale. Original capability gaps and statuses remain separate from this assessment.",
        "",
        "The mapper checked all referenced paths and bound their bytes to the named Git snapshot. It did not independently execute the listed test suites, inspect every source body, adjudicate licenses/holder rights, observe an installed host or obtain prospective outcomes. Worker reports remain scoped inherited evidence. Later code/review/CI results belong in the coordinator's validation record and must not silently relabel this snapshot.",
        "",
        "The initial mapping used `9b7eea4e`; the complete diff to this snapshot was inspected and contains the corroborating-evidence selection repair plus its regression and review evidence. The separate `ba7288c6` wording amendment corrects stale workspace preflight descriptions without changing runtime gates; see [host wording receipt](../host-authority/wording-amendment.json). The coordinator's later `74f52bb6` [full validation report](../full-validation/report.md) records execution against this source; it is separate from this mapper's structural checks. Public source links use the coordinator-verified identical Git tree, not an inaccessible local-only commit.",
        "",
        "## Status vocabulary",
        "",
        "| State | Meaning |",
        "|---|---|",
    ]
    lines += [f"| {key} | {md_cell(value)} |" for key, value in body["scope_states"].items()]
    lines += [
        "",
        "No row claims all of its original acceptance criteria have been satisfied. A preserved guard is useful implementation; it is not evidence that the larger business, scientific or operational capability is qualified. A failed conformance experiment is a completed experiment with a negative adoption decision.",
        "",
        "## Scope counts",
        "",
        "| State | Recommendations | Capabilities |",
        "|---|---:|---:|",
    ]
    a = Counter(row["scope_state"] for row in body["recommendations"])
    b = Counter(row["scope_state"] for row in body["capabilities"])
    lines += [f"| {key} | {a[key]} | {b[key]} |" for key in body["scope_states"]]
    lines += [
        "",
        "Counts describe dispositions only. There is no aggregate percent complete and no automatic advancement between gates.",
        "",
        "## Material work still open",
        "",
        "- Actual owner mandate, budget, jurisdiction, legal/account/product/data rights, liability schedule and verified task corpus.",
        "- General primary-statement extraction/accounting-quality review; broad product payoff/default/redemption/corporate-action models; legal-claim and common-dependency graph.",
        "- Complete end-to-end eight-clock and purpose-aware multi-horizon utility/netting contracts; calibrated derivative/collateral/funding/tax planning.",
        "- Actual fee/fill/latency/impact/capacity observations and a benchmark-defined capital-cost-capacity/stressed-exit business case.",
        "- Independent protected evaluator principals/custody and fresh prospective task/trading evidence. Local hashes and review labels do not establish institutional independence.",
        "- Real offline action support, a justified new adaptation/hedging/scheduling study, and dependent-data monitoring calibration. The frozen RL result does not justify deployment or retuning.",
        "- Actual Windows/native host, account/custody, STOP/containment, reconciliation, recovery and operator continuity qualification; separately authorized bounded authority. The protected 8 February 2027 UTC checkpoint is not automatic activation.",
        "",
        "These are deliberately visible gaps. Some are conditional deferrals under the original roadmap; others are named features not implemented. They are not hidden behind the existence of a catalog, placeholder, test name or synthetic example.",
        "",
        "## Recommendation-by-recommendation crosswalk",
    ]
    family = None
    for row in body["recommendations"]:
        prefix = row["id"].split("-", 1)[0]
        if prefix != family:
            family = prefix
            lines += ["", f"### {family}", "", "| ID and original recommendation | State / workstreams / evidence | Delivered scope | Remaining work or blocker |", "|---|---|---|---|"]
        info = f"{row['scope_state']}; {', '.join(row['workstreams'])}; {', '.join(row['evidence_groups'])}"
        lines.append("| " + " | ".join(md_cell(value) for value in (
            row["id"] + " — " + row["title"], info, row["delivered_scope"], row["remaining_work_or_blocker"],
        )) + " |")
    lines += ["", "## Capability-by-capability crosswalk", "", "| ID and original capability | State / evidence | Delivered scope | Remaining work or blocker |", "|---|---|---|---|"]
    for row in body["capabilities"]:
        info = f"{row['scope_state']}; {', '.join(row['evidence_groups'])}"
        lines.append("| " + " | ".join(md_cell(value) for value in (
            row["id"] + " — " + row["capability"], info, row["delivered_scope"], row["remaining_work_or_blocker"],
        )) + " |")
    lines += ["", "## Pinned evidence groups", "", "Each ID below resolves to source/test/report references at the snapshot. The complete SHA-256/size inventory is in `source-manifest.json`. A test reference is not a new test-run receipt."]
    for key, group in body["evidence_groups"].items():
        lines += ["", f"### {key}: {group['title']}", ""]
        lines += [f"- [{path}]({URL}{body['public_source_commit']}/{path})" for path in group["paths"]]
    lines += [
        "",
        "## Reproduction and interruption recovery",
        "",
        "Run `python docs/research/2026-12-09-roadmap-implementation/workers/qualification-traceability/build_traceability.py` from a checkout containing the pinned public commit `67a030c660d41e9c4339807fa0317f7c73f36e23`. A shallow checkout may first need `git fetch origin 67a030c660d41e9c4339807fa0317f7c73f36e23`. The generator reads Git objects from that public commit and verifies its exact recorded tree. The original local commit is retained only as provenance and need not exist in the clone. The generator verifies exact original ID sets, unique complete manual rows, workstream/evidence references, original acceptance text and all pinned file bytes. A missing object or path fails rather than substituting current HEAD or an unpublished local object.",
        "",
        "Resume from `checkpoint.json`, both explicit decision input files and `traceability-inputs.json`. Review changed source semantics before creating a new snapshot; never automatically promote statuses because tests exist or a later branch is green. Keep originals and failed experiments; append amendments and validate durable publication readback through the coordinator.",
        "",
    ]
    return "\n".join(lines)


def main():
    config = json.loads((HERE / "traceability-inputs.json").read_text(encoding="utf-8"))
    local_provenance = config["source_commit"]
    equivalence = config["publication_equivalence"]
    assert local_provenance == equivalence["local_sha"], "local provenance disagrees with publication mapping"
    # Authenticated publication preserves the tree but changes commit metadata.
    # A fresh clone therefore needs only the public commit, not worker objects.
    ref = equivalence["remote_sha"]
    tree = subprocess.check_output(["git", "rev-parse", f"{ref}^{{tree}}"], cwd=REPO).decode().strip()
    assert tree == equivalence["tree_sha"], "public source does not match the recorded exact tree"
    source_files = {}
    originals = {}
    for name in ("S-recommendations.json", "K-project-capability-gaps.json"):
        path = f"{ORIGINAL}/{name}"
        raw = read_at(ref, path)
        source_files[name] = {"path": path, "bytes": len(raw), "sha256": digest(raw)}
        originals[name] = json.loads(raw)
    recommendations = {row["id"]: row for row in originals["S-recommendations.json"]["records"]}
    capabilities = {row["id"]: row for row in originals["K-project-capability-gaps.json"]["records"]}
    assert len(recommendations) == 133 and len(capabilities) == 28
    groups, states = config["evidence_groups"], config["scope_states"]
    recs = decisions("recommendation-decisions.psv", recommendations, groups, states)
    caps = decisions("capability-decisions.psv", capabilities, groups, states)
    for row in recs:
        original = recommendations[row["id"]]
        row.update(title=original["title"], source_priority_prerequisites=original["priority_prerequisites"],
                   source_acceptance_field="acceptance_falsification_stopping",
                   source_verification_field="verification", source_decision=original.get("decision"),
                   source_record_ref=f"{ORIGINAL}/S-recommendations.json#{row['id']}")
        assert original[row["source_acceptance_field"]] and original[row["source_verification_field"]], row["id"]
    for row in caps:
        original = capabilities[row["id"]]
        assert all(key in recommendations for key in original["recommendation_ids"]), row["id"]
        row.update(capability=original["capability"], source_target_gap=original["target_gap"],
                   source_original_status=original["status"], source_recommendation_ids=original["recommendation_ids"],
                   source_record_ref=f"{ORIGINAL}/K-project-capability-gaps.json#{row['id']}")
    files = []
    for path in sorted({path for group in groups.values() for path in group["paths"]}):
        raw = read_at(ref, path)
        row = {"path": path, "bytes": len(raw), "sha256": digest(raw),
               "verification": "EXISTS_AT_PINNED_COMMIT_AND_BYTES_HASHED",
               "fresh_behavioral_validation_by_mapper": False}
        if path.endswith(".py"):
            tree = ast.parse(raw)
            row["top_level_definition_count"] = sum(isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                                                     for node in tree.body)
        files.append(row)
    body = {"schema": "tradinggym-implementation-traceability/1", "source_commit": local_provenance,
            "source_retrieval_commit": ref,
            "public_source_commit": config["publication_equivalence"]["remote_sha"],
            "publication_equivalence": config["publication_equivalence"],
            "as_of_user_date": config["as_of_user_date"], "original_sources": source_files,
            "scope_states": states, "record_coverage": {"recommendations": len(recs), "capabilities": len(caps)},
            "coverage_is_not_completion": True, "funded_authority": False,
            "validation_scope": "Explicit manual per-ID dispositions plus pinned path/hash/AST checks; not a new all-source audit or test run.",
            "external_evidence": {key: "UNOBSERVED" for key in (
                "actual_owner_mandate", "licensed_data_and_product_rights", "installed_host", "operator_coverage",
                "prospective_benefit", "independent_authorized_approval", "funded_account_authority")},
            "recommendations": recs, "capabilities": caps, "evidence_groups": groups}
    write_json("recommendation-traceability.json", body)
    write_json("source-manifest.json", {"schema": "tradinggym-traceability-sources/1", "source_commit": local_provenance,
                                       "source_retrieval_commit": ref, "files": files})
    (HERE / "recommendation-traceability.md").write_text(make_markdown(body), encoding="utf-8")
    checks = {"exact_recommendation_id_set": len(recs) == 133, "exact_capability_id_set": len(caps) == 28,
              "all_original_priorities_retained_and_acceptance_verification_refs_resolve": True,
              "all_rows_have_unique_manual_disposition_and_remaining_gate": True,
              "all_evidence_paths_exist_at_pinned_commit": True,
              "no_original_acceptance_marked_fully_satisfied": all(not row["all_original_acceptance_criteria_satisfied"] for row in recs + caps),
              "no_financial_authority_granted": all(not row["funded_authority"] for row in recs + caps)}
    assert all(checks.values())
    write_json("validation.json", {"schema": "tradinggym-traceability-validation/1", "source_commit": local_provenance,
                                   "source_retrieval_commit": ref,
                                   "checks": checks, "recommendation_count": len(recs), "capability_count": len(caps),
                                   "unique_pinned_evidence_paths": len(files),
                                   "recommendation_scope_counts": dict(Counter(row["scope_state"] for row in recs)),
                                   "capability_scope_counts": dict(Counter(row["scope_state"] for row in caps)),
                                   "fresh_implementation_tests_run": False, "host_qualification": "UNOBSERVED"})
    print(json.dumps({"recommendations": len(recs), "capabilities": len(caps), "pinned_paths": len(files), "all_structural_checks_passed": True}))


if __name__ == "__main__":
    main()
