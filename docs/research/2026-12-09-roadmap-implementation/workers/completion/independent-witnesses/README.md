# Preserved independent coordinator witnesses

These are the two additional fee/balance and same-venue account-isolation witnesses executed by the independent SPEC reviewer, preserved without byte changes. Their 31-case combined result includes the 29 repository cases; counts overlap.

From `gym-core`, after installing the locked research and verification groups:

```bash
PYTHONPATH=src:. uv run --no-sync pytest -q tests/test_autonomous_paper.py tests/test_autonomous_paper_adaptation.py ../docs/research/2026-12-09-roadmap-implementation/workers/completion/independent-witnesses/autonomous_paper_spec_witnesses.py
```

Use a temporary directory on a filesystem with enough free space for existing repository guards. The source pin and observed independent result remain in `../autonomous-paper-spec-review.md`; this copied script does not add a new run to that count.
