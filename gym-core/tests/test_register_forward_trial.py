"""D1: the forward trial is registered before its results are collected.

Everything here runs in `tmp_path`: registering a design must not open reserved data, run a backtest or
touch the market database, and nothing in this file may reach `D:\\GitHub\\Trade\\data`.
"""

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

import scripts.register_forward_trial as registration
from gym.domain.strategies.forward_signals import BASE_13_SYMBOLS
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.governance.trial_design import (
    ESTIMANDS,
    SCHEDULES,
    UNCERTAINTY_METHODS,
    reconstruct_trial,
)

HEX64 = re.compile(r"[0-9a-f]{64}")


def _root(tmp_path):
    """The store root this command registers into: `<data>/live`, as `commands.common.store_root` lays it out."""
    return tmp_path / "live"


def _register(tmp_path, **kwargs):
    return registration.register_trial(_root(tmp_path), "live", registration.declared_design(**kwargs))


def _registered_events(tmp_path):
    with closing(sqlite3.connect(_root(tmp_path) / "experiments.sqlite3")) as conn:
        return conn.execute("SELECT COUNT(*) FROM events WHERE kind='TRIAL_DESIGN'").fetchone()[0]


def test_the_registered_design_reconstructs_the_comparison_it_froze(tmp_path):
    report = _register(tmp_path)

    assert report["status"] == "REGISTERED"
    assert report["store"] == "live"
    assert HEX64.fullmatch(report["design_id"])
    assert HEX64.fullmatch(report["event_id"])
    assert report["reconstructed_identical"] is True
    assert report["design"] == registration.declared_design().as_record()

    with ExperimentRegistry(_root(tmp_path), store="live") as registry:
        stored = registry.read(report["event_id"])

    assert stored["kind"] == "TRIAL_DESIGN"
    assert stored["exploratory"] is False
    rebuilt = reconstruct_trial(stored, expected_design_id=report["design_id"])
    assert rebuilt == registration.declared_design()
    assert rebuilt.as_record() == report["design"]


def test_the_three_digests_are_the_sha256_values_the_schema_expects(tmp_path):
    report = _register(tmp_path)
    design, declared = report["design"], registration.declared_design().as_record()

    for name in ("data_digest", "code_digest", "fee_digest"):
        assert HEX64.fullmatch(design[name]), name
        assert design[name] == declared[name]

    # A changed cost policy moves the fee digest and only the fee digest.
    other = registration.declared_design(cost_policy_bps=16).as_record()
    assert other["fee_digest"] != design["fee_digest"]
    assert (other["data_digest"], other["code_digest"]) == (design["data_digest"], design["code_digest"])


def test_a_second_registration_reports_the_first_and_appends_nothing(tmp_path):
    first = _register(tmp_path)
    second = _register(tmp_path)

    assert second["status"] == "ALREADY_REGISTERED"
    assert (second["design_id"], second["event_id"]) == (first["design_id"], first["event_id"])
    assert second["design"] == first["design"]
    assert _registered_events(tmp_path) == 1


def test_a_different_declaration_for_the_same_strategy_is_refused_by_name(tmp_path):
    first = _register(tmp_path)
    changed = replace(registration.declared_design(), venue="nobitex")

    with pytest.raises(ValueError, match="DESIGN_CONFLICT") as refused:
        registration.register_trial(_root(tmp_path), "live", changed)

    assert first["design_id"] in str(refused.value)
    assert '"venue"' in str(refused.value)
    assert _registered_events(tmp_path) == 1


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"exposure_matched_benchmark": registration.CONTROL_ID}, "EXPOSURE_MATCHED_REUSES_CONTROL"),
        ({"control_id": registration.STRATEGY_ID}, "MISSING_INDEPENDENT_CONTROL"),
        ({"label_overlap_gap_days": 0}, "MISSING_LABEL_OVERLAP_GAP"),
        ({"test_from": datetime(2026, 1, 1, tzinfo=UTC)}, "NON_CHRONOLOGICAL_SPLIT"),
        # A naive timestamp is deliberate: it is the clause that must be refused.
        ({"universe_as_of": datetime(2026, 12, 5)}, "UNDATED_UNIVERSE"),  # noqa: DTZ001
        ({"account_sizes_quote": (Decimal("1000"), Decimal("0"))}, "INVALID_ACCOUNT_SIZES"),
        ({"primary_outcome": "SHARPE_RATIO"}, "UNKNOWN_PRIMARY_OUTCOME"),
        ({"data_digest": "short"}, "MISSING_DATA_DIGEST"),
    ],
)
def test_a_design_that_fails_a_structural_check_is_refused_by_name(tmp_path, changes, expected):
    invalid = replace(registration.declared_design(), **changes)

    with pytest.raises(ValueError, match=expected):
        registration.register_trial(_root(tmp_path), "live", invalid)

    # A refused design writes nothing at all: no registry, no directory.
    assert not (_root(tmp_path) / "experiments.sqlite3").exists()


def test_the_command_claims_no_authority_and_no_evidence(tmp_path, capsys):
    assert registration.main(["--data", str(tmp_path), "--store", "live"]) == 0
    printed = json.loads(capsys.readouterr().out)

    assert printed["status"] == "REGISTERED"
    assert printed["collects_no_data"] is True
    assert printed["evidence"] == "NONE"
    assert printed["trial_state"] == "DESIGN_REGISTERED_ONLY"
    assert printed["authority"]["authority"] == "PAPER_ONLY"
    assert printed["authority"]["funded_authority"] is False
    assert printed["authority"]["independent_final_evidence"] is False
    assert printed["authority"]["authorizes"] == "NOTHING"
    # The sufficiency component's own answer for a cohort with no observation at all.
    empty = printed["cohort_sufficiency_for_an_empty_cohort"]
    assert empty["outcome"] == "INSUFFICIENT_EVIDENCE"
    assert empty["evidence"]["decision_slots"] == 0
    assert empty["independent_final_evidence"] is False
    # Registering opened no market database.
    assert not (_root(tmp_path) / "market.db").exists()

    # The second invocation is the same registration, not a second design.
    assert registration.main(["--data", str(tmp_path), "--store", "live"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ALREADY_REGISTERED"
    assert _registered_events(tmp_path) == 1


def test_the_declaration_is_the_trial_the_plan_and_the_pinned_replay_describe():
    design = registration.declared_design()

    assert design.structural_problems() == []
    assert design.design_id == registration.declared_design().design_id
    assert design.venue == "wallex"
    assert design.decision_schedule in SCHEDULES
    assert design.universe_symbols == BASE_13_SYMBOLS
    assert design.universe_as_of.tzinfo is not None
    assert design.account_sizes_quote == (Decimal("1000"), Decimal("10000"), Decimal("100000"))
    assert design.starting_state_quote == Decimal("1000")
    assert design.quote_asset == "USDT"
    assert design.primary_outcome == "NET_RETURN_SAME_CALENDAR"
    assert design.control_id in design.benchmarks
    assert design.exposure_matched_benchmark in design.benchmarks
    assert design.exposure_matched_benchmark != design.control_id
    assert design.uncertainty_method in UNCERTAINTY_METHODS
    assert design.estimand_kind in ESTIMANDS

    # Train is the pinned replay window; tune and test follow it, with the label gap really reserved.
    assert (design.train_from, design.train_to) == (registration.PINNED_REPLAY_FROM, registration.PINNED_REPLAY_TO)
    assert (design.train_from < design.train_to < design.tune_from < design.tune_to
            < design.test_from < design.test_to)
    gap = timedelta(days=design.label_overlap_gap_days)
    assert design.label_overlap_gap_days >= 1
    assert design.tune_from - design.train_to >= gap
    assert design.test_from - design.tune_to >= gap
    assert design.test_from > registration.PINNED_REPLAY_TO


def test_a_wider_declared_gap_stays_reserved():
    design = registration.declared_design(label_gap_days=9)

    assert design.structural_problems() == []
    assert design.tune_from - design.train_to == timedelta(days=9)
    assert design.test_from - design.tune_to == timedelta(days=9)


def test_the_command_documents_its_defaults_and_the_no_data_rule():
    help_text = registration.build_parser().format_help()

    assert "STATED DEFAULT" in help_text
    for name in ("min_net_improvement_bps", "max_drawdown_fraction", "capacity_quote",
                 "label_overlap_gap_days", "cost_policy_bps"):
        assert name in help_text
    assert registration.NO_DATA_LINE in help_text
