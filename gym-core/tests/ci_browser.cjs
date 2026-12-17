// Render the shipped saved-run component with synthetic data in Chrome and Edge.
const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require('playwright-core');

async function run() {
  const browser = await chromium.launch({channel: process.platform === 'win32' ? 'msedge' : 'chrome'});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.setContent('<html lang="en"><title>Paper performance</title><body><main><h1>Research</h1><h2>Saved run</h2><div id="report"></div></main></body></html>');
    await page.addScriptTag({path: path.resolve('src/gym/ui/runs.js')});
    await page.addScriptTag({path: require.resolve('axe-core/axe.min.js')});
    await page.evaluate(() => {
      const shown = x => x == null ? 'missing' : String(x);
      Object.assign(window, {t: shown, esc: shown, ratio: shown, percent: shown, num: shown,
        rounded: shown, money: shown, code: shown, digits: shown, amount: shown, signed: () => '',
        list: x => Array.isArray(x) ? x : [], stampHtml: shown, stat: (a,b,c) => [a,b,c].join(' '),
        keyValues: rows => JSON.stringify(rows), table: () => ''});
      document.getElementById('report').innerHTML = performancePanel({
        status:'AVAILABLE', returns:{bootstrap_90:{sharpe_per_period:null,
          probability_sharpe_positive:null,total_return:[-0.1,0.2]}}}, 'USDT');
    });
    const text = await page.locator('#report').innerText();
    assert.match(text, /unavailable/);
    assert.match(text, /-0\.1.*0\.2/);
    const violations = await page.evaluate(async () => (await axe.run()).violations.map(v => v.id));
    assert.deepEqual(violations, []);
    assert.deepEqual(errors, []);
  } finally { await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
