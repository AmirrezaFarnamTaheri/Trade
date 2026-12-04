/* Read-only Multi-Engine Desk, Specialists, Counterfactual Twins & Stress Lab panels. */
window.gymDesk = (() => {
  let overviewMounted = false;
  let labMounted = false;

  function renderOverviewHtml(ctx, overview, strategies, operations) {
    const { esc, keyValues, table } = ctx;
    const pilot = operations.paper_pilot;
    const statement = pilot?.statement;
    const summary = keyValues([
      ['Custody', `${overview.custody_authority} / ${overview.custody_mode}`],
      ['Markets qualified', `${overview.markets_qualified} / ${overview.markets_observed}`],
      ['USDTTMN mid', overview.usdttmn_mid ?? 'UNKNOWN'],
      ['Margin WS8B', operations.hedged_margin?.ws8b_margin_authority_enabled ? 'ENABLED' : 'DISABLED ($0)'],
      [t('deskPaperSlot'), pilot?.slot ? esc(`${pilot.slot} · ${pilot.job_status}`) : t('deskPaperAwaiting')],
      ...(statement?.nav_marked != null ? [[t('deskPaperValue'), esc(`${statement.nav_marked} USDT · ${statement.state}`)]] : []),
    ]);
    const rows = (strategies.specialists || []).map(item => [
      esc(item.strategy_id),
      esc(item.family_id),
      esc(item.qualification?.research_evidence || 'EXPLORATORY'),
      esc(item.qualification?.owner_authorization || 'DISARMED'),
    ]);
    return `${summary}<div class="table-wrap">${table(['Strategy', 'Family', 'Research', 'Owner'], rows)}</div>`;
  }

  function mountOverview(ctx) {
    const host = document.getElementById('desk-overview-panel');
    if (!host || overviewMounted) return;
    overviewMounted = true;
    host.innerHTML = `<div class="actions"><button id="desk-load-overview" type="button" class="button" data-t="deskLoadSummary">${ctx.esc(t('deskLoadSummary'))}</button></div><div id="desk-overview-body" aria-live="polite"></div>`;
    document.getElementById('desk-load-overview').onclick = async () => {
      const target = document.getElementById('desk-overview-body');
      try {
        const [overview, strategies, operations] = await Promise.all([
          ctx.api('/api/desk/overview'),
          ctx.api('/api/desk/strategies'),
          ctx.api('/api/desk/operations'),
        ]);
        target.innerHTML = renderOverviewHtml(ctx, overview, strategies, operations);
      } catch (error) {
        target.innerHTML = `<p class="error">${ctx.esc(error.message || t('requestError'))}</p>`;
      }
    };
  }

  function mountLab(ctx) {
    const host = document.getElementById('desk-workbench');
    if (!host || labMounted) return;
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
    document.getElementById('desk-twins-form').onsubmit = async event => {
      event.preventDefault();
      const out = document.getElementById('desk-twins-output');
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
        const twinRows = Object.entries(res.twins_net_bps || {}).map(([mode, bps]) => [ctx.esc(mode), ctx.esc(String(bps))]);
        out.innerHTML = `<p>Baseline net: <strong>${ctx.esc(String(res.baseline_net_bps))} bps</strong> · Stressed net: <strong>${ctx.esc(String(res.stressed_net_bps))} bps</strong></p><div class="table-wrap">${ctx.table(['Twin mode', 'Net bps'], twinRows)}</div>`;
      } catch (error) {
        out.innerHTML = `<p class="error">${ctx.esc(error.message || t('requestError'))}</p>`;
      }
    };
    document.getElementById('desk-incident-btn').onclick = async () => {
      const out = document.getElementById('desk-twins-output');
      try {
        const bundle = await ctx.api('/api/desk/incident-bundle', {
          method: 'POST',
          body: JSON.stringify({ note: 'Manual workspace snapshot', custody_state: 'DISARMED' }),
        });
        out.innerHTML = `<pre class="output" dir="ltr">${ctx.esc(JSON.stringify(bundle, null, 2))}</pre>`;
      } catch (error) {
        out.innerHTML = `<p class="error">${ctx.esc(error.message || t('requestError'))}</p>`;
      }
    };
  }

  return { mountOverview, mountLab };
})();
