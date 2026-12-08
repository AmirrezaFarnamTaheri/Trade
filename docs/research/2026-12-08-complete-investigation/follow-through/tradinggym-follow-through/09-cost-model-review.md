# Independent CostModel mutation review

Status: **COMPLETE**. Owner: `/root/desk_remediation`.

All **144** assigned original survivors were reviewed. **115 meaningful behavior differences are now killed**:72 by previously omitted existing suites and43 by new independent contract tests. The other29 are explicit observability differences:18 error-message changes, nine postponed-type-annotation changes, and two earlier-validation-message changes. **No mutation in this slice is called mathematically equivalent, and no unresolved case remains.**

These are protection gaps in the original mutation runner/test selection, not115 observed production bugs. The intended source behavior already passed the independent oracles. No production source was changed.

## Reproducible scope and isolation

- Original source commit: `3459570ee606ccaf9a794bd7588503891012242f`.
- The exact original CostModel class equals the frozen current class. Each mutant replaces only that AST class span, including its decorator, in an isolated source copy.
- Current CashBook finite/atomic rejection remains in every isolated copy. No full old sim.py replaced a shared or current source file.
- Every original mutant and patch was hash-checked. Per-ID JSON binds original source, mutant, patch, actual isolated source, failed test, log and JUnit receipt.
- Existing selected suites: test_risk_sizing.py, test_parkinson_volatility.py, test_calibrated_cost_defaults.py, test_impact_cost_models.py, test_postfill_costs.py and test_fractional_sizing_action.py.

## Verification

- Three existing-suite baselines passed31 cases each.144 exact isolated mutant runs:72 killed and72 survived; no infrastructure errors.
- Three new-suite baselines passed24 cases each.72 survivor runs:43 killed and29 observability survivors; no infrastructure errors.
- Final live-worktree combined suite: **55 passed in0.75s**. Ruff passed for the new CostModel and shared-target contract tests.
- New file: `gym-core/tests/test_followthrough_cost_model_contracts.py`.
- SHA-256: `a09c988d82b49525efbbf260053218f52429ea71f0501db4a30c618f4548f2d7`.

New assertions cover inclusive sizing/history bounds, zero and excessive maker/account fees, bounded calibration and fee schedules, exact symbol/value types, serialized opt-in assumptions and reconstruction, trailing sample-variance sizing, flat-close handling, and actual Decimal rounding effects. Frozen description keys/values are treated as economic and replay-identity contracts; they are not waived as cosmetic strings.

## Decimal variance translation is not equivalent

IDs1460 and1461 add/subtract a different constant before centering returns. Variance is translation-invariant in exact arithmetic, but the code uses finite-precision Decimal operations. At precision28, alternate accepted prices1 and1−10^-28 over six closes. The five computed returns are[-10^-28,0,-10^-28,0,-10^-28], with sample variance3×10^-57. A target volatility10^-29 yields allocation0.182574 after six-place downward quantization. Both actual mutants erase those moves during translated rounding and return1. The independent analytic oracle kills both. This tests the currently accepted numerical domain; it does not assert venue tick calibration or economic materiality at that precision.

## Observability receipts and proofs

### Nine postponed type annotations

IDs1235,1241,1243,1251,1253,1255,1257,1259,1261 change T|None to T&None. Because sim.py uses postponed annotations, normal dataclass construction and default cost description still work. Actual typing.get_type_hints(CostModel) fails with TypeError for every one. The pinned source/tests contain no get_type_hints consumer, so these are recorded as observable type metadata differences, not successful runtime-feature protection or mathematical equivalents. Before/after annotation maps, default descriptions and errors are retained in `09-cost-model-work/observability-receipts.json`.

### Two fee-length rejection paths

ID1364 changes the preliminary maximum from80 inclusive to79; ID1365 changes it to81. market_models.decimal independently rejects every fee string over64 characters. Thus the changed boundary values are rejected in both versions, but the first guard and ValueError message differ. Actual80/81-character probes confirm the difference. These are diagnostic contract changes rather than accepted fee-domain or numerical changes, and they are not labeled equivalent.

### Eighteen message-only mutations

The remaining observability IDs change only ValueError text or a field-name fragment inserted into that text. Type checks, branches, fees, sizing, descriptions and success results remain unchanged. The exact IDs and changed lines are retained below/in JSON. Message consumers can still observe them, so they are not discarded as mathematically identical.

## Per-ID decisions

| ID | Function | Classification | Closure | Meaning |
|---:|---|---|---|---|
|1235|CostModel|TYPE_METADATA|Observable; not equivalent|Changes the postponed max_participation annotation from a union to an invalid bitwise-and expression. Actual get_type_hints(CostModel) raises TypeError, while default construction/description remains unchanged. This is observable type metadata, not mathematical equivalence; no source/test consumer of get_type_hints was found in the pinned repository.|
|1241|CostModel|TYPE_METADATA|Observable; not equivalent|Changes the postponed max_fraction annotation from a union to an invalid bitwise-and expression. Actual get_type_hints(CostModel) raises TypeError, while default construction/description remains unchanged. This is observable type metadata, not mathematical equivalence; no source/test consumer of get_type_hints was found in the pinned repository.|
|1243|CostModel|TYPE_METADATA|Observable; not equivalent|Changes the postponed vol_target annotation from a union to an invalid bitwise-and expression. Actual get_type_hints(CostModel) raises TypeError, while default construction/description remains unchanged. This is observable type metadata, not mathematical equivalence; no source/test consumer of get_type_hints was found in the pinned repository.|
|1251|CostModel|TYPE_METADATA|Observable; not equivalent|Changes the postponed maker_fee_rate annotation from a union to an invalid bitwise-and expression. Actual get_type_hints(CostModel) raises TypeError, while default construction/description remains unchanged. This is observable type metadata, not mathematical equivalence; no source/test consumer of get_type_hints was found in the pinned repository.|
|1253|CostModel|TYPE_METADATA|Observable; not equivalent|Changes the postponed calibration annotation from a union to an invalid bitwise-and expression. Actual get_type_hints(CostModel) raises TypeError, while default construction/description remains unchanged. This is observable type metadata, not mathematical equivalence; no source/test consumer of get_type_hints was found in the pinned repository.|
|1255|CostModel|TYPE_METADATA|Observable; not equivalent|Changes the postponed impact_models annotation from a union to an invalid bitwise-and expression. Actual get_type_hints(CostModel) raises TypeError, while default construction/description remains unchanged. This is observable type metadata, not mathematical equivalence; no source/test consumer of get_type_hints was found in the pinned repository.|
|1257|CostModel|TYPE_METADATA|Observable; not equivalent|Changes the postponed hourly_costs annotation from a union to an invalid bitwise-and expression. Actual get_type_hints(CostModel) raises TypeError, while default construction/description remains unchanged. This is observable type metadata, not mathematical equivalence; no source/test consumer of get_type_hints was found in the pinned repository.|
|1259|CostModel|TYPE_METADATA|Observable; not equivalent|Changes the postponed postfill_costs annotation from a union to an invalid bitwise-and expression. Actual get_type_hints(CostModel) raises TypeError, while default construction/description remains unchanged. This is observable type metadata, not mathematical equivalence; no source/test consumer of get_type_hints was found in the pinned repository.|
|1261|CostModel|TYPE_METADATA|Observable; not equivalent|Changes the postponed market_fees annotation from a union to an invalid bitwise-and expression. Actual get_type_hints(CostModel) raises TypeError, while default construction/description remains unchanged. This is observable type metadata, not mathematical equivalence; no source/test consumer of get_type_hints was found in the pinned repository.|
|1272|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1277|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1282|CostModel.__post_init__|Behavior|New contract test|Admits zero participation despite the positive participation contract; a missing executable capacity is no longer rejected at model construction.|
|1287|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1290|CostModel.__post_init__|Behavior|New contract test|Discards each sizing-option value during validation, allowing invalid max_fraction or vol_target into the model.|
|1295|CostModel.__post_init__|Behavior|New contract test|Admits zero max_fraction/vol_target instead of enforcing a strictly positive optional sizing input.|
|1296|CostModel.__post_init__|Behavior|New contract test|Rejects exactly one for max_fraction/vol_target even though the upper bound is inclusive.|
|1297|CostModel.__post_init__|Behavior|New contract test|Raises the sizing-input upper bound from one to two, accepting an out-of-contract fraction or target.|
|1298|CostModel.__post_init__|Behavior|New contract test|Requires nonfiniteness and an out-of-range value together instead of rejecting either; finite invalid sizing parameters escape validation.|
|1300|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1301|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1302|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1305|CostModel.__post_init__|Behavior|Existing omitted test|Rejects the supported minimum lookback of five bars.|
|1306|CostModel.__post_init__|Behavior|Existing omitted test|Rejects the supported minimum lookback of five bars.|
|1307|CostModel.__post_init__|Behavior|New contract test|Rejects the supported maximum lookback of500 bars.|
|1308|CostModel.__post_init__|Behavior|New contract test|Admits501 bars, exceeding the supported history bound.|
|1309|CostModel.__post_init__|Behavior|New contract test|Weakens exact integer/range validation from or to and; a float lookback or an out-of-range integer can be admitted.|
|1310|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1313|CostModel.__post_init__|Behavior|Existing omitted test|Rejects the supported parkinson-ewma model literal, preventing the opt-in range-volatility path.|
|1314|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1318|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1323|CostModel.__post_init__|Behavior|Existing omitted test|Rejects a zero maker fee, even though a genuine zero fee is supported.|
|1324|CostModel.__post_init__|Behavior|New contract test|Admits a maker fee equal to one, allowing all received value to be charged as fee.|
|1325|CostModel.__post_init__|Behavior|New contract test|Raises the maker-fee upper bound to two, admitting rates above100%.|
|1326|CostModel.__post_init__|Behavior|New contract test|Changes the nonfinite/range rejection to a conjunction, allowing finite invalid maker fees.|
|1328|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1330|CostModel.__post_init__|Behavior|Existing omitted test|Rejects ordinary dictionary calibration provenance instead of rejecting other types.|
|1331|CostModel.__post_init__|Behavior|New contract test|Rejects a provenance record of exactly1024 representation characters, changing the inclusive metadata bound.|
|1332|CostModel.__post_init__|Behavior|New contract test|Admits a provenance record of1025 representation characters, exceeding the declared bound.|
|1333|CostModel.__post_init__|Behavior|Existing omitted test|Rejects valid string/bool provenance values and changes which unsupported metadata types are admitted.|
|1334|CostModel.__post_init__|Behavior|Existing omitted test|Rejects valid string/bool provenance values and changes which unsupported metadata types are admitted.|
|1335|CostModel.__post_init__|Behavior|New contract test|Allows a dict to bypass bounded-value validation and can admit non-dict provenance when the other checks are false.|
|1337|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1339|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1341|CostModel.__post_init__|Behavior|Existing omitted test|Rejects valid dictionary account fee schedules instead of rejecting non-dicts.|
|1342|CostModel.__post_init__|Behavior|New contract test|Rejects exactly1000 market fee rows, an included boundary.|
|1343|CostModel.__post_init__|Behavior|New contract test|Admits1001 market fee rows, exceeding the supported schedule budget.|
|1344|CostModel.__post_init__|Behavior|New contract test|Weakens fee-schedule type/size checks to a conjunction; a small non-dict reaches unsupported .items access and an oversized dict can be accepted.|
|1345|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1346|CostModel.__post_init__|Behavior|Existing omitted test|Rejects string symbol keys, breaking valid account fee rows.|
|1347|CostModel.__post_init__|Behavior|Existing omitted test|Rejects ASCII symbols instead of requiring them.|
|1348|CostModel.__post_init__|Behavior|Existing omitted test|Rejects alphanumeric symbols instead of requiring them.|
|1349|CostModel.__post_init__|Behavior|Existing omitted test|Rejects the supported symbol-length interval instead of out-of-range lengths.|
|1350|CostModel.__post_init__|Behavior|New contract test|Rejects supported two-character market symbols.|
|1351|CostModel.__post_init__|Behavior|New contract test|Rejects supported two-character market symbols.|
|1352|CostModel.__post_init__|Behavior|New contract test|Rejects supported32-character market symbols.|
|1353|CostModel.__post_init__|Behavior|New contract test|Admits33-character symbols, exceeding the public row contract.|
|1354|CostModel.__post_init__|Behavior|Existing omitted test|Rejects dictionary maker/taker rows instead of non-dict rows.|
|1355|CostModel.__post_init__|Behavior|Existing omitted test|Rejects the exact maker/taker key set and no longer enforces the supported row shape.|
|1356|CostModel.__post_init__|Behavior|Existing omitted test|Requires an unknown maker field name instead of maker, rejecting correct fee rows.|
|1357|CostModel.__post_init__|Behavior|Existing omitted test|Requires an unknown taker field name instead of taker, rejecting correct fee rows.|
|1358|CostModel.__post_init__|Behavior|New contract test|Weakens the type/ASCII guard, dereferencing invalid non-string keys instead of normalizing them to ValueError; string subclasses can also bypass the original exact-type restriction.|
|1359|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1360|CostModel.__post_init__|Behavior|Existing omitted test|Rejects valid plain-string exact fees instead of non-string values.|
|1361|CostModel.__post_init__|Behavior|Existing omitted test|Rejects fee strings within the supported preliminary length interval.|
|1362|CostModel.__post_init__|Behavior|New contract test|Rejects the one-character exact fee string0, preventing explicit zero account fees.|
|1363|CostModel.__post_init__|Behavior|New contract test|Rejects the one-character exact fee string0, preventing explicit zero account fees.|
|1364|CostModel.__post_init__|EARLIER_VALIDATION_DIAGNOSTIC|Observable; not equivalent|Changes only the first rejection/error message for a fee string of length80. Original outer validation admits length80 but market_models.decimal rejects every string longer than64. Mutant outer validation rejects it earlier. Both raise ValueError; actual messages are retained in observability-receipts.json.|
|1365|CostModel.__post_init__|EARLIER_VALIDATION_DIAGNOSTIC|Observable; not equivalent|Changes only the first rejection/error message for a fee string of length81. The mutant lets it reach decimal, whose independent64-character maximum still rejects it. All accepted rates remain unchanged, but the diagnostic is observable; no equivalence claim.|
|1366|CostModel.__post_init__|Behavior|New contract test|Weakens exact-string type and length validation to a conjunction, allowing type coercion paths or TypeError from len on invalid numeric values instead of the normalized ValueError contract.|
|1367|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1368|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1369|CostModel.__post_init__|Behavior|Existing omitted test|Erases the validated decimal rate before the economic fee bound can be checked.|
|1370|CostModel.__post_init__|Behavior|Existing omitted test|Rejects valid fees in[0,1) and changes the accepted domain.|
|1371|CostModel.__post_init__|Behavior|Existing omitted test|Uses an impossible1<=rate<1 interval, rejecting all fees.|
|1372|CostModel.__post_init__|Behavior|New contract test|Rejects zero account fee despite the inclusive lower bound.|
|1373|CostModel.__post_init__|Behavior|New contract test|Admits a fee exactly one, contrary to the received-value bound.|
|1374|CostModel.__post_init__|Behavior|New contract test|Admits account fees between one and two, beyond100%.|
|1375|CostModel.__post_init__|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1376|CostModel.for_market|Behavior|Existing omitted test|Defaults every market lookup to an explicit zero-fee override, silently dropping ordinary account fees.|
|1377|CostModel.for_market|Behavior|Existing omitted test|Sets the zero-fee override taker rate to one, failing validated construction instead of returning a zero-cost model.|
|1378|CostModel.for_market|Behavior|Existing omitted test|Sets the zero-fee override maker rate to one, failing validated construction instead of returning a zero-cost model.|
|1379|CostModel.for_market|Behavior|Existing omitted test|Drops the explicit zero_fee provenance flag even though numeric rates are zero; frozen cost identity and later fee precedence change.|
|1380|CostModel.for_market|Behavior|Existing omitted test|Reverses market schedule membership, missing configured fees and trying to read absent rows.|
|1382|CostModel.for_market|Behavior|Existing omitted test|Erases the selected maker/taker row before applying market-specific rates.|
|1383|CostModel.for_market|Behavior|Existing omitted test|Reads an unknown taker field, breaking valid per-market fee overrides.|
|1384|CostModel.for_market|Behavior|Existing omitted test|Reads an unknown maker field, breaking valid per-market fee overrides.|
|1402|CostModel.describe|Behavior|Existing omitted test|Renames max_fraction in the frozen description, losing the enabled risk-sizing cap on roundtrip.|
|1403|CostModel.describe|Behavior|Existing omitted test|Serializes max_fraction as None rather than its exact decimal value.|
|1406|CostModel.describe|Behavior|Existing omitted test|Renames vol_lookback, losing the selected historical window in the frozen identity.|
|1408|CostModel.describe|Behavior|Existing omitted test|Emits volatility_model for the default and omits the nondefault model, changing both legacy bytes and opt-in reconstruction.|
|1409|CostModel.describe|Behavior|Existing omitted test|Always emits the model field for the default close-std value, changing the intentional legacy description shape and run identity.|
|1410|CostModel.describe|Behavior|Existing omitted test|Renames volatility_model in the description, losing the opt-in model selection.|
|1411|CostModel.describe|Behavior|Existing omitted test|Serializes the selected volatility model as None, invalidating roundtrip.|
|1414|CostModel.describe|Behavior|Existing omitted test|Renames order_type, losing the limit/market execution-mode choice on reconstruction.|
|1415|CostModel.describe|Behavior|Existing omitted test|Serializes order_type as None, invalidating the supported mode contract.|
|1416|CostModel.describe|Behavior|Existing omitted test|Renames maker_fee_rate, losing the separate exact maker fee in a limit model.|
|1417|CostModel.describe|Behavior|Existing omitted test|Serializes the maker fee as None rather than its exact effective rate.|
|1422|CostModel.describe|Behavior|Existing omitted test|Renames calibration, removing dated provenance from the established description field.|
|1423|CostModel.describe|Behavior|Existing omitted test|Erases calibration provenance from the description.|
|1425|CostModel.describe|Behavior|New contract test|Renames impact_models, losing enabled execution-cost assumptions on description/roundtrip.|
|1426|CostModel.describe|Behavior|New contract test|Erases impact_models from the frozen description, silently removing modeled execution costs on reconstruction.|
|1428|CostModel.describe|Behavior|Existing omitted test|Renames hourly_costs, losing dated time-of-day spread/fee assumptions on reconstruction.|
|1429|CostModel.describe|Behavior|Existing omitted test|Erases hourly cost assumptions from the description.|
|1431|CostModel.describe|Behavior|Existing omitted test|Renames postfill_costs, losing the declared adverse-markout cost assumption.|
|1432|CostModel.describe|Behavior|Existing omitted test|Erases postfill cost assumptions from the frozen description.|
|1434|CostModel.describe|Behavior|Existing omitted test|Renames market_fees, losing the recorded per-market maker/taker schedule on reconstruction.|
|1435|CostModel.describe|Behavior|Existing omitted test|Erases the per-market fee schedule from the frozen description.|
|1436|CostModel.describe|Behavior|Existing omitted test|Renames the explicit zero_fee flag, losing its machine-readable precedence/provenance semantics.|
|1437|CostModel.describe|Behavior|Existing omitted test|Serializes an enabled zero-fee flag as false or None, contradicting the selected fee scenario and changing roundtrip behavior.|
|1438|CostModel.describe|Behavior|Existing omitted test|Serializes an enabled zero-fee flag as false or None, contradicting the selected fee scenario and changing roundtrip behavior.|
|1443|CostModel.size|Behavior|Existing omitted test|Fails to recognize the parkinson-ewma mode and incorrectly uses close-return sizing.|
|1444|CostModel.size|Behavior|Existing omitted test|Reverses the missing-ranges branch: provided ranges become empty, while absent ranges are sliced and fail.|
|1445|CostModel.size|Behavior|Existing omitted test|Takes ranges after the positive lookback index instead of the trailing lookback window, changing coverage and history.|
|1446|CostModel.size|Behavior|Existing omitted test|Erases the range window before its coverage check.|
|1447|CostModel.size|Behavior|Existing omitted test|Rejects exactly enough range observations, changing the inclusive warmup boundary.|
|1448|CostModel.size|Behavior|Existing omitted test|Returns full allocation rather than abstaining when range history is insufficient.|
|1449|CostModel.size|Behavior|Existing omitted test|Erases estimated range volatility before zero-risk and sizing checks.|
|1450|CostModel.size|Behavior|Existing omitted test|Allows a flat range estimate to bypass the zero-risk abstention rule and retain exposure.|
|1451|CostModel.size|Behavior|Existing omitted test|Treats any volatility at or below one as unidentifiable, suppressing ordinary valid range sizing.|
|1452|CostModel.size|Behavior|Existing omitted test|Returns full allocation for a flat range rather than the specified abstention.|
|1455|CostModel.size|Behavior|New contract test|Includes one extra close and therefore one extra older return, violating the trailing lookback window.|
|1457|CostModel.size|Behavior|New contract test|Allows one fewer close than required for the intended number of returns, changing warmup and sample variance.|
|1460|CostModel.size|Behavior|New contract test|Translates return values before finite-precision centering. Although exact real-number variance is translation-invariant, accepted Decimal near-one prices at precision28 lose their1e-28 moves after this translation. The actual mutant returns1 instead of the independently calculated.182574 allocation. This is not equivalent.|
|1461|CostModel.size|Behavior|New contract test|Translates return values before finite-precision centering. Although exact real-number variance is translation-invariant, accepted Decimal near-one prices at precision28 lose their1e-28 moves after this translation. The actual mutant returns1 instead of the independently calculated.182574 allocation. This is not equivalent.|
|1466|CostModel.size|Behavior|New contract test|Adds the mean instead of subtracting it when centering returns, corrupting sample variance.|
|1471|CostModel.size|Behavior|New contract test|Divides squared deviations byn+1 rather thann-1, understating sample volatility and changing the risk cap.|
|1472|CostModel.size|Behavior|New contract test|Divides byn-2 rather thann-1, overstating sample volatility and changing the risk cap.|
|1474|CostModel.size|Behavior|New contract test|Tries to divide by a zero close-return volatility instead of preserving the existing flat-close sizing policy.|
|1481|CostModel.from_description|Behavior|New contract test|Reads an unknown limit-fill-model field and defaults over the actual field, admitting an explicitly unsupported model version.|
|1485|CostModel.from_description|ERROR_MESSAGE|Observable; not equivalent|Changes only a ValueError diagnostic or the field label interpolated into it after the same validation decision. Successful cost values, accepted numeric domain, serialized descriptions and sizing are unchanged. The message remains observable and is not classified as equivalent.|
|1494|CostModel.from_description|Behavior|New contract test|Reads an unknown carry_remainder field, silently disabling the selected continuation mode on reconstruction.|
|1496|CostModel.from_description|Behavior|Existing omitted test|Reads an unknown max_fraction value key when the real key is present, failing reconstruction.|
|1497|CostModel.from_description|Behavior|Existing omitted test|Checks an unknown max_fraction key, silently dropping the enabled sizing cap.|
|1502|CostModel.from_description|Behavior|Existing omitted test|Reads an unknown vol_lookback field, replacing the frozen window with the default20.|
|1504|CostModel.from_description|Behavior|Existing omitted test|Reads an unknown volatility_model field, replacing the opted-in model with close-std.|
|1506|CostModel.from_description|Behavior|Existing omitted test|Reads an unknown order_type field, silently replacing a limit model with market.|
|1508|CostModel.from_description|Behavior|Existing omitted test|Reads an unknown maker_fee_rate value key, failing reconstruction when a separate maker fee is present.|
|1509|CostModel.from_description|Behavior|Existing omitted test|Checks an unknown maker_fee_rate key, silently dropping the separate maker fee.|
|1511|CostModel.from_description|Behavior|Existing omitted test|Reads an unknown calibration field, losing frozen cost provenance.|
|1512|CostModel.from_description|Behavior|New contract test|Reads an unknown impact_models field, silently removing enabled impact assumptions from the reconstructed model.|
|1513|CostModel.from_description|Behavior|Existing omitted test|Reads an unknown market_fees field, dropping the recorded account fee schedule.|
|1514|CostModel.from_description|Behavior|Existing omitted test|Reads an unknown zero_fee field, dropping the explicit zero-fee scenario/provenance flag.|
|1516|CostModel.from_description|Behavior|New contract test|Reads an unknown hourly_costs field, dropping dated spread/fee assumptions on reconstruction.|
|1517|CostModel.from_description|Behavior|Existing omitted test|Reads an unknown postfill_costs field, dropping the adverse-markout cost assumption.|

## Recovery and reproduction

Recovery scripts and manifests are under `09-cost-model-work`. run_cost_omitted_tests.py configures the shared isolated-runner helper in09-independent-mutation-work; run_cost_contract_tests.py retests all72 original survivors against the new suite. Both keep every mutated source outside the repository. observability_probe.py captures the actual annotation and long-fee errors. Preserve the compact scripts, manifests, per-ID log/JUnit receipts and source/patch references; disposable source-copy workers are not dependencies to publish.

No funded account, broker/network action, external engine adoption or browser validation occurred. Root/remaining_ledger integrate this144-ID review with the other families; this report is not a whole-project mutation score.
