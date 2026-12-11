/* Executes production Desk/queue JavaScript; this is not a browser/layout test. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const data = JSON.parse(fs.readFileSync(0, 'utf8'));
const ui = path.join(__dirname, '../src/gym/ui');

function environment(initialLanguage) {
  const nodes = new Map();
  const document = {activeElement: null, getElementById: id => nodes.get(id) || null};
  class Element {
    constructor(id) { this.id = id; this.value = ''; this.isConnected = true; this.dataset = {}; }
    set innerHTML(html) {
      this.html = String(html);
      for (const match of this.html.matchAll(/<[^>]+\bid="([^"]+)"[^>]*>/g)) {
        const node = new Element(match[1]);
        node.value = /\bvalue="([^"]*)"/.exec(match[0])?.[1] || '';
        nodes.set(node.id, node);
      }
    }
    get innerHTML() { return this.html || ''; }
    focus() { document.activeElement = this; }
  }
  for (const id of ['gym-config', 'desk-overview-panel', 'desk-workbench', 'offline-review-events']) nodes.set(id, new Element(id));
  nodes.get('gym-config').textContent = '{"demo":true}';
  const context = vm.createContext({window: {}, document, console,
    location: {hash: '', pathname: '/', search: ''}, history: {replaceState() {}},
    sessionStorage: {getItem() { return null; }, setItem() {}}, addEventListener() {},
  });
  vm.runInContext(fs.readFileSync(path.join(ui, 'workspace-config.js'), 'utf8'), context);
  vm.runInContext(`
    let lang = ${JSON.stringify(initialLanguage)};
    function t(key) { return T[lang][key] || key; }
    function esc(value) { return String(value ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;'); }
    function keyValues(rows) { return '<dl>' + rows.map(([a,b]) => '<dt>'+esc(a)+'</dt><dd>'+b+'</dd>').join('') + '</dl>'; }
    function table(headers, rows) { return '<table><thead>'+headers.map(esc).join('|')+'</thead><tbody>'+rows.map(r => '<tr>'+r.join('|')+'</tr>').join('')+'</tbody></table>'; }
    function setHTML(id, html) { document.getElementById(id).innerHTML = html; }
    function list(value) { return Array.isArray(value) ? value : []; }
    function digits(value) { return String(value); }
    function code(value) { return '<code>'+esc(value)+'</code>'; }
    function empty(value) { return '<p>'+esc(value)+'</p>'; }
    const $ = id => document.getElementById(id);
  `, context);
  let release = null, delay = false, failOverview = false;
  const ticket = id => ({preview_sha256: id.repeat(64), state: 'PREVIEWED', funded_authority: false});
  context.api = async url => {
    if (failOverview && url === '/api/desk/overview') throw new Error('test failure');
    if (url.startsWith('/api/offline-ticket-reviews')) return url.includes('cursor=')
      ? {tickets: [ticket('a')], next_cursor: null, total_tickets: 3, truncated: false}
      : {tickets: [ticket('c'), ticket('b')], next_cursor: '3:2', total_tickets: 3, truncated: true};
    if (url === '/api/desk/twins') {
      if (delay) return new Promise(resolve => { release = resolve; });
      return data.twins;
    }
    return data[url.split('/').pop()];
  };
  vm.runInContext(fs.readFileSync(path.join(ui, 'desk-workspace.js'), 'utf8'), context);
  vm.runInContext(fs.readFileSync(path.join(ui, 'operations.js'), 'utf8'), context);
  const helpers = vm.runInContext('({api, esc, keyValues, table, setHTML})', context);
  return {nodes, context, document, helpers,
    changeLanguage(value) { vm.runInContext(`lang=${JSON.stringify(value)}`, context); context.window.gymDesk.refreshLanguage(); vm.runInContext('renderOfflineReviews()', context); },
    holdNextRequest() { delay = true; }, release() { assert.ok(release); release(data.twins); },
    failOverview() { failOverview = true; },
  };
}

(async () => {
  // Run the production forward renderers, without invoking unrelated canvas panels.
  const section = (start, end) => data.dashboard_js.slice(data.dashboard_js.indexOf(start), data.dashboard_js.indexOf(end));
  const forwardSource = section('// Forward score presentation:', '// Panel 8:')
    + section('// Panel 8:', '// Panel 9:') + section('// Panel 10:', '// Panel 11:');
  const forwardNodes = new Map(['t-fwd', 't-v2'].map(id => [id, {innerHTML: ''}]));
  const forwardContext = vm.createContext({document: {getElementById: id => forwardNodes.get(id)}, DATA: {}});
  vm.runInContext(forwardSource, forwardContext);
  for (const empty of [null, undefined, '0', Infinity]) {
    forwardContext.DATA.forward_score = {paper_nav: empty, e_process: empty, latest_cash_weight: empty,
      last_marked_nav: 987, evidence_status: 'UNQUALIFIED', valuation_status: 'PROVISIONAL_STALE_MARKS', status: '<untrusted>'};
    forwardContext.DATA.v2_forward_score = forwardContext.DATA.forward_score;
    vm.runInContext('drawSmartAndForward(); drawV2Champion();', forwardContext);
    for (const node of forwardNodes.values()) {
      assert.ok(node.innerHTML.includes('<td>Unavailable</td>'));
      assert.ok(node.innerHTML.includes('Last marked only: $987.00 (not a current valuation)'));
      assert.ok(node.innerHTML.includes('PROVISIONAL_STALE_MARKS'));
      assert.ok(node.innerHTML.includes('UNQUALIFIED'));
      assert.ok(node.innerHTML.includes('&lt;untrusted&gt;'));
      assert.ok(!node.innerHTML.includes('$1000.00') && !node.innerHTML.includes('<untrusted>'));
    }
  }
  forwardContext.DATA.forward_score = {paper_nav: 0, e_process: 0, latest_cash_weight: 0, cum_ret_pct: 0};
  forwardContext.DATA.v2_forward_score = forwardContext.DATA.forward_score;
  vm.runInContext('drawSmartAndForward(); drawV2Champion();', forwardContext);
  for (const node of forwardNodes.values()) {
    assert.ok(node.innerHTML.includes('$0.00'));
    assert.ok(node.innerHTML.includes('<td>0.0000</td>'));
    assert.ok(node.innerHTML.includes('<td>0.0%</td>'));
    assert.ok(!node.innerHTML.includes('Last marked only'));
  }
  for (const language of ['en', 'fa']) {
    const env = environment(language), {nodes, context} = env;
    context.window.gymDesk.mountOverview(env.helpers);
    context.window.gymDesk.mountLab(env.helpers);
    await nodes.get('desk-load-overview').onclick();
    const form = nodes.get('desk-twins-form');
    await form.onsubmit({preventDefault() {}});
    const input = nodes.get('desk-gross-bps');
    input.value = '35.5'; input.focus();
    for (const next of [language, language === 'en' ? 'fa' : 'en']) {
      env.changeLanguage(next);
      const overview = nodes.get('desk-overview-body').innerHTML;
      const lab = nodes.get('desk-twins-output').innerHTML;
      assert.ok(overview.includes(next === 'fa' ? 'نگه‌داری دارایی' : 'Custody'));
      assert.ok(overview.includes(next === 'fa' ? 'پیاده‌سازی' : 'Implementation'));
      assert.ok(lab.includes(next === 'fa' ? 'فقط محاسبهٔ فرضی' : 'Illustrative arithmetic only'));
      assert.ok(lab.includes(next === 'fa' ? 'مزیت ناخالص فرضی' : 'Assumed gross edge'));
      assert.ok(lab.includes(next === 'fa' ? 'پیش‌فرض مدل' : 'Model default'));
      assert.ok(lab.includes(next === 'fa' ? 'بدون معامله' : 'No trade'));
      assert.equal(nodes.get('desk-gross-bps'), input);
      assert.equal(input.value, '35.5');
      assert.equal(env.document.activeElement, input);
    }
    env.holdNextRequest();
    const pending = form.onsubmit({preventDefault() {}});
    input.value = '43'; form.oninput();
    env.release(); await pending;
    assert.ok(nodes.get('desk-twins-output').innerHTML.includes(vm.runInContext('t("deskInputsChanged")', context)));
    assert.ok(!nodes.get('desk-twins-output').innerHTML.includes('desk-model'));
    await vm.runInContext('offlineReviews()', context);
    assert.ok(nodes.get('offline-review-events').innerHTML.includes(vm.runInContext('t("offlineReviewMore")', context)));
    await vm.runInContext('offlineReviews({append:true})', context);
    const queue = nodes.get('offline-review-events').innerHTML;
    assert.ok(queue.indexOf('c'.repeat(64)) < queue.indexOf('b'.repeat(64)));
    assert.ok(queue.indexOf('b'.repeat(64)) < queue.indexOf('a'.repeat(64)));
    assert.ok(!queue.includes('data-review-more'));
    await vm.runInContext('offlineReviews()', context);
    assert.equal(nodes.get('offline-review-events').innerHTML, queue, 'automatic polling cannot reset a history traversal');
    env.changeLanguage('fa');
    assert.ok(nodes.get('offline-review-events').innerHTML.includes('نمایش 3 از 3'));
    await vm.runInContext('offlineReviews({reset:true})', context);
    assert.ok(nodes.get('offline-review-events').innerHTML.includes('نمایش 2 از 3'));
    assert.ok(nodes.get('offline-review-events').innerHTML.includes('data-review-more'));
    env.failOverview();
    await nodes.get('desk-load-overview').onclick();
    for (const next of ['en', 'fa']) {
      env.changeLanguage(next);
      assert.ok(nodes.get('desk-overview-body').innerHTML.includes(vm.runInContext('t("requestError")', context)));
    }
  }
  assert.ok(fs.readFileSync(path.join(ui, 'workspace-overview.js'), 'utf8').includes('window.gymDesk?.refreshLanguage?.()'));
  console.log('Desk, queue and forward display contracts passed: EN/FA results/errors, preserved drafts/focus, stale-response rejection, page order, unavailable and zero valuations. Browser layout/axe not asserted.');
})().catch(error => { console.error(error); process.exitCode = 1; });
