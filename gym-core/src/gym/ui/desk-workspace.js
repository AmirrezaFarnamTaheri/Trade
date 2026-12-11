/* Read-only Desk. Illustrative arithmetic is separate from strategy evidence. */
window.gymDesk = (() => {
  let overviewContext = null, labContext = null;
  let overviewData = null, overviewFailed = false, labData = null, labRevision = 0;
  const inputLabels = {
    gross_edge_bps: 'deskGrossEdge', cost_bps: 'deskBaseCost', delay_decay_bps: 'deskDelayDecay',
    alt_venue_edge_bps: 'deskAltVenueDelta', buffer_edge_bps: 'deskBufferDelta', risk_overlay_save_bps: 'deskOverlaySave',
    fee_multiplier: 'deskFeeMult', spread_multiplier: 'deskSpreadMult', fill_prob_multiplier: 'deskFillMult',
    delay_bars: 'deskDelayBars', crash_shock_bps: 'deskCrashBps', usdt_depeg_bps: 'deskDepegBps', venue_outage: 'deskVenueOutage',
  };
  const put = (ctx, id, html) => ctx.setHTML ? ctx.setHTML(id, html) : (document.getElementById(id).innerHTML = html);
  const number = (ctx, value) => `<bdi dir="ltr">${ctx.esc(String(value))}</bdi>`;

  function renderOverview() {
    if (!overviewContext) return;
    if (overviewFailed) {
      put(overviewContext, 'desk-overview-body', `<p class="error">${overviewContext.esc(t('requestError'))}</p>`);
      return;
    }
    if (!overviewData) return;
    const ctx = overviewContext, {overview, strategies, operations} = overviewData;
    const margin = operations.hedged_margin?.ws8b_margin_authority_enabled;
    const summary = ctx.keyValues([
      [t('deskCustody'), ctx.esc(`${overview.custody_authority} / ${overview.custody_mode}`)],
      [t('deskMarketsQualified'), number(ctx, `${overview.markets_qualified} / ${overview.markets_observed}`)],
      [t('deskFxMid'), overview.usdttmn_mid == null ? ctx.esc(t('unknown')) : number(ctx, overview.usdttmn_mid)],
      [t('deskMarginAuthority'), ctx.esc(t(margin === false ? 'deskDisabled' : margin === true ? 'deskEnabled' : 'unknown'))],
    ]);
    const rows = (strategies.specialists || []).map(item => [
      ctx.esc(item.strategy_id), ctx.esc(item.family_id),
      ctx.esc(item.qualification?.research_evidence || 'UNKNOWN'),
      ctx.esc(item.qualification?.operational_integration || 'UNKNOWN'),
      ctx.esc(item.qualification?.owner_authorization || 'UNKNOWN'),
    ]);
    put(ctx, 'desk-overview-body', `${summary}<p class="field-help">${ctx.esc(t('deskSourceOnly'))}</p>`
      + ctx.table([t('deskStrategy'), t('deskFamily'), t('deskResearchEvidence'), t('deskIntegration'), t('deskOwner')], rows));
  }

  function inputTable(ctx, values, defaults, prefix = '') {
    const rows = Object.entries(values || {}).map(([key, value]) => [
      ctx.esc(t(inputLabels[key] || key)),
      typeof value === 'boolean' ? ctx.esc(t(value ? 'yes' : 'no')) : number(ctx, value),
      ctx.esc(t(defaults.includes(prefix + key) ? 'deskDefaultInput' : 'deskSuppliedInput')),
    ]);
    return ctx.table([t('deskInput'), t('deskValue'), t('deskInputSource')], rows);
  }

  function renderLab() {
    if (!labContext || !labData) return;
    const ctx = labContext, {kind, value} = labData;
    if (kind === 'error' || kind === 'changed') {
      put(ctx, 'desk-twins-output', `<p role="status">${ctx.esc(t(kind === 'changed' ? 'deskInputsChanged' : 'requestError'))}</p>`);
      return;
    }
    if (kind === 'incident') {
      put(ctx, 'desk-twins-output', `<p>${ctx.esc(t('deskIncidentNotice'))}</p><pre class="output" dir="ltr">${ctx.esc(JSON.stringify(value, null, 2))}</pre>`);
      return;
    }
    const defaults = value.defaulted_inputs || [];
    const rows = Object.entries(value.twins_net_bps || {}).map(([mode, bps]) => [ctx.esc(t('deskTwin_' + mode)), number(ctx, bps)]);
    put(ctx, 'desk-twins-output', `<p class="notice"><strong>${ctx.esc(t('deskIllustrativeTitle'))}</strong> ${ctx.esc(t('deskIllustrativeNote'))}</p>`
      + ctx.keyValues([[t('deskBaselineNet'), number(ctx, value.baseline_net_bps)], [t('deskStressedNet'), number(ctx, value.stressed_net_bps)]])
      + ctx.table([t('deskTwinMode'), t('deskNetBps')], rows)
      + `<h3>${ctx.esc(t('deskAssumptions'))}</h3>` + inputTable(ctx, value.assumptions, defaults)
      + inputTable(ctx, value.stress_inputs, defaults, 'stress.')
      + `<p class="field-help">${ctx.esc(t('deskFormula'))}</p><p class="field-help">${ctx.esc(t('deskNoReplay'))}</p>`
      + `<details data-key="desk-model"><summary data-focus="desk-model">${ctx.esc(t('deskModelRecord'))}</summary><pre class="output" dir="ltr">${ctx.esc(JSON.stringify({model_version: value.model_version, coefficients: value.coefficients, assumptions_sha256: value.assumptions_sha256, data_lineage: value.data_lineage}, null, 2))}</pre></details>`);
  }

  function mountOverview(ctx) {
    const host = document.getElementById('desk-overview-panel');
    if (!host || overviewContext) return;
    overviewContext = ctx;
    host.innerHTML = `<div class="actions"><button id="desk-load-overview" type="button" class="button" data-t="deskLoadSummary">${ctx.esc(t('deskLoadSummary'))}</button></div><div id="desk-overview-body" aria-live="polite"></div>`;
    document.getElementById('desk-load-overview').onclick = async () => {
      try {
        const [overview, strategies, operations] = await Promise.all([
          ctx.api('/api/desk/overview'), ctx.api('/api/desk/strategies'), ctx.api('/api/desk/operations'),
        ]);
        overviewFailed = false;
        overviewData = {overview, strategies, operations};
        renderOverview();
      } catch (_) {
        overviewData = null;
        overviewFailed = true;
        renderOverview();
      }
    };
  }

  function mountLab(ctx) {
    const host = document.getElementById('desk-workbench');
    if (!host || labContext) return;
    labContext = ctx;
    host.innerHTML = `<p class="notice" data-t="deskIllustrativeNote">${ctx.esc(t('deskIllustrativeNote'))}</p>
      <form id="desk-twins-form" class="toolbar">
        <label for="desk-gross-bps"><span data-t="deskGrossEdge">${ctx.esc(t('deskGrossEdge'))}</span><input id="desk-gross-bps" class="input" type="number" step="0.1" min="-5000" max="5000" value="18" dir="ltr" required></label>
        <label for="desk-cost-bps"><span data-t="deskBaseCost">${ctx.esc(t('deskBaseCost'))}</span><input id="desk-cost-bps" class="input" type="number" step="0.1" min="0" max="2000" value="6" dir="ltr" required></label>
        <label for="desk-fee-mult"><span data-t="deskFeeMult">${ctx.esc(t('deskFeeMult'))}</span><input id="desk-fee-mult" class="input" type="number" step="0.1" min="0.5" max="10" value="1.5" dir="ltr" required></label>
        <label for="desk-crash-bps"><span data-t="deskCrashBps">${ctx.esc(t('deskCrashBps'))}</span><input id="desk-crash-bps" class="input" type="number" step="50" min="-5000" max="0" value="-500" dir="ltr" required></label>
        <label for="desk-depeg-bps"><span data-t="deskDepegBps">${ctx.esc(t('deskDepegBps'))}</span><input id="desk-depeg-bps" class="input" type="number" step="50" min="-5000" max="5000" value="-200" dir="ltr" required></label>
        <label for="desk-delay-bars"><span data-t="deskDelayBars">${ctx.esc(t('deskDelayBars'))}</span><input id="desk-delay-bars" class="input" type="number" step="1" min="0" max="20" value="1" dir="ltr" required></label>
        <button id="desk-run-twins" type="submit" class="button" data-t="deskRunTwins">${ctx.esc(t('deskRunTwins'))}</button>
        <button id="desk-incident-btn" type="button" class="button" data-t="deskIncidentBtn">${ctx.esc(t('deskIncidentBtn'))}</button>
      </form><div id="desk-twins-output" aria-live="polite"></div>`;
    const form = document.getElementById('desk-twins-form');
    form.oninput = () => { labRevision++; labData = {kind: 'changed'}; renderLab(); };
    form.onsubmit = async event => {
      event.preventDefault();
      const revision = ++labRevision;
      try {
        const value = await ctx.api('/api/desk/twins', {
          method: 'POST',
          body: JSON.stringify({
            gross_edge_bps: Number(document.getElementById('desk-gross-bps').value),
            cost_bps: Number(document.getElementById('desk-cost-bps').value),
            stress: {
              fee_multiplier: Number(document.getElementById('desk-fee-mult').value),
              crash_shock_bps: Number(document.getElementById('desk-crash-bps').value),
              usdt_depeg_bps: Number(document.getElementById('desk-depeg-bps').value),
              delay_bars: Number(document.getElementById('desk-delay-bars').value),
            },
          }),
        });
        if (revision !== labRevision) return;
        labData = {kind: 'twins', value};
      } catch (_) { if (revision === labRevision) labData = {kind: 'error'}; }
      renderLab();
    };
    document.getElementById('desk-incident-btn').onclick = async () => {
      const revision = ++labRevision;
      try {
        const value = await ctx.api('/api/desk/incident-bundle', {method: 'POST', body: '{}'});
        if (revision !== labRevision) return;
        labData = {kind: 'incident', value};
      } catch (_) { if (revision === labRevision) labData = {kind: 'error'}; }
      renderLab();
    };
  }

  function refreshLanguage() { renderOverview(); renderLab(); }
  return {mountOverview, mountLab, refreshLanguage};
})();
