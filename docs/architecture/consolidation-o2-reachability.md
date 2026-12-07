# O2 — run-store reachability, measured over the whole store

**Status: measurement complete, nothing deleted.** This closes the gap left by
[consolidation-a1-a2-inventory.md](consolidation-a1-a2-inventory.md), which could only run
`scripts/run_store_reachability.py` on a 5,000-file sample. The full pass has now been run once,
against the whole run store, read-only.

The instrument is `gym-core/scripts/run_store_reachability.py` (`--limit` defaults to *no limit*, so
the CLI already supported a full pass; it needed no change). Tests:
`gym-core/tests/test_run_store_reachability.py`, 10 cases — not re-run for this measurement, and no
Python or test file was edited.

## The command

Run from `D:\GitHub\Trade\gym-core`, 2026-12-06:

```powershell
D:\GitHub\Trade\gym-core\.venv\Scripts\python.exe scripts/run_store_reachability.py `
  --runs-dir D:\GitHub\Trade\data\live\runs `
  --roots-file D:/GitHub/Trade/evidence `
  --out $env:PI_SCRATCH_DIR\reachability-full.json
```

`--limit` omitted on purpose: that is the whole store, subdirectories included, one sequential pass,
one file in memory at a time. `--roots-file evidence` reuses the same external-root convention as the
5,000-file sample so the two runs are comparable. `--out` wrote only to the session scratch directory,
never into the repo or the store.

## Measured result

| Quantity | Value |
|---|---|
| wall-clock, command launch → report written | **1,397 s (23 min 17 s)**, single-threaded |
| files scanned | **53,037** (52,972 in `runs/`, 62 in `runs/portfolios/`, 3 in `runs/validations/`), 22.41 GB logical |
| throughput | ~38 files/s, ~16.5 MB/s |
| parseable JSON payloads | 53,037 — **0 unparseable**, 0 non-object |
| run-id universe (distinct 16-hex stems) | **53,011** |
| duplicate stems | 0 |
| non-16-hex-stem files inside the store | 26 — 13 × `<id>.evidence.json`, 13 × `<id>-<hex>.decision.json` |
| `evidence/` roots | 157 files, 639 tokens (480 distinct), **5 of them are run ids** |
| run→run edges as counted by the instrument | **41** edges, 28 distinct cited ids, from **29** citing files, `max_in_degree` 2 |
| …of which emitted by store sidecar files naming their own parent run | **26 edges over 13 ids** (see below) |
| ids reachable from `evidence/` seeds (transitive) | **5** |
| `unreferenced` per the instrument | **52,978** |
| ambiguous tokens | **8** distinct, all `identifier_not_run_id`; **0** `run_id_in_digest_field` |

Consistency check on the instrument's own arithmetic: 53,011 universe − 28 cited by another entry −
5 reachable from roots − 0 unparseable = 52,978 unreferenced. The 5 `evidence/` seeds and the 28
cited ids are disjoint sets.

## The store's own sidecars inflate the edge count

The instrument keys every `*.json` in the store by its file stem, so a sidecar such as
`134d1c79dba9f64c.evidence.json` is a citation *source* whose stem (`134d1c79dba9f64c.evidence`) is
not in the id universe and therefore is not excluded by the `token != self_id` guard. A separate,
equally read-only check re-used the instrument's own `iter_tokens` / `token_kind` over just those 26
files:

- 26 of 26 sidecars contain their parent run id in a `run_id` field → 26 self-descriptions.
- 26 sidecars cite **nothing else**; they touch exactly 13 distinct parent ids, 2 files each, which
  is precisely the observed `max_in_degree = 2`.
- Residual after removing them: 41 − 26 = **15 edges over 15 distinct ids, from 3 payload files**
  (29 citing files − 26 sidecars). This is arithmetic consistent with the measured totals, not a
  second measured pass; the identities of those 3 citing payloads were not extracted.

So the truthful reading of the internal graph is: **15 of 53,011 ids (0.028 %) are cited by a
different run payload, by 3 payloads**, and 13 further ids are "referenced" only by their own sidecar
files. That raises the candidate set from 52,978 to 52,991 ids that are cited neither from
`evidence/` nor by another payload — 53,011 − 15 − 5.

## What this proves

1. The run store is a **write-only archive with a near-empty internal reference graph** — now measured
   over all 53,037 files instead of a 5,000-file slice. The 5,000-file sample's 2 edges extrapolate
   badly: the full store has 41 (15 real), and the sample's zero `evidence/` citations were a sampling
   artefact — the full pass finds 5.
2. The store is **intact and homogeneous**: 0 unparseable files, 0 duplicate stems, 0 files whose
   payload is not a JSON object. No interrupted writes were observed to break the pass.
3. Digest-shaped 16-hex tokens are **not** being mistaken for references: `run_id_in_digest_field` is
   0. Only 8 identifier-shaped tokens resolve to no run (e.g. `comparison_id`), and each is reported
   rather than silently counted.
4. Any claim that run payloads cross-reference each other at scale is **refuted**, at full scale.

## What this does *not* prove

- **The deletion candidate set is NOT established by this measurement.** A low in-degree inside the
  run store says only that runs do not cite runs. It says nothing about reads that do not embed a run
  id: `research.sqlite3`, `experiments.sqlite3` and `sweeps/*.sqlite3` key by symbol / strategy /
  config hash; `allocation/`, `studies/` and the registered-replay paths were not scanned as roots;
  and a human or an operator report can name a run without its 16-hex id. "Unreferenced by this graph"
  ≠ "unused".
- It does not show that 52,978 files are **disposable**. It does not test rebuildability, replay
  coverage, or the owner's retention policy.
- It does not measure **allocated** bytes, so it states no reclaimable figure. `runs/*.json` are
  `Archive, Compressed` on NTFS; the 22.41 GB here is logical size.
- It is a single pass. Determinism is asserted by a test on synthetic fixtures, not re-verified here
  by running the store twice.
- `ambiguous_tokens` and `unreferenced` samples in the JSON report are capped at 25 entries
  (`SAMPLE_CAP`); only the counts are full-population.
- **No bytes were deleted, moved, compacted or rewritten.** The store's file count (53,037) and newest
  mtime were identical before and after the pass; the one file this task wrote is this document.

## Caveats recorded at run time

- **Live processes existed while the pass ran**: `gym.cli run` (collector, two copies), two
  `record_multi_venue_quotes.py` instances, two `gym.cli research start --poll-seconds 60` workers and
  two `refresh_hourly_candles.py` instances. They write to `market.db`, `multi_venue_quotes.sqlite3`
  and `raw/`, **not** to the run store.
- **No file under `data/live/runs` was written during the measurement**: 0 of 53,037 files have an
  mtime inside the 21:45–22:20 window, the newest payload is `2026-11-24T00:31:28`, and the file count
  is unchanged after the pass. A concurrent research worker would have invalidated the universe
  mid-scan (the universe is built before the scan, so a late write would appear as an unparsed or an
  uncounted file); that did not happen here.
- The store is **larger than the A1/A2 inventory recorded** (52,980 → 53,037 files), so any figure in
  that document is now slightly stale.
- A full pass costs ~23 minutes and reads every payload; it should be re-run only deliberately, not in
  a loop, and never while a collector or research worker is able to append runs.

## Dry-run receipt

| Item | Value |
|---|---|
| instrument | `gym-core/scripts/run_store_reachability.py` (`dry_run: true`, no deletion path) |
| scope | full store, `--limit` absent |
| bytes deleted | **0** |
| reclaimed | **0** |
| candidate class | none proven — `runs/*.json` is cited by neither `evidence/` nor (almost) any payload, but the non-id readers above were not scanned |
| reason for not acting | an owner authorisation plus a scan of the non-id registries is required before any of the 52,991 ids can be called a candidate |
