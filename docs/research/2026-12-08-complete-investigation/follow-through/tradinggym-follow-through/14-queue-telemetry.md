# Research queue telemetry — completed local prerequisite

The read-only extractor uses the existing research_jobs created/started/finished timestamps to report queue waits, right censoring, peak queued/running counts and queue occupancy. It ignores job request and outcome payloads. An explicit as-of cutoff is required. Future arrivals are omitted, invalid clock order refuses, and simultaneous interval endpoints use half-open semantics.

Five frozen synthetic cases passed: empty queue, no contention, overlapping queued jobs, right-censored wait and future arrivals. Invalid finish-before-start clocks refuse. An independent SQLite fixture confirms a two-second queue wait, unchanged database bytes and omission of request/outcome canaries. Exact receipts and source/protocol hashes are in 14-queue-telemetry-verification.json.

The current schema does not record row availability vintages, so the report explicitly identifies its query as a retrospective event-time view of the current snapshot. It does not claim that a historical reader had access to the current rows. Recorded time and reconstructible historical availability are different facts.

No actual owner queue database was available or measured. Job utility, mandatory coverage, compute cost and a useful-effect threshold remain unsupplied. The report therefore always leaves the learning decision NOT_ESTABLISHED. Empty or homogeneous real workloads would be evidence to stop scheduler-learning work. No scheduler, admission rule or authority was changed.

Run the synthetic verification with `python 14-queue-telemetry.py --selftest`. To measure an existing permitted queue, use `python 14-queue-telemetry.py --database /absolute/path/research-jobs.sqlite --as-of <explicit ISO timestamp>`. The database must already exist and is opened in read-only mode.
