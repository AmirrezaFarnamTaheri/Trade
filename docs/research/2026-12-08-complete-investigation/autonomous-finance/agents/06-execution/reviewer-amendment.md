# Independent reviewer amendment — original study unchanged

The independent validation specialist reported its review of copied frozen study artifacts at `agents/10-validation/review-results/execution-risk.json`. It confirmed the finite 17 mechanisms through 70 independently derived fields and 12 cancel prefixes, including the identical-public-observation 0/2-X fill witness and 101.101-USD obligation after terminal acknowledgment before delayed fill detail.

The reviewer also probed inputs outside the frozen population:

1. A terminal cumulative quantity of 2 followed by a third-unit fill did not create an explicit discrepancy/quarantine/hold state.
2. A negative fill price was accepted by the toy replay.

These are material limits on general reuse. The fixture protocol assumed valid internally consistent external events; it did not test a hostile or erroneous intake boundary. Production intake must reject invalid price/quantity/fee/unit values before mutation, check cumulative versus unique-fill consistency, preserve contradictory raw evidence, quarantine the affected account/intent and retain a conservative obligation until independent reconciliation resolves it. An order-status callback is not sufficient proof.

The original protocol, code, cases, first raw run and repeat remain unchanged. No general simulator or production readiness claim is made. EXE-04 and report.md include the new acceptance gates. The reviewer counts are separate from this specialist’s 244 field comparisons and are not added as if they were independent market samples.

A second clarification concerns the frozen baseline’s implementation-shortfall shorthand. The final report declares target and filled quantities in net inventory units and separates actual fee currencies; the spot equation uses net received base so base fees are not double-counted. This is an explicit refinement, not a change to frozen evidence.
