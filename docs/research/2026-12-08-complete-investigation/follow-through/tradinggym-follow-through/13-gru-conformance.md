# GRU representation conformance — bounded synthetic result

## Decision

The tested NumPy `CompactGRU.predict` path and Decimal `SafeModel` path agree to a maximum absolute error of **8.881784197001252e-16** over 32 frozen synthetic cases, below the declared 1e-10 tolerance. This comparison includes an explicit external adapter for preprocessing and output transformation. It does **not** establish that the current production weight format is a complete, interchangeable export format, or that any model predicts market outcomes usefully.

## What was compared

The protocol fixes two random seeds, regression and binary tasks, lookbacks of one and sixteen, and four input cases per combination. The actual implementations are exercised using the same synthetic weights and inputs. Matrix orientation is transposed where required, the update-gate convention is mapped by negating its weights, standardized inputs are clipped to the research range, and the task-specific output transformation is applied explicitly.

The frozen protocol is `13-gru-conformance-protocol.json`; the executable comparison is `13-gru-conformance.py`; all 32 input/model/manifest identities and numeric outcomes are in `13-gru-conformance-results.json`. Protocol SHA-256: `58636150a427b6aa7f808ae46b1de82c3a39eb9b591454644ee9d10ca11f8437`. Implementation SHA-256: `a7098557f70410f4f8561d3566460ece2d04a5c18ef059e8c9e24064822f9862`.

## Why the adapter matters

The deliberately incorrect update-gate mapping exceeds tolerance in all 32 cases. Omitting input clipping exceeds tolerance in 30 cases. These negative controls show that matching tensor dimensions and naming a model GRU are insufficient to establish the same function. The recorded maximum error applies to this finite case set; different sigmoid saturation bounds in the two implementations prevent treating it as a universal mathematical bound.

## Remaining production contract

The current `safe-model-weights/1` format does not encode every preprocessing, clipping and output transformation used by this comparison. A production export would need those semantics, source-model lineage, supported numeric ranges and rejection behavior encoded and enforced, followed by its own independent conformance review. No such exporter or runtime switch was installed here. Random synthetic weights were not trained, no held-out market data was inspected, and no scientific qualification or financial authority follows from this arithmetic result.

This closes a bounded representation experiment and records a concrete export prerequisite. It does not replace a forecast-to-decision experiment, causal calibration study, independent training reproduction or live task evaluation.
