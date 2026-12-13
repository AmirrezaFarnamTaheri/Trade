# Published-head review corrections

Review input: the owner's assessment of `af879c4`, cut off at 10 December 2026,
13:12:02 Asia/Tehran. This is additional to the earlier uploaded roadmap review.

## R1: predecessor availability

The local continuation already included predecessor `recorded_at` and native
`consumed_at` in the new-decision bound when these exact review cases were added.
Two new public-account regressions pass: a monotonically increasing receipt clock
with a backdated decision cutoff, and a native receipt clock rolled behind the
predecessor. They compare all registry records before and after rejection, verify
the current account is identical, and retrieve the original completed request.

The preflight now checks the new consumption clock explicitly against the same
bound. It previously also failed through the downstream requirement that a fresh
decision cutoff cannot follow native consumption. Completed historical retries
still return before new-operation preflight; unfinished replay retains its own
registered receipt cutoff. The existing interrupted-replay tests are retained.

## R2: read-only inspection

The original failure reproduced on local `dd64901`: an empty existing journal was
initialized before the workspace error. A second witness showed that reading a
valid DELETE-mode journal changed its bytes and journal mode. The baseline run
contained **2 failures and 5 passes in 5.98 seconds**, including the public native
controller CLI test. Its seven cases were the first six cases in
`tests/test_paper_review_corrections.py` and the native controller CLI case.

The corrected reader uses SQLite `mode=ro` and `query_only`, validates the existing
version, table and retention triggers, and never invokes the initializing writer
constructor. It keeps ordinary WAL visibility. The existing model-evidence reader
now uses the shared opener, as do workspace, account, controller and producer
inspection. Invalid, empty and unsupported journals are refused unchanged.

The original six correction cases are unchanged. Four additional cases verify
the adjacent PAPER readers and the read connection's write prohibition. The
existing model-provenance WAL, journal-mode and legacy-file cases remain in place.

## Verification

The corrected selection passed **110 tests in 33.33 seconds**: published-review
corrections, persistent account recovery, workspace and activity, model provenance,
and the actual-child-process native controller CLI. Full-package source, tests and
scripts Ruff passed after import ordering. The unchanged complexity ceiling passed
with zero functions above 20. These are overlapping focused tests, not a final
combined-suite or hosted-head result.

No original review evidence or old source claim has been rewritten. The current
acceptance register records these corrections separately from durable history,
authentic data, prospective usefulness and broader product development.
