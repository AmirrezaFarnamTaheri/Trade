"""Content-addressed decision headers and immutable scoped state versions."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from types import MappingProxyType

from ..strategy import digest


def _check_sha256(value: str) -> None:
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("canonical SHA-256 required")


@dataclass(frozen=True, slots=True)
class StateComponentRef:
    version: int
    digest_sha256: str

    def __post_init__(self) -> None:
        if type(self.version) is not int or self.version < 0:
            raise ValueError("nonnegative state version required")
        _check_sha256(self.digest_sha256)


@dataclass(frozen=True, slots=True)
class ScopeKey:
    venue_id: str
    account_id: str
    asset_or_instrument_id: str

    def __post_init__(self) -> None:
        if not all(isinstance(key, str) and key for key in (self.venue_id, self.account_id, self.asset_or_instrument_id)):
            raise ValueError("complete scope key required")


@dataclass(frozen=True, slots=True)
class ScopeVersion:
    ledger_seq: int
    working_orders_ver: int
    reality_ver: int
    policy_sha256: str

    def __post_init__(self) -> None:
        if any(type(v) is not int or v < 0 for v in (self.ledger_seq, self.working_orders_ver, self.reality_ver)):
            raise ValueError("nonnegative scope versions required")
        _check_sha256(self.policy_sha256)


def scope_component_ref(version: int, scopes: Mapping[ScopeKey, ScopeVersion]) -> StateComponentRef:
    if any(type(key) is not ScopeKey or type(value) is not ScopeVersion for key, value in scopes.items()):
        raise ValueError("scope view requires immutable scope keys and versions")
    rows = sorted(scopes, key=lambda k: (k.venue_id, k.account_id, k.asset_or_instrument_id))
    return StateComponentRef(version, digest([[asdict(key), asdict(scopes[key])] for key in rows]))


@dataclass(frozen=True, slots=True)
class DecisionFrameHeader:
    environment: str
    simulation_fidelity: str
    ts_decision_ns: int
    ingestion_watermark_seq: int
    observations_ref: StateComponentRef
    ledger_ref: StateComponentRef
    working_orders_ref: StateComponentRef
    reality_ref: StateComponentRef
    qualification_ref: StateComponentRef
    owner_policy_ref: StateComponentRef
    feature_artifacts_ref: StateComponentRef
    sim_seed_ref: StateComponentRef
    scoped_state_ref: StateComponentRef

    def __post_init__(self) -> None:
        if not all(isinstance(v, str) and v for v in (self.environment, self.simulation_fidelity)):
            raise ValueError("environment and fidelity required")
        if any(type(v) is not int or v < 0 for v in (self.ts_decision_ns, self.ingestion_watermark_seq)):
            raise ValueError("nonnegative decision time and watermark required")
        if any(type(ref) is not StateComponentRef for ref in (
            self.observations_ref, self.ledger_ref, self.working_orders_ref, self.reality_ref,
            self.qualification_ref, self.owner_policy_ref, self.feature_artifacts_ref, self.sim_seed_ref,
            self.scoped_state_ref,
        )):
            raise ValueError("immutable component references required")


@dataclass(frozen=True, slots=True)
class DecisionFrame:
    header: DecisionFrameHeader
    scopes: Mapping[ScopeKey, ScopeVersion]
    frame_id: str = field(init=False)

    def __post_init__(self) -> None:
        if type(self.header) is not DecisionFrameHeader:
            raise ValueError("immutable decision header required")
        snapshot = MappingProxyType(dict(self.scopes))
        ref = self.header.scoped_state_ref
        if ref != scope_component_ref(ref.version, snapshot):
            raise ValueError("scope state digest does not match decision header")
        object.__setattr__(self, "scopes", snapshot)
        object.__setattr__(self, "frame_id", digest(asdict(self.header)))

    def scopes_match(self, required: tuple[ScopeKey, ...], current: Mapping[ScopeKey, ScopeVersion]) -> bool:
        return bool(required) and all(key in self.scopes and self.scopes[key] == current.get(key) for key in required)
