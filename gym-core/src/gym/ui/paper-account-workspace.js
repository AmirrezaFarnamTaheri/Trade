window.gymPaperAccounts = (() => {
  let context = null, result = null, state = '', revision = 0, busy = false;
  const node = id => document.getElementById(id);

  // Keep the journal's integer quanta exact; Number would lose large balances.
  function exactAmount(quanta, exponent) {
    const raw = String(quanta), digits = raw.replace(/^-/, '').padStart(exponent + 1, '0');
    const amount = exponent ? digits.slice(0, -exponent) + '.' + digits.slice(-exponent) : digits;
    return (raw.startsWith('-') ? '-' : '') + amount;
  }

  function code(value) { return `<bdi dir="ltr">${context.esc(String(value))}</bdi>`; }
  function balances(rows) {
    return context.table([t('paperDeskAsset'), t('paperDeskClass'), t('paperDeskAmount')],
      rows.map(row => [context.esc(row.asset), context.esc(t('paperDesk_' + row.class)),
        code(exactAmount(row.quanta, row.atomic_exponent))]));
  }

  function assessment(row) {
    if (!row) return `<p>${context.esc(t('paperDeskNoAssessment'))}</p>`;
    const current = row.matches_current_revision && row.within_declared_time_window;
    return `<h4>${context.esc(t('paperDeskTreasury'))}</h4><p>${context.esc(t(current ? 'paperDeskCurrent' : 'paperDeskHistorical'))}</p>`
      + context.keyValues([
        [t('paperDeskAssessmentDate'), code(row.as_of)],
        [t('paperDeskRevision'), code(row.account_revision)],
        [t('paperDeskBacking'), code(exactAmount(row.physical_cash_backing_quanta, 6))],
        [t('paperDeskRequired'), code(exactAmount(row.required_reserve_quanta, 6))],
        [t('paperDeskGap'), code(exactAmount(row.physical_cash_backing_shortfall_quanta, 6))],
        [t('paperDeskAccess'), code(row.effective_access_status)],
      ]);
  }

  function account(row) {
    return `<article><h3>${code(row.account_id)}</h3>`
      + context.keyValues([[t('paperDeskRevision'), code(row.revision)],
          [t('paperDeskPending'), code(row.pending_decision_ids.length)]])
      + balances(row.balances) + assessment(row.latest_treasury_assessment)
      + `<h4>${context.esc(t('paperDeskHistory'))}</h4>`
      + context.table([t('paperDeskRevision'), t('paperDeskAssessmentDate'), t('paperDeskStatus')],
          row.history.map(item => [code(item.revision), code(item.decision_as_of), code(item.status)]))
      + `<p>${context.esc(t('paperDeskEarlier'))}: ${code(row.earlier_revisions)}</p>`
      + `<details><summary>${context.esc(t('paperDeskEvidence'))}</summary><pre class="output" dir="ltr">${context.esc(JSON.stringify(row, null, 2))}</pre></details></article>`;
  }

  function render() {
    if (!context) return;
    node('paper-account-status').textContent = state ? t(state) : '';
    context.setHTML('paper-account-result', result
      ? context.keyValues([[t('paperDeskSnapshot'), code(result.observed_at)]])
        + `<h3>${context.esc(t('paperDeskUnits'))}</h3>` + balances(result.totals_by_asset_and_balance_class)
        + `<p class="field-help">${context.esc(t('paperDeskNoValuation'))}</p>` + result.accounts.map(account).join('')
      : '');
  }

  function mount(ctx) {
    if (context) return;
    const host = node('paper-account-workspace');
    if (!host) return;
    context = ctx;
    const label = (id, key) => `<label for="${id}"><span data-t="${key}">${ctx.esc(t(key))}</span>`;
    host.innerHTML = `<h2 data-t="paperDeskTitle">${ctx.esc(t('paperDeskTitle'))}</h2>
      <p class="field-help" data-t="paperDeskHelp">${ctx.esc(t('paperDeskHelp'))}</p>
      <form id="paper-account-form">
        ${label('paper-owner', 'paperDeskOwner')}<input id="paper-owner" class="input" dir="ltr" maxlength="128" required></label>
        ${label('paper-mandate', 'paperDeskMandate')}<input id="paper-mandate" class="input" dir="ltr" maxlength="128" required></label>
        ${label('paper-accounts', 'paperDeskAccounts')}<textarea id="paper-accounts" class="input" dir="ltr" rows="3" maxlength="1032" required></textarea></label>
        <button id="paper-account-load" class="button" type="submit" data-t="paperDeskLoad">${ctx.esc(t('paperDeskLoad'))}</button>
      </form><p id="paper-account-status" role="status" aria-live="polite"></p><div id="paper-account-result"></div>`;
    const form = node('paper-account-form');
    form.oninput = () => { revision++; result = null; state = 'paperDeskChanged'; render(); };
    form.onsubmit = async event => {
      event.preventDefault();
      if (busy) return;
      const current = ++revision;
      busy = true; node('paper-account-load').disabled = true;
      result = null; state = 'loading'; render();
      try {
        const value = {owner_id: node('paper-owner').value.trim(), mandate_id: node('paper-mandate').value.trim(),
          account_ids: node('paper-accounts').value.split(/\r?\n/).map(x => x.trim()).filter(Boolean), history_limit: 5};
        const response = await ctx.api('/api/research/action', {method: 'POST',
          body: JSON.stringify({action: 'paper-workspace', value})});
        if (current === revision) { result = response; state = ''; }
      } catch (_) { if (current === revision) { result = null; state = 'requestError'; } }
      finally { busy = false; node('paper-account-load').disabled = false; render(); }
    };
  }
  return {mount, refreshLanguage: render};
})();
