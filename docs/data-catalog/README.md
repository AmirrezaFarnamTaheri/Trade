# Local data catalog

The 18 December 2026 snapshot covers 71,735 Git-ignored files under `data/`, totaling 10,960,871,257 bytes. Git stores the catalog. The original databases, market archives, arrays and model weights remain local.

- [Dataset inventory](datasets.csv) groups files by dataset and extension. It includes file counts, total and minimum/maximum byte sizes, and the earliest and latest filesystem modification times in UTC. These dates describe local files, not trading history.
- [Research file manifest](research-files.csv) records 51,489 public-source and research files with repository-relative paths, byte counts, modification times and SHA-256 digests. Treat CSV fields as UTF-8 text. Compare hashes against local copies before reproducing results.
- Operational, live, private and simulation data appear only in aggregate. The catalog excludes development environments, tooling caches and files outside the data root. A changing collector can create or modify files during enumeration.

## Dataset guide

Binance daily bars and funding archives are under `binance-public`. The dominance study uses venue history under `research/dominance-dec17`. The opportunity directory contains hourly inputs, eligibility caches, training panels, model checkpoints, predictions, and the extended grid's market arrays. The sequence challenge and daily trend trials have separate research folders. Live history uses partitioned market records and local database state. These sources differ in time coverage, instrument availability and observation frequency.

See the [market matrix](../../evidence/h2a-studies/wide-markets.csv), [coverage by fold](../../evidence/h2a-studies/wide-coverage.csv) and [study findings](../../evidence/h2a-studies/wide-review.md) for what can actually be evaluated. A file's presence alone does not establish usable history.

Run `python gym-core/scripts/studies/ignored_catalog.py` from the checkout with Python 3.11 or later to refresh both CSV files. Review newly introduced datasets and update the snapshot counts before publishing.
