"""Strict recurring-source, paper scope and permission contracts."""

import copy
from datetime import timedelta

import pytest

from gym.domain.paper_controller import (
    INPUT_SCHEMA,
    SCHEMA,
    require_fresh_input,
    validate_input,
    validate_plan,
)
from tests.support import START
from tests.test_persistent_paper import decision


def plan():
    return {"schema": SCHEMA, "controller_id": "daily-controller", "producer_id": "local-provider",
            "owner_id": "declared-owner", "mandate_id": "research-mandate", "account_id": "case-1",
            "execution_policy": "DECLARED_POLICY_TARGETS_V1", "max_cycles": 4, "max_new_cycles": 2,
            "wall_seconds": 1, "worker_seconds": 30, "poll_seconds": 1, "source_max_age_seconds": 60,
            "rolling": {"window_seconds": 86400, "max_notional_quote": "700", "max_decisions": 5}}


def envelope(sequence=1):
    value = decision()
    del value["request_id"], value["expected_account_revision"]
    return {"schema": INPUT_SCHEMA, "producer_id": "local-provider", "sequence": sequence,
            "produced_at": START.isoformat(), "rights": {"basis": "synthetic-test-declaration",
                "allowed_uses": ["RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"],
                "expires_at": (START + timedelta(days=1)).isoformat()}, "decision": value, "signals": []}


def test_contracts_and_freshness_are_explicit():
    assert validate_plan(plan(), "demo") == plan()
    assert validate_input(envelope()) == envelope()
    require_fresh_input(envelope(), plan(), START)
    for mutate in (lambda x: x.update(environment="live"), lambda x: x.update(max_cycles=65536),
                   lambda x: x.update(worker_seconds=True), lambda x: x["rolling"].update(max_notional_quote="0.0000001"),
                   lambda x: x.update(execution_policy="UNQUALIFIED_AI")):
        value = plan()
        mutate(value)
        with pytest.raises(ValueError):
            validate_plan(value, "demo")


@pytest.mark.parametrize("mutation", [
    lambda x: x["rights"].update(allowed_uses=["RESEARCH_READ"]),
    lambda x: x["rights"].update(expires_at=START.isoformat()),
    lambda x: x["decision"].update(request_id="forged"),
    lambda x: x["decision"]["markets"][0].update(available_at=(START + timedelta(seconds=1)).isoformat()),
    lambda x: x["signals"].append({"signal_id": "x", "instrument_id": "paper:BTCUSDT", "action": "SHORT", "available_at": START.isoformat()}),
])
def test_invalid_inputs_cannot_rebind_identity_or_smuggle_future_markets(mutation):
    value = envelope()
    mutation(value)
    with pytest.raises(ValueError):
        validate_input(value)


def test_input_scope_staleness_and_permission_expiry_are_checked_at_consumption():
    for at in (START - timedelta(seconds=1), START + timedelta(seconds=61), START + timedelta(days=1)):
        with pytest.raises(ValueError):
            require_fresh_input(envelope(), plan(), at)
    value = copy.deepcopy(envelope())
    value["decision"]["mandate"]["account_id"] = "foreign"
    with pytest.raises(ValueError, match="scope"):
        require_fresh_input(value, plan(), START)


def test_immutable_input_acquisition_preserves_original_bytes_and_refuses_ambiguity(tmp_path):
    from gym.services.paper_controller_inputs import (
        acquire_controller_input,
        publish_controller_input,
    )

    assert acquire_controller_input(tmp_path, 1) is None
    receipt = publish_controller_input(tmp_path, envelope())
    assert publish_controller_input(tmp_path, envelope()) == receipt
    acquired = acquire_controller_input(tmp_path, 1)
    assert acquired["input"] == envelope()
    assert acquired["input_sha256"] == receipt["input_sha256"]
    changed = envelope()
    changed["rights"]["basis"] = "different-declaration"
    with pytest.raises(ValueError, match="different immutable"):
        publish_controller_input(tmp_path, changed)
    (tmp_path / ("000001-" + "0" * 64 + ".json")).write_text("{}")
    with pytest.raises(ValueError, match="ambiguous"):
        acquire_controller_input(tmp_path, 1)


def test_input_corruption_and_links_cannot_be_acquired(tmp_path):
    from pathlib import Path

    from gym.services.paper_controller_inputs import (
        acquire_controller_input,
        publish_controller_input,
    )

    receipt = publish_controller_input(tmp_path, envelope())
    path = Path(receipt["path"])
    path.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="SHA-256"):
        acquire_controller_input(tmp_path, 1)
    path.unlink()
    path.symlink_to(tmp_path / (receipt["input_sha256"] + ".json"))
    with pytest.raises(ValueError, match="links"):
        acquire_controller_input(tmp_path, 1)


@pytest.mark.parametrize("mutate", [lambda x: x.update(decision=[]),
    lambda x: x["rights"].update(allowed_uses=[[], "DERIVE", "STORE", "DISPLAY"]),
    lambda x: x.update(signals=[{"signal_id": "x", "instrument_id": [], "action": "ENTRY", "available_at": START.isoformat()}])])
def test_malformed_nested_contracts_are_controlled_validation_failures(mutate):
    value = envelope()
    mutate(value)
    with pytest.raises(ValueError):
        validate_input(value)


def test_native_input_parser_does_not_accept_duplicate_keys(tmp_path):
    from hashlib import sha256

    from gym.services.paper_controller_inputs import acquire_controller_input

    raw = b'{"schema":"a","schema":"b"}'
    (tmp_path / ("000001-" + sha256(raw).hexdigest() + ".json")).write_bytes(raw)
    with pytest.raises(ValueError, match="strict readable JSON"):
        acquire_controller_input(tmp_path, 1)


def test_stale_signal_is_not_refreshed_by_a_fresh_producer_envelope():
    value = envelope()
    value["signals"] = [{"signal_id": "stale-entry", "instrument_id": "paper:BTCUSDT", "action": "ENTRY",
                         "available_at": (START - timedelta(seconds=61)).isoformat()}]
    validate_input(value)
    with pytest.raises(ValueError, match="signal is stale"):
        require_fresh_input(value, plan(), START)
