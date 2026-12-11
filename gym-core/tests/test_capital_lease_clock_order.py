from dataclasses import replace
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from gym.domain.accounting.capital import (
    CapitalAdmissionDenied,
    CapitalLease,
    LeaseEvent,
    LeaseEventKind,
    LeaseGrant,
    LeaseState,
    apply_lease_event,
)
from gym.domain.accounting.double_entry_ledger import AccountingInvariantError
from gym.domain.accounting.order_attempt import OrderEvent, OrderEventKind
from gym.services.trading.workflow_oms import WorkflowOMS

from .test_capital_arbiter import admit, candidate, funded
from .test_workflow_oms import SCOPE, USDT


def local(year, month, day, hour, minute, *, zone="Europe/Berlin", fold=0):
    return datetime(year, month, day, hour, minute, tzinfo=ZoneInfo(zone), fold=fold)


TRANSITIONS = (
    (local(2026, 10, 25, 2, 30), 3600),
    (local(2026, 3, 29, 1, 30), 7200),
    (local(2026, 10, 4, 1, 45, zone="Australia/Lord_Howe"), 3600),
)


@pytest.mark.parametrize("at,ttl", TRANSITIONS)
def test_lease_ttl_and_native_order_gates_use_elapsed_seconds(tmp_path, at, ttl):
    store, service, opening = funded(tmp_path)
    proposed = candidate("seasonal")
    proposed = replace(proposed, request=replace(proposed.request, lease_ttl_seconds=ttl))
    granted = service.grant(proposed, USDT, "clock-frame", opening, at=at)
    deadline = at.astimezone(UTC) + timedelta(seconds=ttl)
    lease = store.capital_lease(SCOPE, "seasonal")
    assert lease.grant.expires_at == deadline
    assert lease.usable_at(deadline - timedelta(microseconds=1))
    assert not lease.usable_at(deadline)

    oms = WorkflowOMS(store, SCOPE)
    with pytest.raises(AccountingInvariantError, match="active capital lease"):
        admit(oms, "seasonal", granted.seq, at=deadline)
    assert store.verify() == granted
    admitted = admit(oms, "seasonal", granted.seq, at=at)
    with pytest.raises(CapitalAdmissionDenied, match="before order transmission"):
        oms.observe("expired-send", OrderEvent("order-1", OrderEventKind.BEGIN_SEND), at=deadline)
    assert store.verify() == admitted


def test_direct_lease_contract_accepts_forward_time_across_the_repeated_hour():
    at = local(2026, 10, 25, 2, 30, fold=0)
    expiry = local(2026, 10, 25, 2, 15, fold=1)
    grant = LeaseGrant("engine", "pool", 5, USDT, 100, expiry)
    lease = apply_lease_event(None, LeaseEvent("fold", LeaseEventKind.GRANT, grant), at)
    assert lease.changed_at == at.astimezone(UTC)
    assert lease.grant.expires_at == expiry.astimezone(UTC)
    assert lease.usable_at(local(2026, 10, 25, 2, 45, fold=0))
    assert not lease.usable_at(expiry)


def test_direct_lease_contract_rejects_an_earlier_revoke_in_the_repeated_hour():
    at = local(2026, 10, 25, 2, 15, fold=1)
    grant = LeaseGrant("engine", "pool", 5, USDT, 100, local(2026, 10, 25, 3, 30))
    lease = apply_lease_event(None, LeaseEvent("fold", LeaseEventKind.GRANT, grant), at)
    with pytest.raises(ValueError, match="clock changed"):
        apply_lease_event(lease, LeaseEvent("fold", LeaseEventKind.REVOKE),
                          local(2026, 10, 25, 2, 45, fold=0))


def test_direct_lease_state_and_queries_reject_unzoned_time():
    at = datetime(2026, 12, 9, tzinfo=UTC)
    grant = LeaseGrant("engine", "pool", 5, USDT, 100, at + timedelta(hours=1))
    with pytest.raises(ValueError, match="aware"):
        CapitalLease("naive", grant, LeaseState.ACTIVE, at.replace(tzinfo=None))
    lease = CapitalLease("aware", grant, LeaseState.ACTIVE, at)
    with pytest.raises(ValueError, match="aware"):
        lease.usable_at(at.replace(tzinfo=None))
    with pytest.raises(ValueError, match="aware"):
        apply_lease_event(lease, LeaseEvent("aware", LeaseEventKind.REVOKE), at.replace(tzinfo=None))
