# Independent mutation review — shared receipts and portfolio targets

Status: **COMPLETE**. Owner: `/root/desk_remediation`.

All **187** assigned original survivors were independently reviewed: **179 meaningful behavioral differences, four diagnostic-only differences, and four equivalents with explicit source proofs**. Every meaningful behavioral mutation is now killed:111 by the previously omitted suites and68 by new independent contract tests. No unresolved case remains in this assigned slice.

“Real uncovered behavior” describes an original-runner coverage gap. It does not mean179 production defects. The original source already had the intended behavior in the exercised cases; the test selection/assertions failed to protect it.

## Scope and reproducibility

- Original pinned commit: `3459570ee606ccaf9a794bd7588503891012242f`.
- SharedMarketReceipt:73 mutants; portfolio conditional gold/provider/frozen targets:114 mutants.
- Exact original mutant files and patches were hash-verified before isolated application. No mutant touched the shared worktree.
- sim.py retests transplanted only the unchanged original SharedMarketReceipt class into a frozen current source copy. The current atomic/finite CashBook fix remained present; unrelated regression cannot masquerade as a kill.
- portfolio_policy.py was byte-identical between pinned original and frozen current source; full exact original mutants were used.
- Full per-ID patches, original source hashes, isolated-source hashes, failing tests, JUnit and log locations are in the adjacent JSON.

## Verification

- Existing omitted suites:39 cases; three independent worker baselines passed.187 isolated mutant runs:111 killed,76 survived, zero infrastructure errors.
- New contract suite first version:35 cases; three worker baselines passed.76 survivor runs:66 killed,10 survived.
- Two accepted-domain precision counterexamples then became independent arithmetic regression assertions. Final suite:37 cases. Both precision mutants were killed after a passing37-case baseline.
- Final combined live-worktree verification: **76 passed in2.44s**. Ruff passed for the new test file.
- The initial new receipt fixture used bid=ask and was correctly rejected as a zero-spread quote. The fixture was corrected to bid9/ask10 with independent sell-proceeds expectations before any candidate mutant run. This was not a production failure.

New test file: `gym-core/tests/test_followthrough_shared_target_contracts.py`.
SHA-256: `3edebc89af6e7bdcec9a1fb97f3abca4ce6b325513b29d5bc23ab3abce63b61a`.

The tests check exact receipt identity and nonfill envelopes, constructor-owned state, settled-fund and subunit-capacity bounds, exactly-ten breadth and half-positive boundaries, zero/missing/flat gold data, gold headroom and risk-budget scaling, optimizer cost/limit arguments, and causal frozen holdings/breadth/acceleration. Unit fixtures provide feasible optimizer answers to isolate the target layer; the preexisting actual optimizer/integration path remains covered by the omitted suites.

## Precision cases are not equivalent

Mutant1832 changes a160-digit capacity context to161. A finite161-digit participation rate is currently accepted by CostModel. Under ambient precision200, the extra digit changes the actual fill and exact balances. Mutant1851 changes the accumulator precision; a funding-limited1/7 fill at caller precision200 changes the public used-capacity amount. The new oracle derives the1/7 values by integer division/remainders, independently of Decimal localcontext rounding. Raw before/after outputs are in `09-independent-mutation-work/precision-counterexamples.json`. These are accepted-domain contract checks; they do not establish economically calibrated161-digit venue inputs.

## Equivalence proofs

### E1 — IDs2702 and2736: strict zip

Both callers build an active/name tuple of lengthn and a current-weight tuple of exactlyn. solve_s1_s5_admm_weights builds its OptimizationProblem with those same symbols/current weights and returns solve_convex_portfolio(...).weights. Forn=0 the solver returns(). Otherwise its initial projection preserves list length; every projection clips/maps the same indices or replaces values in place, and every ADMM update uses range(n). Every normal return is tuple(z) of lengthn. A malformed dependency/input that raises before returning does so before either zip. Therefore both inputs to zip have equal length on every normal internal path, and strict=True/False produces identical mappings. This proof assumes the pinned internal solver, not arbitrary monkeypatching.

### E2 — ID2716: defensive gold fallback

build_target_provider calls conditional_gold_targets with empty target mappings for the supplied timestamps. conditional_gold_targets adds a timestamp to active only after assigning target[gold], where gold is the constant XAUTUSDT, and storing that map as adjusted[ts]. The provider enters its weak-date branch only for those active timestamps. Thus defensive[ts] necessarily contains XAUTUSDT; changing the .get default from0 to1 cannot be observed. The invariant is producer/consumer-specific.

### E3 — ID2731: empty generated day

compute_slow_sleeves constructs all_ts as the union of ts_avail keys of bars indexed under BASE_13_SYMBOLS. For each emitted timestamp, at least one of those symbols has a bar. Its final symbol loop unconditionally inserts a SleeveSignal for each present bar, regardless of entry eligibility. Therefore every emitted day map contains at least one base-universe symbol. The build_frozen_slow_targets active tuple is never empty for an emitted day; an empty panel emits no dates at all. The mutated continue/break branch is unreachable for this pinned producer.

The JSON records SHA-256 identities for original portfolio_policy.py, strategy_sleeves.py, covariance_models.py, convex_optimizer.py, sim.py and market_models.py. Revisit these proofs if their producer/solver invariants change.

## Diagnostic-only survivors

IDs1787,1792 and1798 alter only ValueError text after an already-decided rejection. ID1799 changes only the field-name string interpolated by decimal validation into diagnostic messages. They remain observable to error-message consumers and are deliberately **not** counted as equivalent; no economic/state decision changes. Stable wording can be retained or changed explicitly as an observability contract.

## Per-ID decisions

| ID | Function | Classification | Closure / proof | Meaning |
|---:|---|---|---|---|
|1781|SharedMarketReceipt|Behavior|New contract test|Makes capacity consumption caller-injectable through the constructor; a negative injected BUY amount can expand capacity. The original constructor owns the initially empty state.|
|1782|SharedMarketReceipt|Behavior|Existing omitted test|Replaces the per-instance capacity dictionary with None; execute can no longer read or advance consumed capacity.|
|1783|SharedMarketReceipt|Behavior|New contract test|Makes the filled-reference set caller-injectable; a forged reference suppresses an otherwise valid intent. Initial replay/idempotency state is owned by the receipt.|
|1784|SharedMarketReceipt|Behavior|Existing omitted test|Replaces the per-instance filled-reference set with None; the first duplicate-membership check fails.|
|1785|SharedMarketReceipt.__post_init__|Behavior|Existing omitted test|Deletes the cost-model binding and raises on a valid receipt instead of validating its supported execution contract.|
|1786|SharedMarketReceipt.__post_init__|Behavior|Existing omitted test|Reverses instrument identity validation, rejecting matching instruments and admitting the mismatch branch.|
|1787|SharedMarketReceipt.__post_init__|Diagnostic|Observable wording|Only changes ValueError text after an instrument mismatch has already been rejected; exception type, branch, balances, capacity, and successful outputs are unchanged. Exception text remains observable.|
|1788|SharedMarketReceipt.__post_init__|Behavior|Existing omitted test|Rejects every valid capped receipt and admits the missing-cap condition before later failure.|
|1789|SharedMarketReceipt.__post_init__|Behavior|Existing omitted test|Rejects the supported market-order mode because the order-type predicate no longer accepts the literal market value.|
|1790|SharedMarketReceipt.__post_init__|Behavior|Existing omitted test|Rejects the supported market-order mode because the order-type predicate no longer accepts the literal market value.|
|1791|SharedMarketReceipt.__post_init__|Behavior|New contract test|Allows a market receipt with no participation cap because the missing-cap and unsupported-order checks become a conjunction. Such a receipt lacks the required shared-capacity contract.|
|1792|SharedMarketReceipt.__post_init__|Diagnostic|Observable wording|Only changes ValueError text after an unsupported cost mode has already been rejected. This is diagnostic observability, not mathematical equivalence.|
|1793|SharedMarketReceipt.execute|Behavior|Existing omitted test|Reverses the valid-side predicate, rejecting BUY/SELL and permitting unsupported sides to reach execution.|
|1794|SharedMarketReceipt.execute|Behavior|Existing omitted test|Changes the BUY discriminator in validation, so a valid buy is rejected.|
|1795|SharedMarketReceipt.execute|Behavior|Existing omitted test|Changes the SELL discriminator in validation, so a valid sale is rejected.|
|1796|SharedMarketReceipt.execute|Behavior|Existing omitted test|Rejects nonempty references and permits an empty reference; reverses the intent identity precondition.|
|1797|SharedMarketReceipt.execute|Behavior|New contract test|Weakens side/reference validation to require both errors together; an unsupported side with a reference, or a valid side without one, is admitted.|
|1798|SharedMarketReceipt.execute|Diagnostic|Observable wording|Only changes ValueError text on an invalid side/reference. It does not change validation or economic state; the message is nevertheless an observable diagnostic.|
|1799|SharedMarketReceipt.execute|Diagnostic|Observable wording|Only changes the argument name interpolated by decimal validation into errors. market_models.decimal uses name for diagnostics, never its arithmetic or acceptance decisions.|
|1800|SharedMarketReceipt.execute|Behavior|New contract test|Admits zero requested quantity instead of rejecting an invalid positive intent before execution. Error/nonfill behavior is part of the order-input contract.|
|1801|SharedMarketReceipt.execute|Behavior|Existing omitted test|Erases the validated quantity, causing subsequent quantity comparisons or subtraction to fail.|
|1802|SharedMarketReceipt.execute|Behavior|New contract test|Renames the ref field of early nonfill receipts. The intent linkage disappears even though successful market_order receipts retain their separate ref field.|
|1803|SharedMarketReceipt.execute|Behavior|New contract test|Renames side on early nonfill receipts, losing the replayable order direction.|
|1804|SharedMarketReceipt.execute|Behavior|New contract test|Renames decision_time on early nonfill receipts, losing the decision clock in the public envelope.|
|1805|SharedMarketReceipt.execute|Behavior|New contract test|Renames status on early nonfill receipts; a consumer can no longer read the common receipt state field.|
|1806|SharedMarketReceipt.execute|Behavior|New contract test|Changes the NONFILL state value to an unknown value on early rejections. This is a machine-readable state contract, not cosmetic text.|
|1807|SharedMarketReceipt.execute|Behavior|New contract test|Renames requested_qty on early nonfills, losing the exact original order amount.|
|1808|SharedMarketReceipt.execute|Behavior|New contract test|Renames cancelled_qty on early nonfills, losing the exact entire unfilled amount.|
|1809|SharedMarketReceipt.execute|Behavior|Existing omitted test|Replaces the nonfill envelope with None, so an early return cannot build its required mapping.|
|1810|SharedMarketReceipt.execute|Behavior|Existing omitted test|Reverses duplicate membership; a fresh intent is rejected as a duplicate while an already filled reference can be reexecuted.|
|1812|SharedMarketReceipt.execute|Behavior|Existing omitted test|Renames the structured reason key for duplicate rejection; callers lose the reason contract.|
|1813|SharedMarketReceipt.execute|Behavior|Existing omitted test|Changes the duplicate reason code, breaking the stable explanation for idempotent suppression.|
|1814|SharedMarketReceipt.execute|Behavior|New contract test|Fails to recognize CLOSED; this guard carries the shared-receipt closure rule and cannot be delegated to generic quote qualification.|
|1815|SharedMarketReceipt.execute|Behavior|Existing omitted test|Treats an open receipt as closed and does not apply the closed guard to a closed one.|
|1817|SharedMarketReceipt.execute|Behavior|New contract test|Renames the structured reason key on a closed-market rejection.|
|1818|SharedMarketReceipt.execute|Behavior|New contract test|Changes the CLOSED_RECEIPT reason code, a meaningful receipt state explanation.|
|1819|SharedMarketReceipt.execute|Behavior|Existing omitted test|Selects the wrong displayed side for a buy, invalidating side-specific capacity and fills.|
|1820|SharedMarketReceipt.execute|Behavior|Existing omitted test|Selects the wrong displayed side for a buy, invalidating side-specific capacity and fills.|
|1821|SharedMarketReceipt.execute|Behavior|Existing omitted test|Discards observed displayed capacity and reports unavailable size for a valid quote.|
|1822|SharedMarketReceipt.execute|Behavior|Existing omitted test|Rejects all present displayed sizes and can dereference None when size is absent.|
|1823|SharedMarketReceipt.execute|Behavior|Existing omitted test|Rejects finite valid displayed size and can pass nonfinite size toward arithmetic.|
|1824|SharedMarketReceipt.execute|Behavior|New contract test|Changes zero displayed size from DISPLAYED_CAPACITY_UNAVAILABLE to the exhausted-capacity path. These states differ in the returned reason even when both refrain from filling.|
|1825|SharedMarketReceipt.execute|Behavior|New contract test|Incorrectly rejects positive displayed size at or below one unit; legitimate fractional-asset fills disappear.|
|1826|SharedMarketReceipt.execute|Behavior|New contract test|Requires both missing size and nonfinite size instead of guarding either; None is dereferenced and nonfinite data can reach later comparison.|
|1828|SharedMarketReceipt.execute|Behavior|New contract test|Renames the reason key for missing, zero, or nonfinite displayed capacity.|
|1829|SharedMarketReceipt.execute|Behavior|New contract test|Changes the unavailable-capacity reason code, a public machine-readable explanation.|
|1830|SharedMarketReceipt.execute|Behavior|Existing omitted test|Starts each side with one unit already consumed, reducing its first executable capacity.|
|1831|SharedMarketReceipt.execute|Behavior|Existing omitted test|Erases the prior consumed amount, preventing remaining-capacity arithmetic.|
|1832|SharedMarketReceipt.execute|Behavior|New contract test|Changes capacity rounding from160 to161 significant digits. CostModel accepts a finite161-digit participation rate; under caller precision200 the actual fill differs. This is a demonstrated exact-output difference, not an economically calibrated input or a mathematical equivalent.|
|1833|SharedMarketReceipt.execute|Behavior|Existing omitted test|Sets Decimal context precision to None, which raises instead of computing a valid capacity.|
|1834|SharedMarketReceipt.execute|Behavior|Existing omitted test|Divides by participation instead of multiplying, expanding a subunit participation cap rather than limiting it.|
|1835|SharedMarketReceipt.execute|Behavior|Existing omitted test|Adds prior consumed capacity instead of subtracting it, allowing later intents to reuse or expand spent liquidity.|
|1836|SharedMarketReceipt.execute|Behavior|Existing omitted test|Erases remaining capacity, preventing its exhaustion check and requested-size bound.|
|1837|SharedMarketReceipt.execute|Behavior|Existing omitted test|Allows zero remainder into market_order instead of returning the exhausted reason; changes the exact nonfill contract after capacity is spent.|
|1838|SharedMarketReceipt.execute|Behavior|Existing omitted test|Treats any remaining capacity at or below one unit as exhausted; a legitimate final partial fill is lost.|
|1840|SharedMarketReceipt.execute|Behavior|Existing omitted test|Renames the reason key for an exhausted shared receipt.|
|1841|SharedMarketReceipt.execute|Behavior|Existing omitted test|Changes the stable shared-capacity-exhausted reason code.|
|1842|SharedMarketReceipt.execute|Behavior|New contract test|Uses twice the funded sizing fraction before the requested/capacity bound. A requested amount above settled funds changes from a valid partial fill to insufficient-cash rejection or an oversell attempt.|
|1843|SharedMarketReceipt.execute|Behavior|Existing omitted test|Starts the one-element quote list at index1, so the sole receipt is never executable.|
|1844|SharedMarketReceipt.execute|Behavior|Existing omitted test|Erases the market_order result instead of executing and describing the fill.|
|1845|SharedMarketReceipt.execute|Behavior|Existing omitted test|Reads an unknown quantity key and treats an actual fill as zero, corrupting consumed and cancelled amounts.|
|1846|SharedMarketReceipt.execute|Behavior|Existing omitted test|Uses a nonnumeric default for missing fill quantity; a legitimate nonfill then raises Decimal conversion error.|
|1847|SharedMarketReceipt.execute|Behavior|Existing omitted test|Erases parsed filled quantity; accounting and cancellation subtraction fail.|
|1848|SharedMarketReceipt.execute|Behavior|Existing omitted test|Looks up an unknown status key and fails on a valid market_order receipt.|
|1849|SharedMarketReceipt.execute|Behavior|Existing omitted test|Updates consumed capacity and idempotency state on nonfills instead of fills.|
|1850|SharedMarketReceipt.execute|Behavior|Existing omitted test|Uses an impossible filled-status literal and fails to consume capacity or remember successful references.|
|1851|SharedMarketReceipt.execute|Behavior|New contract test|Changes consumed-capacity rounding from160 to161 significant digits. An ordinary funding-limited1/7 fill under caller precision200 yields different public used state; an integer-rational rounding oracle proves the difference.|
|1852|SharedMarketReceipt.execute|Behavior|Existing omitted test|Assigns an invalid None Decimal precision during successful-fill accounting.|
|1853|SharedMarketReceipt.execute|Behavior|Existing omitted test|Subtracts fills from consumed capacity, allowing subsequent orders to reuse liquidity.|
|1854|SharedMarketReceipt.execute|Behavior|Existing omitted test|Stores None as consumed capacity after a successful fill, corrupting the next intent calculation.|
|1856|SharedMarketReceipt.execute|Behavior|New contract test|Renames requested_qty in the successful/ordinary-nonfill return envelope. Exact original intent quantity is a receipt contract even if some fill-specific paths happen to populate the same field.|
|1857|SharedMarketReceipt.execute|Behavior|Existing omitted test|Renames cancelled_qty, losing the reported remainder of the intent.|
|1858|SharedMarketReceipt.execute|Behavior|Existing omitted test|Adds filled size to requested size instead of subtracting, overstating the cancelled amount.|
|2636|conditional_gold_targets|Behavior|Existing omitted test|Changes the canonical gold asset identity, corrupting crypto exclusion, gold momentum lookup and the output allocation key.|
|2637|conditional_gold_targets|Behavior|Existing omitted test|Changes the canonical gold asset identity, corrupting crypto exclusion, gold momentum lookup and the output allocation key.|
|2638|conditional_gold_targets|Behavior|Existing omitted test|Uses only gold as the crypto breadth universe, making the ten-crypto confirmation impossible.|
|2639|conditional_gold_targets|Behavior|Existing omitted test|Erases the crypto symbol collection, so confirmed breadth cannot be constructed.|
|2640|conditional_gold_targets|Behavior|Existing omitted test|Erases the per-symbol dated bars and breaks momentum construction.|
|2641|conditional_gold_targets|Behavior|Existing omitted test|Erases the result mapping, preventing adjusted or unchanged targets from being returned.|
|2642|conditional_gold_targets|Behavior|Existing omitted test|Erases the active-date set; defensive dates cannot be recorded and the return type changes even for a nondefensive sample.|
|2643|conditional_gold_targets|Behavior|Existing omitted test|Erases the momentum mapping; valid endpoints can no longer contribute to breadth.|
|2644|conditional_gold_targets|Behavior|Existing omitted test|Looks forward one day instead of back one day for the final momentum endpoint, violating the intended closed historical window.|
|2645|conditional_gold_targets|Behavior|Existing omitted test|Shifts the latest momentum endpoint from one day ago to two days ago, changing availability and returns.|
|2646|conditional_gold_targets|Behavior|Existing omitted test|Discards the final momentum endpoint, making every symbol unavailable.|
|2647|conditional_gold_targets|Behavior|Existing omitted test|Looks forward22 days instead of back22 days for the starting momentum endpoint.|
|2648|conditional_gold_targets|Behavior|Existing omitted test|Shifts the starting endpoint from22 to23 days ago, changing the measured return and data requirement.|
|2649|conditional_gold_targets|Behavior|Existing omitted test|Discards the starting endpoint, making every symbol unavailable.|
|2650|conditional_gold_targets|Behavior|Existing omitted test|Skips valid complete available endpoints and can process invalid ones; reverses the causal data admission predicate.|
|2651|conditional_gold_targets|Behavior|Existing omitted test|Rejects an endpoint available exactly at the decision timestamp; this changes inclusive point-in-time semantics.|
|2652|conditional_gold_targets|Behavior|New contract test|Admits zero endpoints as positive prices; a zero initial price can divide by zero and a zero final price can incorrectly supply the tenth confirmed observation.|
|2653|conditional_gold_targets|Behavior|New contract test|Rejects valid positive prices at or below one unit, changing breadth for subunit-priced assets.|
|2654|conditional_gold_targets|Behavior|Existing omitted test|A present bar bypasses completeness/availability/finite-price checks because the guard changes and to or.|
|2655|conditional_gold_targets|Behavior|Existing omitted test|Stops processing all later symbols when one symbol lacks valid endpoints, instead of skipping only that symbol.|
|2656|conditional_gold_targets|Behavior|Existing omitted test|Uses price multiplication instead of a price ratio, changing the sign and magnitude of observed momentum.|
|2657|conditional_gold_targets|Behavior|Existing omitted test|Adds one instead of subtracting one from the price ratio, so ordinary losses become positive momentum.|
|2658|conditional_gold_targets|Behavior|Existing omitted test|Subtracts two instead of one, so ordinary positive returns become negative momentum.|
|2659|conditional_gold_targets|Behavior|Existing omitted test|Stores None instead of a momentum return, breaking positive-breadth comparisons.|
|2660|conditional_gold_targets|Behavior|Existing omitted test|Selects missing momentum symbols rather than observed ones, causing missing-key failure or empty breadth.|
|2661|conditional_gold_targets|Behavior|Existing omitted test|Erases the observed-momentum vector, preventing the breadth threshold.|
|2662|conditional_gold_targets|Behavior|New contract test|Raises the minimum confirmation from ten observed crypto assets to eleven. Exactly ten valid observations are a distinct supported boundary.|
|2663|conditional_gold_targets|Behavior|New contract test|Raises the minimum confirmation from ten observed crypto assets to eleven. Exactly ten valid observations are a distinct supported boundary.|
|2664|conditional_gold_targets|Behavior|New contract test|Counts flat returns as positive instead of requiring a strictly positive return, changing defensive dates.|
|2665|conditional_gold_targets|Behavior|New contract test|Requires a return above100% to count as positive, making ordinary positive breadth look defensive.|
|2666|conditional_gold_targets|Behavior|New contract test|Treats an exactly half-positive market as defensive despite the strictly-less-than-half rule.|
|2667|conditional_gold_targets|Behavior|New contract test|Multiplies the observed count by two rather than dividing, making the breadth condition trivially true for any sufficiently observed market.|
|2668|conditional_gold_targets|Behavior|New contract test|Changes the positive-count threshold from one half to one third; a four-positive/ten-observed sample changes branch.|
|2669|conditional_gold_targets|Behavior|Existing omitted test|Changes sufficient observations and weak breadth to or, allowing defensive allocation without both requirements.|
|2670|conditional_gold_targets|Behavior|Existing omitted test|Divides crypto weights by0.8 rather than reducing them by20%, expanding risk on defensive dates.|
|2671|conditional_gold_targets|Behavior|Existing omitted test|Multiplies weights by1.8 rather than0.8, expanding risk on defensive dates.|
|2672|conditional_gold_targets|Behavior|Existing omitted test|Erases the scaled target mapping before inserting the defensive gold allocation.|
|2673|conditional_gold_targets|Behavior|Existing omitted test|Changes the gold concentration ceiling from30% to130%, allowing the intended absolute gold cap to be exceeded.|
|2674|conditional_gold_targets|Behavior|New contract test|Assumes100% existing gold exposure when gold is absent from input targets, instead of zero.|
|2675|conditional_gold_targets|Behavior|Existing omitted test|Subtracts the positive defensive gold budget instead of adding it.|
|2676|conditional_gold_targets|Behavior|New contract test|Allocates120% of the risk budget to the gold boost instead of20%; the outer gold cap can hide this on some fixtures but not a small-risk-budget case.|
|2677|conditional_gold_targets|Behavior|New contract test|Divides20% by the gross budget instead of taking20% of it; the boost no longer scales down with the risk budget.|
|2678|conditional_gold_targets|Behavior|New contract test|Treats missing gold momentum as positive, authorizing a boost without gold evidence.|
|2679|conditional_gold_targets|Behavior|New contract test|Treats flat or absent gold momentum as positive, authorizing a boost without a strictly positive gold return.|
|2680|conditional_gold_targets|Behavior|Existing omitted test|Requires gold return above100% rather than above zero, suppressing the ordinary positive-gold defensive boost.|
|2681|conditional_gold_targets|Behavior|New contract test|Adds a full unit of gold budget when gold is not positive, instead of adding zero.|
|2682|conditional_gold_targets|Behavior|New contract test|Replaces the zero headroom floor with one, bypassing the actual remaining gross-risk budget.|
|2683|conditional_gold_targets|Behavior|New contract test|Adds existing crypto allocation to gross budget rather than subtracting it, overstating available gold headroom.|
|2684|conditional_gold_targets|Behavior|New contract test|Subtracts existing gold instead of the scaled crypto holdings when computing remaining gold headroom.|
|2685|conditional_gold_targets|Behavior|Existing omitted test|Stores None as the gold allocation, breaking the numeric target contract.|
|2686|conditional_gold_targets|Behavior|Existing omitted test|Stores None for the adjusted defensive-date targets instead of the allocation mapping.|
|2687|conditional_gold_targets|Behavior|Existing omitted test|Stores None on nondefensive dates instead of preserving the supplied targets.|
|2688|build_target_provider|Behavior|Existing omitted test|Erases the frozen daily signal mapping, so the returned provider cannot derive a day proposal.|
|2689|build_target_provider|Behavior|Existing omitted test|Erases dated return history, so the provider cannot construct its causal covariance input.|
|2690|build_target_provider|Behavior|Existing omitted test|Erases the tuple of defensive targets and weak dates, raising while building a provider.|
|2691|build_target_provider.propose|Behavior|Existing omitted test|Erases the selected day signals, breaking active-symbol selection.|
|2692|build_target_provider.propose|Behavior|Existing omitted test|Selects symbols missing from the day signals rather than present symbols, breaking feature/holdings alignment.|
|2693|build_target_provider.propose|Behavior|Existing omitted test|Erases the active-symbol tuple, so aligned holdings, covariance and optimizer inputs cannot be built.|
|2694|build_target_provider.propose|Behavior|New contract test|Discards the dated trade-limit callback; the optimizer no longer receives the execution-weight bounds.|
|2695|build_target_provider.propose|Behavior|Existing omitted test|Divides by the optimizer/holding horizon ratio instead of multiplying, changing the cost penalty.|
|2696|build_target_provider.propose|Behavior|Existing omitted test|Multiplies the two horizons instead of dividing, changing the horizon-adjusted cost penalty.|
|2697|build_target_provider.propose|Behavior|Existing omitted test|Uses two minus gross weight as the cash buffer instead of one minus gross weight, suppressing investable budget.|
|2698|build_target_provider.propose|Behavior|Existing omitted test|Adds gross weight to the cash buffer instead of subtracting it, suppressing investable budget.|
|2699|build_target_provider.propose|Behavior|New contract test|Changes the optimizer keyword trade_weight_limits to an unknown name when caps are present. This is an executable API contract, not diagnostic text.|
|2700|build_target_provider.propose|Behavior|New contract test|Passes trade-weight limits only when they are None, omitting actual constraints and changing the solver call contract.|
|2701|build_target_provider.propose|Behavior|Existing omitted test|Erases optimizer weights, preventing construction of a symbol-to-weight mapping.|
|2702|build_target_provider.propose|Equivalent|E1|Removing strict zip changes no supported result: names and the internal solver return always have the same length. Proof E1 establishes the complete internal length invariant, not merely a passing test.|
|2703|build_target_provider.propose|Behavior|Existing omitted test|Erases the solved target map; returns None on ordinary dates or fails during a defensive overlay.|
|2704|build_target_provider.propose|Behavior|New contract test|Reverses defensive-date membership, applying the overlay to ordinary dates and skipping confirmed weak dates.|
|2705|build_target_provider.propose|Behavior|New contract test|Divides solved crypto weights by0.8 rather than applying the20% defensive haircut.|
|2706|build_target_provider.propose|Behavior|New contract test|Multiplies solved crypto weights by1.8 instead of0.8, expanding risk on weak dates.|
|2707|build_target_provider.propose|Behavior|New contract test|Keeps only gold in the crypto subtotal, discarding the crypto allocation that should be scaled.|
|2708|build_target_provider.propose|Behavior|New contract test|Fails to exclude the actual gold symbol from the crypto subtotal; the temporary scaled gold value then incorrectly consumes headroom before being overwritten.|
|2709|build_target_provider.propose|Behavior|New contract test|Erases the crypto mapping before calculating or returning a defensive overlay.|
|2710|build_target_provider.propose|Behavior|New contract test|Writes the gold target under an unknown asset symbol, losing the canonical gold holding.|
|2711|build_target_provider.propose|Behavior|New contract test|Raises the gold concentration cap from30% to130%, allowing an excessive defensive gold target when headroom permits.|
|2712|build_target_provider.propose|Behavior|New contract test|Looks up an unknown key for existing gold weight, discarding the solver gold holding.|
|2713|build_target_provider.propose|Behavior|New contract test|Assumes a full unit of existing gold weight when the solver has no gold symbol.|
|2714|build_target_provider.propose|Behavior|New contract test|Subtracts the defensive boost from solved gold instead of adding it.|
|2715|build_target_provider.propose|Behavior|New contract test|Looks up an unknown key in the defensive target map, silently dropping the positive gold boost.|
|2716|build_target_provider.propose|Equivalent|E2|The changed get default is unreachable: every weak date returned by conditional_gold_targets has already had the canonical XAUTUSDT key assigned. Proof E2 binds this producer/consumer invariant.|
|2717|build_target_provider.propose|Behavior|New contract test|Floors remaining gold headroom at one instead of zero, allowing the total gross budget to be exceeded.|
|2718|build_target_provider.propose|Behavior|New contract test|Adds scaled crypto to the gross budget rather than subtracting it, overstating available gold headroom.|
|2719|build_target_provider.propose|Behavior|New contract test|Stores None as the final gold target, violating the numeric allocation contract.|
|2720|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the frozen signal mapping before breadth extraction and daily iteration.|
|2721|build_frozen_slow_targets|Behavior|New contract test|Erases the returned breadth evidence. This output is a meaningful strategy diagnostic used alongside targets, even when weights happen to be unchanged.|
|2722|build_frozen_slow_targets|Behavior|Existing omitted test|Erases dated returns required to compute the daily covariance.|
|2723|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the targets mapping, preventing daily targets from being stored.|
|2724|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the acceleration mapping, preventing causal acceleration evidence from being stored.|
|2725|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the prior-holdings mapping before the first active day is sized.|
|2726|build_frozen_slow_targets|Behavior|Existing omitted test|Erases prior S1 state before calculating first or later acceleration.|
|2727|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the day signal mapping before determining active assets.|
|2728|build_frozen_slow_targets|Behavior|Existing omitted test|Chooses assets absent from day signals rather than assets with observed signals, breaking covariance and forecast alignment.|
|2729|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the active tuple so every day is skipped rather than solved.|
|2730|build_frozen_slow_targets|Behavior|Existing omitted test|Skips days with active signals, erasing legitimate daily targets.|
|2731|build_frozen_slow_targets|Equivalent|E3|The changed continue/break branch is unreachable with compute_slow_sleeves output. Every emitted timestamp has at least one base-universe symbol; the empty-panel case emits no timestamps. Proof E3 binds this exact producer.|
|2732|build_frozen_slow_targets|Behavior|New contract test|Assumes an initial100% weight for an unheld symbol instead of zero, changing the optimizer previous-holdings input.|
|2733|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the aligned current-weight tuple needed by the optimizer.|
|2734|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the horizon covariance, invalidating optimization.|
|2735|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the optimizer solution, invalidating target construction.|
|2736|build_frozen_slow_targets|Equivalent|E1|Removing strict zip changes no supported result because active symbols and the internal solver return always have equal length. Proof E1 also covers this caller.|
|2737|build_frozen_slow_targets|Behavior|New contract test|Includes exactly1e-6 target weight instead of applying the strict greater-than pruning boundary, changing published holdings and the following day state.|
|2738|build_frozen_slow_targets|Behavior|New contract test|Drops valid weights between1e-6 and2e-6, changing targets and next-day holdings input.|
|2739|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the day target map, breaking returned targets and prior-state copying.|
|2740|build_frozen_slow_targets|Behavior|Existing omitted test|Stores None rather than the computed day target map in the returned series.|
|2741|build_frozen_slow_targets|Behavior|Existing omitted test|Erases prior target holdings after a day, breaking closed-loop sizing on the next day.|
|2742|build_frozen_slow_targets|Behavior|Existing omitted test|Erases the acceleration map before assigning symbol values.|
|2743|build_frozen_slow_targets|Behavior|New contract test|Treats missing/zero S1 trend as one instead of zero, corrupting subsequent causal acceleration.|
|2744|build_frozen_slow_targets|Behavior|Existing omitted test|Uses and rather than or for S1 fallback, mapping nonzero trend to zero and leaving None unhandled.|
|2745|build_frozen_slow_targets|Behavior|Existing omitted test|Erases current S1 trend, preventing numeric acceleration.|
|2746|build_frozen_slow_targets|Behavior|New contract test|Adds prior trend to current trend rather than taking their difference, corrupting both initial and later acceleration.|
|2747|build_frozen_slow_targets|Behavior|New contract test|Returns None instead of per-symbol acceleration. This is a meaningful output contract, not cosmetic metadata.|
|2748|build_frozen_slow_targets|Behavior|Existing omitted test|Stores None as prior S1 trend, breaking the next observed acceleration.|
|2749|build_frozen_slow_targets|Behavior|New contract test|Stores None instead of the date acceleration mapping, destroying a returned causal signal series.|

## Reproduction

Use the explicit worktree/isolated PYTHONPATH and test-tmp directory shown in each JSON command. The experiment scripts are `09-independent-mutation-work/run_omitted_tests.py`, `run_contract_tests.py` and `precision_probe.py`. The35-case pre-precision test snapshot is retained as `contract-tests-before-precision.py`; final production tests contain37 cases. Disposable worker source copies are not a deliverable dependency. Keep the compact manifests, scripts, exact mutant/patch references, per-ID logs and JUnit receipts.

## Remaining limitations

There are no unresolved assigned mutants. This is the187-mutant independent slice only; it is not the project-wide score or proof of trading safety. Diagnostic wording remains an observability choice. The four equivalence proofs must be revisited if their pinned internal contracts change. No browser validation, real trading, funded account action or external-engine adoption is implied by these tests.
