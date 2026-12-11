# Evidence figure inventory

Medium: static SVG and PNG assets for the research report and PDF. No art-directed or interactive composition is needed. Root performs an explicit local specialist pass using the statistical-and-uncertainty-visualization and report-packaging skills; all research-agent slots are allocated to substantive reviews.

| Layer | Job and data | Encoding and accessibility | Verification |
|---|---|---|---|
| RL switching benchmark | Compare all four preregistered switching-cost cells under stable and shifted persistence; mean arbitrary reward per step across 32 synthetic seeds, with reported seed-bootstrap 95% intervals | Two panels with shared vertical scale; point/error bars for Q, learned-model control and immediate bandit; zero line for flat. Two accent hues plus neutral. Explicit labels, caption and CSV equivalent | Read result JSON directly; verify every plotted interval encloses its mean; all predefined cells included; inspect PNG for clipping. No market-return or universal ranking claim |
| Calibration shift benchmark | Compare fixed, rolling and adaptive interval coverage across four phases in 100 synthetic streams | Percentage axis from 0 to 100; nominal 90% line; point/error bars using 1.96 times per-seed standard error. Direct phase labels, legend, caption and source CSV | Verify phase/method count and coverage range; disclose conditional Monte Carlo intervals and adaptive infinite sets; inspect PNG at export size |

Figure ownership is root; fresh-pass status is local specialist reasoning with skills read before design. The surrounding report supplies decisions and limitations, not a decorative dashboard. Source code is12-build-figures.py. Numeric source tables remain the authoritative exact lookup. Images are not evidence of venue profitability.
