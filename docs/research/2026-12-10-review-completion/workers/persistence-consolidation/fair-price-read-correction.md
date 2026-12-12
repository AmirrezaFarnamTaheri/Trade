# Public fair-price inspection correction

At source `49edfe5`, the public `fairprice-read` action used the writable journal constructor. Three unchanged witnesses reproduced creation of a missing journal, initialization of an empty file, and conversion of a valid DELETE-mode journal to WAL during inspection. A fourth witness already confirmed rejection of a foreign version-1 file after the independent schema correction.

`FairPriceJournal(..., readonly=True)` now requires an existing supported journal, opens SQLite with `mode=ro` and `query_only`, and reuses the owner's schema validation in a read snapshot. The public read action selects this path. Recording retains the existing transactional writable constructor; no schema version or observation identity changes.

The retained `fair-price-read-before.log` contains the original three failures. All four unchanged witnesses pass after correction, including a direct SQLite write refusal and byte-identical DELETE-mode inspection. The related fair-price and initialization cohort passed **41 tests in 0.40 seconds**. These overlap previous persistence checks and do not replace final combined source validation.

The independent persistence report's observation that public fair-price reads still use a writer describes the source it reviewed; this later correction resolves that separate finding.
