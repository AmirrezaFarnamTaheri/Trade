"""Contract and import-direction witnesses for the named implementation owners."""

import json
import subprocess
import sys
from typing import get_type_hints

import pytest

from gym.domain.accounting.capital import RankedCapitalRequest
from gym.domain.forecasts.proposals import CapitalBudgetRequest
from gym.domain.registry import catalog, create_strategy
from gym.domain.strategy import digest


def test_capital_request_annotation_is_resolvable_without_forecast_dependency():
    assert get_type_hints(RankedCapitalRequest)["request"] is CapitalBudgetRequest
    from gym.domain.accounting.capital import CapitalBudgetRequest as owned_request

    assert owned_request is CapitalBudgetRequest


def test_strategy_catalog_and_default_configuration_hashes_are_preserved():
    # Recorded against f0a34ac before moving implementation ownership.
    assert digest(catalog()) == "69d0dfa34f4d112e25c49cc4d871c32ed7025f2de3c8b393a6a8457ba5a35f13"
    assert digest({row["id"]: create_strategy(row["id"]).config_hash for row in catalog()}) == (
        "ce4b4dde0e9407e215587e48b75476ca0da01a6f7c4ae95e54ecbd6ec92757f5"
    )
    assert create_strategy("signal-blend").config_hash == "5fbd8bc1fa359e262876943c1caa45a5d98a7c98f5f53caab7d29c40fde0739a"


def test_blend_historical_exports_are_the_exact_new_owners():
    from gym.domain import blend_strategies, registry, signal_blend

    assert blend_strategies.SignalBlend is signal_blend.SignalBlend
    assert blend_strategies.SignalMember is signal_blend.SignalMember
    assert blend_strategies.blend_from_names is registry.blend_from_names
    assert registry.STRATEGIES["signal-blend"][0] is registry.blend_from_names
    assert type(blend_strategies.blend_from_names()) is signal_blend.SignalBlend


@pytest.mark.parametrize(("owner", "facades"), [
    ("gym.domain.accounting.capital", ["gym.domain.forecasts.proposals"]),
    ("gym.domain.signal_blend", ["gym.domain.registry", "gym.domain.blend_strategies"]),
    ("gym.services.paper_account_verification", ["gym.services.persistent_paper", "gym.services.paper_history_storage"]),
    ("gym.services.paper_history_policy", ["gym.services.persistent_paper", "gym.services.paper_history_storage"]),
    ("gym.services.paper_controller_source", ["gym.services.paper_controller", "gym.services.paper_native_controller", "gym.services.research_process"]),
])
def test_implementation_owner_does_not_import_its_facades(owner, facades):
    command = ("import importlib,json,sys; sys.path=json.loads(sys.argv[1]); "
               "importlib.import_module(sys.argv[2]); "
               "assert not set(json.loads(sys.argv[3])).intersection(sys.modules)")
    subprocess.run([getattr(sys, "_base_executable", sys.executable), "-I", "-c", command,
                    json.dumps(sys.path), owner, json.dumps(facades)],
                   check=True, capture_output=True, text=True)


def test_history_compatibility_exports_resolve_to_one_owner():
    from gym.services import (
        paper_account_history,
        paper_account_verification,
        paper_history_policy,
        paper_history_storage,
        persistent_paper,
    )

    assert persistent_paper._history is paper_account_history.read_account_history
    assert persistent_paper._append_state is paper_account_history.append_account_state
    assert persistent_paper._verified_response is paper_account_verification.verify_account_state
    assert persistent_paper.pending_account_operations is paper_account_history.pending_account_operations
    assert paper_history_storage.storage_migration is paper_history_policy.storage_migration
    assert paper_history_storage.require_snapshot_headroom is paper_history_policy.require_snapshot_headroom


def test_native_controller_compatibility_exports_have_one_owner():
    from gym.services import (
        paper_controller,
        paper_controller_source,
        paper_native_controller,
    )

    assert paper_native_controller.execute_native_producer_step is paper_controller_source.execute_native_producer_step
    assert paper_native_controller._matches_plan is paper_controller_source.verify_source_binding
    assert paper_native_controller.produce_next_owned is paper_controller.produce_next_owned
    assert paper_native_controller.run_native_paper_controller is paper_controller.run_native_paper_controller


def test_account_clocks_preserve_distinct_publication_and_consumption_bounds():
    from gym.domain.market_models import instant
    from gym.domain.persistent_paper import (
        account_predecessor_cutoff,
        account_publication_cutoff,
    )
    from gym.services.paper_order_records import predecessor_cutoff

    row = {"decision_as_of": "2026-12-01T01:00:00Z", "recorded_at": "2026-12-01T02:00:00Z",
           "report": {"account": {"journal_through": "2026-12-01T03:00:00Z"},
                      "consumed_at": "2026-12-01T04:00:00Z"}}
    assert account_publication_cutoff(row) == instant("2026-12-01T03:00:00Z")
    assert account_predecessor_cutoff(row) == instant("2026-12-01T04:00:00Z")
    assert predecessor_cutoff is account_predecessor_cutoff
    del row["report"]["consumed_at"]
    assert account_predecessor_cutoff(row) == account_publication_cutoff(row)


def test_shared_journal_record_sequence_retains_legacy_identity():
    from gym.services.paper_account_history import AccountHistory
    from gym.services.paper_snapshot_pages import JournalRecordSequence

    assert AccountHistory is JournalRecordSequence
