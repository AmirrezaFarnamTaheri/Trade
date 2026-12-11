# Independent actual CLI reproduction

**PASS_SCOPED** at root source `f52198957e0321f5f27e8a3433c0e69e4a3510be`.

From the repository root, the actual installed `gym-core/.venv/bin/gymctl` executed the committed one-minute examples in a fresh output directory:

1. `workbench adapt-local-data …/examples/adaptation-request.json --output-root …/final-autonomous-cli-example/bundles` — exit 0, 60 bars, two scenarios and 60 causal modeled quotes.
2. `workbench autonomous-paper …/final-autonomous-cli-example/workbench …/examples/autonomous-request.json --adapted-manifest <returned path> --adapted-manifest-sha256 <returned hash> --store demo` — exit 0, `REPLAYED`.
3. The exact same autonomous command — exit 0, byte-identical stdout and identical parsed result.

`commands.json` retains complete argv, absolute paths, working directory, timing, exit codes and stdout/stderr hashes. The request files, both synthetic minute CSVs and the retained study are copied under `requests-and-source-fixtures/`; their original byte hashes, lengths and modification timestamps were unchanged after execution. The bundle and frozen SQLite snapshot hashes were verified directly.

The result has **30 target events, seven generated intents and seven simulated fills**: four BTC and three ETH. Treasury begins with 1,000 USDT, reserves a 200-USDT liability and 100-USDT buffer, and gives the native replay 700 USDT. Conservation is `EXACT`; modeled liability payments are 200 and treasury closing cash is 100. The experiment journal contains exactly one `REGISTRATION` and one `RESULT` after retry.

| Identity | SHA-256 |
| --- | --- |
| Adaptation bundle | `2279ff96e466511d9fd671fefd88a1d08450f62879b94a924166810d925470b8` |
| Immutable report | `d055ef87f9cfadb040f13a6925f932879714677a9b41b1e700226f64cae0e8b2` |
| Frozen source snapshot | `cc2707dae22605b29265153ec2d1af745bee330b66fc7692122fe07f7d6b3a5b` |
| Initial and retry stdout | `ce9977a4dfafcc31d07388a0d4c8ca7066e26f2a360c035b23b1e5c1df81fa32` |
| This directory's `receipt.json` | `31be0ecc72163b792a1ddbe6cbab13b1cd8a6c1f4495d037f93a7b52fda25358` |

Inputs remain explicitly invented price/volume series with a pinned retained study and declared fees/lot/capacity terms. Native decimal research accounting, independent account capacity, false funded/submission authority and unestablished prospective efficacy remain explicit. This is actual CLI reproducibility, not empirical trading qualification.

The initial read-only audit harness used the wrong registry basename after all three CLI commands had succeeded. It was corrected to `experiments.sqlite3`, and retained outputs were audited without repeating the CLI. No repository file was edited and no commit was made. No optional hourly or additional execution was performed.
