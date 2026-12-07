/* Read-only Multi-Engine Desk, Specialists, Counterfactual Twins & Stress Lab panels. */
window.gymDesk = (() => {
  let overviewMounted = false;
  let labMounted = false;
  let busy = false;
  // The last rendered facts and the language they were rendered in: applyLang() re-translates only
  // nodes carrying data-t, so these panels repaint their own text when the language changes.
  const cache = { overview: null, overviewLang: "", lab: null, labLang: "" };
  const lang = () => document.documentElement.lang || "en";
  /** Numbers, ISO instants and machine codes keep one left-to-right run inside Persian copy. */
  const ltr = (esc, text) => `<bdi dir="ltr">${esc(text)}</bdi>`;

  function overviewHtml(ctx, overview, strategies, operations) {
    const { esc, table, keyValues } = ctx;
    const pilot = operations.paper_pilot;
    const statement = pilot?.statement;
    const summary = keyValues([
      [t('deskCustody'), ltr(esc, `${overview.custody_authority} / ${overview.custody_mode}`)],
      [t('deskMarketsQualified'), ltr(esc, `${num(overview.markets_qualified)} / ${num(overview.markets_observed)}`)],
      [t('deskFxMid'), amount(overview.usdttmn_mid)],
      [t('deskMarginWs8b'), esc(t(operations.hedged_margin?.ws8b_margin_authority_enabled ? 'deskMarginEnabled' : 'deskMarginDisabled'))],
      [t('deskPaperSlot'), pilot?.slot ? ltr(esc, `${pilot.slot} · ${pilot.job_status}`) : esc(t('deskPaperAwaiting'))],
      ...(statement?.nav_marked != null
        ? [[t('deskPaperValue'), `<bdi dir="ltr">${num(statement.nav_marked)} USDT · ${esc(statement.state)}</bdi>`]]
        : []),
    ]);
    const rows = (strategies.specialists || []).map(item => [
      code(item.strategy_id),
      code(item.family_id),
      code(item.qualification?.research_evidence || 'EXPLORATORY'),
      code(item.qualification?.owner_authorization || 'DISARMED'),
    ]);
    // `cards` reflows each row under its own data-label heading below 600px instead of scrolling a
    // four-column table sideways on a phone.
    return `${summary}<div class="cards">${table([t('strategy'), t('family'), t('deskResearchHead'), t('deskOwnerHead')], rows)}</div>`;
  }

  function twinsHtml(ctx, result) {
    const { esc, table } = ctx;
    const unit = esc(t('deskBpsUnit'));
    const net = value => `<strong>${num(value)} ${unit}</strong>`;
    const rows = Object.entries(result.twins_net_bps || {}).map(([mode, bps]) => [code(mode), num(bps)]);
    return `<p>${esc(t('deskBaselineNet'))}: ${net(result.baseline_net_bps)} · ${esc(t('deskStressedNet'))}: ${net(result.stressed_net_bps)}</p>`
      + `<div class="cards">${table([t('deskTwinModeHead'), t('deskNetBpsHead')], rows, '', [1])}</div>`;
  }

  function incidentHtml(ctx, bundle) {
    return `<pre class="output" dir="ltr">${ctx.esc(JSON.stringify(bundle, null, 2))}</pre>`;
  }

  function paintOverview(ctx) {
    const target = document.getElementById('desk-overview-body');
    if (!target || !cache.overview) return;
    target.innerHTML = overviewHtml(ctx, cache.overview.overview, cache.overview.strategies, cache.overview.operations);
    cache.overviewLang = lang();
  }

  function paintLab(ctx) {
    const out = document.getElementById('desk-twins-output');
    if (!out || !cache.lab) return;
    out.innerHTML = cache.lab.kind === 'twins' ? twinsHtml(ctx, cache.lab.data) : incidentHtml(ctx, cache.lab.data);
    cache.labLang = lang();
  }

  /** One request at a time: a second click cannot post a duplicate twin run or incident bundle. */
  function setBusy(value) {
    busy = value;
    for (const id of ['desk-load-overview', 'desk-run-twins', 'desk-incident-btn']) {
      const button = document.getElementById(id);
      if (button) button.disabled = value;
    }
  }

  async function loadOverview(ctx) {
    const target = document.getElementById('desk-overview-body');
    if (!target || busy) return;
    setBusy(true);
    target.innerHTML = `<p class="field-help" role="status">${ctx.esc(t('rsWorking'))}</p>`;
    try {
      const [overview, strategies, operations] = await Promise.all([
        ctx.api('/api/desk/overview'),
        ctx.api('/api/desk/strategies'),
        ctx.api('/api/desk/operations'),
      ]);
      cache.overview = { overview, strategies, operations };
      paintOverview(ctx);
    } catch (error) {
      target.innerHTML = `<p class="error">${ctx.esc(error.message || t('requestError'))}</p>`;
    } finally { setBusy(false); }
  }

  async function runTwins(ctx) {
    const out = document.getElementById('desk-twins-output');
    if (!out || busy) return;
    setBusy(true);
    out.innerHTML = `<p class="field-help" role="status">${ctx.esc(t('rsWorking'))}</p>`;
    try {
      const res = await ctx.api('/api/desk/twins', {
        method: 'POST',
        body: JSON.stringify({
          gross_edge_bps: 18,
          cost_bps: 6,
          stress: {
            fee_multiplier: Number(document.getElementById('desk-fee-mult').value),
            crash_shock_bps: Number(document.getElementById('desk-crash-bps').value),
            usdt_depeg_bps: Number(document.getElementById('desk-depeg-bps').value),
            delay_bars: Number(document.getElementById('desk-delay-bars').value),
          },
        }),
      });
      cache.lab = { kind: 'twins', data: res };
      paintLab(ctx);
    } catch (error) {
      out.innerHTML = `<p class="error">${ctx.esc(error.message || t('requestError'))}</p>`;
    } finally { setBusy(false); }
  }

  async function buildIncident(ctx) {
    const out = document.getElementById('desk-twins-output');
    if (!out || busy) return;
    setBusy(true);
    out.innerHTML = `<p class="field-help" role="status">${ctx.esc(t('rsWorking'))}</p>`;
    try {
      const bundle = await ctx.api('/api/desk/incident-bundle', {
        method: 'POST',
        body: JSON.stringify({ note: t('deskIncidentNote'), custody_state: 'DISARMED' }),
      });
      cache.lab = { kind: 'incident', data: bundle };
      paintLab(ctx);
    } catch (error) {
      out.innerHTML = `<p class="error">${ctx.esc(error.message || t('requestError'))}</p>`;
    } finally { setBusy(false); }
  }

  function mountOverview(ctx) {
    const host = document.getElementById('desk-overview-panel');
    if (!host) return;
    if (!overviewMounted) {
      overviewMounted = true;
      host.innerHTML = `<div class="actions"><button id="desk-load-overview" type="button" class="button" data-t="deskLoadSummary">${ctx.esc(t('deskLoadSummary'))}</button></div><div id="desk-overview-body" aria-live="polite"></div>`;
      document.getElementById('desk-load-overview').onclick = () => loadOverview(ctx);
    }
    if (cache.overview && cache.overviewLang !== lang()) paintOverview(ctx);
  }

  function mountLab(ctx) {
    const host = document.getElementById('desk-workbench');
    if (!host) return;
    if (!labMounted) {
      labMounted = true;
      host.innerHTML = `
      <form id="desk-twins-form" class="toolbar">
        <label for="desk-fee-mult"><span data-t="deskFeeMult">${ctx.esc(t('deskFeeMult'))}</span><input id="desk-fee-mult" class="input" type="number" step="0.1" min="0.5" max="10" value="1.5" dir="ltr"></label>
        <label for="desk-crash-bps"><span data-t="deskCrashBps">${ctx.esc(t('deskCrashBps'))}</span><input id="desk-crash-bps" class="input" type="number" step="50" min="-5000" max="0" value="-500" dir="ltr"></label>
        <label for="desk-depeg-bps"><span data-t="deskDepegBps">${ctx.esc(t('deskDepegBps'))}</span><input id="desk-depeg-bps" class="input" type="number" step="50" min="-5000" max="5000" value="-200" dir="ltr"></label>
        <label for="desk-delay-bars"><span data-t="deskDelayBars">${ctx.esc(t('deskDelayBars'))}</span><input id="desk-delay-bars" class="input" type="number" step="1" min="0" max="20" value="1" dir="ltr"></label>
        <button id="desk-run-twins" type="submit" class="button" data-t="deskRunTwins">${ctx.esc(t('deskRunTwins'))}</button>
        <button id="desk-incident-btn" type="button" class="button" data-t="deskIncidentBtn">${ctx.esc(t('deskIncidentBtn'))}</button>
      </form>
      <div id="desk-twins-output" aria-live="polite"></div>`;
      document.getElementById('desk-twins-form').onsubmit = event => { event.preventDefault(); runTwins(ctx); };
      document.getElementById('desk-incident-btn').onclick = () => buildIncident(ctx);
    }
    if (cache.lab && cache.labLang !== lang()) paintLab(ctx);
  }

  return { mountOverview, mountLab };
})();
