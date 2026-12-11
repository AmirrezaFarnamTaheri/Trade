"""Offline HTML5 Canvas JS drawing routines for the research dashboard."""
from __future__ import annotations

DASHBOARD_JS_CORE = (
    '<script>\n'
    'const DATA = __DATA_JSON__;\n'
    "document.getElementById('gen-ts').textContent = DATA.generated_at.slice(0, 19).replace('T', ' ') + ' UTC';\n"
    '\n'
    "const tip = document.getElementById('tip');\n"
    'function showTip(ev, text) {\n'
    '  tip.textContent = text;\n'
    "  tip.style.opacity = '1';\n"
    "  tip.style.left = Math.min(window.innerWidth - 280, ev.clientX + 14) + 'px';\n"
    "  tip.style.top = Math.max(12, ev.clientY - 12) + 'px';\n"
    '}\n'
    "function hideTip() { tip.style.opacity = '0'; }\n"
    '\n'
    'function setupCanvas(id) {\n'
    '  const c = document.getElementById(id);\n'
    '  const dpr = window.devicePixelRatio || 1;\n'
    '  const rect = c.getBoundingClientRect();\n'
    '  c.width = Math.max(300, Math.floor(rect.width * dpr));\n'
    '  c.height = Math.max(200, Math.floor(rect.height * dpr));\n'
    "  const ctx = c.getContext('2d');\n"
    '  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);\n'
    '  return { c, ctx, w: rect.width, h: rect.height };\n'
    '}\n'
    '\n'
    'function bindHover(canvas, rects) {\n'
    '  canvas.onmousemove = (ev) => {\n'
    '    const r = canvas.getBoundingClientRect();\n'
    '    const x = ev.clientX - r.left, y = ev.clientY - r.top;\n'
    '    const hit = rects.find(b => x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h);\n'
    '    if (hit) showTip(ev, hit.tip); else hideTip();\n'
    '  };\n'
    '  canvas.onmouseleave = hideTip;\n'
    '}\n'
    '\n'
    '// KPI Cards\n'
    '(function renderKpis() {\n'
    "  const leader = DATA.strategies.find(s => s.status === 'LEADER') || {};\n"
    '  const fa = (DATA.factor_attribution || {}).DROP_S2_LEADER || {};\n'
    '  const vAvg = DATA.venue_execution.length\n'
    '    ? (DATA.venue_execution.reduce((a, b) => a + b.oneway_taker_saving_bps, 0) / DATA.venue_execution.length).toFixed(1)\n'
    "    : '0.0';\n"
    '  const cards = [\n'
    "    { lbl: 'Standing Leader (S1+S5)', val: '$' + (leader.ending_nav || 0).toFixed(2), cls: 'pos', note: '+' + (leader.ret_pct || 0) + '% vs +100.2% B&H' },\n"
    "    { lbl: 'Annualized Sharpe', val: (leader.ann_sharpe || 0).toFixed(3), cls: 'acc', note: 'MaxDD ' + (leader.max_dd_pct || 0) + '% (vs 58.2% B&H)' },\n"
    "    { lbl: 'Bear-Year Stress (Seen)', val: (leader.stress_ret_pct || 0).toFixed(2) + '%', cls: 'pos', note: 'vs -36.44% Buy & Hold' },\n"
    "    { lbl: 'Orthogonal Alpha (OLS)', val: '+' + (fa.ann_alpha_pct || 0).toFixed(2) + '%/yr', cls: 'pos', note: 'Residual Sharpe ' + (fa.residual_ann_sharpe || 0) + ' · R² ' + (fa.r_squared || 0) },\n"
    "    { lbl: 'Nobitex Execution Edge', val: '+' + vAvg + ' bps/leg', cls: 'acc', note: '5/5 live pairs cheaper (~1.1%/yr)' },\n"
    '  ];\n'
    "  document.getElementById('kpi-row').innerHTML = cards.map(k =>\n"
    '    `<div class="kpi"><div class="lbl">${k.lbl}</div><div class="val ${k.cls}">${k.val}</div><div class="note">${k.note}</div></div>`\n'
    "  ).join('');\n"
    '})();\n'
    '\n'
    '// Panel 1: Histogram\n'
    "let histMode = 'both';\n"
    'function setHistMode(mode) {\n'
    '  histMode = mode;\n'
    "  ['both', 'leader', 'bh'].forEach(m => document.getElementById('btn-' + m).classList.remove('active'));\n"
    "  document.getElementById('btn-' + (mode === 'buyhold' ? 'bh' : mode)).classList.add('active');\n"
    '  drawHistogram();\n'
    '}\n'
    '\n'
    'function drawHistogram() {\n'
    "  const { c, ctx, w, h } = setupCanvas('c-hist');\n"
    '  const L = DATA.histograms.leader, B = DATA.histograms.buyhold;\n'
    '  const labels = L.labels || [];\n'
    '  const pad = { l: 48, r: 16, t: 18, b: 56 };\n'
    '  const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;\n'
    "  const maxC = Math.max(1, ...(histMode === 'leader' ? L.counts : histMode === 'buyhold' ? B.counts : [...L.counts, ...B.counts]));\n"
    '\n'
    '  ctx.clearRect(0, 0, w, h);\n'
    "  ctx.strokeStyle = '#253047'; ctx.fillStyle = '#8fa1bf'; ctx.font = '11px Inter, sans-serif';\n"
    '  for (let i = 0; i <= 4; i++) {\n'
    '    const y = pad.t + ph * (1 - i / 4);\n'
    '    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke();\n'
    '    ctx.fillText(Math.round(maxC * i / 4), 6, y + 4);\n'
    '  }\n'
    '\n'
    '  const step = pw / Math.max(1, labels.length);\n'
    '  const rects = [];\n'
    '  labels.forEach((lbl, i) => {\n'
    '    const x0 = pad.l + i * step + 1;\n'
    '    const bw = Math.max(2, step - 2);\n'
    "    if (histMode === 'both' || histMode === 'buyhold') {\n"
    '      const bh = (B.counts[i] / maxC) * ph;\n'
    "      ctx.fillStyle = 'rgba(245, 158, 11, 0.42)';\n"
    '      ctx.fillRect(x0, pad.t + ph - bh, bw, bh);\n'
    '    }\n'
    "    if (histMode === 'both' || histMode === 'leader') {\n"
    '      const lh = (L.counts[i] / maxC) * ph;\n'
    "      ctx.fillStyle = 'rgba(56, 189, 248, 0.72)';\n"
    '      ctx.fillRect(x0 + bw * 0.14, pad.t + ph - lh, bw * 0.72, lh);\n'
    '    }\n'
    '    rects.push({\n'
    '      x: x0, y: pad.t, w: bw, h: ph,\n'
    '      tip: `Bucket: ${lbl}\n'
    'S1+S5 Leader: ${L.counts[i]} days\n'
    'Buy & Hold: ${B.counts[i]} days`\n'
    '    });\n'
    '    if (i % 3 === 0 || i === labels.length - 1) {\n'
    '      ctx.save();\n'
    '      ctx.translate(x0 + bw / 2, pad.t + ph + 10);\n'
    '      ctx.rotate(-0.45);\n'
    "      ctx.fillStyle = '#8fa1bf';\n"
    "      ctx.textAlign = 'right';\n"
    "      ctx.fillText(lbl.split(' to ')[0], 0, 0);\n"
    '      ctx.restore();\n'
    '    }\n'
    '  });\n'
    '  bindHover(c, rects);\n'
    '\n'
    '  const ls = L.stats || {}, bs = B.stats || {};\n'
    "  document.getElementById('hist-stats').innerHTML = `\n"
    '    <span><i class="swatch" style="background:#38bdf8"></i><b>S1+S5 Leader:</b> std ${ls.std_pct}% · skew ${ls.skew} · worst ${ls.worst_day_pct}% · best +${ls.best_day_pct}% · flat-cash ${ls.flat_days_pct}% days</span>\n'
    '    <span><i class="swatch" style="background:#f59e0b"></i><b>Buy &amp; Hold:</b> std ${bs.std_pct}% · skew ${bs.skew} · worst ${bs.worst_day_pct}% · best +${bs.best_day_pct}%</span>\n'
    '  `;\n'
    '}\n'
    '\n'
    '// Generic Horizontal/Vertical Bar Helper\n'
    'function drawBarChart(canvasId, items, opts) {\n'
    '  const { c, ctx, w, h } = setupCanvas(canvasId);\n'
    '  const pad = { l: opts.leftPad || 52, r: 18, t: 20, b: opts.bottomPad || 64 };\n'
    '  const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;\n'
    '  const vals = items.map(it => it.val);\n'
    '  const minV = Math.min(0, ...vals), maxV = Math.max(0.0001, ...vals);\n'
    '  const span = (maxV - minV) || 1;\n'
    '  const zeroY = pad.t + (maxV / span) * ph;\n'
    '\n'
    '  ctx.clearRect(0, 0, w, h);\n'
    "  ctx.strokeStyle = '#253047'; ctx.fillStyle = '#8fa1bf'; ctx.font = '11px Inter, sans-serif';\n"
    '  for (let i = 0; i <= 4; i++) {\n'
    '    const v = minV + (span * i / 4);\n'
    '    const y = pad.t + ((maxV - v) / span) * ph;\n'
    '    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke();\n'
    '    ctx.fillText(opts.fmt ? opts.fmt(v) : v.toFixed(1), 6, y + 4);\n'
    '  }\n'
    "  ctx.strokeStyle = '#475569';\n"
    '  ctx.beginPath(); ctx.moveTo(pad.l, zeroY); ctx.lineTo(w - pad.r, zeroY); ctx.stroke();\n'
    '\n'
    '  const step = pw / Math.max(1, items.length);\n'
    '  const bw = Math.min(54, step * 0.62);\n'
    '  const rects = [];\n'
    '  items.forEach((it, i) => {\n'
    '    const cx = pad.l + i * step + step / 2;\n'
    '    const yVal = pad.t + ((maxV - it.val) / span) * ph;\n'
    '    const top = Math.min(zeroY, yVal);\n'
    '    const bh = Math.max(2, Math.abs(zeroY - yVal));\n'
    '    ctx.fillStyle = it.color;\n'
    '    ctx.fillRect(cx - bw / 2, top, bw, bh);\n'
    "    ctx.fillStyle = '#e6edf7';\n"
    "    ctx.textAlign = 'center';\n"
    '    ctx.fillText(opts.fmt ? opts.fmt(it.val) : it.val.toFixed(2), cx, it.val >= 0 ? top - 5 : top + bh + 12);\n'
    "    ctx.fillStyle = '#8fa1bf';\n"
    '    ctx.save();\n'
    '    ctx.translate(cx, pad.t + ph + 12);\n'
    '    ctx.rotate(-0.28);\n'
    "    ctx.textAlign = 'right';\n"
    '    ctx.fillText(it.label, 4, 0);\n'
    '    ctx.restore();\n'
    '    rects.push({ x: cx - bw / 2, y: top, w: bw, h: bh, tip: it.tip });\n'
    '  });\n'
    '  bindHover(c, rects);\n'
    '}\n'
    '\n'
    'function drawGroupedBars(canvasId, groups, s1Name, s2Name, c1, c2, fmt) {\n'
    '  const { c, ctx, w, h } = setupCanvas(canvasId);\n'
    '  const pad = { l: 50, r: 16, t: 22, b: 52 };\n'
    '  const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;\n'
    '  const allV = groups.flatMap(g => [g.v1, g.v2]);\n'
    '  const minV = Math.min(0, ...allV), maxV = Math.max(0.0001, ...allV);\n'
    '  const span = (maxV - minV) || 1;\n'
    '  const zeroY = pad.t + (maxV / span) * ph;\n'
    '\n'
    '  ctx.clearRect(0, 0, w, h);\n'
    "  ctx.strokeStyle = '#253047'; ctx.fillStyle = '#8fa1bf'; ctx.font = '11px Inter, sans-serif';\n"
    '  for (let i = 0; i <= 4; i++) {\n'
    '    const v = minV + (span * i / 4);\n'
    '    const y = pad.t + ((maxV - v) / span) * ph;\n'
    '    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke();\n'
    '    ctx.fillText(fmt(v), 6, y + 4);\n'
    '  }\n'
    "  ctx.strokeStyle = '#475569';\n"
    '  ctx.beginPath(); ctx.moveTo(pad.l, zeroY); ctx.lineTo(w - pad.r, zeroY); ctx.stroke();\n'
    '\n'
    '  const step = pw / Math.max(1, groups.length);\n'
    '  const bw = Math.min(24, step * 0.32);\n'
    '  const rects = [];\n'
    '  groups.forEach((g, i) => {\n'
    '    const cx = pad.l + i * step + step / 2;\n'
    '    [{ v: g.v1, col: c1, dx: -bw - 2, nm: s1Name }, { v: g.v2, col: c2, dx: 2, nm: s2Name }].forEach(b => {\n'
    '      const yv = pad.t + ((maxV - b.v) / span) * ph;\n'
    '      const top = Math.min(zeroY, yv);\n'
    '      const bh = Math.max(2, Math.abs(zeroY - yv));\n'
    '      ctx.fillStyle = b.col;\n'
    '      ctx.fillRect(cx + b.dx, top, bw, bh);\n'
    '      rects.push({ x: cx + b.dx, y: top, w: bw, h: bh, tip: `${g.label} · ${b.nm}: ${fmt(b.v)}\n'
    "${g.extra || ''}` });\n"
    '    });\n'
    "    ctx.fillStyle = '#8fa1bf'; ctx.textAlign = 'center';\n"
    '    ctx.fillText(g.label, cx, pad.t + ph + 18);\n'
    '  });\n'
    '  // Mini legend top-right\n'
    '  ctx.fillStyle = c1; ctx.fillRect(w - 190, 4, 10, 10);\n'
    "  ctx.fillStyle = '#e6edf7'; ctx.textAlign = 'left'; ctx.fillText(s1Name, w - 176, 13);\n"
    '  ctx.fillStyle = c2; ctx.fillRect(w - 95, 4, 10, 10);\n'
    "  ctx.fillStyle = '#e6edf7'; ctx.fillText(s2Name, w - 81, 13);\n"
    '  bindHover(c, rects);\n'
    '}\n'
    '\n'
    '// Panel 2: Strategy Comparison\n'
    "let stratMetric = 'ann_sharpe';\n"
    'function setStratMetric(metric, btn) {\n'
    '  stratMetric = metric;\n'
    "  document.querySelectorAll('#strat-tabs button').forEach(b => b.classList.remove('active'));\n"
    "  btn.classList.add('active');\n"
    '  drawStrategies();\n'
    '}\n'
    '\n'
    'function drawStrategies() {\n'
    '  const fmts = {\n'
    '    ann_sharpe: v => v.toFixed(2),\n'
    "    ending_nav: v => '$' + Math.round(v),\n"
    "    max_dd_pct: v => v.toFixed(1) + '%',\n"
    "    stress_ret_pct: v => (v >= 0 ? '+' : '') + v.toFixed(1) + '%',\n"
    "    fees_usdt: v => '$' + Math.round(v),\n"
    '  };\n'
    '  const items = DATA.strategies.map(s => ({\n'
    '    label: s.name,\n'
    '    val: s[stratMetric],\n'
    "    color: s.status === 'LEADER' ? '#22c55e' : s.status === 'BENCHMARK' ? '#f59e0b' : s.status === 'BASELINE' ? '#38bdf8' : '#64748b',\n"
    '    tip: `${s.name} [${s.status}]\n'
    "NAV: $${s.ending_nav} (${s.ret_pct >= 0 ? '+' : ''}${s.ret_pct}%)\n"
    'Sharpe: ${s.ann_sharpe} · MaxDD: ${s.max_dd_pct}%\n'
    'Bear Stress: ${s.stress_ret_pct}% · Fees: $${s.fees_usdt}`,\n'
    '  }));\n'
    "  drawBarChart('c-strat', items, { fmt: fmts[stratMetric], bottomPad: 76 });\n"
    '}\n'
    '\n'
    '// Panel 3: 2x2 Entry/Exit + OLS Factor Table\n'
    'function draw2x2AndFactor() {\n'
    '  const items = DATA.entry_exit_2x2.map((c, idx) => ({\n'
    "    label: c.label.replace(' (5-Seed)', ''),\n"
    '    val: c.ann_sharpe,\n'
    "    color: idx === 0 ? '#22c55e' : idx < 3 ? '#38bdf8' : '#64748b',\n"
    '    tip: `${c.label}\n'
    'Ann. Sharpe: ${c.ann_sharpe}\n'
    'Full Return: +${c.ret_pct}%\n'
    'MaxDD: ${c.max_dd_pct}% · Bear Stress: ${c.stress_ret_pct}%`,\n'
    '  }));\n'
    "  drawBarChart('c-2x2', items, { fmt: v => v.toFixed(2), bottomPad: 74 });\n"
    '\n'
    '  const fa = DATA.factor_attribution || {};\n'
    '  const rows = Object.entries(fa).map(([k, v]) => `\n'
    '    <tr class="${k === \'DROP_S2_LEADER\' ? \'leader-row\' : \'\'}">\n'
    '      <td>${k}</td>\n'
    '      <td class="pos">+${v.ann_alpha_pct.toFixed(2)}%</td>\n'
    '      <td>${v.beta_btc.toFixed(3)}</td>\n'
    '      <td>${v.beta_gold.toFixed(3)}</td>\n'
    '      <td>${v.r_squared.toFixed(3)}</td>\n'
    '      <td class="acc">${v.residual_ann_sharpe.toFixed(3)}</td>\n'
    '    </tr>\n'
    "  `).join('');\n"
    "  document.getElementById('t-factor').innerHTML = `\n"
    '    <thead><tr><th>Arm (OLS, N=839)</th><th>Ann. Alpha</th><th>β BTC</th><th>β Gold</th><th>R²</th><th>Resid. Sharpe</th></tr></thead>\n'
    '    <tbody>${rows}</tbody>\n'
    '  `;\n'
    '}\n'
    '\n'
    '// Panel 4: Fast Sleeves S3/S4\n'
    'function drawFastSleeves() {\n'
    '  const items = DATA.fast_sleeves.map(f => ({\n'
    '    label: f.label,\n'
    '    val: f.ret_pct,\n'
    "    color: f.ret_pct >= 0 ? '#f59e0b' : '#ef4444',\n"
    '    tip: `${f.label}\n'
    "Return: ${f.ret_pct >= 0 ? '+' : ''}${f.ret_pct}%\n"
    'Ann. Sharpe: ${f.ann_sharpe}\n'
    'MaxDD: ${f.max_dd_pct}%`,\n'
    '  }));\n'
    "  drawBarChart('c-fast', items, { fmt: v => (v >= 0 ? '+' : '') + v.toFixed(1) + '%', bottomPad: 76 });\n"
    '}\n'
    '\n'
    '// Panel 5A: Venue Execution\n'
    'function drawVenue() {\n'
    '  const groups = DATA.venue_execution.map(r => ({\n'
    '    label: r.symbol,\n'
    '    v1: r.wallex_allin_taker_bps,\n'
    '    v2: r.nobitex_allin_taker_bps,\n'
    '    extra: `One-way saving: +${r.oneway_taker_saving_bps} bps · Annual S1+S5 saving: +${r.est_annual_s1_s5_drag_saving_pct}%/yr`,\n'
    '  }));\n'
    "  drawGroupedBars('c-venue', groups, 'Wallex L1', 'Nobitex -30%', '#ef4444', '#22c55e', v => v.toFixed(1) + 'bp');\n"
    '}\n'
    '\n'
    '// Panel 5B: Causal BUY vs SELL\n'
    'function drawCausal() {\n'
    '  const bySym = {};\n'
    '  DATA.causal_execution.forEach(r => {\n'
    '    bySym[r.symbol] = bySym[r.symbol] || { label: r.symbol, v1: 0, v2: 0 };\n'
    "    if (r.side === 'BUY') bySym[r.symbol].v1 = r.opportunistic_savings_bps;\n"
    '    else bySym[r.symbol].v2 = r.opportunistic_savings_bps;\n'
    '  });\n'
    "  drawGroupedBars('c-causal', Object.values(bySym), 'BUY Savings', 'SELL Savings', '#22c55e', '#ef4444', v => (v >= 0 ? '+' : '') + v.toFixed(1));\n"
    '}\n'
    '\n'
    '// Panel 6: Experiments A, B, C\n'
)

DASHBOARD_JS_STUDIES = (
    'function drawExpAbc() {\n'
    '  const items = (DATA.exp_abc_spot || []).map(a => ({\n'
    "    label: a.name.replace('EXP_', '').replace('_ASSETS', '').replace('_LEADER', ''),\n"
    '    val: a.full.ann_sharpe,\n'
    "    color: a.name.includes('4H_CRASH_EXIT') ? '#22c55e' : a.name.includes('BASE_13') ? '#38bdf8' : a.name.includes('33_') ? '#f59e0b' : '#a78bfa',\n"
    '    tip: `${a.name}\n'
    "NAV: $${a.full.ending_nav} (${a.full.ret_pct >= 0 ? '+' : ''}${a.full.ret_pct}%)\n"
    'Sharpe: ${a.full.ann_sharpe} · MaxDD: ${a.full.max_dd_pct}%\n'
    'Bear Stress: ${a.stress.ret_pct}% · Fees: $${a.fees_usdt} · Borrow: $${a.extra_borrow_usdt}`,\n'
    '  }));\n'
    "  if (items.length) drawBarChart('c-abc', items, { fmt: v => v.toFixed(2), bottomPad: 84 });\n"
    '\n'
    '  const mRows = (DATA.exp_abc_margin || []).map(m => `\n'
    '    <tr>\n'
    '      <td>${m.name}</td>\n'
    '      <td class="${m.ret_pct >= 0 ? \'pos\' : \'neg\'}">$${m.ending_nav.toFixed(2)} (${m.ret_pct >= 0 ? \'+\' : \'\'}${m.ret_pct}%)</td>\n'
    '      <td>${m.ann_sharpe.toFixed(3)}</td>\n'
    '      <td>${m.max_dd_pct.toFixed(2)}%</td>\n'
    '      <td>${m.trades}</td>\n'
    '      <td class="${m.liquidations > 0 ? \'neg\' : \'pos\'}">${m.liquidations}</td>\n'
    '      <td>$${m.total_borrow_usdt.toFixed(2)}</td>\n'
    '      <td>$${m.total_fees_usdt.toFixed(2)}</td>\n'
    '    </tr>\n'
    "  `).join('');\n"
    '  if (mRows) {\n'
    "    document.getElementById('t-margin').innerHTML = `\n"
    '      <thead><tr><th>Standalone Paper Margin (Wallex 32.85%/yr Borrow)</th><th>Ending NAV</th><th>Sharpe</th><th>MaxDD</th><th>Trades</th><th>Liquidations</th><th>Borrow ($)</th><th>Fees+Slip ($)</th></tr></thead>\n'
    '      <tbody>${mRows}</tbody>\n'
    '    `;\n'
    '  }\n'
    '}\n'
    '\n'
    '// Panel 7A: GRU-Ignition\n'
    'function drawGruIgnition() {\n'
    '  const g = DATA.gru_ignition || {};\n'
    '  const arms = [\n'
    "    ['Plain 1.0x (NBX16)', g.plain_1x_nbx16, '#38bdf8'],\n"
    "    ['Plain 1.5x (NBX16)', g.plain_15x_nbx16, '#f59e0b'],\n"
    "    ['GRU Dynamic (NBX16)', g.gru_dynamic_nbx16, '#22c55e'],\n"
    "    ['GRU Dynamic (WLX25)', g.gru_dynamic_wlx25, '#a78bfa'],\n"
    '  ].filter(x => x[1]).map(([label, a, color]) => ({\n'
    '    label,\n'
    '    val: a.ann_sharpe,\n'
    '    color,\n'
    '    tip: `${label}\n'
    "NAV: $${a.ending_nav} (${a.ret_pct >= 0 ? '+' : ''}${a.ret_pct}%)\n"
    "Bear Stress: ${a.stress_ret_pct >= 0 ? '+' : ''}${a.stress_ret_pct}%\n"
    'Sharpe: ${a.ann_sharpe} · MaxDD: ${a.max_dd_pct}%\n'
    'Liqs: ${a.liquidations} · Borrow: $${a.total_borrow_usdt}`,\n'
    '  }));\n'
    "  if (arms.length) drawBarChart('c-gru', arms, { fmt: v => v.toFixed(2), bottomPad: 72 });\n"
    '}\n'
    '\n'
    '// Panel 7B: Orthogonal Alpha Audit (3A/3B/3C)\n'
    'function drawOrthogonal() {\n'
    '  const o = DATA.orthogonal_alpha || {};\n'
    '  const b3 = o.study_3b_gru_vol_cov_only || {};\n'
    '  const c3 = o.study_3c_gold_and_macro || {};\n'
    '  const fl = (o.study_3a_flush_rebound || [])[0];\n'
    '  const dc = (o.study_3a_deadcat_short || [])[0];\n'
    '  const items = [];\n'
    "  if (b3.baseline_13) items.push({ label: 'BASE_13 XAUT', val: b3.baseline_13.full.ann_sharpe, color: '#22c55e', tip: `BASE_13 XAUT (Champion)\n"
    'Sharpe: ${b3.baseline_13.full.ann_sharpe} · Return: +${b3.baseline_13.full.ret_pct}%` });\n'
    "  if (c3.paxg_base_13) items.push({ label: 'BASE_13 PAXG', val: c3.paxg_base_13.full.ann_sharpe, color: '#38bdf8', tip: `BASE_13 PAXG\n"
    'Sharpe: ${c3.paxg_base_13.full.ann_sharpe} · Return: +${c3.paxg_base_13.full.ret_pct}%` });\n'
    "  if (b3.gru_vol_cov_only) items.push({ label: 'GRU-Vol Cov', val: b3.gru_vol_cov_only.full.ann_sharpe, color: '#f59e0b', tip: `GRU-Vol Cov Only\n"
    'Sharpe: ${b3.gru_vol_cov_only.full.ann_sharpe} · Return: +${b3.gru_vol_cov_only.full.ret_pct}%` });\n'
    "  if (c3.macro_standalone) items.push({ label: 'Macro RP', val: c3.macro_standalone.ann_sharpe, color: '#a78bfa', tip: `Macro Commodities RP\n"
    'Sharpe: ${c3.macro_standalone.ann_sharpe} · Return: +${c3.macro_standalone.ret_pct}% · Corr: ${c3.macro_standalone.corr_vs_base_13}` });\n'
    "  if (fl) items.push({ label: 'Flush Long 0h', val: fl.ann_sharpe, color: '#ef4444', tip: `Flush Rebound 2h 0h\n"
    'Sharpe: ${fl.ann_sharpe} · Return: ${fl.ret_pct}%` });\n'
    "  if (dc) items.push({ label: 'DeadCat Short', val: dc.ann_sharpe, color: '#ef4444', tip: `DeadCat Short 2h 0h\n"
    'Sharpe: ${dc.ann_sharpe} · Return: ${dc.ret_pct}%` });\n'
    "  if (items.length) drawBarChart('c-orth', items, { fmt: v => v.toFixed(2), bottomPad: 72 });\n"
    '}\n'
    '\n'
    '''// Forward score presentation: missing valuations are not cash or successful evidence.
function forwardText(value) {
  return String(value ?? 'UNAVAILABLE').replaceAll('&', '&amp;').replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;').replaceAll('"', '&quot;');
}
function forwardNumber(value, digits, prefix = '', suffix = '', scale = 1) {
  return typeof value === 'number' && Number.isFinite(value) && Number.isFinite(value * scale)
    ? prefix + (value * scale).toFixed(digits) + suffix : 'Unavailable';
}
function forwardStatus(score) {
  return `${forwardText(score.status)}<br><small>Evidence: ${forwardText(score.evidence_status)}; Valuation: ${forwardText(score.valuation_status)}; Accounting: ${forwardText(score.accounting_status)}; Inference: ${forwardText(score.inference_status)}</small>`;
}
function forwardNav(score, withReturn = false) {
  let value = forwardNumber(score.paper_nav, 2, '$');
  if (withReturn) value += ` (${forwardNumber(score.cum_ret_pct, 2, '', '%')})`;
  if (!Number.isFinite(score.paper_nav) && Number.isFinite(score.last_marked_nav)) {
    value += `<br><small>Last marked only: ${forwardNumber(score.last_marked_nav, 2, '$')} (not a current valuation); basis: ${forwardText(score.last_marked_nav_basis)}</small>`;
  }
  return value;
}

'''
    '// Panel 8: Side-Asymmetric Smart Execution & Live Forward Champion Tracker\n'
    'function drawSmartAndForward() {\n'
    '  const groups = [];\n'
    '  (DATA.smart_execution || []).forEach(r => {\n'
    "    groups.push({ label: r.symbol.replace('USDT', '') + ' BUY', v1: r.buy.wallex_taker_bps, v2: r.buy.asym_router_bps, extra: `Saving: +${r.buy.saving_asym_vs_wallex_bps} bps · Passive Fill: ${r.buy.passive_buy_fill_pct}%` });\n"
    "    groups.push({ label: r.symbol.replace('USDT', '') + ' SELL', v1: r.sell.wallex_taker_bps, v2: r.sell.asym_router_bps, extra: `Saving: +${r.sell.saving_asym_vs_wallex_bps} bps · Nobitex Cheaper: ${r.sell.nobitex_cheaper_pct}%` });\n"
    '  });\n'
    "  if (groups.length) drawGroupedBars('c-smart', groups, 'Wallex Taker', 'Asym Router', '#ef4444', '#22c55e', v => v.toFixed(1) + 'bp');\n"
    '\n'
    '  const f = DATA.forward_score || {};\n'
    '  const h = DATA.operational_health || {};\n'
    "  document.getElementById('t-fwd').innerHTML = `\n"
    '    <thead><tr><th>Paper Forward Tracker (DISARMED)</th><th>Status</th><th>Forward Days</th><th>Paper NAV</th><th>Diagnostic e-process (not a validated e-value)</th><th>Cash Weight</th><th>Live NBX / WLX Spread</th><th>Watchdog Health</th></tr></thead>\n'
    '    <tbody><tr class="leader-row">\n'
    '      <td>70% BASE_13_S1_S5 (XAUT) + 30% Frozen GRU-Ignition</td>\n'
    '      <td class="acc">${forwardStatus(f)}</td>\n'
    '      <td>${forwardNumber(f.forward_days, 2)} (${forwardNumber(f.observations, 0)} snaps)</td>\n'
    '      <td>${forwardNav(f, true)}</td>\n'
    '      <td>${forwardNumber(f.e_process, 4)}</td>\n'
    '      <td>${forwardNumber(f.latest_cash_weight, 1, \'\', \'%\', 100)}</td>\n'
    '      <td>${forwardNumber(f.median_live_nobitex_spread_bps, 2)} / ${forwardNumber(f.median_live_wallex_spread_bps, 2)} bps</td>\n'
    '      <td class="${h.overall_status === \'OK\' ? \'pos\' : \'acc\'}">${h.overall_status || \'—\'} (DISARMED)</td>\n'
    '    </tr></tbody>\n'
    '  `;\n'
    '}\n'
    '\n'
    '// Panel 9: Higher-Order Momentum & 4-Part Quantitative Study\n'
    'function drawHigherOrder() {\n'
    '  const h = DATA.higher_order || {};\n'
    '  const p1a = h.part_1a_second_order_1d || {};\n'
    '  const p1b = h.part_1b_gru_ignition_second_order || {};\n'
    "  const p3 = (h.part_3_sleeve_weighting || []).filter(x => x.name.endsWith('NBX16'));\n"
    '  const p4 = h.part_4_structural_breakdown_short || [];\n'
    '  const items = [];\n'
    "  if (p1a.baseline_13) items.push({ label: '1d BASE_13', val: p1a.baseline_13.full.ann_sharpe, color: '#38bdf8', tip: `BASE_13_S1_S5\n"
    'Sharpe: ${p1a.baseline_13.full.ann_sharpe} · Bear: ${p1a.baseline_13.stress.ret_pct}%` });\n'
    "  if (p1a.ACCEL_BLEND_20) items.push({ label: '1d + 2nd-Order', val: p1a.ACCEL_BLEND_20.full.ann_sharpe, color: '#22c55e', tip: `ACCEL_BLEND_20 (v2 Candidate)\n"
    'Sharpe: ${p1a.ACCEL_BLEND_20.full.ann_sharpe} · Return: +${p1a.ACCEL_BLEND_20.full.ret_pct}% · Bear: +${p1a.ACCEL_BLEND_20.stress.ret_pct}%` });\n'
    "  if (p1b.gru_6feat_baseline) items.push({ label: 'GRU6 NBX16', val: p1b.gru_6feat_baseline.nbx16.ann_sharpe, color: '#38bdf8', tip: `GRU-Ignition 6-feat\n"
    'Sharpe: ${p1b.gru_6feat_baseline.nbx16.ann_sharpe} · Return: +${p1b.gru_6feat_baseline.nbx16.ret_pct}%` });\n'
    "  if (p1b.gru_8feat_second_order) items.push({ label: 'GRU8 + Accel', val: p1b.gru_8feat_second_order.nbx16.ann_sharpe, color: '#22c55e', tip: `GRU-Ignition 8-feat (v2 Candidate)\n"
    'Sharpe: ${p1b.gru_8feat_second_order.nbx16.ann_sharpe} · Return: +${p1b.gru_8feat_second_order.nbx16.ret_pct}% · Bear: +${p1b.gru_8feat_second_order.nbx16.stress_ret_pct}%` });\n'
    "  const st50 = p3.find(x => x.name === 'STATIC_50_50_NBX16');\n"
    "  const wfrp = p3.find(x => x.name === 'WF_INV_VOL_RP_NBX16');\n"
    "  if (st50) items.push({ label: 'Static 50/50', val: st50.full.ann_sharpe, color: '#a78bfa', tip: `Static 50/50 Shared Ledger (NBX16)\n"
    'Sharpe: ${st50.full.ann_sharpe} · MaxDD: ${st50.full.max_dd_pct}% · Bear: +${st50.stress.ret_pct}%` });\n'
    "  if (wfrp) items.push({ label: 'WF Risk-Parity', val: wfrp.full.ann_sharpe, color: '#f59e0b', tip: `Walk-Forward Inv-Vol RP (NBX16)\n"
    'Sharpe: ${wfrp.full.ann_sharpe} · Avg Slow Wt: ${(wfrp.avg_slow_weight*100).toFixed(1)}%` });\n'
    "  if (p4[0]) items.push({ label: '1d Short WLX', val: p4[0].ann_sharpe, color: '#ef4444', tip: `Structural Short 1d (Wallex Margin)\n"
    'Full: ${p4[0].ret_pct}% · Bear Stress: +${p4[0].stress_ret_pct}% · Borrow: $${p4[0].total_borrow_usdt}` });\n'
    "  if (p4[2]) items.push({ label: '1d Short Perp', val: p4[2].ann_sharpe, color: '#f59e0b', tip: `Structural Short 1d (Zero-Borrow Perp CF)\n"
    'Full: ${p4[2].ret_pct}% · Bear Stress: +${p4[2].stress_ret_pct}%` });\n'
    "  if (items.length) drawBarChart('c-ho', items, { fmt: v => v.toFixed(2), bottomPad: 74 });\n"
    '}\n'
    '\n'
    '// Panel 10: Unified v2 Champion vs v1 Champion\n'
    'function drawV2Champion() {\n'
    '  const v2 = DATA.v2_verify || {};\n'
    "  const arms = (v2.arms || []).filter(a => a.name.endsWith('NBX16'));\n"
    '  const items = arms.map(a => ({\n'
    "    label: a.name.replace('_NBX16', '').replace('V2_', ''),\n"
    '    val: a.full.ann_sharpe,\n'
    "    color: a.name.startsWith('V2_') ? '#22c55e' : a.name.startsWith('V1_') ? '#38bdf8' : '#64748b',\n"
    '    tip: `${a.name}\n'
    "NAV: $${a.full.ending_nav} (${a.full.ret_pct >= 0 ? '+' : ''}${a.full.ret_pct}%)\n"
    "Bear Stress: ${a.stress.ret_pct >= 0 ? '+' : ''}${a.stress.ret_pct}%\n"
    'Sharpe: ${a.full.ann_sharpe} · MaxDD: ${a.full.max_dd_pct}%\n'
    "Fills: ${a.fills} · Fees: $${a.fees_usdt} · vs v1: ${a.vs_v1_bps >= 0 ? '+' : ''}${a.vs_v1_bps} bps/d`,\n"
    '  }));\n'
    "  if (items.length) drawBarChart('c-v2', items, { fmt: v => v.toFixed(2), bottomPad: 82 });\n"
    '\n'
    '  const f1 = DATA.forward_score || {};\n'
    '  const f2 = DATA.v2_forward_score || {};\n'
    "  document.getElementById('t-v2').innerHTML = `\n"
    '    <thead><tr><th>Parallel Paper Forward Track (DISARMED)</th><th>Status</th><th>Days (Snaps)</th><th>Paper NAV</th><th>Diagnostic e-process (not a validated e-value)</th><th>Cash Weight</th><th>Live NBX / WLX Spread</th></tr></thead>\n'
    '    <tbody>\n'
    '      <tr>\n'
    '        <td>v1 Champion: 70% BASE_13 (XAUT) + 30% 2h GRU6</td>\n'
    '        <td class="acc">${forwardStatus(f1)}</td>\n'
    '        <td>${forwardNumber(f1.forward_days, 2)} (${forwardNumber(f1.observations, 0)})</td>\n'
    '        <td>${forwardNav(f1)}</td>\n'
    '        <td>${forwardNumber(f1.e_process, 4)}</td>\n'
    '        <td>${forwardNumber(f1.latest_cash_weight, 1, \'\', \'%\', 100)}</td>\n'
    '        <td>${forwardNumber(f1.median_live_nobitex_spread_bps, 2)} / ${forwardNumber(f1.median_live_wallex_spread_bps, 2)} bps</td>\n'
    '      </tr>\n'
    '      <tr class="leader-row">\n'
    '        <td>v2 Champion: 70% ACCEL+Metals + Joint ADMM + 30% Twin GRU11 Path-PnL (Conformal/DD)</td>\n'
    '        <td class="acc">${forwardStatus(f2)}</td>\n'
    '        <td>${forwardNumber(f2.forward_days, 2)} (${forwardNumber(f2.observations, 0)})</td>\n'
    '        <td>${forwardNav(f2)}</td>\n'
    '        <td>${forwardNumber(f2.e_process, 4)}</td>\n'
    '        <td>${forwardNumber(f2.latest_cash_weight, 1, \'\', \'%\', 100)}</td>\n'
    '        <td>${forwardNumber(f2.median_live_nobitex_spread_bps, 2)} / ${forwardNumber(f2.median_live_wallex_spread_bps, 2)} bps</td>\n'
    '      </tr>\n'
    '    </tbody>\n'
    '  `;\n'
    '}\n'
    '\n'
    '// Panel 11: Live Multi-Venue Observatory\n'
    'function drawLiveVenue() {\n'
    '  const lv = DATA.live_venue_telemetry || {};\n'
    '  const spreads = (lv.spreads || []).filter(r => r.nbx_spread_bps != null && r.wlx_spread_bps != null).slice(0, 12);\n'
    '  const groups = spreads.map(r => ({\n'
    "    label: r.symbol.replace('USDT', ''),\n"
    '    v1: r.wlx_spread_bps,\n'
    '    v2: r.nbx_spread_bps,\n'
    "    extra: `NBX vs WLX receipt-time basis: ${r.nbx_vs_wlx_basis_bps_exact != null ? r.nbx_vs_wlx_basis_bps_exact + ' bps' : 'Unavailable'}; ${r.comparison_status}`,\n"
    '  }));\n'
    '  if (groups.length) {\n'
    "    drawGroupedBars('c-live-venue', groups, 'Wallex Spread', 'Nobitex Spread', '#f59e0b', '#22c55e', v => v.toFixed(1) + 'bp');\n"
    '  }\n'
    '\n'
    "  let status = document.getElementById('live-venue-observation-status');\n"
    "  if (!status) { status = document.createElement('div'); status.id = 'live-venue-observation-status'; document.getElementById('c-live-venue').after(status); }\n"
    '  status.replaceChildren();\n'
    "  const scope = document.createElement('p');\n"
    "  scope.textContent = `Comparison as of ${lv.as_of || 'unknown'}; receipt-age limit ${lv.comparison_policy?.max_age_seconds ?? 'unknown'}s; skew limit ${lv.comparison_policy?.max_skew_seconds ?? 'unknown'}s. Quotes are observations, not executable arbitrage or verified settlement.`;\n"
    '  status.append(scope);\n'
    '  for (const row of lv.spreads || []) {\n'
    "    const line = document.createElement('p');\n"
    "    line.textContent = `${row.symbol}: ${row.comparison_status}; NBX receipt ${row.nbx_observation?.available_at ?? 'missing'}, event ${row.nbx_observation?.event_at ?? 'not supplied'} (${row.nbx_observation?.status ?? 'unknown'}); WLX receipt ${row.wlx_observation?.available_at ?? 'missing'}, event ${row.wlx_observation?.event_at ?? 'not supplied'} (${row.wlx_observation?.status ?? 'unknown'}); receipt skew ${row.receipt_skew_seconds ?? 'unknown'}s; basis ${row.nbx_vs_wlx_basis_bps_exact ?? 'unavailable'} bps (rounded to 0.01 bps).`;\n"
    '    status.append(line);\n'
    '  }\n'
    '\n'
    "  const priority = ['USDT', 'BTC', 'ETH', 'XRP', 'SOL', 'DOGE', 'ADA', 'LTC'];\n"
    '  const allPools = lv.pools || [];\n'
    '  const topPools = [\n'
    '    ...priority.map(c => allPools.find(p => p.currency === c)).filter(Boolean),\n'
    '    ...allPools.filter(p => !priority.includes(p.currency)).slice(0, 4),\n'
    '  ].slice(0, 10);\n'
    '  const pRows = topPools.map(p => `\n'
    '    <tr class="${p.currency === \'USDT\' ? \'leader-row\' : \'\'}">\n'
    '      <td>${p.currency}</td>\n'
    '      <td class="pos">+${p.apr_pct.toFixed(2)}%</td>\n'
    '      <td>${p.fill_pct.toFixed(1)}%</td>\n'
    '    </tr>\n'
    "  `).join('');\n"
    "  document.getElementById('t-live-pools').innerHTML = `\n"
    '    <thead><tr><th>Nobitex Liquidity Pool</th><th>Live APR</th><th>Filled</th></tr></thead>\n'
    '    <tbody>${pRows || \'<tr><td colspan="3" style="color:var(--muted)">No live pool snapshots yet</td></tr>\'}</tbody>\n'
    '  `;\n'
    '\n'
    '  const sh = lv.v2_shadow || {};\n'
    '  const trigCount = (sh.nobitex_margin_2x_eligible_triggers || []).length;\n'
    '  const rRows = (lv.margin_ratios || []).map(r => `\n'
    '    <tr>\n'
    '      <td>${r.symbol}</td>\n'
    '      <td class="pos">${r.long_pct.toFixed(1)}%</td>\n'
    '      <td class="neg">${r.short_pct.toFixed(1)}%</td>\n'
    '    </tr>\n'
    "  `).join('');\n"
    '  const fairCount = (lv.fair_prices || []).length;\n'
    "  document.getElementById('t-live-ratios').innerHTML = `\n"
    '    <thead><tr><th>Wallex Public Margin Ratios &amp; v2 Shadow</th><th>Long / Value</th><th>Short / Meta</th></tr></thead>\n'
    '    <tbody>\n'
    '      ${rRows || \'<tr><td colspan="3" style="color:var(--muted)">Waiting for next Wallex ratio poll</td></tr>\'}\n'
    '      <tr class="leader-row">\n'
    '        <td>v2 Shadow: Nobitex 2.0x Eligible Triggers</td>\n'
    '        <td class="acc">${trigCount}</td>\n'
    "        <td>Idle USDT APR: ${sh.live_idle_usdt_pool_apr_pct != null ? '+' + sh.live_idle_usdt_pool_apr_pct + '%' : '—'}</td>\n"
    '      </tr>\n'
    '      <tr>\n'
    '        <td>Wallex Centrifugo all@fairPrice Feed</td>\n'
    '        <td class="pos">${fairCount} pairs</td>\n'
    '        <td>DISARMED Observatory</td>\n'
    '      </tr>\n'
    '    </tbody>\n'
    '  `;\n'
    '}\n'
    '\n'
    'function drawAll() {\n'
    '  drawHistogram();\n'
    '  drawStrategies();\n'
    '  draw2x2AndFactor();\n'
    '  drawFastSleeves();\n'
    '  drawVenue();\n'
    '  drawCausal();\n'
    '  drawExpAbc();\n'
    '  drawGruIgnition();\n'
    '  drawOrthogonal();\n'
    '  drawSmartAndForward();\n'
    '  drawHigherOrder();\n'
    '  drawV2Champion();\n'
    '  drawLiveVenue();\n'
    '}\n'
    "window.addEventListener('resize', drawAll);\n"
    'drawAll();\n'
    '</script>\n'
)
