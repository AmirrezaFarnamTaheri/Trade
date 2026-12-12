"""Scheduled policy changes cannot silently retarget a native source seed."""

from dataclasses import replace
from datetime import timedelta
from fractions import Fraction

from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses
from gym.services import (
    paper_controller,
    paper_controller_source,
    paper_financial_actions,
    paper_market_producer,
    persistent_paper,
)
from gym.services.persistent_paper_snapshots import account_scope
from tests.test_paper_market_producer import setup
from tests.test_paper_native_controller import inline, new_falling_cut, run


def managed_setup(tmp_path, monkeypatch):
    root, initial, seed, controls, clock = setup(tmp_path, monkeypatch)
    for module in (paper_controller, paper_controller_source, paper_financial_actions):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    marks = {"BTC": Fraction(150)}
    risk = SpotGrossRiskPolicy("USDT", marks, Fraction(1), illustrative_spot_stresses(marks, "USDT"))
    first = PortfolioRiskMandate("native-first", (account_scope("case-1"),), risk, clock[0],
                                 clock[0] + timedelta(minutes=5), "declared-marks-1", "declared-rights-1")
    second = replace(first, mandate_id="native-next", supersedes=first.mandate_id,
                     valid_from=first.expires_at, expires_at=first.expires_at + timedelta(minutes=5),
                     marks_evidence_ref="declared-marks-2", rights_evidence_ref="declared-rights-2")
    controls.update(schema="tradinggym-paper-controller/3", risk_schedule=[first.body(), second.body()])
    return root, initial, seed, controls, clock


def test_native_schedule_enrolls_before_generation_and_renews_on_fresh_cut(tmp_path, monkeypatch):
    root, initial, seed, controls, clock = managed_setup(tmp_path, monkeypatch)
    inline(monkeypatch)
    outcome = run(root, controls, seed, tmp_path)
    assert outcome["schema"] == "tradinggym-paper-controller/4"
    assert outcome["state"] == "PAUSED_CYCLE_BUDGET", outcome
    assert outcome["risk_policy"]["applied"] is True
    first = persistent_paper.read_paper_account(root, "case-1")
    assert first["revision"] == initial["revision"] + 2
    records = paper_market_producer.read_paper_market_producer(root, seed["producer_id"])["records"]
    assert records[0]["result"]["envelope"]["source_context"]["account_revision"] == 2
    new_falling_cut(tmp_path, clock)
    outcome = run(root, controls, seed, tmp_path)
    assert outcome["state"] == "COMPLETED", outcome
    assert outcome["risk_policy"]["mandate_id"] == "native-next"
    final = persistent_paper.read_paper_account(root, "case-1")
    assert final["revision"] == 5
    assert final["report"]["account"]["portfolio_risk_mandate"] == controls["risk_schedule"][1]
    records = paper_market_producer.read_paper_market_producer(root, seed["producer_id"])["records"]
    assert [row["result"]["envelope"]["source_context"]["account_revision"] for row in records] == [2, 4]


def test_managed_native_rejects_stale_seed_before_financial_change(tmp_path, monkeypatch):
    root, initial, seed, controls, _ = managed_setup(tmp_path, monkeypatch)
    inline(monkeypatch)
    seed["expected_account_state_id"] = "0" * 64
    outcome = run(root, controls, seed, tmp_path)
    assert outcome["state"] == "RUN_FAILED" and "seed" in outcome["error"]
    assert outcome["producer_workers_started"] == 0
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_managed_native_expired_window_pauses_without_source_or_mutation(tmp_path, monkeypatch):
    root, initial, seed, controls, clock = managed_setup(tmp_path, monkeypatch)
    clock[0] += timedelta(minutes=11)
    inline(monkeypatch)
    outcome = run(root, controls, seed, tmp_path)
    assert outcome["state"] == "PAUSED_RISK_POLICY_WINDOW", outcome
    assert outcome["producer_workers_started"] == 0
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_isolated_native_source_worker_requires_enrolled_schedule(tmp_path, monkeypatch):
    import pytest

    from gym.domain.paper_controller import validate_plan
    from gym.services.paper_controller_records import register_plan
    from gym.services.paper_controller_source import execute_native_producer_step

    root, initial, seed, controls, _ = managed_setup(tmp_path, monkeypatch)
    request = validate_plan({**controls, "schema": "tradinggym-paper-controller/4", "native_producer": seed,
                             "max_source_attempts": 4}, "demo")
    paths = {key + "_root": str(tmp_path / key) for key in ("market", "evidence", "inbox", "delivery")}
    for key in ("evidence", "inbox", "delivery"):
        (tmp_path / key).mkdir(exist_ok=True)
    plan = register_plan(root, request, paths, "demo")
    with pytest.raises(ValueError, match="exact scheduled risk policy"):
        execute_native_producer_step(root, plan["id"], 1)
    assert paper_market_producer.read_paper_market_producer(root, seed["producer_id"])["records"] == []
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_lost_native_delivery_recovers_old_source_before_policy_renewal(tmp_path, monkeypatch):
    from gym.domain.model import iso

    root, _, seed, controls, clock = managed_setup(tmp_path, monkeypatch)
    controls["max_cycles"] = 1
    switch_at = clock[0] + timedelta(seconds=5)
    controls["risk_schedule"][0]["expires_at"] = iso(switch_at)
    controls["risk_schedule"][1]["valid_from"] = iso(switch_at)
    inline(monkeypatch)

    def lose_delivery(*_args, **_kwargs):
        raise OSError("delivery interrupted after journal publication")

    with monkeypatch.context() as broken:
        broken.setattr(paper_market_producer, "publish_controller_input", lose_delivery)
        failed = run(root, controls, seed, tmp_path)
        assert failed["state"] == "PRODUCER_FAILED", failed
    enrolled = persistent_paper.read_paper_account(root, "case-1")
    assert enrolled["revision"] == 2
    before = paper_market_producer.read_paper_market_producer(root, seed["producer_id"])["records"]
    assert len(before) == 1 and before[0]["state"] == "PUBLISHED"
    clock[0] = switch_at
    result = run(root, controls, seed, tmp_path)
    assert result["state"] == "COMPLETED", result
    assert result["risk_policy"]["state"] == "RECOVERING_REGISTERED_SOURCE"
    assert result["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert persistent_paper.read_paper_account(root, "case-1") == enrolled
    assert paper_market_producer.read_paper_market_producer(root, seed["producer_id"])["records"] == before
