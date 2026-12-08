# Explicit pre-evaluation amendment v2

During structural verification of frozen v1, a scalar hard-gate probe raised NumPy OverflowError: Python integer 1000 out of bounds for int8. Vectorized financial paths already use float cash and price; the scalar probe exposed implicit scalar type promotion. No training, validation score, or final evaluation was generated.

Correction: convert cash and price inputs explicitly to float arrays inside the gate. Financial action, reward, costs, parameters, seeds, trial count and selection rules are unchanged. Frozen experiment.py and experiment-freeze.json are preserved unmodified. The corrected file is experiment-v2.py; its distinct freeze is experiment-freeze-v2.json and results go to experiment-output-v2. This amendment is included in the v2 hash freeze.

The original failed verification is part of the negative/failed execution record. The separate DP/LP comparisons had run before the scalar gate probe failed; no pass artifact was written because the complete verification did not finish.
