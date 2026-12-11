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
    const asset = row.quote_asset || 'USDT', exponent = row.quote_exponent ?? 6;
    return `<h4>${context.esc(t('paperDeskTreasury'))}</h4><p>${context.esc(t(current ? 'paperDeskCurrent' : 'paperDeskHistorical'))}</p>`
      + context.keyValues([
        [t('paperDeskAssessmentDate'), code(row.as_of)],
        [t('paperDeskRevision'), code(row.account_revision)],
        [t('paperDeskBacking').replace('USDT', asset), code(exactAmount(row.physical_cash_backing_quanta, exponent))],
        [t('paperDeskRequired').replace('USDT', asset), code(exactAmount(row.required_reserve_quanta, exponent))],
        [t('paperDeskGap').replace('USDT', asset), code(exactAmount(row.physical_cash_backing_shortfall_quanta, exponent))],
        [t('paperDeskAccess'), code(row.effective_access_status)],
      ]);
  }

  function account(row) {
    return `<article><h3>${code(row.account_id)}</h3>`
      + context.keyValues([[t('paperDeskRevision'), code(row.revision)],
          [t('paperDeskPending'), code((row.pending_operation_ids || row.pending_decision_ids).length)]])
      + balances(row.balances) + treasury(row.treasury_state) + assessment(row.latest_treasury_assessment)
      + orders(row.order_continuity)
      + activity(row.controller_activity) + review(row.latest_portfolio_review)
      + horizon(row.latest_horizon_review) + instruments(row.instruments) + transfers(row.pending_account_transfers)
      + `<h4>${context.esc(t('paperDeskHistory'))}</h4>`
      + context.table([t('paperDeskRevision'), t('paperDeskAssessmentDate'), t('paperDeskStatus')],
          row.history.map(item => [code(item.revision), code(item.decision_as_of), code(item.status)]))
      + `<p>${context.esc(t('paperDeskEarlier'))}: ${code(row.earlier_revisions)}</p>`
      + `<details><summary>${context.esc(t('paperDeskEvidence'))}</summary><pre class="output" dir="ltr">${context.esc(JSON.stringify(row, null, 2))}</pre></details></article>`;
  }

  function treasury(value) {
    if (!value) return '';
    const asset = value.quote_asset || 'USDT';
    return `<h4>${context.esc(t('paperDeskObligations'))}</h4>`
      + context.keyValues([[t('paperDeskMinimumBuffer'), code(value.contract.minimum_buffer + ' ' + asset)]])
      + (value.contract.liabilities.length
        ? context.table([t('paperDeskObligation'), t('paperDeskAmount'), t('paperDeskDue')],
            value.contract.liabilities.map(row => [code(row.liability_id), code(row.amount + ' ' + asset), code(row.due_at)]))
        : `<p>${context.esc(t('paperDeskNoObligations'))}</p>`)
      + (value.movements.length ? context.table([t('paperDeskMovement'), t('paperDeskStatus'), t('paperDeskAmount')],
          value.movements.map(row => [code(row.movement_id), code(row.status), code(exactAmount(row.amount_quanta, row.atomic_exponent ?? 6) + ' ' + (row.asset || 'USDT'))])) : '');
  }

  function orders(value) {
    if (!value) return '';
    const pending = value.orders.filter(row => row.lifecycle !== 'CLOSED');
    return `<h4>${context.esc(t('paperDeskOrders'))}</h4>`
      + (pending.length ? context.table([t('paperDeskOrder'), t('paperDeskStatus'), t('paperDeskOrderQuantity'),
          t('paperDeskCancellation'), t('paperDeskSettlement')], pending.map(row => [code(row.order_id), code(row.lifecycle),
          code(exactAmount(row.filled_quanta, row.base.atomic_exponent) + ' / '
            + exactAmount(row.requested_quanta, row.base.atomic_exponent) + ' ' + row.base.asset),
          code(row.cancellation), code(row.settlement)])) : `<p>${context.esc(t('paperDeskNoOrders'))}</p>`)
      + context.keyValues([[t('paperDeskReconciliation'), code(value.reconciliation_breaks.length)]]);
  }

  function activity(value) {
    const rows = value?.controllers || [];
    return `<h4>${context.esc(t('paperDeskControllers'))}</h4>`
      + (rows.length ? context.table([t('paperDeskController'), t('paperDeskStatus'), t('paperDeskNextSource')],
          rows.map(row => [code(row.controller_id), code(row.latest_cycle?.state || 'NO_CYCLES'), code(row.next_sequence)]))
        : `<p>${context.esc(t('paperDeskControllerNone'))}</p>`)
      + `<p class="field-help">${context.esc(t('paperDeskReceiptOnly'))}</p>`
      + (value?.older_controllers_omitted ? `<p>${context.esc(t('paperDeskOlderControllers'))}</p>` : '');
  }

  function review(value) {
    if (!value) return '';
    return `<h4>${context.esc(t('paperDeskPortfolioReview'))}</h4>`
      + context.keyValues([[t('paperDeskAssessmentDate'), code(value.as_of)],
          [t('paperDeskRevision'), code(value.account_revision)]])
      + `<p class="field-help">${context.esc(t('paperDeskReviewHistory'))}</p>`
      + context.table([t('paperDeskEvent'), t('paperDeskStatus'), t('paperDeskExposure')],
          value.items.map(item => [code(item.event_id), code(item.status), code(item.gross_exposure_share ?? t('unknown'))]))
      + context.table([t('paperDeskReviewLane'), t('paperDeskSelected'), t('paperDeskWaiting')],
          value.routing.routes.map(route => [code(route.route_id), code(route.selected_event_ids.join(', ')),
            code(route.waiting_event_ids.join(', '))]));
  }

  function horizon(value) {
    if (!value) return '';
    const current = value.matches_current_revision && value.fresh_at_inspection;
    return `<h4>${context.esc(t('paperDeskHorizons'))}</h4>`
      + `<p>${context.esc(t(current ? 'paperDeskCurrent' : 'paperDeskHistorical'))}</p>`
      + `<p class="field-help">${context.esc(t('paperDeskHorizonScenario'))}</p>`
      + context.keyValues([[t('paperDeskAssessmentDate'), code(value.as_of)],
          [t('paperDeskRevision'), code(value.account_revision)],
          [t('paperDeskScenarioCash').replace('USDT', value.resources.quote_asset || 'USDT'),
            code(exactAmount(value.resources.remaining_scenario_cash_quanta, value.resources.quote_atomic_exponent ?? 6))]])
      + context.table([t('paperDeskProposal'), t('paperDeskAsset'), t('paperDeskStatus')],
          value.items.map(item => [code(item.proposal_id), code(item.asset), code(item.status)]));
  }

  function instruments(rows) {
    if (!rows?.length) return '';
    return `<h4>${context.esc(t('paperDeskInstruments'))}</h4>`
      + context.table([t('paperDeskAsset'), t('paperDeskLotStep'), t('paperDeskPriceTick'), t('paperDeskFeeRate')],
          rows.map(row => [code(row.symbol), code(exactAmount(row.rules.qty_step_quanta, row.rules.base_exponent)),
            code(row.rules.price_tick), code(row.rules.taker_fee_rate)]));
  }

  function transfers(rows) {
    if (!rows?.length) return '';
    return `<h4>${context.esc(t('paperDeskPairedTransfers'))}</h4>`
      + context.table([t('paperDeskMovement'), t('paperDeskFromAccount'), t('paperDeskToAccount'), t('paperDeskAmount')],
          rows.map(row => [code(row.transfer_id), code(row.source_account_id), code(row.destination_account_id),
            code(row.amount + ' ' + row.asset)]))
      + `<p class="field-help">${context.esc(t('paperDeskTransferPending'))}</p>`;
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
