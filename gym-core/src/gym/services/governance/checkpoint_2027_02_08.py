"""Identity of the frozen checkpoint document on the v5.1 baseline."""

from datetime import date
from hashlib import sha256

PROTOCOL_PATH = "docs/2027-02-08-checkpoint-protocol.md"
PROTOCOL_SHA256 = "f89d69ab0fb49b0adabd3ead6b7847047d868d071f6bbbab61c5a251d7e6b8f6"
CHECKPOINT_DAY = date(2027, 2, 8)
HOLDOUT_START = date(2025, 11, 24)
HOLDOUT_END = date(2026, 11, 23)
REGISTERED_TRIALS = 21
BREADTH_SEALED_THROUGH = date(2027, 5, 19)


def verify_protocol(document: bytes) -> None:
    """Fail closed on any byte-level drift from the pinned document."""
    if sha256(document).hexdigest() != PROTOCOL_SHA256:
        raise ValueError("2027-02-08 checkpoint protocol digest mismatch")
