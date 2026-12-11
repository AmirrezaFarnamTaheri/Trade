# Open questions

## Decisions that constrain the target

- Who is the accountable mandate owner/operator, what jurisdiction and financial activity are intended, and which user/client suitability duties apply?
- Is the primary product personal research, professional decision support, portfolio oversight, own-account trading or services for others? These have different data, governance and economic requirements.
- What capital, acceptable loss, liquidity reserve, leverage and counterparty exposures are authorized, if any? This assignment grants none.
- Which actual instruments/venues, legal access, data licenses, custody and financing arrangements are available? Market metadata alone is insufficient.
- What observation/decision/execution latency is economically necessary? No measured need for a broad distributed or HFT architecture was established.

## Financial/control design questions

- Which mandates need physical account isolation versus virtual sleeve attribution, and what internal transfer/lot/tax policy applies?
- How should expected utility compare different horizons, currencies, tail risks and liquidity commitments? Return per locked-capital-hour is a baseline rather than a universal objective.
- Which global constraints must be checked synchronously and which can safely be conservatively delegated as finite envelopes?
- What source coverage and confirmation standard resolves unknown orders, corrections, settlement and collateral obligations for each venue/product?
- What emergency actions are explicitly authorized under stale data or venue outages, and who handles remaining inventory, borrow and collateral obligations?
- How should automatic demotion isolate a bad model/source without unnecessarily disabling observation, account truth or separately authorized protective responses?

## Scientific/agent questions

- Can independent evaluation identities/data permissions be enforced without imposing an impractical operator burden? Current process limits do not by themselves establish that separation.
- Which research tasks materially benefit from multiple agents at matched cost, and what misses/false alarms carry the greatest financial consequence?
- What counts as a validated online-adaptation envelope, and which changes require full artifact requalification?
- How will protected confirmation data, repeated looks, evolving data vendors and model-service version changes be governed?
- What information value justifies further research or paid data acquisition, and when should a line of experimentation stop?

## Project evidence still needed

- Current native Windows/installed-host/venue acceptance and qualified cancellation/protective lifecycle remain outside this review.
- The repair branch is unmerged. How will it pass existing review/CI/publication gates without changing accepted financial authority?
- No fresh host receipt was obtained for collectors, schedulers or forward observations. Which prospective windows and current operational states can be independently verified?
- The dedicated independent challenge of ARCH-EXP-01 and the architecture conclusions is pending. Its findings should be preserved separately; the original baseline/protocol/run must remain unchanged.
- Broad investment-thesis/financial-statement coverage was not found in the targeted source inspection. A later feature inventory may locate additional work; non-discovery here is not a proof of absence.

## Potential blind spots

Legal/accounting/tax jurisdiction detail, human factors and incident staffing, end-client product obligations, cyber threat execution, alternative-asset custody, and correlated infrastructure failures need specialist treatment. The architecture accounts for those interfaces but does not claim their requirements have been fully validated.
