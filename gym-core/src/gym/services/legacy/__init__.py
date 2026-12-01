"""Quarantined legacy entrypoints preserved for 2027-02-08 continuity obligations (G15, G30).

New v5.1 domain/service/UI modules must NEVER import from gym.services.legacy or its
quarantined continuity modules (`allocation`, `mix_journal`, `breadth_journal`, `paper`, `live_paper`).
"""

from .. import allocation, breadth_journal, live_paper, mix_journal, paper

__all__ = ["allocation", "breadth_journal", "live_paper", "mix_journal", "paper"]
