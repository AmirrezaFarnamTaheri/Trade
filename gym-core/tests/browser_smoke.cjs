'use strict';
// Real-browser smoke test (Edge on Windows, Chrome/Chromium elsewhere). Node 22 built-ins and an isolated synthetic store.
// GYM_PYTHON and GYM_BROWSER override the interpreter and browser executables.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const net = require('node:net');
const { spawn, spawnSync } = require('node:child_process');

const core = path.resolve(__dirname, '..');
const windows = process.platform === 'win32';
const python = process.env.GYM_PYTHON || path.join(core, '.venv', windows ? 'Scripts' : 'bin', windows ? 'python.exe' : 'python');
const browserPath = [process.env.GYM_BROWSER,
  path.join(process.env['PROGRAMFILES(X86)'] || 'C:/Program Files (x86)', 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
].find(candidate => candidate && fs.existsSync(candidate));
const temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'tradinggym-ui-'));
const artifacts = path.resolve(process.env.GYM_SCREENSHOT_DIR || path.join(core, '..', '.pi', 'ui-verification'));
const errors = [];
let browser, server, socket;
let diagnostic = async () => ({});
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

async function until(check, label, timeout = 30000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    try { const result = await check(); if (result) return result; } catch {}
    await pause(100);
  }
  throw new Error(`Timed out: ${label}`);
}

function launch(executable, args) {
  // Own process group off Windows, so stop() also ends the browser's helper processes.
  const child = spawn(executable, args, { cwd: core, windowsHide: true, detached: !windows, stdio: ['ignore', 'pipe', 'pipe'] });
  child.stdout.on('data', data => { child.output = (child.output || '').slice(-4000) + data; });
  child.on('error', error => errors.push(error.message));
  child.stderr.on('data', data => { child.lastError = (child.lastError || '').slice(-1000) + data.toString().slice(-1000); });
  return child;
}

function stop(child) {
  if (!child?.pid || child.exitCode !== null) return;
  if (windows) spawnSync('taskkill.exe', ['/pid', String(child.pid), '/t', '/f'], { windowsHide: true, stdio: 'ignore', timeout: 10000 });
  else try { process.kill(-child.pid, 'SIGKILL'); } catch {}
}

function assertPortfolioEntryPoints(receipt) {
  const {from, to, resolution, cash, strategy, params, rules_mode, cost, cash_by_currency, rank_gate, policy,
    universe_selection: selection} = receipt.inputs;
  const request = {from, to, resolution, cash, strategy, params, rules_mode, cost, cash_by_currency, rank_gate, policy};
  if (selection.watchlist) request.watchlist_id = selection.watchlist.watchlist_id;
  const requestPath = path.join(temporary, 'portfolio-cli-request.json');
  fs.writeFileSync(requestPath, JSON.stringify(request));
  const cli = spawnSync(python, ['-m', 'gym.cli', '--data', temporary, 'research', 'portfolio-replay', requestPath, '--demo'],
    {cwd: core, encoding: 'utf8', timeout: 60000, windowsHide: true});
  assert.equal(cli.status, 0, cli.stderr || cli.stdout || String(cli.error));
  const result = JSON.parse(cli.stdout);
  assert.deepEqual([result.run_id, result.outputs_digest, result.universe_selection.manifest_id],
    [receipt.run_id, receipt.outputs_digest, selection.manifest_id]);
  const source = [
    'import asyncio, json, sys',
    'from datetime import datetime',
    'from pathlib import Path',
    'from gym.services.research_ledger import ResearchLedger',
    'from gym.services.research_process import calculate',
    'root = Path(sys.argv[1]) / "demo"',
    'receipt = json.loads(sys.argv[2])',
    'inputs = receipt["inputs"]',
    'length = datetime.fromisoformat(inputs["to"]) - datetime.fromisoformat(inputs["from"])',
    'selector = {"watchlist_id": inputs["universe_selection"]["watchlist"]["watchlist_id"]} if inputs["universe_selection"].get("watchlist") else {}',
    'options = {key: inputs[key] for key in ("cash_by_currency", "rank_gate", "policy") if key in inputs}',
    'options.update({key: inputs["cost"][key] for key in ("max_participation",) if key in inputs["cost"]})',
    'with ResearchLedger(root / "research.sqlite3") as ledger:',
    '    hyp = ledger.register({"symbol": inputs["symbols"][0], "strategy": inputs["strategy"], "params": inputs["params"]})',
    '    ledger.schedule({"hypothesis_id": hyp["hypothesis_id"], "first_at": inputs["to"], "every_seconds": 86400,',
    '        "lookback_seconds": int(length.total_seconds()), "resolution": inputs["resolution"], "cash": inputs["cash"],',
    '        "fee_rate": inputs["cost"]["fee_rate"], **options, **selector})',
    'tick = asyncio.run(calculate(root, "tick", store="demo", at=inputs["to"]))',
    'with ResearchLedger(root / "research.sqlite3") as ledger:',
    '    reports = [json.loads(ledger.conn.execute("SELECT body FROM reports WHERE job_id=? AND due_at=?",',
    '        (item["job_id"], item["due_at"])).fetchone()[0]) for item in tick["completed"]]',
    'print(json.dumps({"tick": tick, "reports": reports}))',
  ].join('\n');
  const envelope = {run_id: receipt.run_id, inputs: receipt.inputs};
  const run = spawnSync(python, ['-c', source, temporary, JSON.stringify(envelope)],
    {cwd: core, encoding: 'utf8', timeout: 60000, windowsHide: true});
  assert.equal(run.status, 0, run.stderr || String(run.error));
  assert.deepEqual(JSON.parse(run.stdout).reports.map(item => [item.run_id, item.outputs_digest]),
    [[receipt.run_id, receipt.outputs_digest]], run.stdout);
}

(async () => {
  assert(browserPath, 'Edge, Chrome or Chromium is required (or set GYM_BROWSER)');
  assert(fs.existsSync(python), 'gym-core .venv is required');
  fs.mkdirSync(artifacts, { recursive: true });
  // Give the fixture an open USDTTMN session regardless of the runner's wall clock.
  const fixtureEnd = new Date();
  fixtureEnd.setUTCDate(fixtureEnd.getUTCDate() - 1);
  fixtureEnd.setUTCHours(14, 0, 0, 0);
  const fixtureStart = new Date(fixtureEnd.getTime() - (4 * 60 - 1) * 60000);
  const seed = 'import sys; from datetime import datetime; from gym.commands import daemon; from gym.cli import main; '
    + 'clock = datetime.fromisoformat(sys.argv.pop(1)); daemon.now_utc = lambda: clock; raise SystemExit(main())';
  const seeded = spawnSync(python, ['-c', seed, fixtureEnd.toISOString(), '--data', temporary, 'demo-seed', '--hours', '4'],
    { cwd: core, encoding: 'utf8', timeout: 180000, windowsHide: true });
  assert.equal(seeded.status, 0, `synthetic seeding failed: ${seeded.error || seeded.signal || ''}\n${seeded.stderr || seeded.stdout || ''}`);
  const referenceSeed = spawnSync(python, ['-c', 'from pathlib import Path; import sys; '
    + 'from gym.adapters.store import MarketDB; from tests.test_reference_desk import seed_reference_market; '
    + 'db = MarketDB(Path(sys.argv[1])); print(seed_reference_market(db, include_contract=False)); db.c.close()',
    path.join(temporary, 'demo', 'market.db')], { cwd: core, encoding: 'utf8', timeout: 60000, windowsHide: true });
  assert.equal(referenceSeed.status, 0, `reference fixture seeding failed: ${referenceSeed.error || referenceSeed.signal || ''}\n${referenceSeed.stderr || referenceSeed.stdout || ''}`);
  const referenceCutoff = referenceSeed.stdout.trim();
  const listener = net.createServer();
  await new Promise(resolve => listener.listen(0, '127.0.0.1', resolve));
  const port = listener.address().port;
  await new Promise(resolve => listener.close(resolve));
  const origin = `http://127.0.0.1:${port}`;
  server = launch(python, ['-m', 'gym.cli', '--data', temporary, 'run', '--demo', '--port', String(port), '--no-browser']);
  // The session key lives only in the printed link's fragment; without it every write is refused.
  const link = await until(() => new RegExp(`${origin}/#t=[\\w-]+`).exec(server.output || '')?.[0], 'demo server link');
  await until(async () => (await fetch(origin)).ok, 'demo server');
  const profile = path.join(temporary, 'edge-profile');
  // Containers and Ubuntu 24.04 runners block Chrome's user-namespace sandbox; this test page is local and trusted.
  browser = launch(browserPath, [...(windows ? [] : ['--no-sandbox']), '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-background-networking', '--disable-component-update', '--disable-sync', '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank']);
  const debugging = await until(() => fs.readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split(/\r?\n/)[0], 'browser CDP');
  const page = await (await fetch(`http://127.0.0.1:${debugging}/json/new?about:blank`, { method: 'PUT' })).json();
  socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.addEventListener('open', resolve, { once: true }); socket.addEventListener('error', reject, { once: true }); });
  let sequence = 0;
  const pending = new Map();
  socket.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails.exception?.description || message.params.exceptionDetails.text);
    const call = pending.get(message.id);
    if (call) { pending.delete(message.id); clearTimeout(call.timer); message.error ? call.reject(new Error(message.error.message)) : call.resolve(message.result); }
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++sequence;
    const timer = setTimeout(() => { pending.delete(id); reject(new Error(`CDP timeout: ${method}`)); }, 30000);
    pending.set(id, { resolve, reject, timer });
    socket.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async expression => {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
    return result.result.value;
  };
  diagnostic = async () => ({ errors, page: await evaluate(`({
    title:document.title, hash:location.hash, ready:document.readyState,
    focus:{id:document.activeElement?.id,html:document.activeElement?.outerHTML.slice(0,1000),
      visible:document.activeElement?.matches(':focus-visible'),documentFocused:document.hasFocus(),
      outlineStyle:getComputedStyle(document.activeElement).outlineStyle},
    formValid:document.querySelector('#compare-form')?.checkValidity(),
    button:document.querySelector('#compare-submit')?.outerHTML,
    fieldsDisabled:document.querySelector('#comparison-fields')?.disabled,
    portfolioStatus:document.querySelector('#portfolio-status')?.textContent,
    portfolioError:window.__portfolioError,
    portfolioFormValid:document.querySelector('#portfolio-form')?.checkValidity(),
    invalidPortfolioControls:[...document.querySelectorAll('#portfolio-form :invalid')].map(node => node.id),
    values:[...document.querySelectorAll('#compare-form input,#compare-form select')].map(n=>({id:n.id,value:n.value})),
    result:document.querySelector('#compare-result')?.textContent.slice(0,3000),
    requests:performance.getEntriesByType('resource').filter(n=>n.name.includes('/api/compare')).map(n=>({url:n.name,duration:n.duration})),
    intercepted:!!window.__comparison
  })`) });
  await send('Runtime.enable');
  await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url: link });
  await until(() => evaluate('document.querySelectorAll("#market-rows tr[data-symbol]").length > 0 || document.querySelector("#market-rows")?.textContent.includes("BTC")'), 'real market rows');
  async function exerciseReferenceDesk() {
    const gapAt = new Date(Date.parse(referenceCutoff) - 5 * 86400 * 1000).toISOString();
    await evaluate(`document.querySelector('nav [data-view="research"]').click(); document.querySelector('#tab-workbench').click()`);
    await evaluate(`document.querySelector('#research-workbench').closest('details').open = true`);
    await until(() => evaluate(`document.querySelector('#research-action') && !document.querySelector('#panel-workbench').hidden`), 'reference workbench');
    await evaluate(`(() => {
      const action = document.querySelector('#research-action');
      action.value = 'reference-decision-audit'; action.dispatchEvent(new Event('change'));
      document.querySelector('#research-action-input').value = JSON.stringify({as_of: ${JSON.stringify(referenceCutoff)}, lookback_days: 10,
        opening_liquidity_bps: 0, opening_price_gap: {at: ${JSON.stringify(gapAt)}, drop_bps: 1000}});
      document.querySelector('#research-action-form button').click();
    })()`);
    const decisionJobId = await until(() => evaluate(`(() => {
      const row = JSON.parse(document.querySelector('#research-action-result').textContent || '{}');
      return row.action === 'reference-decision-audit' && row.id;
    })()`), 'reference decision job submission');
    // Surface terminal job failures rather than timing out on a button which only completed jobs render.
    const token = new URLSearchParams(new URL(link).hash.slice(1)).get('t');
    assert.ok(token, 'synthetic server session token is available');
    const job = await until(async () => {
      const response = await fetch(`${origin}/api/research/jobs/${decisionJobId}`, {
        headers: {'X-Gym-Token': token}, signal: AbortSignal.timeout(5000)
      });
      if (!response.ok) return false;
      const state = await response.json();
      return ['COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'].includes(state.state) && state;
    }, 'reference decision job completion', 150000);
    assert.equal(job.state, 'COMPLETED', JSON.stringify(job.outcome));
    await until(async () => {
      await evaluate(`document.querySelector('#research-queue-refresh').click()`);
      return evaluate(`!!document.querySelector('[data-reference-job="${decisionJobId}"]')`);
    }, 'reference decision inspector button');
    await evaluate(`document.querySelector('[data-reference-job="${decisionJobId}"]').click()`);
    const firstFrame = await until(() => evaluate(`document.querySelector('#reference-frame-body table') &&
      document.querySelector('#reference-frame').value`), 'rendered decision inspector');
    assert.match(firstFrame, /^[0-9a-f]{64}$/);
    assert.ok(await evaluate(`document.querySelector('#reference-scenario-body tbody tr')?.getBoundingClientRect().height > 0`),
      'paired opening liquidity result is visible');
    assert.ok(await evaluate(`document.querySelector('#reference-scenario-body').textContent.includes('10%')`), 'price gap is visible');
    const downloadPath = path.join(temporary, 'downloads');
    fs.mkdirSync(downloadPath);
    await send('Page.setDownloadBehavior', {behavior: 'allow', downloadPath});
    await evaluate(`document.querySelector('#reference-incident').click()`);
    const incidentName = `reference-incident-${firstFrame.slice(0, 12)}.json`;
    const incident = await until(() => JSON.parse(fs.readFileSync(path.join(downloadPath, incidentName), 'utf8')), 'incident JSON download');
    assert.equal(incident.schema, 'simulated-reference-incident/1');
    assert.equal(incident.decision.frame_id, firstFrame);
    assert.equal(incident.funded_authority, false);
    assert.match(incident.bundle_sha256, /^[0-9a-f]{64}$/);
    await evaluate(`document.querySelector('#reference-account').click()`);
    await until(() => evaluate(`JSON.parse(document.querySelector('#reference-account-body').textContent).funded_authority === false`),
      'read-only replay account');
    await evaluate(`document.querySelector('#language-toggle').click()`);
    await until(() => evaluate(`document.documentElement.dir === 'rtl' &&
      document.querySelector('#reference-inspector-title').textContent.includes('بررسی تصمیم‌ها')`), 'Persian decision inspector');
    assert.equal(await evaluate(`document.querySelector('#reference-frame').value`), firstFrame);
    await evaluate(`document.querySelector('#language-toggle').click()`);
  }
  if (process.env.GYM_REFERENCE_DESK_ONLY === '1') {
    await exerciseReferenceDesk();
    assert.deepEqual(errors, [], 'browser exceptions');
    console.log('PASS: real Decision Inspector, incident JSON download and Persian RTL');
    return;
  }
  const routes = await evaluate('[...document.querySelectorAll("nav [data-view]")].map(node => node.dataset.view)');
  assert.equal(routes.length, 9);
  // Axe scans each view in both languages and themes. Critical violations fail; serious ones are reported.
  let axeSource = null;
  if (process.env.AXE_PATH) {
    // CI explicitly requests this audit: a missing library must not skip it.
    axeSource = fs.readFileSync(process.env.AXE_PATH, 'utf8');
  } else {
    try { axeSource = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8'); } catch {}
  }
  const accessibility = {};
  async function display(theme, language) {
    await evaluate(`(() => {
      if (document.documentElement.dataset.theme !== ${JSON.stringify(theme)})
        document.querySelector('#theme-toggle').click();
      if (document.documentElement.lang !== ${JSON.stringify(language)})
        document.querySelector('#language-toggle').click();
    })()`);
  }
  const initialDisplay = await evaluate('[document.documentElement.dataset.theme, document.documentElement.lang]');
  if (axeSource) await evaluate(axeSource + '; true');
  const displayModes = axeSource
    ? ['light', 'dark'].flatMap(theme => ['en', 'fa'].map(language => [theme, language]))
    : [initialDisplay];
  for (const [theme, language] of displayModes) {
    await display(theme, language);
    for (const route of routes) {
      const view = `${language}/${theme}/${route}`;
      await evaluate(`document.querySelector('nav [data-view="${route}"]').click()`);
      await until(() => evaluate(`document.querySelector('#v-${route}')?.hidden === false`), `navigation ${view}`);
      if (!axeSource) continue;
      await pause(800);
      accessibility[view] = await evaluate(`axe.run(document, {
        runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa']
      }).then(result => result.violations.map(v => ({ id: v.id, impact: v.impact, nodes: v.nodes.length, help: v.help,
        details: v.nodes.slice(0, 5).map(n => ({ target: n.target, failure: n.failureSummary })) })))`);
    }
  }
  await display(...initialDisplay);
  const critical = Object.entries(accessibility).flatMap(([route, found]) => found.filter(v => v.impact === 'critical').map(v => `${route}: ${v.id} (${v.nodes}) ${v.help}`));
  assert.equal(await evaluate("performance.getEntriesByType('resource').some(({name}) => name.includes('/operator-timeline.mjs'))"), false,
    'evidence module stays off the startup path');
  await evaluate(`(() => {
    document.querySelector('nav [data-view="health"]').click();
    document.querySelector('#operator-timeline-source').value = 'feed-quality';
    document.querySelector('#operator-timeline-form').requestSubmit();
  })()`);
  await until(() => evaluate(`performance.getEntriesByType('resource').some(({name}) =>
    name.includes('/api/timeline?') && new URL(name).searchParams.get('source') === 'feed-quality')
    && document.querySelector('#operator-timeline-results').textContent.trim()
    && !document.querySelector('#operator-timeline-form button').disabled
    && !document.querySelector('#operator-timeline-results').textContent.includes(t('requestError'))`),
  'filtered evidence timeline');
  assert.equal(await evaluate(`performance.getEntriesByType('resource').filter(({name}) => {
    const url = new URL(name);
    return url.pathname === '/operator-timeline.mjs' && /^[a-f0-9]{16}$/.test(url.searchParams.get('v'));
  }).length`), 1, 'versioned evidence module loads on demand');
  for (const [route, found] of Object.entries(accessibility))
    for (const v of found.filter(v => v.impact === 'serious')) console.log(`a11y serious · ${route}: ${v.id} (${v.nodes}) ${v.help}`);
  assert.deepEqual(critical, [], 'critical accessibility violations');
  await evaluate('document.querySelector("nav [data-view=markets]").click()');
  await evaluate('document.fonts.ready.then(() => true)');
  assert(await evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), 'desktop horizontal overflow');
  const screenshots = [];
  async function screenshot(name) {
    const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
    fs.writeFileSync(path.join(artifacts, name), Buffer.from(shot.data, 'base64'));
    screenshots.push(name);
  }
  await screenshot('markets-desktop.png');
  await evaluate(`(() => {
    const original = window.fetch.bind(window);
    window.__restoreFxFetch = () => { window.fetch = original; };
    window.fetch = (url, init) => String(url).includes('/api/fx-route?')
      ? Promise.resolve(Response.json({
        direction: 'TMN_TO_USDT', fee_per_leg: '0.001', depth_scope: 'TOP_OF_BOOK_ONLY', max_quote_age_seconds: 120,
        routes: [{route: 'BTCTMN > BTCUSDT', legs: 2, received: '100.500000', capacity: '10000000',
          fits_displayed_size: true, leg_details: [{symbol: 'BTCTMN', side: 'BUY', bid: '9000000', ask: '9001000',
            displayed_base_quantity: '2', spread_bps: '1.11', quote_at: '2026-11-21T10:00:00.000000Z'}]}],
        direct_available: true,
        direct_route: {route: 'USDTTMN', legs: 1, received: '100.000000'},
        saving_vs_direct_bps: 50,
        order_submitted: false
      })) : original(url, init);
    document.querySelector('#fx-route-form').closest('details').open = true;
    document.querySelector('#fx-route-submit').click();
  })()`);
  await until(() => evaluate(`(() => {
    const text = document.querySelector('#fx-route-output').textContent;
    return text.includes('BTCTMN > BTCUSDT') && text.includes('100') && text.includes('50')
      && text.includes('2026-11-21T10:00:00.000000Z') && text.includes('120');
  })()`), 'successful FX route, direct proceeds and quote evidence');
  await evaluate("window.__restoreFxFetch(); document.querySelector('#fx-route-form').closest('details').open = false");
  async function openMarketDepth() {
    await until(() => evaluate(`document.querySelector('[data-market="BTCUSDT"]')`), 'BTCUSDT row');
    await evaluate(`(() => {
      const button = document.querySelector('[data-market="BTCUSDT"]');
      if (button.getAttribute('aria-expanded') !== 'true') { button.focus(); button.click(); }
    })()`);
    await until(() => evaluate('document.querySelectorAll(".depth-track").length === 6'), 'observed demo book depth');
    assert(await evaluate(`(() => {
      const cells = [...document.querySelectorAll('.depth-row [role=cell]')];
      const band = state.markets.markets.find(row => row.symbol === 'BTCUSDT').liquidity.bands[0];
      return cells[0].textContent === digits(band.bid_base) &&
        Math.max(...cells.map(cell => Number(cell.querySelector('rect + rect').getAttribute('width')))) === 100;
    })()`), 'depth displays exact amounts and shares one scale');
    assert(await evaluate(`(() => {
      const chart = document.querySelector('.depth-figure');
      chart.scrollIntoView({block:'center', inline:'nearest'});
      const {left, right} = chart.getBoundingClientRect();
      return left >= -1 && right <= innerWidth + 1;
    })()`), 'depth chart fits without sideways scrolling');
  }
  await openMarketDepth();
  assert.equal(await evaluate('document.activeElement?.dataset.market'), 'BTCUSDT', 'pair keeps keyboard focus');
  if (process.env.GYM_SCREENSHOTS === '1') await screenshot('market-depth-desktop-en.png');
  await evaluate(`(() => {
    const market = state.markets.markets.find(row => row.symbol === 'BTCUSDT');
    window.__restoreDepth = () => { market.liquidity = original; renderMarkets(); };
    const original = market.liquidity;
    market.liquidity = {status: 'UNAVAILABLE', bands: []};
    renderMarkets();
  })()`);
  assert(await evaluate(`document.querySelector('.depth-section').textContent.includes('No usable order book depth') &&
    !document.querySelector('.depth-track')`), 'missing depth shows a message, not a zero bar');
  if (process.env.GYM_SCREENSHOTS === '1') await screenshot('market-depth-unavailable.png');
  await evaluate('window.__restoreDepth(); delete window.__restoreDepth');
  await evaluate(`(() => { const select = document.querySelector('#market-sort');
    select.value = 'spread'; select.dispatchEvent(new Event('change', {bubbles:true}));
    document.querySelector('[data-market="BTCUSDT"]').click(); window.scrollTo(0, 0);
  })()`);
  if (process.env.GYM_SCREENSHOTS === '1') {
    for (const route of routes) {
      await evaluate(`document.querySelector('nav [data-view="${route}"]').click()`);
      await evaluate('refresh()');
      await screenshot(`desktop-${route}.png`);
    }
  }
  await evaluate('document.querySelector("nav [data-view=research]").click()');
  await evaluate(`(() => {
    const form = document.querySelector("#run-filter-form");
    form.elements.symbol.value = "btcusdt";
    form.elements.strategy.value = "ema-trend";
    form.elements.date_from.value = "2026-11-01";
    form.elements.fee_rate.value = "0.001";
    form.elements.evidence_stage.value = "UNKNOWN";
    form.requestSubmit();
  })()`);
  await until(() => evaluate(`performance.getEntriesByType('resource').some(({name}) => {
    if (!name.includes('/api/runs?')) return false;
    const {searchParams: q} = new URL(name);
    return q.get('symbol') === 'BTCUSDT' && q.get('strategy') === 'ema-trend'
      && q.get('date_from') === '2026-11-01' && q.get('fee_rate') === '0.001'
      && q.get('evidence_stage') === 'UNKNOWN' && q.get('offset') === '0';
  })`), 'saved run filters submit to the real catalog endpoint');
  await evaluate(`(() => {
    const form = document.querySelector("#run-filter-form");
    form.reset();
    form.requestSubmit();
  })()`);
  await evaluate('document.querySelector("#tab-compare").click()');
  await until(() => evaluate('!document.querySelector("#comparison-fields").disabled'), 'research catalog');
  await evaluate(`(() => {
    document.querySelector('#compare-symbol').value = 'BTCUSDT';
    document.querySelector('#compare-symbol').dispatchEvent(new Event('change', {bubbles:true}));
    for (const [id, value] of [['candidate-first','ema-trend'],['candidate-second','sma-reversion']]) {
      const node = document.getElementById(id); node.value = value; node.dispatchEvent(new Event('change', {bubbles:true}));
    }
    document.querySelector('#compare-resolution').value = '1min';
    document.querySelector('#compare-fee').value = '0.001';
    const original = window.fetch.bind(window);
    window.fetch = async (...args) => { const response = await original(...args);
      if (String(args[0]).includes('/api/compare')) { window.__comparisonStatus = response.status; window.__comparison = await response.clone().json(); }
      return response;
    };
    return true;
  })()`);
  await until(() => evaluate('document.querySelector("#compare-from").value && document.querySelector("#compare-to").value'), 'paired UTC window');
  await until(() => evaluate('!document.querySelector("#comparison-fields").disabled && !document.querySelector("#compare-submit").matches(":disabled")'), 'symbol coverage refresh completed');
  assert(await evaluate('document.querySelector("#compare-form").checkValidity()'), 'research form validity');
  await evaluate('document.querySelector("#compare-submit").click()');
  const comparison = await until(() => evaluate('window.__comparison || null'), 'real paired comparison', 60000);
  assert.equal(await evaluate('window.__comparisonStatus'), 200, JSON.stringify(comparison));
  assert.equal(comparison.mode, 'COMPARE');
  assert.equal(comparison.runs.length, 2);
  assert.equal(comparison.runs[0].inputs.data, comparison.runs[1].inputs.data);
  assert.equal(comparison.runs[0].inputs.snapshots, comparison.runs[1].inputs.snapshots);
  await until(() => evaluate('document.querySelector("#compare-result").textContent.includes("ema-trend")'), 'rendered paper result');
  await screenshot('research-desktop.png');
  await evaluate('document.querySelector("#tab-workbench").click()');
  await until(() => evaluate(`!document.querySelector('#panel-workbench').hidden &&
    document.querySelector('#portfolio-load')?.disabled === false`), 'mounted portfolio workbench');
  await evaluate('document.querySelector("#portfolio-load").click()');
  await until(() => evaluate('!document.querySelector("#portfolio-fields").disabled'), 'whole-market workbench setup');
  assert(await evaluate(`document.querySelector('#portfolio-universe').value === 'whole' &&
    document.querySelector('#portfolio-symbol-options').hidden && !document.querySelector('#portfolio-mixed-cash').hidden`));
  assert(await evaluate(`document.querySelector('#portfolio-parameter-exit_venue_stop')?.max === '3' &&
    document.querySelector('#portfolio-parameter-exit_stop_limit_offset_bps')?.labels[0].textContent.includes('Stop-limit offset')`));
  await evaluate(`(() => {
    document.querySelector('#portfolio-from').value = '${fixtureStart.toISOString().slice(0, 19)}';
    document.querySelector('#portfolio-to').value = '${fixtureEnd.toISOString().slice(0, 19)}';
    document.querySelector('#portfolio-resolution').value = '1min';
    document.querySelector('#portfolio-rank-method').value = 'momentum';
    document.querySelector('#portfolio-mixed-cap').value = '0.125';
    document.querySelector('#portfolio-mixed-buffer').value = '0.2';
    const fetchComparison = window.fetch;
    window.fetch = async (...args) => {
      const response = await fetchComparison(...args);
      if (String(args[0]).includes('/api/research/action') && !response.ok)
        window.__portfolioError = (await response.clone().json()).error;
      return response;
    };
    document.querySelector('#portfolio-submit').click();
  })()`);
  const portfolioDisplay = await until(() => evaluate(`window.__portfolioError ||
    document.querySelector('#portfolio-result').textContent.includes('Historical catalogue coverage')`),
  'rendered whole-market portfolio', 60000);
  assert.equal(portfolioDisplay, true, String(portfolioDisplay));
  assert.equal(await evaluate('document.querySelector("#portfolio-receipt-json").textContent'), '');
  await evaluate('document.querySelector("#portfolio-receipt").open = true');
  const portfolioReceipt = await until(() => evaluate(`(() => {
    const raw = document.querySelector('#portfolio-receipt-json')?.textContent;
    return raw ? JSON.parse(raw) : null;
  })()`), 'verified whole-market receipt');
  const portfolioInputs = portfolioReceipt.inputs;
  assert.equal(portfolioInputs.universe_selection.schema, 'whole-spot-universe/1');
  assert.equal(portfolioInputs.rank_gate.method, 'momentum');
  assert.deepEqual(portfolioInputs.policy, {max_weight: '0.125', cash_buffer: '0.2'});
  assert.equal(portfolioInputs.symbols.length, 5);
  assertPortfolioEntryPoints(portfolioReceipt);
  await evaluate(`(() => {
    const action = document.querySelector('#research-action');
    action.value = 'campaign-status';
    action.dispatchEvent(new Event('change'));
    document.querySelector('#research-action-input').value = JSON.stringify({limit: 1});
    document.querySelector('#research-action-form button').click();
  })()`);
  const researchJobId = await until(() => evaluate(`
    JSON.parse(document.querySelector('#research-action-result').textContent || '{}').id
  `), 'durable research job submission');
  await until(async () => {
    await evaluate(`document.querySelector('#research-queue-refresh').click()`);
    return evaluate(`document.querySelector('[data-view-job="${researchJobId}"]')?.closest('li').textContent.includes('Completed')`);
  }, 'durable research job completion', 30000);
  await evaluate(`document.querySelector('[data-view-job="${researchJobId}"]').click()`);
  const queuedJob = await until(() => evaluate(`(() => {
    const row = JSON.parse(document.querySelector('#research-action-result').textContent || '{}');
    return row.id === '${researchJobId}' && row.state === 'COMPLETED' ? row : null;
  })()`), 'durable research job receipt');
  assert.equal(queuedJob.funded_authority, false);
  await exerciseReferenceDesk();
  await evaluate(`(() => {
    const form = document.querySelector('#prospective-register-form');
    form.closest('details').open = true;
    const now = Date.now(), minute = 60000;
    const at = offset => new Date(now + offset * minute).toISOString().slice(0, 16);
    for (const [field, value] of Object.entries({
      hypothesis: 'Freeze a demo trial budget', 'minimum-uplift': '25', symbol: 'BTCUSDT',
      'selection-end': at(-30), 'test-from': at(15), 'test-to': at(30), 'trial-budget': '3',
    })) document.querySelector('#prospective-' + field).value = value;
    form.requestSubmit();
  })()`);
  const governedComparison = await until(() => evaluate(`(() => {
    const receipt = document.querySelector('#prospective-result pre');
    return receipt ? JSON.parse(receipt.textContent) : null;
  })()`), 'prospective trial-budget registration');
  assert.equal(governedComparison.configuration.trial_budget, 3);
  assert.equal(governedComparison.funded_authority, false);
  assert.equal(await evaluate(`document.querySelector('#research-action option[value="prospective-assess-multiplicity"]')?.textContent`),
    'Assess effective trial count');
  await evaluate(`(() => {
    const action = document.querySelector('#research-action');
    action.value = 'watchlist-save';
    action.dispatchEvent(new Event('change'));
    document.querySelector('#research-action-input').value = JSON.stringify({
      name: 'Browser watchlist', effective_from: '${fixtureStart.toISOString()}', symbols: ['BTCUSDT', 'ETHTMN']
    });
    document.querySelector('#research-action-form button').click();
  })()`);
  const watchlistId = await until(() => evaluate(`
    JSON.parse(document.querySelector('#research-action-result').textContent || '{}').watchlist?.watchlist_id
  `), 'saved watchlist revision');
  await evaluate(`
    document.querySelector('#portfolio-receipt').open = false;
    document.querySelector('#portfolio-universe').value = 'watchlist';
    document.querySelector('#portfolio-universe').dispatchEvent(new Event('change'));
    document.querySelector('#portfolio-watchlist').value = '${watchlistId}';
    document.querySelector('#portfolio-submit').click();
  `);
  await until(() => evaluate(`document.querySelector('#portfolio-result').textContent.includes('${watchlistId}')`), 'rendered watchlist replay', 60000);
  await evaluate('document.querySelector("#portfolio-receipt").open = true');
  const watchedReceipt = await until(() => evaluate(`(() => {
    const raw = document.querySelector('#portfolio-receipt-json')?.textContent;
    if (!raw) return null;
    const receipt = JSON.parse(raw);
    return receipt.inputs.universe_selection.watchlist?.watchlist_id === '${watchlistId}' ? receipt : null;
  })()`), 'verified watchlist receipt');
  assertPortfolioEntryPoints(watchedReceipt);
  await evaluate(`(() => {
    const action = document.querySelector('#research-action');
    action.value = 'watchlist-save';
    action.dispatchEvent(new Event('change'));
    document.querySelector('#research-action-input').value = JSON.stringify({
      name: 'Exposure fixture', effective_from: '${fixtureStart.toISOString()}', symbols: ['BTCUSDT', 'ETHUSDT']
    });
    document.querySelector('#research-action-form button').click();
  })()`);
  const exposureWatchlist = await until(() => evaluate(`(() => {
    const watchlist = JSON.parse(document.querySelector('#research-action-result').textContent || '{}').watchlist;
    return watchlist?.name === 'Exposure fixture' ? watchlist.watchlist_id : null;
  })()`), 'saved exposure watchlist');
  await evaluate(`
    document.querySelector('#portfolio-receipt').open = false;
    document.querySelector('#portfolio-universe').value = 'watchlist-single';
    document.querySelector('#portfolio-universe').dispatchEvent(new Event('change'));
    document.querySelector('#portfolio-watchlist').value = '${exposureWatchlist}';
    document.querySelector('#portfolio-rank-method').value = 'off';
    document.querySelector('#portfolio-cap').value = '0.125';
    document.querySelector('#portfolio-buffer').value = '0.2';
    document.querySelector('#portfolio-submit').click();
  `);
  await until(() => evaluate(`document.querySelector('#portfolio-result').textContent.includes('${exposureWatchlist}')`),
    'rendered exposure watchlist replay', 60000);
  await evaluate('document.querySelector("#portfolio-receipt").open = true');
  const exposureReceipt = await until(() => evaluate(`(() => {
    const raw = document.querySelector('#portfolio-receipt-json')?.textContent;
    if (!raw) return null;
    const receipt = JSON.parse(raw);
    return receipt.inputs.universe_selection.watchlist?.watchlist_id === '${exposureWatchlist}' ? receipt : null;
  })()`), 'verified exposure receipt');
  assert.equal(exposureReceipt.inputs.policy.max_weight, '0.125');
  assert.equal(exposureReceipt.inputs.policy.cash_buffer, '0.2');
  assertPortfolioEntryPoints(exposureReceipt);
  await evaluate(`document.querySelector("#portfolio-receipt").open = false;
    document.querySelector('#portfolio-universe').value = 'curated';
    document.querySelector('#portfolio-universe').dispatchEvent(new Event('change'));
    document.querySelector('#language-toggle').click();`);
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  assert(await evaluate(`document.documentElement.dir === 'rtl' &&
    document.querySelector('#portfolio-universe').value === 'curated' &&
    document.querySelector('#portfolio-symbols').required &&
    document.querySelector('#portfolio-parameter-exit_stop_limit_offset_bps')?.labels[0].textContent.includes('سفارش محدود') &&
    document.querySelector('.nav a[aria-current="page"]').getBoundingClientRect().height <= 64 &&
    document.documentElement.scrollWidth <= innerWidth + 1`));
  if (process.env.GYM_SCREENSHOTS === '1') {
    await evaluate('document.querySelector("#portfolio-workbench").scrollIntoView()');
    await screenshot('portfolio-whole-mobile-fa.png');
  }
  await send('Emulation.clearDeviceMetricsOverride');
  await evaluate('document.querySelector("#language-toggle").click()');
  await evaluate(`location.hash = '#research/runs/${comparison.runs[0].run_id}'`);
  const benchmark = await until(() => evaluate(`(() => {
    const chart = document.querySelector('#run-detail .run-benchmark');
    if (state.record?.run_id !== '${comparison.runs[0].run_id}' || !chart) return null;
    return {
      zeros: [...chart.querySelectorAll('li svg line')].map(line => line.getAttribute('x1')),
      cash: chart.querySelector('li:last-child bdi')?.textContent,
    };
  })()`), 'saved demo run benchmark');
  assert.deepEqual(benchmark.zeros, ['50', '50']);
  assert.equal(Number(benchmark.cash), 0);
  assert.ok(await evaluate(`(() => {
    const placed = '2026-11-21T10:00:00.000000Z';
    const receipt = {ref: 'BTCUSDT#1', maker: true, placed_at: placed, status: 'FILLED', queue_ahead: '3',
      limit_prints_considered: 2, suspected_identical_prints: 1, identical_print_capacity_qty: '0.2', qty: '0.5'};
    renderRun({...state.record, result: {...state.record.result, orders: [receipt,
      {ref: 'BTCUSDT#1.1', parent: 'BTCUSDT#1', placed_at: placed, status: 'CANCELLED', remaining_qty: '0.8'}]}});
    const timeline = document.querySelector('[data-key="maker-timeline"]');
    const passed = timeline.querySelectorAll('tbody tr').length === 2
      && timeline.textContent.includes('BTCUSDT#1 → BTCUSDT#1.1')
      && timeline.textContent.includes('0.2') && timeline.textContent.includes(t('unknown'));
    const filter = timeline.querySelector('[data-maker-status]');
    filter.value = 'CANCELLED';
    filter.dispatchEvent(new Event('change', {bubbles: true}));
    const filtered = document.querySelectorAll('[data-key="maker-timeline"] tbody tr');
    const matched = filtered.length === 1 && filtered[0].textContent.includes('BTCUSDT#1.1');
    renderRun(state.record);
    return passed && matched;
  })()`), 'maker timeline retains partial, duplicate and unknown evidence');
  if (process.env.GYM_SCREENSHOTS === '1') await screenshot('run-benchmark-desktop-en.png');
  await evaluate(`(() => {
    const summary = document.querySelector('[data-key="run-benchmarks"] summary');
    summary.focus(); summary.click(); renderRun(state.record);
  })()`);
  assert.ok(await evaluate('document.querySelector("[data-key=run-benchmarks]").open && document.activeElement.dataset.focus === "run-benchmarks"'));
  if (process.env.GYM_SCREENSHOTS === '1') await screenshot('run-benchmark-details-en.png');
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await evaluate(`document.querySelector('#language-toggle').click();
    if (document.documentElement.dataset.theme !== 'dark') document.querySelector('#theme-toggle').click();
    document.querySelector('[data-key="run-benchmarks"]').open = false;
    document.querySelector('.run-benchmark').closest('section').scrollIntoView();`);
  assert.ok(await evaluate(`document.documentElement.dir === 'rtl' && document.documentElement.scrollWidth <= innerWidth + 1 &&
    document.querySelector('[data-key="run-benchmarks"] summary').getBoundingClientRect().height >= 44`));
  if (process.env.GYM_SCREENSHOTS === '1') await screenshot('run-benchmark-mobile-fa-dark.png');
  assert.ok(await evaluate(`(() => {
    renderRun({ ...state.record, baselines: {} });
    document.querySelector('[data-key="run-benchmarks"]').closest('section').scrollIntoView();
    return !document.querySelector('.run-benchmark') && document.querySelector('#run-detail').textContent.includes(t('baselineMissing'));
  })()`));
  if (process.env.GYM_SCREENSHOTS === '1') await screenshot('run-benchmark-unavailable-fa.png');
  await send('Emulation.clearDeviceMetricsOverride');
  await evaluate(`document.querySelector('#language-toggle').click(); document.querySelector('#theme-toggle').click();
    document.querySelector('#tab-compare').click();`);
  await send('Page.reload');
  await until(() => evaluate('document.querySelector("#compare-fee")?.value === "0.001" && !document.querySelector("#comparison-fields")?.disabled'), 'persisted research inputs');
  // Reload creates a new global object; later populated-Desk audits need axe in this document too.
  if (axeSource) await evaluate(axeSource + '; true');
  const theme = await evaluate('document.documentElement.dataset.theme');
  await evaluate('document.querySelector("#theme-toggle").click()');
  assert.notEqual(await evaluate('document.documentElement.dataset.theme'), theme);
  await evaluate('document.querySelector("#language-toggle").click()');
  assert.equal(await evaluate('document.documentElement.dir'), 'rtl');
  assert.equal(await evaluate('document.documentElement.lang'), 'fa');
  await evaluate('document.querySelector("nav [data-view=markets]").click()');
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  assert(await evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), 'mobile RTL horizontal overflow');
  await screenshot('markets-mobile-fa.png');
  assert.equal(await evaluate('document.querySelector("#market-sort").value'), 'spread', 'market sort survives reload');
  await openMarketDepth();
  if (process.env.GYM_SCREENSHOTS === '1') await screenshot('market-depth-mobile-fa-dark.png');
  await evaluate('document.querySelector("#language-toggle").click()');
  await evaluate('document.querySelector("#theme-toggle").click()');
  await openMarketDepth();
  if (process.env.GYM_SCREENSHOTS === '1') await screenshot('market-depth-mobile-en-light.png');
  await evaluate(`document.querySelector('[data-market="BTCUSDT"]').click(); window.scrollTo(0, 0);`);
  assert.equal(await evaluate('document.documentElement.dir'), 'ltr');
  await screenshot('markets-mobile-en.png');
  const mobileTargets = [];
  for (const width of [375, 600]) {
    await send('Emulation.setDeviceMetricsOverride', { width, height: 844, deviceScaleFactor: 1, mobile: true });
    for (const selectedTheme of ['light', 'dark']) {
      for (const language of ['en', 'fa']) {
        await display(selectedTheme, language);
        for (const route of routes) {
          await evaluate(`document.querySelector('nav [data-view="${route}"]').click()`);
          await until(() => evaluate(`document.querySelector('#v-${route}')?.hidden === false`), `mobile navigation ${route}`);
          const geometry = await evaluate(`(() => {
            const controls = [...document.querySelectorAll('.button, .segmented button, .tabs [role="tab"], .symbol-button')]
              .filter(node => node.getClientRects().length)
              .map(node => ({ id: node.id || node.textContent.trim(), height: node.getBoundingClientRect().height }));
            return { overflow: document.documentElement.scrollWidth > innerWidth + 1, controls };
          })()`);
          assert.equal(geometry.overflow, false, `${width}px ${language} ${selectedTheme} ${route}: horizontal overflow`);
          assert(geometry.controls.length > 0, `${route}: no visible action controls checked`);
          assert.deepEqual(geometry.controls.filter(control => control.height < 43.99), [],
            `${width}px ${language} ${selectedTheme} ${route}: action, tab and market-selection targets below 44px`);
          if (process.env.GYM_SCREENSHOTS === '1' && route === 'overview') {
            await evaluate('refresh()');
            await screenshot(`overview-${width}-${language}-${selectedTheme}.png`);
          }
          mobileTargets.push({ width, language, theme: selectedTheme, route,
            controls: geometry.controls.length, minimumHeight: Math.min(...geometry.controls.map(control => control.height)) });
        }
      }
    }
  }
  if (await evaluate('document.documentElement.lang') !== 'en')
    await evaluate('document.querySelector("#language-toggle").click()');
  await send('Page.bringToFront');
  await evaluate('document.querySelector("#theme-toggle").focus()');
  assert(await evaluate('document.hasFocus() && document.activeElement?.id === "theme-toggle"'), 'keyboard focus start');
  await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
  const keyboardFocus = (await diagnostic()).page.focus;
  console.log('Keyboard focus:', JSON.stringify(keyboardFocus));
  assert.equal(keyboardFocus.id, 'zone-toggle', 'Tab advances from theme to zone control');
  assert(keyboardFocus.documentFocused && keyboardFocus.visible && keyboardFocus.outlineStyle !== 'none', 'keyboard focus outline');
  // Destructive rule actions open a labelled dialog: Cancel has focus, cancelling sends nothing and refocuses the trigger.
  await evaluate('document.querySelector("nav [data-view=rules]").click()');
  await until(() => evaluate('document.querySelector("#v-rules")?.hidden === false'), 'rules view');
  await evaluate(`(() => { window.__posts = 0; const original = window.fetch; window.fetch = (url, init) => { if ((init?.method || "GET") === "POST") window.__posts += 1; return original(url, init); }; return true; })()`);
  await evaluate('document.querySelector("#load-preset").click()');
  await until(() => evaluate('document.querySelector("dialog.confirm-dialog")?.open === true'), 'confirmation dialog');
  assert(await evaluate('document.activeElement?.value === "cancel" && document.querySelector("dialog.confirm-dialog").getAttribute("aria-labelledby") === "confirm-dialog-text"'), 'dialog focus and label');
  await evaluate('document.activeElement.click()');
  await until(() => evaluate('!document.querySelector("dialog.confirm-dialog") && document.activeElement?.id === "load-preset"'), 'dialog closed and focus returned');
  assert.equal(await evaluate('window.__posts'), 0, 'cancelled preset must not POST');
  // A failing source is named in the banner, and the banner clears once the source answers again.
  await evaluate(`(() => { const original = window.fetch; window.__restoreFetch = () => { window.fetch = original; };
    window.fetch = (url, init) => String(url).includes('/api/markets') ? Promise.reject(new TypeError('offline')) : original(url, init); return true; })()`);
  await evaluate('document.querySelector("nav [data-view=overview]").click()');
  await until(() => evaluate('!document.querySelector("#connection-error").hidden && document.querySelector("#connection-error-detail").textContent.includes("markets")'), 'named failing source');
  await evaluate('window.__restoreFetch(); document.querySelector("#retry").click()');
  await until(() => evaluate('document.querySelector("#connection-error").hidden'), 'banner clears after recovery');
  await until(() => evaluate('document.querySelectorAll("#overview-answer .trial-counts li").length === 4 && document.querySelectorAll("#overview-answer .answer-trials tbody tr").length >= 9'), 'outcome chart and trial register');
  assert.ok(await evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'overview does not overflow');
  await evaluate(`(() => {
    const original = window.fetch;
    window.__restoreFetch = () => { window.fetch = original; };
    window.fetch = (url, init) => String(url).includes('/api/evidence') ? Promise.reject(new TypeError('offline')) : original(url, init);
    const summary = document.querySelector('#overview-answer summary');
    summary.focus();
    summary.click();
  })()`);
  await evaluate('refresh()');
  assert.ok(await evaluate(`document.querySelector('#overview-answer').textContent.includes('Showing evidence last loaded at')`));
  assert.ok(await evaluate(`document.querySelector('#overview-answer details').open && document.activeElement.matches('#overview-answer summary')`));
  await evaluate('window.__restoreFetch(); document.querySelector("#retry").click()');
  await until(() => evaluate(`!document.querySelector('#overview-answer').textContent.includes('Showing evidence last loaded at')`), 'evidence freshness recovers');
  assert.ok(await evaluate('document.querySelector("#overview-answer details").open'));
  await evaluate(`(() => {
    const filter = document.querySelector('#trial-verdict-filter');
    filter.focus();
    filter.value = 'OPEN';
    filter.dispatchEvent(new Event('change', { bubbles: true }));
  })()`);
  assert.ok(await evaluate(`(() => {
    const rows = [...document.querySelectorAll('.answer-trials tbody tr')];
    return rows.length > 0 && rows.every(row => row.cells[2].textContent === 'Not run') && document.activeElement.id === 'trial-verdict-filter';
  })()`), 'filter shows only open trials and keeps focus');
  await evaluate('refresh()');
  assert.equal(await evaluate('document.querySelector("#trial-verdict-filter").value'), 'OPEN');
  await evaluate(`(() => {
    const filter = document.querySelector('#trial-verdict-filter');
    filter.value = '';
    filter.dispatchEvent(new Event('change', { bubbles: true }));
  })()`);
  assert.ok(await evaluate(`document.querySelectorAll('.answer-trials tbody tr').length >= 9`), 'all verdicts restores the register');
  await screenshot('overview-answer.png');
  // Persian desktop view of the densest tables, for a human RTL review; layout must hold without overflow.
  await evaluate('document.querySelector("#language-toggle").click()');
  await until(() => evaluate('document.documentElement.lang === "fa" && document.documentElement.dir === "rtl"'), 'Persian overview');
  await evaluate('document.querySelector("#overview-answer details").open = true');
  assert.ok(await evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Persian overview does not overflow');
  await screenshot('overview-answer-fa.png');
  await evaluate('document.querySelector("#language-toggle").click(); refresh()');
  await evaluate(`(() => {
    const prior = state.evidence, original = window.fetch;
    const fixture = { ...prior, forward: {
      symbol: 'BTCUSDT', net: '-12.50', hold_net: '8.25', days: 4, missing_days: 0,
      withheld: 0, trades: 2, fees: '0.25', latest: '2026-11-18T12:00:00Z'
    } };
    window.fetch = (url, init) => String(url) === '/api/evidence'
      ? Promise.resolve(Response.json(fixture)) : original(url, init);
    window.__restoreEvidence = () => { window.fetch = original; };
  })()`);
  await until(() => evaluate('document.querySelectorAll(".forward-comparison li").length === 3'), 'synthetic forward comparison');
  assert.deepEqual(await evaluate(`[...document.querySelectorAll('.forward-comparison li')].map(row => [row.querySelector('bdi').textContent, Number(row.querySelector('rect:nth-child(2)').getAttribute('x'))])`), [['-12.50', 0], ['0', 50], ['8.25', 50]], 'benchmark compares losses, cash and gains on one scale');
  if (process.env.GYM_SCREENSHOTS === '1') {
    await evaluate('document.querySelector(".answer-trials").open = false; document.querySelector(".trial-forward").scrollIntoView()');
    await screenshot('overview-forward-demo.png');
  }
  await evaluate('window.__restoreEvidence()');
  // Exercise read-only Desk and explicitly illustrative arithmetic in a real browser.
  await evaluate(`(() => {
    const deskOverview = document.querySelector('#desk-overview-panel')?.closest('details');
    if (deskOverview) deskOverview.open = true;
    document.querySelector('#desk-load-overview')?.click();
  })()`);
  await until(() => evaluate('document.querySelectorAll("#desk-overview-body tbody tr").length === 5'), 'desk 5 specialists overview');
  await evaluate(`(() => {
    document.querySelector('nav [data-view="research"]').click();
    document.querySelector('#tab-workbench').click();
  })()`);
  await until(() => evaluate('!!document.querySelector("#desk-run-twins")'), 'desk lab mounted');
  await evaluate(`(() => {
    const deskLab = document.querySelector('#desk-workbench')?.closest('details');
    if (deskLab) deskLab.open = true;
    document.querySelector('#desk-run-twins')?.click();
  })()`);
  await until(() => evaluate('document.querySelectorAll("#desk-twins-output table").length === 3'), 'desk variations and both assumption tables');
  assert.equal(await evaluate('document.querySelector("#desk-twins-output table tbody").rows.length'), 5, 'five illustrative variations');
  await evaluate(`(() => {
    window.__deskDraft = document.querySelector('#desk-gross-bps');
    window.__deskDraft.value = '35.5';
    window.__deskDraft.focus();
  })()`);
  const deskChecks = [];
  for (const width of [1280, 375]) {
    await send('Emulation.setDeviceMetricsOverride', { width, height: 1000, deviceScaleFactor: 1, mobile: width === 375 });
    for (const language of ['en', 'fa']) {
      await display('light', language);
      const observed = await evaluate(`(() => {
        const output = document.querySelector('#desk-twins-output').textContent;
        return { language: document.documentElement.lang, direction: document.documentElement.dir,
          assumptionVisible: output.includes(t('deskGrossEdge')) && output.includes(t('deskDefaultInput')),
          illustrativeVisible: output.includes(t('deskIllustrativeTitle')) && output.includes(t('deskNoReplay')),
          overviewTranslated: document.querySelector('#desk-overview-body').textContent.includes(t('deskCustody')),
          draftPreserved: document.querySelector('#desk-gross-bps') === window.__deskDraft && window.__deskDraft.value === '35.5',
          focusPreserved: document.activeElement === window.__deskDraft,
          overflow: document.documentElement.scrollWidth > innerWidth + 1,
          labelBound: !!document.querySelector('label[for="desk-gross-bps"]'),
          liveOutput: document.querySelector('#desk-twins-output').getAttribute('aria-live') };
      })()`);
      assert.deepEqual(observed, {language, direction: language === 'fa' ? 'rtl' : 'ltr',
        assumptionVisible: true, illustrativeVisible: true, overviewTranslated: true,
        draftPreserved: true, focusPreserved: true, overflow: false, labelBound: true, liveOutput: 'polite'},
      `populated Desk ${width}px ${language}`);
      if (axeSource) {
        const violations = await evaluate(`axe.run(document.querySelector('#desk-workbench'), {
          runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa']
        }).then(result => result.violations.map(v => ({id: v.id, impact: v.impact})))`);
        assert.deepEqual(violations.filter(v => ['serious', 'critical'].includes(v.impact)), [], 'populated Desk accessibility');
        observed.accessibility = violations;
      }
      await evaluate(`document.querySelector('#desk-workbench').scrollIntoView()`);
      await screenshot(`desk-${width}-${language}.png`);
      deskChecks.push({width, ...observed});
    }
  }
  await evaluate(`document.querySelector('#desk-gross-bps').dispatchEvent(new Event('input', {bubbles: true}))`);
  assert.ok(await evaluate(`document.querySelector('#desk-twins-output').textContent.includes(t('deskInputsChanged'))`), 'edited assumptions invalidate the rendered result');
  await evaluate(`document.querySelector('#desk-incident-btn').click()`);
  await until(() => evaluate(`document.querySelector('#desk-twins-output pre')?.textContent.includes('tradinggym-incident-bundle/2')`), 'bounded incident export');
  assert.deepEqual(await evaluate(`(() => {
    const data = JSON.parse(document.querySelector('#desk-twins-output pre').textContent);
    return [data.funded_authority, data.order_submitted, data.free_text_included, data.custody_state];
  })()`), [false, false, false, 'NOT_OBSERVED'], 'incident export cannot assert custody or carry arbitrary free text');
  await send('Emulation.setDeviceMetricsOverride', {width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false});
  await evaluate('document.querySelector("nav [data-view=overview]").click()');
  assert.deepEqual(errors, [], 'browser exceptions');
  const report = { mode: 'DEMO', routes, comparison_id: comparison.comparison_id,
    accessibility: axeSource ? accessibility : 'axe-core not installed', mobileTargets, keyboardFocus, screenshots, deskChecks,
    checks: [`${routes.length} real views`, 'real paired replay and result rendering', 'identical decision/data windows', 'persisted form inputs', 'theme switch', 'EN/FA RTL switch', 'desktop/mobile overflow', '44px mobile action, tab and market-selection targets at 375px/600px in both languages and themes', 'keyboard focus', 'confirmation dialog cancel', 'named failing source and recovery', 'no JavaScript exceptions'] };
  fs.writeFileSync(path.join(artifacts, 'browser-report.json'), JSON.stringify(report, null, 2));
  console.log(`PASS: real browser UI (${path.basename(browserPath)}); screenshots/report: ${artifacts}`);
})().catch(async error => {
  fs.mkdirSync(artifacts, { recursive: true });
  try { fs.writeFileSync(path.join(artifacts, 'browser-failure.json'), JSON.stringify(await diagnostic(), null, 2)); } catch {}
  console.error(error.stack || error.message); if (server?.lastError) console.error(server.lastError); process.exitCode = 1;
}).finally(() => {
  socket?.close();
  stop(browser);
  stop(server);
  try { fs.rmSync(temporary, { recursive: true, force: true, maxRetries: 3, retryDelay: 100 }); } catch {}
});
