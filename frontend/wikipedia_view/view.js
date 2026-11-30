// Wikipedia (US) view for the team dashboard. Loaded before the page's main script, so it only defines
// functions; they call the page's helpers ($, css, esc, fmt, fmtWeek, monthYear, signed, ratio, table,
// segPress, tooltipStyle, alpha, MINUS) when the view opens.
//   window.INDICATORLAB_API  the Indicator Lab API (Lambda Function URL): /hot, /attention
//   window.WIKI_EDITS_API    the on-demand edit-sentiment service (src/wiki_recent_edits.py)
//   window.WIKI_TICKERS      {ticker: article title} of the US Wikipedia universe, for the search box
const WIKI_RANGE_DEFAULT = 156;          // weeks shown first: 3 years
const WIKI_RATIO_CAP = 64;               // the views chart's log axis runs 0.25x .. 64x, as on the Stock page
let wikiT = null, wikiRows = [], wikiRange = WIKI_RANGE_DEFAULT, wikiCharts = [], wikiReq = 0, wikiReady = false;

const wikiGet = (path) => fetch(window.INDICATORLAB_API + path).then(r => r.ok ? r.json() : Promise.reject(r.status));
const wikiName = (t) => (window.WIKI_TICKERS[t] || "").replace(/_/g, " ");

function renderWiki(t) {
  if (!wikiReady) setupWiki();
  loadWikiHot();
  t = (t || "").toUpperCase();
  if (t && t !== wikiT) openWiki(t);
  else if (!t) { wikiT = null; $("wikiStock").hidden = true; $("wikiTitle").textContent = "Wikipedia (US)"; }
}

function setupWiki() {
  wikiReady = true;
  $("wikiTickers").innerHTML = Object.keys(window.WIKI_TICKERS).sort()
    .map(t => `<option value="${t}">${esc(wikiName(t))}</option>`).join("");
  $("wikiSearch").onsubmit = (e) => {
    e.preventDefault();
    const t = $("wikiTicker").value.trim().toUpperCase();
    if (!window.WIKI_TICKERS[t]) { $("wikiMsg").textContent = `${t || "That"} is not one of the ${Object.keys(window.WIKI_TICKERS).length} US stocks tracked.`; return; }
    location.hash = `wiki/${t}`;
  };
  segPress($("wikiRange"), "n", wikiRange);
  $("wikiRange").onclick = (e) => {
    const b = e.target.closest("button"); if (!b) return;
    wikiRange = Number(b.dataset.n); segPress($("wikiRange"), "n", wikiRange); drawWiki();
  };
}

async function loadWikiHot() {
  try {
    const rows = await wikiGet("/hot?market=us");
    if (rows[0]) $("wikiHotSub").textContent = `Views on ${fmtWeek(rows[0].as_of.slice(0, 10))} divided by the median day of the previous 8 weeks. Select a stock to open it.`;
    table($("wikiHot"), [
      { h: "Stock", f: r => `<a class="tk" href="#wiki/${r.ticker}">${r.ticker}</a><span class="tk-name">${esc(wikiName(r.ticker))}</span>` },
      { h: "Views vs normal", num: true, f: r => ratio(r.ratio) },
      { h: "Spike", f: r => r.spike ? '<span class="flag">● spike</span>' : '<span class="muted">no</span>' },
    ], rows.map(r => ({ ...r, _href: `wiki/${r.ticker}` })), "No daily Wikipedia rows yet.");
  } catch (e) { $("wikiHot").innerHTML = `<tr><td class="muted">The API did not answer (${esc(e)}).</td></tr>`; }
}

async function openWiki(t) {
  wikiT = t;
  $("wikiTicker").value = t; $("wikiMsg").textContent = "";
  $("wikiTitle").textContent = `${t} on Wikipedia`;
  $("wikiStock").hidden = false;
  loadWikiEdits(t);
  try { wikiRows = (await wikiGet(`/attention/${t}?source=wikipedia`)).filter(r => r.week); }
  catch (e) { wikiRows = []; $("wikiMsg").textContent = `No weekly Wikipedia data for ${t} (${e}).`; }
  if (wikiT === t) drawWiki();
}

function drawWiki() {
  wikiCharts.forEach(c => c.destroy()); wikiCharts = [];
  const rows = wikiRange ? wikiRows.slice(-wikiRange) : wikiRows, labels = rows.map(r => r.week);
  if (!rows.length) return;
  const net = (r) => r.n_scored ? r.sentiment_pos - r.sentiment_neg : null;
  const clampR = (r) => r == null ? null : Math.min(WIKI_RATIO_CAP, Math.max(0.25, r));
  const maxR = Math.max(4, ...rows.map(r => r.ratio ?? 0));
  const gutter = (s) => { s.width = 56; };
  const xAxis = (show) => ({ type: "category", offset: true, grid: { display: false }, border: { color: css("--line-strong") },
    ticks: show ? { color: css("--ink-3"), maxRotation: 0, autoSkip: true, maxTicksLimit: 8, callback: (v) => monthYear(labels[v]) } : { display: false } });
  const base = (label) => ({ responsive: true, maintainAspectRatio: false, animation: false, layout: { padding: { right: 8 } },
    interaction: { mode: "index", intersect: false },
    plugins: { legend: { display: false }, tooltip: { ...tooltipStyle(), displayColors: false,
      callbacks: { title: (it) => `Week of ${fmtWeek(labels[it[0].dataIndex])}`, label } } } });

  wikiCharts.push(new Chart($("wikiViews"), { type: "line",
    data: { labels, datasets: [{ data: rows.map(r => clampR(r.ratio)), borderColor: css("--chart-white"), borderWidth: 1.25, spanGaps: true,
      pointRadius: rows.map(r => r.spike ? 4 : 0), pointBackgroundColor: css("--panel"), pointBorderColor: css("--chart-blue"), pointBorderWidth: 2,
      pointHoverRadius: 3, pointHoverBackgroundColor: css("--chart-white") }] },
    options: { ...base((it) => { const r = rows[it.dataIndex];
        return `${ratio(r.ratio)} · ${fmt(r.value)} views, median ${fmt(r.baseline)} · ${fmt(r.edits)} edits${r.spike ? " · spike" : ""}`; }),
      scales: { x: xAxis(false), y: { type: "logarithmic", min: 0.25, max: 2 ** Math.ceil(Math.log2(Math.min(WIKI_RATIO_CAP, maxR))), afterFit: gutter,
        afterBuildTicks: (s) => { s.ticks = [0.25, 0.5, 1, 2, 4, 8, 16, 32, 64].filter(v => v >= s.min && v <= s.max).map(value => ({ value })); },
        grid: { color: (g) => g.tick && g.tick.value === 1 ? css("--chart-base") : css("--line"), lineWidth: (g) => g.tick && g.tick.value === 1 ? 1.5 : 1 },
        border: { display: false }, ticks: { color: css("--ink-3"), callback: v => v + "×" } } } } }));

  wikiCharts.push(new Chart($("wikiTone"), { type: "line",
    data: { labels, datasets: [{ data: rows.map(net), borderColor: css("--chart-white"), borderWidth: 1.5, pointRadius: 0, pointHoverRadius: 3,
      pointHoverBackgroundColor: css("--chart-white"), spanGaps: false,
      fill: { target: { value: 0 }, above: alpha(css("--up"), 0.28), below: alpha(css("--down"), 0.28) } }] },
    options: { ...base((it) => { const r = rows[it.dataIndex];
        return r.n_scored ? `tone ${signed(net(r))} (${fmt(r.n_scored)} sentences)` : "no added prose"; }),
      scales: { x: xAxis(true), y: { suggestedMin: -0.5, suggestedMax: 0.5, afterFit: gutter, border: { display: false },
        grid: { color: (g) => g.tick && g.tick.value === 0 ? css("--chart-base") : css("--line") },
        ticks: { color: css("--ink-3"), maxTicksLimit: 5, callback: v => (v > 0 ? "+" : v < 0 ? MINUS : "") + Math.abs(v).toFixed(1) } } } } }));
}

async function loadWikiEdits(t) {
  const req = ++wikiReq;
  $("wikiEditsLists").hidden = true;
  $("wikiEditsMsg").textContent = `Fetching ${t}'s last 30 days of edits and scoring them with FinBERT. The first search of the day takes up to a minute.`;
  let d;
  try {
    const r = await fetch(`${window.WIKI_EDITS_API}?ticker=${encodeURIComponent(t)}`);
    d = await r.json();
    if (!r.ok) throw d.detail || r.status;
  } catch (e) {
    if (req === wikiReq) $("wikiEditsMsg").textContent = `The edit-sentiment service did not answer (${typeof e === "string" ? e : "offline"}).`;
    return;
  }
  if (req !== wikiReq) return;             // a newer search started while this one ran
  const left = d.n_reverted + d.n_reverts;
  $("wikiEditsMsg").textContent = `${fmt(d.n_edits)} edits to ${d.articles.map(a => a.replace(/_/g, " ")).join(" and ")} in the ${d.days} days to ${fmtWeek(d.as_of.slice(0, 10))}` +
    (left ? ` (${fmt(d.n_reverted)} reverted and ${fmt(d.n_reverts)} reverts left out)` : "") +
    `. ${fmt(d.n_with_text)} added prose: ${fmt(d.n_sentences)} sentences scored.`;
  wikiEditTable($("wikiPos"), d.positive, "No edit this month added text FinBERT reads as positive.");
  wikiEditTable($("wikiNeg"), d.negative, "No edit this month added text FinBERT reads as negative.");
  $("wikiEditsLists").hidden = false;
}

function wikiEditTable(el, rows, empty) {
  if (!rows.length) { el.innerHTML = `<tr><td class="muted">${empty}</td></tr>`; return; }
  el.innerHTML = '<thead><tr><th>Date</th><th class="num">Tone</th><th>What the edit added</th></tr></thead><tbody>' +
    rows.map(r => `<tr><td>${fmtWeek(r.timestamp.slice(0, 10))}<span class="sub"><a href="${esc(r.diff_url)}" target="_blank" rel="noopener">diff ↗</a></span></td>` +
      `<td class="num ${r.net >= 0 ? "up" : "down"}">${signed(r.net)}</td>` +
      `<td class="text">${esc(r.sentence)}<span class="sub">${r.n_sentences > 1 ? `strongest of ${r.n_sentences} sentences · ` : ""}summary: ${esc(r.comment || "none")}</span></td></tr>`).join("") +
    "</tbody>";
}
