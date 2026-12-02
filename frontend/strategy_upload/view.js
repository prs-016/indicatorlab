// "Compare your own strategy" on the Strategies page. A visitor's CSV of weekly net returns is parsed here,
// scored with the strategy log's own metrics and verdict rule (src/reddit/backtest_strategies.py `metrics`,
// `verdict`, MIN_WEEKS = 52), and drawn on Joshua's growth-of-$1 chart. Nothing leaves the tab and nothing is
// logged. Runs after the page's main script: it wraps his loadStrategyLog and equityStyle so the line survives
// a change of backtest run and a click on his legend.
{
  const MIN_WEEKS = 52, WEEKS_A_YEAR = 52, MAX_ROWS = 2000, MAX_BYTES = 1_000_000;
  const MAX_WEEKLY = 5;                  // a "return" above +500% a week is almost surely a percent, not a decimal
  const ID = "YOURS";
  let mine = null;                       // {name, weeks, growth, net, positions, metrics}

  function parse(text) {
    const lines = text.replace(/^﻿/, "").split(/\r?\n/).map(l => l.trim()).filter(Boolean);
    if (lines.length < 2) throw Error("The file has no data rows.");
    if (lines.length - 1 > MAX_ROWS) throw Error(`Up to ${MAX_ROWS.toLocaleString()} weeks, please.`);
    const head = lines[0].toLowerCase().split(",").map(h => h.trim().replace(/^"|"$/g, ""));
    const col = (...names) => head.findIndex(h => names.includes(h));
    const iw = col("week", "date"), ir = col("return", "net", "net_return"), ii = col("invested");
    if (iw < 0 || ir < 0) throw Error('The first row needs a "week" and a "return" column.');
    const rows = lines.slice(1).map((line, k) => {
      const c = line.split(",").map(x => x.trim().replace(/^"|"$/g, ""));
      const week = c[iw], r = Number(c[ir]);
      if (!/^\d{4}-\d{2}-\d{2}$/.test(week || "") || Number.isNaN(Date.parse(week))) throw Error(`Row ${k + 2}: "${week}" is not a YYYY-MM-DD date.`);
      if (c[ir] === "" || !Number.isFinite(r) || r <= -1) throw Error(`Row ${k + 2}: "${c[ir]}" is not a weekly return above -1.`);
      if (r > MAX_WEEKLY) throw Error(`Row ${k + 2}: ${r} looks like a percentage. Use decimals (0.012 for 1.2%).`);
      const inv = ii < 0 ? r !== 0 : ["1", "true", "yes"].includes((c[ii] || "").toLowerCase());
      return { week, r, inv };
    }).sort((a, b) => a.week.localeCompare(b.week));
    if (new Set(rows.map(x => x.week)).size !== rows.length) throw Error("Each week may appear only once.");
    return rows;
  }

  // The same numbers as metrics() and verdict() in src/reddit/backtest_strategies.py
  function score(rows) {
    const r = rows.map(x => x.r), n = r.length;
    const growth = []; let g = 1, peak = 1, dd = 0;
    for (const x of r) { g *= 1 + x; peak = Math.max(peak, g); dd = Math.min(dd, g / peak - 1); growth.push(g); }
    const mu = r.reduce((a, b) => a + b, 0) / n;
    const sd = n > 1 ? Math.sqrt(r.reduce((a, b) => a + (b - mu) ** 2, 0) / (n - 1)) : NaN;
    const inv = rows.filter(x => x.inv);
    const m = { eval_weeks: n, invested_weeks: inv.length, total_return_net: g - 1, ann_return_net: g ** (WEEKS_A_YEAR / n) - 1,
      sharpe_net: n > 1 && sd > 0 ? mu / sd * Math.sqrt(WEEKS_A_YEAR) : NaN, t_stat_net: n > 1 && sd > 0 ? mu / (sd / Math.sqrt(n)) : NaN,
      max_drawdown_net: dd, hit_rate_invested: inv.length ? inv.filter(x => x.r > 0).length / inv.length : NaN };
    m.verdict = n < MIN_WEEKS ? `INSUFFICIENT DATA (<${MIN_WEEKS} evaluation weeks)` : !inv.length ? "FAILED (never traded)"
      : m.sharpe_net >= 0.5 && Math.abs(m.t_stat_net) >= 2 && m.t_stat_net > 0 ? "PROMISING (needs out-of-sample check)"
      : m.sharpe_net > 0 ? "WEAK" : "FAILED";
    return { growth, net: r, positions: rows.map(x => x.inv ? "invested" : "in cash"), metrics: m };
  }

  function showResult() {
    $("suResultWrap").hidden = !mine;
    if (!mine) return;
    const m = mine.metrics, pct = (x) => Number.isFinite(x) ? (x * 100).toFixed(1) + "%" : "n/a";
    $("suResult").innerHTML = "<thead><tr>" + ["Strategy", "Period", "Weeks (inv.)", "Total net", "Ann. net", "Sharpe", "t", "Max DD", "Hit rate", "Verdict"]
      .map((h, i) => `<th class="${i >= 2 && i <= 8 ? "num" : ""}">${h}</th>`).join("") + "</tr></thead><tbody><tr>" +
      `<td><i class="sw sw-yours"></i> ${esc(mine.name)} <span class="muted">(yours, not logged)</span></td>` +
      `<td class="muted">${mine.weeks[0]} → ${mine.weeks[mine.weeks.length - 1]}</td>` +
      `<td class="num">${fmt(m.eval_weeks)} (${fmt(m.invested_weeks)})</td><td class="num">${dir(m.total_return_net, pct(m.total_return_net))}</td>` +
      `<td class="num">${dir(m.ann_return_net, pct(m.ann_return_net))}</td><td class="num">${fmt(m.sharpe_net, 2)}</td><td class="num">${fmt(m.t_stat_net, 2)}</td>` +
      `<td class="num">${pct(m.max_drawdown_net)}</td><td class="num">${pct(m.hit_rate_invested)}</td><td>${verdictPill(m.verdict)}</td></tr></tbody>`;
  }

  // Put the uploaded line on Joshua's chart, widening its weeks to the union when the upload covers others
  function draw() {
    if (!equityChart) return;
    const ds = equityChart.data.datasets.filter(d => d._id !== ID);
    if (mine) {
      const s = { name: mine.name, weeks: mine.weeks, growth: mine.growth, net: mine.net, positions: mine.positions };
      ds.push({ label: `Yours: ${mine.name}`, ...equityStyle(ID), borderCapStyle: "round", borderJoinStyle: "round", pointRadius: 0, pointHoverRadius: 4,
        pointHoverBorderColor: css("--panel"), pointHoverBorderWidth: 2, spanGaps: true, _id: ID, _s: s,
        _m: Object.fromEntries(mine.weeks.map((w, i) => [w, i])) });
    }
    const weeks = [...new Set(ds.flatMap(d => d._s.weeks))].sort();
    ds.forEach(d => { d.data = weeks.map(w => d._m[w] == null ? null : d._s.growth[d._m[w]]); });
    equityChart.data.labels = weeks;
    equityChart.data.datasets = ds;
    equityChart.update("none");
    $("equityLegend").querySelector(".su-key")?.remove();
    if (mine) $("equityLegend").insertAdjacentHTML("beforeend", `<span class="key su-key"><i class="sw sw-yours"></i>Yours: ${esc(mine.name)}</span>`);
  }

  const baseStyle = equityStyle;
  equityStyle = (id) => id === ID ? { borderColor: css("--brass"), borderWidth: 2.5, borderDash: [], order: 0 } : baseStyle(id);
  const baseLoad = loadStrategyLog;
  loadStrategyLog = async (...a) => { await baseLoad(...a); draw(); };
  const baseKeys = renderEquityKeys;
  renderEquityKeys = (run) => { baseKeys(run); if (mine) draw(); };

  $("suFile").onchange = async (e) => {
    const f = e.target.files[0]; e.target.value = "";
    if (!f) return;
    try {
      if (f.size > MAX_BYTES) throw Error("The file is over 1 MB.");
      const rows = parse(await f.text());
      mine = { name: f.name.replace(/\.csv$/i, "").slice(0, 40), weeks: rows.map(x => x.week), ...score(rows) };
      $("suMsg").textContent = `${rows.length} weeks loaded.`;
    } catch (err) { mine = null; $("suMsg").textContent = err.message; }
    $("suRemove").hidden = !mine;
    showResult(); draw();
  };
  $("suRemove").onclick = () => { mine = null; $("suRemove").hidden = true; $("suMsg").textContent = "Removed."; showResult(); draw(); };

  // The example is the logged equal-weight benchmark's weekly returns, so it lands exactly on the dashed line
  $("suTemplate").onclick = (e) => {
    e.preventDefault();
    const b = equityChart?.data.datasets.find(d => d._id === "B0")?._s;
    const body = b ? b.weeks.map((w, i) => `${w},${b.net[i]}`).join("\n") : "2023-01-30,0.012\n2023-02-06,-0.004";
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([`week,return\n${body}\n`], { type: "text/csv" }));
    a.download = "example_strategy.csv"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
}
