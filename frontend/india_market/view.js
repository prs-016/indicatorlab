// India versions of the dashboard's pages, shown while the URL has ?market=in: Home, This week, Spikes,
// Strategies and Data status, laid out like Joshua's Hong Kong pages. They read api/in/*.json (written by
// src/india_dashboard_snapshot.py when the site is staged) and live NSE quotes from the API's /live/india.
// Stock opens the any-stock search for an India stock (#stock/in/{TICKER}), which has its two years of data.
// The Market bar and the router hook (frontend/wikipedia_view) decide when these pages show; this script only
// defines functions and is loaded before the page's main script, so the first route() can call indiaRoute.
const IN_VIEWS = ["home", "now", "spikes", "strategies", "data"];
const IN_DEFAULT_STOCK = "RELIANCE";
const IN_HOME_ROWS = 8;                  // stocks on the Home page's "most viewed against normal" list
const IN_LIVE_MAX_AGE_MS = 60 * 1000;    // reuse a /live/india answer for a minute
const IN_LIVE_WAIT_MS = 4000;            // a page waits this long for quotes (a cold API is slower), then draws without
const inFiles = {};
let inReq = 0, inLiveAt = 0, inLiveP = null, inView = null;

const inEsc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const inNum = (v, d = 0) => v == null ? "—" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: d });
const inPct = (v, d = 1) => v == null ? "—" : `${v > 0 ? "+" : ""}${inNum(v * 100, d)}%`;
const inRatio = (v) => v == null ? "—" : `${inNum(v, 2)}×`;
const inWeek = (w) => new Date(w + "T00:00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const inStock = (t, name) => `<a href="#stock/in/${encodeURIComponent(t)}"><b>${inEsc(name || t)}</b><span class="sub">${inEsc(t)}</span></a>`;
const inStat = (v, label) => `<div class="in-stat"><strong>${inEsc(v)}</strong><span>${inEsc(label)}</span></div>`;
const inHead = (title, lede) => `<div class="page-head"><div><h1>${title}</h1><p class="lede">${lede}</p></div></div>`;
const inTable = (heads, rows) => `<div class="in-scroll"><table><thead><tr>${heads.map(h => `<th${h.startsWith(" ") ? ' class="num"' : ""}>${inEsc(h.trim())}</th>`).join("")}</tr></thead>
  <tbody>${rows.join("") || `<tr><td colspan="${heads.length}" class="in-empty">Nothing to show yet.</td></tr>`}</tbody></table></div>`;
const inViews = (r) => r.views == null ? `<span class="muted">No article</span>`
  : `<span class="${r.spike ? "in-flag" : ""}">${inNum(r.views)} <span class="sub">${inRatio(r.ratio)} normal${r.spike ? " · SPIKE" : ""}</span></span>`;

function inGet(name) {
  inFiles[name] ||= fetch(`api/in/${name}.json`, { cache: "no-store" })
    .then(r => r.ok ? r.json() : Promise.reject(new Error(`api/in/${name}.json answered ${r.status}`)))
    .catch(e => { delete inFiles[name]; throw e; });
  return inFiles[name];
}

// {open, quotes: {TICKER: quote}} from the API, or null when it can't be reached (the pages still draw)
function inLive() {
  if (!inLiveP || Date.now() - inLiveAt > IN_LIVE_MAX_AGE_MS) {
    inLiveAt = Date.now();
    inLiveP = fetch(`${window.INDICATORLAB_API}/live/india`).then(r => r.ok ? r.json() : null)
      .then(d => d && { open: d.open, quotes: Object.fromEntries((d.quotes || []).map(q => [q.symbol.replace(/\.NS$/, ""), q])) })
      .catch(() => null);
  }
  return Promise.race([inLiveP, new Promise(done => setTimeout(() => done(null), IN_LIVE_WAIT_MS))]);
}
const inLiveCount = (live) => live ? Object.keys(live.quotes).length : 0;
const inLiveNote = (live) => !live ? "Live NSE quotes are unavailable right now."
  : inLiveCount(live) ? `NSE quotes from Jamal's live collector${live.open ? ", market open" : ", last trade of the session"}.`
  : "No NSE quotes yet: the collector runs during market hours, 09:15–15:30 IST.";
function inPrice(q) {
  if (!q) return [`<td class="num muted">—</td>`, `<td class="num muted">—</td>`];
  const cls = q.change_pct > 0 ? "in-up" : q.change_pct < 0 ? "in-down" : "";
  return [`<td class="num">₹${inNum(q.price, 2)}</td>`, `<td class="num ${cls}">${q.change_pct == null ? "—" : inPct(q.change_pct / 100, 2)}</td>`];
}

// ---------------------------------------------------------------- router entry points
function indiaRoute() {
  const root = document.getElementById("in-dashboard");
  if (!root) return false;
  const view = IN_VIEWS.includes(location.hash.replace(/^#/, "").split("/")[0]) ? location.hash.replace(/^#/, "").split("/")[0] : "home";
  document.body.dataset.market = "in";
  document.body.dataset.view = view;
  document.querySelectorAll(".topnav a").forEach(a => a.dataset.view === view ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (view !== inView) window.scrollTo(0, 0);
  inView = view;
  root.hidden = false;
  root.innerHTML = '<p class="in-empty" role="status">Loading India data…</p>';
  const req = ++inReq;
  const need = { home: ["now", "spikes", "strategies"], now: ["now"], spikes: ["spikes"], strategies: ["strategies"], data: ["status", "now"] }[view];
  Promise.all([...need.map(inGet), inLive()]).then(got => {
    if (req !== inReq) return;
    const files = Object.fromEntries(need.map((n, i) => [n, got[i]])), live = got[need.length];
    root.innerHTML = { home: inHome, now: inNow, spikes: inSpikes, strategies: inStrategies, data: inData }[view](files, live);
    const find = document.getElementById("inFind");
    if (find) find.oninput = () => root.querySelectorAll("[data-in-find]").forEach(tr => { tr.hidden = !tr.dataset.inFind.includes(find.value.trim().toLowerCase()); });
  }).catch(e => {
    if (req === inReq) root.innerHTML = `${inHead("India data unavailable", "")}<p class="in-banner" role="alert">${inEsc(e.message)}</p>`;
  });
  return true;
}

function indiaLeave() {
  const root = document.getElementById("in-dashboard");
  if (root) root.hidden = true;
  inReq++;
  inView = null;
  if (document.body.dataset.market === "in") document.body.dataset.market = "us";
}

// ---------------------------------------------------------------- pages
const inByRatio = (rows) => [...rows].sort((a, b) => (b.ratio ?? -1) - (a.ratio ?? -1));

function inBoardRows(rows, live, weeks) {
  return rows.map(r => `<tr data-in-find="${inEsc(`${r.ticker} ${r.name}`.toLowerCase())}"><td>${inStock(r.ticker, r.name)}</td>
    ${inPrice(live?.quotes[r.ticker]).join("")}<td>${inViews(r)}</td>
    ${weeks ? r.weeks.map(w => `<td class="num${w.spike ? " in-flag" : ""}">${inRatio(w.ratio)}</td>`).join("") : ""}</tr>`);
}

function inHome({ now, spikes, strategies }, live) {
  const kept = strategies.rows.filter(r => r.sharpe != null).length;
  return `<div class="in-hero"><span class="in-chip">INDIA · NIFTY 100</span><h1>A closer look at<br>Indian stocks.</h1>
    <p>Follow NSE prices, see when Wikipedia attention rises above normal, and compare the India strategy research.</p>
    <div class="controls"><a class="button primary" href="#now">Explore this week →</a><a class="button" href="#stock/in/${IN_DEFAULT_STOCK}">Open a stock</a></div></div>
    <div class="in-stats">${inStat(now.tracked, "NIFTY 100 stocks tracked")}${inStat(inLiveCount(live), "Live NSE quotes")}
      ${inStat(now.with_attention, "Stocks with a Wikipedia article")}${inStat(spikes.weekly.length, `Weekly spikes since ${inWeek(now.weeks[0] || now.as_of)}`)}</div>
    <div class="in-banner">${inEsc(inLiveNote(live))}</div>
    <div class="in-method">
      <div class="panel"><h2>Follow the market</h2><p>NSE prices in rupees from Jamal's collector, refreshed through each trading session.</p></div>
      <div class="panel"><h2>Read the attention</h2><p>English Wikipedia views over the last seven days, against each article's normal week: the same spike rule as the US pages.</p></div>
      <div class="panel"><h2>Inspect the research</h2><p>Jamal's ten India strategies: ${kept} backtested (PROVISIONAL), with rank IC, Sharpe and return against the Nifty 50.</p></div></div>
    <section class="panel"><div class="panel-head"><h2>Most viewed against normal</h2><a href="#now">All ${now.tracked} stocks →</a></div>
      ${inTable(["Company", " NSE price", " Change", "Wikipedia views, last 7 days"], inBoardRows(inByRatio(now.rows).slice(0, IN_HOME_ROWS), live, false))}</section>`;
}

function inNow({ now }, live) {
  return inHead("This week · India", `English Wikipedia views over the seven days to ${inEsc(now.as_of)}, against each article's normal week, and the full weeks since ${inEsc(now.weeks[0] || "")} (spikes in orange).`) +
    `<div class="in-banner">${inEsc(inLiveNote(live))}</div>
    <section class="panel"><div class="toolbar"><h2>NIFTY 100 stocks <span class="in-chip">${now.tracked}</span></h2>
      <label class="controls">Find a stock <input id="inFind" type="search" placeholder="Name or NSE symbol"></label></div>
      ${inTable(["Company", " NSE price", " Change", "Wikipedia views, last 7 days", ...now.weeks.map(w => ` ${inWeek(w)}`)], inBoardRows(inByRatio(now.rows), live, true))}
      <p class="in-note">Dated columns are full weeks (Monday to Sunday), views against normal (× the 8-week baseline). Stocks without an English article show no views. Open a stock for two years of weekly views, its Hindi article and Reddit.</p></section>`;
}

function inSpikes({ spikes }) {
  const rule = spikes.rule;
  const rows = (list) => list.map(r => `<tr><td>${inEsc(r.period)}</td><td>${inStock(r.ticker, r.name)}</td><td class="num">${inNum(r.views)}</td>
    <td class="num">${inNum(r.baseline)}</td><td class="num in-flag">${inRatio(r.ratio)}</td></tr>`);
  return inHead("Spikes · India", `Weeks when a stock's English Wikipedia views reached ${rule.ratio}× its normal week (the median of the previous ${rule.baseline_weeks}), the same rule as the US pages. Attention is a signal to look closer, not a trade.`) +
    `<section class="panel"><div class="panel-head"><h2>${spikes.weekly.length} weekly spikes</h2></div>
      ${inTable(["Week of", "Company", " Views", " Normal week", " Against normal"], rows(spikes.weekly))}</section>
    <section class="panel"><div class="panel-head"><h2>Flagged in the last 7 days</h2></div>
      ${inTable(["Period", "Company", " Views", " Normal week", " Against normal"], rows(spikes.current))}</section>`;
}

function inStrategies({ strategies: s }) {
  const b = s.benchmark;
  const rows = s.rows.map(r => `<tr><td><b>${inEsc(r.id.replaceAll("_", " "))}</b><span class="sub">${inEsc(r.what)}</span></td>
    <td title="${inEsc(r.status)}">${/PROVISIONAL/.test(r.status) ? "Provisional" : "Not evaluable"}</td><td class="num">${inNum(r.ic, 4)}</td><td class="num">${inNum(r.sharpe, 2)}</td><td class="num">${inPct(r.net_return)}</td>
    <td class="num ${r.vs_benchmark_pp > 0 ? "in-up" : r.vs_benchmark_pp < 0 ? "in-down" : ""}">${r.vs_benchmark_pp == null ? "—" : `${r.vs_benchmark_pp > 0 ? "+" : ""}${inNum(r.vs_benchmark_pp, 1)} pts`}</td>
    <td class="${/^Keep/.test(r.recommendation) ? "" : "in-flag"}">${inEsc(r.recommendation)}</td></tr>`);
  rows.push(`<tr class="in-bench"><td>${inEsc(b.name)}, buy and hold</td><td>Benchmark</td><td class="num">—</td><td class="num">${inNum(b.sharpe, 2)}</td><td class="num">${inPct(b.net_return)}</td><td class="num">—</td><td></td></tr>`);
  return inHead("Strategies · India", "Jamal's ten India strategies. Saved research results, displayed without running or changing any strategy.") +
    `<div class="in-banner">PROVISIONAL results: final PM decisions are pending, and the recommendations are research priorities, not decisions. ${inEsc(s.setup)}</div>
    <section class="panel in-strats"><div class="panel-head"><h2>Strategy results</h2><span class="in-chip">EIGHT-STOCK BASELINE</span></div>
      ${inTable(["Strategy and what it does", "Status", " Rank IC", " Net Sharpe", " Net return", " vs Nifty 50", "Research recommendation"], rows)}
      <p class="in-note">Sharpe: daily net returns, annualized. Net return: cumulative over the test, after costs. Evidence reviewed ${inEsc(s.reviewed.slice(0, 10))} · ${inEsc(s.source)}.</p></section>`;
}

function inData({ status, now }, live) {
  const rows = status.sources.map(x => `<tr><td><b>${inEsc(x.name)}</b></td><td>${inEsc(x.table)}</td><td class="num">${x.stocks == null ? "—" : inNum(x.stocks)}</td><td>${inEsc(x.through || "—")}</td></tr>`);
  return inHead("Data status · India", `What the India pages are built from. Built ${inEsc(status.built_at.replace("T", " ").slice(0, 16))} UTC; live quotes are read when a page opens.`) +
    `<div class="in-stats">${inStat(status.tracked, "NIFTY 100 stocks tracked")}${inStat(now.with_attention, "With a Wikipedia article")}
      ${inStat(inLiveCount(live), live?.open ? "Live quotes · market open" : "Live quotes · market closed")}${inStat(now.weeks.length, "Full weeks since the research cutoff")}</div>
    <section class="panel"><div class="panel-head"><h2>Sources</h2></div>${inTable(["Source", "Where", " Stocks", "Through"], rows)}
      <p class="in-note">India has no Reddit rows in the shared tables, so these pages use Wikipedia and prices only, like Hong Kong's.</p></section>`;
}
