/**
 * Portfolio contract design v0.1 — research specification, not production code.
 * One financial ledger; monetary values use decimal strings plus currency.
 * Invariants require an admission/reconciliation implementation; types alone do not enforce them.
 */
type Id = string;
type Decimal = string;
type Instant = string;
type Currency = string;
type Version = { id: Id; revision: number; sha256: string };
type Money = { amount: Decimal; currency: Currency };
type Quantity = { amount: Decimal; instrument_id: Id; unit: 'share'|'contract'|'token'|'principal'; multiplier_version: Id };
type Snapshot = { ledger: Version; valuations: Version; instruments: Version; as_of: Instant; knowledge_as_of: Instant };
type Envelope = { schema_version: 'portfolio/0.1'; message_id: Id; idempotency_key: Id; created_at: Instant; issuer: Id; authority_ref: Version };
type FinancialPerimeter = { legal_entity_id: Id; beneficial_owner_id: Id; account_id: Id; custodian_id: Id; mandate: Version; sleeve_id: Id };
type Clocks = { observation_at: Instant; forecast_start: Instant; forecast_end: Instant; decision_at: Instant; execution_start: Instant; execution_deadline: Instant; expected_exit: Instant; latest_settlement: Instant; revalidate_at: Instant };
type DatedResource = { resource: 'settled_cash'|'collateral'|'borrow'|'gross_headroom'|'factor_headroom'|'venue_capacity'; resource_id: Id; amount: Decimal; unit: string; account_id: Id; from: Instant; until: Instant; stress_scenario_id?: Id };
type ConstraintResult = { rule: Version; class: 'hard_admission'|'soft_objective'; observed: Decimal; bound: Decimal; unit: string; pass: boolean; model_ref?: Version; coverage: 'complete'|'partial'|'unknown' };

interface InvestmentProposal extends Envelope {
  type: 'investment_proposal'; perimeter: FinancialPerimeter; snapshot: Snapshot;
  intent: { kind: 'target_exposure'|'trade_delta'; quantities: Quantity[]; position_refs: Id[] };
  purpose: 'alpha'|'strategic_rebalance'|'liability_funding'|'portfolio_hedge'|'execution_obligation';
  clocks: Clocks; expires_at: Instant; minimum_size: Quantity; maximum_size: Quantity;
  forecast: { scenario_set: Version; dated_cashflows_ref: Version; probability_model?: Version; uncertainty: Version; no_repeatability_assumption: boolean };
  economics: { benchmark_proposal_id: Id; cost_scenario_ref: Version; tax_rule_ref?: Version; incremental_utility_estimate: Decimal; utility_unit: string };
  resources_requested: DatedResource[]; dependencies: Id[]; mutually_exclusive: Id[];
  protected_position_authorization?: Version; invalidate_if: Version; research_evidence: Version[];
}

interface CapitalReservation extends Envelope {
  type: 'capital_reservation'; proposal_ids: Id[]; perimeter: FinancialPerimeter;
  expected_ledger_version: Version; committed_ledger_version: Version;
  state: 'reserved'|'submitted'|'partially_filled'|'cancel_pending'|'outcome_unknown'|'settlement_pending'|'consumed'|'released'|'rejected';
  resources: DatedResource[]; maximum_order_quantities: Quantity[]; worst_cash_costs: Money[];
  risk_admission: Version; expires_at: Instant; linked_orders: Id[]; converted_fill_ids: Id[];
  release_conditions: { venue_finality_required: boolean; remaining_quantity_zero: boolean; reconciliation_watermark?: Id };
}

interface ArbitrationDecision extends Envelope {
  type: 'arbitration_decision'; snapshot: Snapshot; proposal_ids: Id[];
  decisions: { proposal_id: Id; result: 'admit'|'reduce'|'reject'|'defer'; admitted_quantities: Quantity[]; reasons: string[] }[];
  objective: Version; solver: Version; oracle_or_feasibility_report: Version;
  constraint_results: ConstraintResult[]; opportunity_cost: { resource: DatedResource; marginal_value: Decimal; value_unit: string; validity_neighborhood: string }[];
  counterfactual_plans: Version[]; reservation_ids: Id[]; fallback_policy: Version;
}

interface NettingPlan extends Envelope {
  type: 'netting_plan'; snapshot: Snapshot;
  compatibility: { owner: Id; account: Id; instrument: Id; settlement_bucket: Id; approved_allocation_rule: Version };
  original_intents: { proposal_id: Id; signed_quantity: Quantity; sleeve: Id }[];
  attribution_transfers: { from_sleeve: Id; to_sleeve: Id; quantity: Quantity; reference_price: Money; pricing_policy: Version }[];
  residual_external_orders: { signed_quantity: Quantity; proposal_allocations: { proposal: Id; share: Decimal }[]; reservation_id: Id }[];
  tax_lot_disposition_policy?: Version; protected_hedge_checks: ConstraintResult[];
  accounting_rule: 'internal_transfer_is_not_market_fill_or_gain';
}

interface ExecutionObligation extends Envelope {
  type: 'execution_obligation'; parent_order_id: Id; reservation_id: Id;
  perimeter: FinancialPerimeter; quantity: Quantity; price_limit: Money;
  deadline: Instant; allowed_venues: Id[]; allowed_order_types: string[];
  urgency_policy: Version; maximum_cost: Money; hedge_dependencies: Id[];
  on_unknown_outcome: 'retain_reservation_reconcile'; on_infeasible: 'escalate_approved_fallback';
}

interface SettlementEvent extends Envelope {
  type: 'settlement_event'; external_event_id: Id; trade_id: Id; fill_ids: Id[];
  trade_time: Instant; contractual_settlement: Instant; knowledge_time: Instant;
  state: 'expected'|'confirmed'|'failed'|'reversed'; evidence_ref: Version;
  postings: { account_id: Id; ledger_account: Id; debit_or_credit: 'debit'|'credit'; money?: Money; quantity?: Quantity }[];
  fees: Money[]; taxes: Money[]; fx_trade_refs: Id[]; reservation_conversions: Id[];
  reversal_of?: Id;
}

interface ExposureSnapshot extends Envelope {
  type: 'exposure_snapshot'; snapshot: Snapshot;
  exposures: { dimension: 'gross_notional'|'net_notional'|'delta'|'vega'|'duration'|'issuer'|'currency'|'factor'|'counterparty'; dimension_id: Id; current: Decimal; committed_worst_fill: Decimal; stress: Decimal; unit: string }[];
  legal_netting_sets: { id: Id; legal_opinion: Version; perimeter: FinancialPerimeter; current_gross: Money; current_net: Money; collateral: Money[] }[];
  potential_margin_calls: { scenario: Version; due: Instant; money: Money; eligible_collateral: Id[] }[];
  spendable_liquidity: DatedResource[]; constraint_results: ConstraintResult[];
  completeness: 'complete'|'partial'|'unknown'; missing_inputs: Id[];
}

/**
 * State rules:
 * - Atomic reservation uses expected ledger version and idempotency key.
 * - Filled economics replace reserved resources; never double count a fill and its reservation.
 * - Cancel requests, timeouts and local expiry cannot release an order with unknown outcome.
 * - Settlement receipts become spendable only under explicit eligibility and confirmed evidence.
 * - Internal attribution transfers conserve financial positions and net asset value.
 * - Virtual sleeve gross, actual financial gross and legally netted counterparty exposure are distinct.
 * - Consumers reject unsupported schema/mandate versions and incomplete required risk coverage.
 */
