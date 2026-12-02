// Wikipedia view for the team dashboard, with US, India and Hong Kong tabs (#wiki, #wiki/in, #wiki/hk),
// switched by the page's Market bar (wikiMarketBar below, which runs the bar on every page).
// The US tab has the stored research weeks (#wiki/{TICKER}); India and Hong Kong list the daily job's
// "most viewed against normal" and open a stock in the any-stock search, which draws its English and
// Hindi or Chinese article views. Loaded before the page's main script, so it only defines functions; they
// call the page's helpers ($, css, esc, fmt, fmtWeek, monthYear, signed, ratio, table, segPress,
// tooltipStyle, alpha, MINUS) when the view opens.
//   window.LOOKUP_STOCKS     the search's stock list [{t, m, n}], for India and Hong Kong names
//   window.INDICATORLAB_API  the Indicator Lab API (Lambda Function URL): /hot, /attention
//   window.WIKI_EDITS_API    the on-demand edit-sentiment service (src/wiki_recent_edits.py)
//   window.WIKI_TICKERS      {ticker: article title} of the US Wikipedia universe, for the search box
const WIKI_RANGE_DEFAULT = 156;          // weeks shown first: 3 years
const WIKI_RATIO_CAP = 64;               // the views chart's log axis runs 0.25x .. 64x, as on the Stock page
const WIKI_MARKETS = {   // tab -> /hot?market= value and the page's lede
  us: { api: "us", lede: "Views of each stock's Wikipedia article against its own normal week, and the tone of the text editors add to it. Search a stock to score its last month of edits." },
  in: { api: "india", lede: "NIFTY 100 companies' English Wikipedia articles, yesterday against their normal day. Open a stock to see two years of weekly views, with its Hindi article." },
  hk: { api: "hk", lede: "Hang Seng companies' Wikipedia articles, yesterday against their normal day. Open a stock to see two years of weekly views, with its Chinese article." },
};
let wikiT = null, wikiRows = [], wikiRange = WIKI_RANGE_DEFAULT, wikiCharts = [], wikiReq = 0, wikiReady = false;
let wikiMarket = null, wikiHotReq = 0;

const wikiGet = (path) => fetch(window.INDICATORLAB_API + path).then(r => r.ok ? r.json() : Promise.reject(r.status));
const wikiName = (t) => (window.WIKI_TICKERS[t] || "").replace(/_/g, " ");

// The page's Market bar (US, India, Hong Kong) switches the market of the page you are on. The market is the
// URL's ?market= (none: US; hk: Joshua's Hong Kong pages, his hk-market.js; in: our India pages,
// frontend/india_market). Those modules draw the main pages (Home, This week, Spikes, Strategies, Data status;
// Stock for HK, while India's Stock is the any-stock search at #stock/in/...). Our other pages have no market
// mode: Wikipedia shows the market as its tab, a searched stock as its own market, About and India history none.
// A capture listener runs before his US/HK click handlers and stops the click, and wikiMarketRoute (called
// first by the router) keeps the URL and the page in step, so every nav link works from every market.
const WIKI_BAR_TABS = ["us", "in", "hk"];
const WIKI_MAIN_VIEWS = ["", "home", "now", "stock", "spikes", "strategies", "data"];   // pages with a market mode
const WIKI_LOOKUP_HASH = /^#stock\/(us|in|hk)\//i;                                     // the any-stock search
const WIKI_IN_STOCK = "#stock/in/RELIANCE";                                            // India's Stock page
const wikiUrlMarket = () => ({ hk: "hk", in: "in" })[new URLSearchParams(location.search).get("market")] || "us";
const wikiHkOn = () => !!window.HKDashboard?.active();
const wikiView = () => location.hash.replace(/^#/, "").split("/")[0];
const wikiMain = () => WIKI_MAIN_VIEWS.includes(wikiView()) && !WIKI_LOOKUP_HASH.test(location.hash);
const wikiBarButtons = () => [...document.querySelectorAll('.context .seg[aria-label="Market"] button')];

// Open `hash` in market `m`. His HK module follows ?market=hk through his own popstate handler (it redraws
// when HK turns on or off); otherwise the router runs here. `replace` when the navigation is already in history.
function wikiGo(m, hash, replace = false) {
  const url = new URL(location.href);
  if (m === "us") url.searchParams.delete("market"); else url.searchParams.set("market", m);
  url.hash = hash;
  if (url.href === location.href) return;
  const hkBefore = wikiHkOn();
  wikiLastMarket = m;                      // so the Back/Forward listener below doesn't route a second time
  history[replace ? "replaceState" : "pushState"](null, "", url);
  window.dispatchEvent(new PopStateEvent("popstate"));
  if (wikiHkOn() === hkBefore) window.route();
  wikiMarketBar();
}

// The market the current page shows (a Wikipedia tab, a searched stock's market, India history's India, or the
// main pages' mode), or null for a page without one (About)
function wikiPageMarket() {
  const [v0, t] = location.hash.replace(/^#/, "").split("/");
  const lk = location.hash.match(WIKI_LOOKUP_HASH);
  if (v0 === "wiki") return WIKI_BAR_TABS.includes(t) ? t : "us";
  if (lk) return lk[1].toLowerCase();
  if (v0 === "india-history") return "in";
  return wikiMain() ? wikiUrlMarket() : null;
}
// The market last chosen or shown: a main page opened from another page keeps it (Wikipedia's India tab ->
// Spikes opens India's Spikes)
let wikiSticky = wikiUrlMarket();

function wikiMarketPick(m) {
  wikiSticky = m;
  const v0 = wikiView();
  if (v0 === "wiki") return wikiGo("us", m === "us" ? "#wiki" : `#wiki/${m}`);
  if (v0 === "stock" || WIKI_LOOKUP_HASH.test(location.hash))      // tickers differ by market: each one's default
    return m === "in" ? wikiGo("us", WIKI_IN_STOCK) : wikiGo(m, "#stock");
  wikiGo(m, wikiMain() ? location.hash || "#home" : "#home");
}

// Router hook, before anything else draws: true when it has handled the route (drawn India, or moved the URL
// and re-routed). In a market mode, Wikipedia opens that market's tab and other pages leave the mode.
function wikiMarketRoute() {
  const handled = wikiMarketRouteFor(wikiUrlMarket(), wikiView());
  wikiSticky = wikiPageMarket() || wikiSticky;
  return handled;
}

function wikiMarketRouteFor(m, v0) {
  if (m === "us" && wikiSticky !== "us" && wikiMain()) { wikiGo(wikiSticky, location.hash || "#home", true); return true; }
  if (m !== "in") window.indiaLeave?.();
  if (m === "us") return false;
  if (v0 === "wiki" && !location.hash.split("/")[1]) { wikiGo("us", `#wiki/${m}`, true); return true; }
  if (m === "in" && v0 === "stock" && !WIKI_LOOKUP_HASH.test(location.hash)) { wikiGo("us", WIKI_IN_STOCK, true); return true; }
  if (!wikiMain()) { wikiGo("us", location.hash, true); return true; }
  if (m === "in") return window.indiaRoute ? window.indiaRoute() : (wikiGo("us", "#wiki/in", true), true);
  return false;                                                        // HK: his module draws it
}

function wikiMarketBar() {
  const btns = wikiBarButtons();
  if (btns.length !== WIKI_BAR_TABS.length) return;
  const shown = wikiPageMarket() || wikiSticky;
  btns.forEach((b, i) => {
    b.disabled = false;
    b.removeAttribute("title");
    b.setAttribute("aria-pressed", String(WIKI_BAR_TABS[i] === shown));
  });
}

window.addEventListener("hashchange", wikiMarketBar);
// Back/Forward across ?market=in: his handler only redraws when HK turns on or off
let wikiLastMarket = wikiUrlMarket();
window.addEventListener("popstate", () => {
  const m = wikiUrlMarket();
  if ((m === "in") !== (wikiLastMarket === "in") && !wikiHkOn()) window.route();
  wikiLastMarket = m;
  wikiMarketBar();
});
window.addEventListener("DOMContentLoaded", () => {
  const seg = document.querySelector('.context .seg[aria-label="Market"]');
  seg?.addEventListener("click", (e) => {
    const i = wikiBarButtons().indexOf(e.target.closest("button"));
    if (i < 0) return;
    e.stopPropagation();
    wikiMarketPick(WIKI_BAR_TABS[i]);
  }, true);
  wikiMarketBar();
});

// Name of a stock on the India or Hong Kong tab ("0700.HK" -> "Tencent"), from the search's stock list

const wikiOtherName = (m, ticker) => ((window.LOOKUP_STOCKS || [])
  .find(s => s.m === m && s.t === ticker.replace(/\.(HK|NS)$/, "")) || {}).n || "";

function renderWiki(t) {
  if (!wikiReady) setupWiki();
  const tab = WIKI_MARKETS[t] ? t : "us";          // #wiki and #wiki/{TICKER} are the US tab
  if (tab !== wikiMarket) {
    wikiMarket = tab;
    $("wikiLede").textContent = WIKI_MARKETS[tab].lede;
    $("wikiSearch").hidden = tab !== "us"; $("wikiOtherNote").hidden = tab === "us"; $("wikiMsg").textContent = "";
  }
  wikiMarketBar();
  loadWikiHot();
  const tk = tab === "us" && t && !WIKI_MARKETS[t] ? t.toUpperCase() : "";
  if (tk && tk !== wikiT) openWiki(tk);
  else if (!tk) { wikiT = null; $("wikiStock").hidden = true; $("wikiTitle").textContent = "Wikipedia"; }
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
  const m = wikiMarket, req = ++wikiHotReq;
  // US rows open the research chart below; India and Hong Kong rows open the any-stock search
  const href = (r) => m === "us" ? `wiki/${r.ticker}` : `stock/${m}/${r.ticker.replace(/\.(HK|NS)$/, "")}`;
  const name = (r) => m === "us" ? wikiName(r.ticker) : wikiOtherName(m, r.ticker);
  try {
    const rows = await wikiGet(`/hot?market=${WIKI_MARKETS[m].api}`);
    if (req !== wikiHotReq) return;                  // another tab was opened meanwhile
    $("wikiHotSub").textContent = rows[0]
      ? `Views on ${fmtWeek(rows[0].as_of.slice(0, 10))} divided by the median day of the previous 8 weeks. Select a stock to open it.`
      : "Yesterday's article views divided by the median day of the previous 8 weeks.";
    table($("wikiHot"), [
      { h: "Stock", f: r => `<a class="tk" href="#${href(r)}">${esc(r.ticker.replace(/\.(HK|NS)$/, ""))}</a><span class="tk-name">${esc(name(r))}</span>` },
      { h: "Views vs normal", num: true, f: r => ratio(r.ratio) },
      { h: "Spike", f: r => r.spike ? '<span class="flag">● spike</span>' : '<span class="muted">no</span>' },
    ], rows.map(r => ({ ...r, _href: href(r) })), "No daily Wikipedia rows for this market yet.");
  } catch (e) { if (req === wikiHotReq) $("wikiHot").innerHTML = `<tr><td class="muted">The API did not answer (${esc(e)}).</td></tr>`; }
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
