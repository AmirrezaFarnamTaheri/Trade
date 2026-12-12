const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {T} = require('./vocabulary.cjs');

function page(api) {
  const nodes = new Map();
  class Node {
    constructor(id) { this.id = id; this.value = ''; }
    set innerHTML(html) {
      this.html = html;
      for (const [, id] of html.matchAll(/\bid="([^"]+)"/g)) nodes.set(id, new Node(id));
    }
    get innerHTML() { return this.html || ''; }
  }
  nodes.set('paper-account-workspace', new Node('paper-account-workspace'));
  let language = 'en';
  const context = {window: {}, document: {getElementById: id => nodes.get(id)}, t: key => T[language][key] || key};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../src/gym/ui/paper-account-workspace.js'), 'utf8'), context);
  const esc = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
  const helpers = {api, esc, setHTML: (id, html) => { nodes.get(id).innerHTML = html; },
    keyValues: rows => rows.map(([a, b]) => `<dt>${esc(a)}</dt><dd>${b}</dd>`).join(''),
    table: (headers, rows) => '<table>' + headers.map(esc).join('|') + rows.map(row => row.join('|')).join('\n') + '</table>'};
  context.window.gymPaperAccounts.mount(helpers);
  return {nodes, mount: () => context.window.gymPaperAccounts.mount(helpers),
    language: value => { language = value; context.window.gymPaperAccounts.refreshLanguage(); }};
}
function data() {
  const balance = {asset: '<BTC>', class: 'ASSET_AVAILABLE', atomic_exponent: 8, quanta: '123456789012345678901'};
  return {observed_at: '2026-12-10T00:00:00Z', totals_by_asset_and_balance_class: [balance],
    accounts: [{account_id: '<account>', revision: 3, pending_decision_ids: ['unresolved'], balances: [balance],
      treasury_state: {contract: {minimum_buffer: '100', liabilities: [
        {liability_id: '<obligation>', amount: '20.000001', due_at: '2026-12-11T00:00:00Z'}]},
        movements: [{movement_id: '<payment>', status: 'IN_TRANSIT', amount_quanta: '20000001'},
          {movement_id: '<foreign>', status: 'SETTLED', amount_quanta: '12345', asset: 'TMN', atomic_exponent: 0}]},
      order_continuity: {orders: [{order_id: '<order>', lifecycle: 'WORKING', cancellation: 'ACKNOWLEDGED',
        settlement: 'UNSETTLED', base: {asset: '<BTC>', atomic_exponent: 8},
        requested_quanta: '123456789012345678901', filled_quanta: '100000001'}], reconciliation_breaks: [{}]},
      controller_activity: {controllers: [{controller_id: '<controller>', next_sequence: 4,
        latest_cycle: {state: 'PENDING_RECOVERY'}}], older_controllers_omitted: true},
      latest_portfolio_review: {as_of: '2026-12-09T01:00:00Z', account_revision: 2,
        items: [{event_id: '<event>', status: 'REVIEW_EVIDENCE_GAP', gross_exposure_share: '2/33'}],
        routing: {routes: [{route_id: '<route>', selected_event_ids: ['selected'], waiting_event_ids: ['waiting']}]}},
      latest_horizon_review: {as_of: '2026-12-09T01:00:00Z', account_revision: 2,
        matches_current_revision: false, fresh_at_inspection: false,
        resources: {remaining_scenario_cash_quanta: '9007199254740991000'},
        items: [{proposal_id: '<proposal>', asset: '<SOL>', status: 'WAIT_AVAILABLE_CASH'}]},
      instruments: [{symbol: '<SOLUSDT>', rules: {qty_step_quanta: '1000', base_exponent: 6,
        price_tick: '0.01', taker_fee_rate: '0.001'}}],
      pending_account_transfers: [{transfer_id: '<transfer>', source_account_id: '<source>',
        destination_account_id: '<destination>', asset: 'USDT', amount: '100.000001'}],
      earlier_revisions: 0, history: [{revision: 3, decision_as_of: '2026-12-10T00:00:00Z', status: '<COMPLETE>'}],
      latest_treasury_assessment: {matches_current_revision: false, within_declared_time_window: true,
        account_revision: 2, as_of: '2026-12-09T00:00:00Z', physical_cash_backing_quanta: '1000001',
        required_reserve_quanta: '1200000', physical_cash_backing_shortfall_quanta: '199999',
        effective_access_status: 'FROZEN'}}]};
}
function submit(p) { return p.nodes.get('paper-account-form').onsubmit({preventDefault() {}}); }

test('paper workspace displays exact units, escaped facts and historical assessment state', async () => {
  const calls = [];
  const p = page(async (_url, options) => { calls.push(JSON.parse(options.body)); return data(); });
  p.nodes.get('paper-owner').value = 'owner'; p.nodes.get('paper-mandate').value = 'mandate';
  p.nodes.get('paper-accounts').value = 'a\r\nb';
  await submit(p);
  assert.deepEqual(calls, [{action: 'paper-workspace', value: {
    owner_id: 'owner', mandate_id: 'mandate', account_ids: ['a', 'b'], history_limit: 5}}]);
  const html = p.nodes.get('paper-account-result').innerHTML;
  assert.ok(html.includes('1234567890123.45678901') && html.includes('0.199999'));
  assert.ok(html.includes('&lt;account&gt;') && html.includes('&lt;COMPLETE&gt;') && !html.includes('<BTC>'));
  assert.ok(html.includes(T.en.paperDeskHistorical) && !html.includes(T.en.paperDeskCurrent));
  assert.ok(html.includes(T.en.paperDeskReceiptOnly) && html.includes(T.en.paperDeskReviewHistory));
  assert.ok(html.includes('&lt;controller&gt;') && html.includes('PENDING_RECOVERY'));
  assert.ok(html.includes('&lt;event&gt;') && html.includes('2/33') && html.includes('&lt;route&gt;'));
  assert.ok(html.includes('selected') && html.includes('waiting') && html.includes(T.en.paperDeskOlderControllers));
  assert.ok(html.includes('&lt;obligation&gt;') && html.includes('20.000001 USDT') && html.includes('&lt;payment&gt;'));
  assert.ok(html.includes('&lt;foreign&gt;') && html.includes('12345 TMN'));
  assert.ok(html.includes('&lt;order&gt;') && html.includes('1.00000001 / 1234567890123.45678901 &lt;BTC&gt;'));
  assert.ok(html.includes('ACKNOWLEDGED') && html.includes('UNSETTLED') && html.includes(T.en.paperDeskReconciliation));
  assert.ok(html.includes(T.en.paperDeskHorizonScenario) && html.includes('9007199254740.991000'));
  assert.ok(html.includes('&lt;proposal&gt;') && html.includes('WAIT_AVAILABLE_CASH') && !html.includes('<SOL>'));
  assert.ok(html.includes('0.001000') && html.includes('&lt;SOLUSDT&gt;') && html.includes(T.en.paperDeskInstruments));
  assert.ok(html.includes('&lt;transfer&gt;') && html.includes('&lt;destination&gt;') && html.includes('100.000001 USDT'));
  const input = p.nodes.get('paper-owner');
  p.language('fa'); p.mount();
  assert.equal(p.nodes.get('paper-owner'), input);
  assert.equal(input.value, 'owner');
  assert.ok(p.nodes.get('paper-account-result').innerHTML.includes(T.fa.paperDeskHistorical));
  assert.equal(calls.length, 1);
});

test('selection changes and failed refreshes cannot present a stale response as current', async () => {
  let resolve;
  const p = page(() => new Promise(done => { resolve = done; }));
  const pending = submit(p);
  p.nodes.get('paper-owner').value = 'new-owner';
  p.nodes.get('paper-account-form').oninput();
  resolve(data()); await pending;
  assert.equal(p.nodes.get('paper-account-result').innerHTML, '');
  assert.equal(p.nodes.get('paper-account-status').textContent, T.en.paperDeskChanged);
  assert.equal(p.nodes.get('paper-account-load').disabled, false);
  const failure = page(async () => { throw new Error('unavailable'); });
  await submit(failure);
  assert.equal(failure.nodes.get('paper-account-status').textContent, T.en.requestError);
  assert.equal(failure.nodes.get('paper-account-result').innerHTML, '');
});

test('treasury assessment uses the exact declared quote scale and currency label', async () => {
  const value = data();
  const row = value.accounts[0];
  row.quote_asset = 'USD';
  row.treasury_state.quote_asset = 'USD';
  row.treasury_state.contract.liabilities[0].amount = '20.01';
  Object.assign(row.latest_treasury_assessment, {quote_asset: 'USD', quote_exponent: 2,
    physical_cash_backing_quanta: '9007199254740991001', required_reserve_quanta: '12001',
    physical_cash_backing_shortfall_quanta: '1'});
  const p = page(async () => value);
  await submit(p);
  const html = p.nodes.get('paper-account-result').innerHTML;
  assert.ok(html.includes('90071992547409910.01') && html.includes('120.01'));
  assert.ok(html.includes(T.en.paperDeskBacking.replace('USDT', 'USD')) && html.includes('20.01 USD'));
  p.language('fa');
  assert.ok(p.nodes.get('paper-account-result').innerHTML.includes(T.fa.paperDeskRequired.replace('USDT', 'USD')));
});
