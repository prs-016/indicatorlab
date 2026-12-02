<!-- ============================================================
     👋 HUMAN-READ SECTION — read this yourself first. Delete this
     whole block (down to the divider) once you're done, or leave
     it — agents will just skip past an HTML comment either way.
     ============================================================ -->

# For DS3 Students: What Is AGENTS.md and Why Does This Repo Have One?

## The problem it solves

Every AI coding tool invented its own file for "here's context about my
project, please read this first": Cursor uses `.cursorrules`, Claude Code
uses `CLAUDE.md`, GitHub Copilot uses `.github/copilot-instructions.md`,
and so on. If you used more than one tool, you had to write the same
instructions multiple times in multiple formats.

**`AGENTS.md`** is the fix: a single, open, cross-tool standard — think of
it as **a README, but written for an AI agent instead of a human**. It was
put together by the teams behind OpenAI Codex, Cursor, Google, and others
specifically so you write your project instructions *once* and every
major coding agent (Claude Code, Cursor, Codex, Copilot, and more) reads
the same file. As of writing, tens of thousands of repos use it and
~20+ tools support it natively.

## What it's for

When an agent opens your repo, it has no idea:
- what the project actually does or who it's for
- how to install dependencies and run things
- where "real" code lives vs. scratch/exploration code
- how your team runs tests
- what conventions you follow (style, structure, docstrings...)
- what it should *never* do (touch `main` directly, commit secrets, etc.)

`AGENTS.md` answers all of that up front, once, so you don't have to
re-explain your project in every single chat with every tool. The agent
auto-discovers it just by being in the repo — you don't have to `@`
mention it (though you still can, to be explicit).

## Why DS3 wants you comfortable with this

- **It's now industry standard.** Understanding how to write good agent
  instructions — clear, specific, scoped, not overly long — is a real
  skill you'll use at any internship or job that touches AI tooling.
- **It's portable.** Whatever tool you or a future teammate prefers
  (Claude Code, Cursor, Codex, Copilot...), the same file works. You're
  not locked into one assistant.
- **It documents your project for humans too.** A well-written AGENTS.md
  is often just as useful for a new teammate joining the project as it is
  for an AI agent.
- **It's the difference between "the agent guesses" and "the agent
  knows."** Vague instructions produce vague/wrong help. Specific ones —
  "run `pytest` from the repo root," not "run tests" — get you working
  code the first time.

## Keep it alive — this is not a one-time setup step

A stale AGENTS.md is worse than none at all: it actively lies to the next
person (or agent) who trusts it. Every teammate on this project — and
every agent they work with — reads the *same* file, so it has to stay
accurate as the project actually changes.

**The rule: any time an agent (or you) adds a feature, changes how
something is run/tested, changes the structure, or adds a new
dependency/convention, AGENTS.md gets updated in the same PR.** Not
"eventually," not "someone else's job" — the same change that made the
file outdated is responsible for fixing it. See the instruction to this
effect in the template below; don't delete it.

## AGENTS.md vs. the `ds3-code-review` skill

These are two different things and both matter:
- **`AGENTS.md`** = standing context about *this whole project* (what it
  is, how to run it, conventions). The agent reads it automatically for
  *any* task in this repo.
- **`SKILL.md` files** (like `ds3-code-review`) = instructions for one
  *specific task* — in this case, running a strict read-only code review.
  You (or the agent) reach for it only when that specific job comes up.

A good mental model: AGENTS.md is "everything you need to know to work in
this repo," a skill is "here's exactly how to do this one thing well."

## How to fill this out (do this now)

This file is a **template**. Go through every `[bracketed placeholder]`
below and replace it with real info about your specific project — nobody
else can fill this in for you, since every DS3 project is different. Keep
the sections short and factual; don't write paragraphs the agent doesn't
need. If a command doesn't work, the agent will trust it and waste time —
so actually run each command yourself before writing it down.

Where this file goes: **the repo root**, named exactly `AGENTS.md`. If
your project ever splits into clearly separate sub-projects (e.g. a
`frontend/` and a `models/` pipeline that are basically unrelated), you
can also drop an additional `AGENTS.md` inside a subfolder — the agent
uses the one closest to the file it's working on.

Nothing tool-specific to install — Claude Code, Cursor, and Codex all
read `AGENTS.md` at the repo root automatically, no setup needed. (Claude
Code will also read a `CLAUDE.md` if present, and Cursor also honors
`.cursor/rules/` — but for a shared team repo, put the real content here
so it works everywhere, and keep the others as thin pointers to this file
if you need tool-specific extras.)

<!-- ============================================================
     TEMPLATE STARTS HERE — this is what the agent actually reads.
     Replace every [bracketed] placeholder below.
     ============================================================ -->


# AGENTS.md

## Project overview

Indicator Lab (DS3, UC San Diego): weekly attention data (Wikipedia page views and edits, Reddit
chatter and sentiment, search-trend alternatives) for US stocks, tested as trading signals, built so
Indian and Hong Kong stocks can be added as a config change. For the DS3 team and mentors.

**Status:** active development (Week 2)
**Primary language(s)/framework(s):** Python 3.11+, pandas, numpy, requests, yfinance, FastAPI, pytest

## Repo structure

```
.
├── README.md
├── config.yaml        # markets, stocks, subreddits, Wikipedia titles, spike rule, holdout, splits
├── config/            # title maps: us_sp500_wiki_titles.csv, hk_wiki_titles.csv (Jack), india_wiki_titles.csv + india_wiki_mapping_ledger.json (Jamal)
├── requirements-api.txt  # slim deps for the two AWS images below (no torch)
├── requirements-analyze.txt  # search worker image: torch, FinBERT, yfinance, google-genai
├── infra/             # AWS: shared/ + reddit/ + dashboard/ (Joshua); api/ + wikipedia/ + analyze/ Dockerfiles (James)
├── .env.example
├── requirements.txt
├── pytest.ini         # puts the repo root on sys.path for `pytest`
├── notebooks/
│   └── wikipedia.ipynb   # Week 2 Wikipedia results; imports everything from src/
├── src/
│   ├── config.py          # loader for config.yaml (`from src import config`)
│   ├── wiki_attention.py  # page views (+ redirects), Monday weeks, shared spike rule `flag_spikes`
│   ├── wiki_edits.py      # revision history, weekly edits, reverts, summary keyword tags
│   ├── wiki_prices.py     # weekly returns, returns 1-4 weeks after, abnormal returns, bootstrap CIs
│   ├── wiki_pipeline.py   # pulls + caches everything, writes the shared weekly table
│   ├── wiki_titles.py     # checks every configured Wikipedia title against Wikipedia and Wikidata
│   ├── wiki_sentiment.py  # FinBERT sentiment of the article text added each week, returns tests
│   ├── wiki_analysis.py   # spike-vs-normal returns, edit timing, tags, tone, last-3-weeks table
│   ├── wiki_strategy.py   # Wikipedia-only strategy with random-portfolio baseline
│   ├── wiki_complex.py    # complex strategies S1-S7, full evaluation, Vibe-Trading export
│   ├── wiki_export.py     # attention records (wiki_weekly / wiki_current / prices_weekly / wiki_edit_summaries parquet) for the API
│   ├── wiki_daily.py      # daily AWS job (Lambda): views + revisions for US/India/HK, rewrites wiki_current
│   ├── wiki_gold.py       # blind hand-label sample of edit sentences; grades FinBERT against it
│   ├── wiki_recent_edits.py  # dashboard search: last 30 days / 100 edits of one stock, FinBERT on demand
│   ├── wiki_dashboard_stage.py  # inserts frontend/wikipedia_view into a copy of Joshua's hosted page
│   ├── india_dashboard_snapshot.py  # api/in/*.json for the India pages (wiki_current, wiki_weekly_recent, Jamal's
│   │                                #   strategy_log.csv shown as PROVISIONAL): python -m src.india_dashboard_snapshot <snapshot>
│   ├── wiki_on_demand.py  # any-stock search, Wikipedia part: 104-week views (+ top 5 redirects), spike-week edits
│   ├── resolve.py         # any-stock search: ticker + market -> ResolvedStock (local lists, Wikidata, yfinance)
│   ├── india_wikipedia_mapping.py  # Jamal's offline adapter: India current titles from the evidence ledger
│   ├── markets/           # Jamal's india_symbols.py (NSE/BSE normalize_in, india_names) and shared errors.py
│   ├── resolve_common_words.txt  # names too ordinary to search Reddit for alone (seed list, not the top 5,000)
│   ├── analyze/           # any-stock search: cache.py (S3/local cache), metrics.py (Part 1 rule + summary),
│   │                      # explain.py (Gemini, validated), job.py (jobs, Part 1/Part 2, worker Lambda handler)
│   ├── sentiment/finbert_scorer.py  # Joshua's FinbertScorer, shared by Reddit and Wikipedia (+ ScoreCache)
│   ├── trends_compare.py  # Google Trends alternatives (GDELT, trendspy) vs Wikipedia views
│   └── api/               # FastAPI app: main.py, one router per source, dashboard.py (Week 3 routes),
│                          # storage.py (reads data/ locally or s3://indicatorlab-data on AWS)
├── frontend/
│   ├── reddit_dashboard/  # Joshua's Week 2 Reddit page
│   ├── dashboard/     # dashboard v1 (static HTML + Chart.js 4.4.1; API URL in config.js)
│   ├── wikipedia_view/  # Wikipedia view (#wiki, #wiki/in, #wiki/hk), staged by wiki_dashboard_stage; also runs the Market bar on
│   │                    #   every page: it switches the current page's market (?market=hk: Joshua's HK pages; ?market=in:
│   │                    #   india_market/), keeps the last market across tabs, and leaves the mode for pages without one.
│   │                    #   Staging turns HK / India on when the snapshot has api/hk/ (src/hk_dashboard/snapshot.SnapshotData)
│   │                    #   / api/in/ (src/india_dashboard_snapshot.py); see wiki_dashboard_stage
│   ├── india_market/    # India Home, This week, Spikes, Strategies, Data status at ?market=in (Stock: #stock/in/{T});
│   │                    #   reads api/in/*.json + the API's /live/india
│   ├── stock_lookup/    # any-stock search: header form (search.html) + stock view at #stock/{market}/{ticker}[/{week}]
│   ├── about/           # About page (#about): project, rules ({{placeholders}} filled from config.yaml), PRs, team
│   └── strategy_upload/ # "Compare your own strategy" on the Strategies page: CSV of weekly net returns, scored in the browser with
│                        #   backtest_strategies.metrics/verdict, never logged; hides the laptop-only Run/Rebuild buttons
├── tests/             # pytest tests for src/ (no network: HTTP calls are mocked)
│   └── fixtures/api/  # small parquet/JSON tables for the API tests (make_fixtures.py rebuilds them)
├── docs/              # AGENTS.md, HANDOVER.md (what runs where, refreshing the site, open items), DESIGN_DOC.md (team design doc), DesignDoc.md (DS3 guide), codeReviewer.md, docs/wikipedia/ reports
├── data/              # git-ignored; raw/ never edited by hand
│   ├── raw/wikipedia/  # views_{research,recent}/, revisions_{research,recent}/<lang>/, prices/
│   ├── processed/     # wiki_weekly / wiki_current / prices_weekly / wiki_edit_summaries.parquet (the bucket's processed/ layout)
│   ├── processed/wikipedia/
│   └── shared/        # attention_weekly_<source>_{research,recent}.csv in the team format
│                      # (+ attention_weekly_wikipedia.csv, both periods, read by src/reddit)
└── results/           # git-ignored outputs (tables, strategy runs)
```

## Dev environment / setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in your own local values — never commit .env
```

- `WIKIMEDIA_CONTACT` in `.env` is required for any Wikipedia pull (Wikimedia rejects clients without a
  contact address in the User-Agent).
- Data is not in git. Rebuild it with the pipeline below (about 25 minutes the first time, then cached).

## Running things

- Pull/refresh Wikipedia data and rebuild the weekly tables: `python -m src.wiki_pipeline`
- Check the configured Wikipedia titles (run after adding a stock or language): `python -m src.wiki_titles`
- Edit sentiment (FinBERT; the first run downloads the model and one diff per stock-week, then caches):
  `python -m src.wiki_sentiment`, or `python -m src.wiki_sentiment analyse` for the returns tests only; `python -m src.wiki_sentiment strategy` scores all 51 stocks for S4 (`*_research_strategy.csv`)
- Wikipedia-only strategy (team train/test split, 200 random portfolios): `python -m src.wiki_strategy`
- Complex strategies S1-S7 (rules fixed before the first run: `docs/wikipedia/week3_strategies.md` for S1-S4,
  `docs/wikipedia/week4_strategies.md` for S5-S7): `python -m src.wiki_complex`, writing
  `results/wikipedia/week4_*.csv`; add `--vibe` to also write Vibe-Trading run dirs to `~/.vibe-trading/runs/`
  (Week 4 format: `position_adjustment: "rebalance"`, the market's benchmark, target weights embedded in
  `code/signal_engine.py` as a CSV string). Run one from Vibe's `agent/` folder with
  `python -m backtest.runner ~/.vibe-trading/runs/<name>`; results are in `artifacts/metrics.csv`.
  - Needs `VIBE_TRADING_ROOT` in `.env` (a Vibe-Trading checkout): the deflated Sharpe is Vibe's
    `deflated_sharpe_ratio` (`agent/src/quantlib/multipletesting.py`), loaded by file path because both repos
    have a `src` package. Its two tests skip when the variable is unset.
  - First run per cutoff pulls Yahoo OHLCV into `data/raw/wikipedia/prices/ohlcv_US_<YYYYMMDD>.parquet` (network).
  - Week 3 outputs (cutoff 2025-10-01) are kept in `results/wikipedia/pre_cutoff_20251001/`.
- S&P 500 views and edits, Nov 2021 to Oct 2026 (`wikipedia.sp500` in config.yaml): `python -m src.wiki_sp500`.
  - `python -m src.wiki_sp500 titles` alone rebuilds `config/us_sp500_wiki_titles.csv` from the list page as of
    the day before the holdout.
  - Raw caches go to `data/raw/wikipedia/sp500/`.
  - Weekly tables: `data/processed/wikipedia/sp500_weekly_{research,recent}.csv`. The recent table is never
    for strategy tests.
- Attention records for the API and dashboard: `python -m src.wiki_export` (after the pipeline and sentiment)
- Results notebook: `jupyter lab notebooks/wikipedia.ipynb` (Restart and Run All; needs the pipeline output)
- API: `uvicorn src.api.main:app --reload --port 8000`, docs at http://localhost:8000/docs
  (Week 2: `/tickers`, `/attention`, `/price`; Week 3: `/health`, `/attention/{ticker}`, `/prices/{ticker}`,
  `/edits/{ticker}`, `/sentiment/{ticker}`, `/spikes`, `/hot`, `/live/{market}`, `/runs`). It reads `data/` unless `INDICATORLAB_DATA` is set
  (e.g. `s3://indicatorlab-data`, which needs `boto3` and AWS credentials); see `.env.example`.
  Joshua's Reddit routes are under `/reddit/` (`src/api/reddit_routes.py`) and read `INDICATORLAB_DATA_URI` instead.
- Daily Wikipedia job (what the AWS Lambda runs at 06:00 UTC): `python -m src.wiki_daily [--day YYYY-MM-DD]`.
  India titles: `config/india_wiki_titles.csv` plus `config/india_wiki_mapping_ledger.json` (copied from Jamal's
  `feature/india-wikipedia-integration`; 88 of the NIFTY 100, keyed `RELIANCE.NS`). The ledger says which title is
  current: the CSV's `valid_from` is blank for most rows, so never pick India titles by newest date.
- India in the any-stock search: `src/resolve.py` uses Jamal's `src/markets/india_symbols.py` (PR #9, copied from
  `feature/india-symbols-n1` with `config/india_wiki_coverage.csv` and `config/india_wiki_identity_review.json`).
  India files are synced from `origin/main` (Jamal's merged PRs). 11 of the 12 companies without their own
  English article use the parent or group article Prakhar approved (`india_proxies()`, from the ledger's
  `parent_proxy`/`group_proxy` rows); the result carries `wiki_proxy` and the page labels the link. Research
  calls `india_names()` with its exact-title default and never sees proxies. SOLARINDS has no approved article:
  it tries Wikidata only when the listing's name is the company's own (Wikidata lists ABB Group on the NSE as
  `ABB`); otherwise the title stays null. A yfinance outage raises
  `SymbolLookupUnavailable`, and `POST /analyze` answers 503 `lookup_unavailable`.
  It writes `raw/wikipedia/date=.../` and `processed/wiki_current.parquet` under `INDICATORLAB_DATA` (data/
  when unset); about 4 minutes for ~150 stocks. Views are each article's own title, without redirects.
- FinBERT accuracy on Wikipedia: `python -m src.wiki_gold sample` writes 200 blind test-split sentences to `data/processed/wikipedia/validation/wiki_gold_sample.csv` (never overwritten); fill `label` with p/n/u/s, then `python -m src.wiki_gold evaluate` writes `results/wikipedia/finbert_gold_eval.csv` and `finbert_gold_confusion.csv`.
- AWS (us-east-2, by hand in the console): images `infra/api/Dockerfile` (API on Lambda + Function URL via
  the Lambda Web Adapter; App Runner takes no new customers) and `infra/wikipedia/Dockerfile`. Steps:
  `infra/README.md`. `/runs` reads the Vibe key from `VIBE_API_KEY`, else SSM `api.vibe_key_param`.
- Dashboard v1: start the API with `CORS_ORIGINS=http://localhost:5173`, then
  `python -m http.server 5173 -d frontend/dashboard` and open http://localhost:5173.
  Details, `?api=` override and deploy steps: `frontend/dashboard/README.md`.
- Team dashboard with the Wikipedia view (US research charts; India and HK hot lists that open the search), staged (Joshua's page and his CloudFront site untouched):
  copy his hosted site once, read-only, to `build/team_dashboard_snapshot/`, then
  `python -m src.wiki_dashboard_stage` (writes `build/team_dashboard_staging/`),
  `python -m src.wiki_recent_edits serve` (edit-sentiment search on port 8766) and
  `python -m http.server 5173 -d build/team_dashboard_staging`; open http://localhost:5173/#wiki.
  The view lives in `frontend/wikipedia_view/`. `python -m src.wiki_recent_edits AAPL` prints one search.
  The same staging also inserts the any-stock search (`frontend/stock_lookup/`): a search form in every page's
  header and the stock view at `#stock/{us|in|hk}/{ticker}[/{week}]` (Joshua's `#stock/{TICKER}` is unchanged).
  Locally: `INDICATORLAB_CACHE=local CORS_ORIGINS=http://127.0.0.1:5173 uvicorn src.api.main:app --port 8000`,
  `python -m src.wiki_dashboard_stage --api http://127.0.0.1:8000`, then open
  http://127.0.0.1:5173/#stock/us/NVDA. The autocomplete list and spike rule come from our tables and config.yaml.
  Staging also adds the About page (`frontend/about/`, nav link after Data status); an unfilled placeholder
  fails the staging.
  Hosted: https://main.d163d11hbc5nnd.amplifyapp.com (Amplify manual deploy of the staged page; redeploy
  steps in infra/README.md step 9; its origin is in the API's `CORS_ORIGINS`).
  On AWS the API hands each search to the worker Lambda `indicatorlab-analyze` (`infra/analyze/`,
  `requirements-analyze.txt`; set up in infra/README.md step 8b). On S3 the cache percent-encodes keys, because
  Arrow can't parse a URI holding a Hindi or Chinese title.
- Any-stock search (dashboard only, final week): `POST /analyze`, `GET /analyze/{job_id}`,
  `GET /analyze/{ticker}/spike/{week}?market=` in `src/api/analyze.py`. Jobs run in a local thread pool, or in
  the worker Lambda named by `ANALYZE_WORKER_FUNCTION` on AWS. Cache: `analyze/...` under `INDICATORLAB_DATA`
  (`INDICATORLAB_CACHE=local` forces `data/`). Gemini needs `GEMINI_API_KEY` (`.env`) or SSM
  `/indicatorlab/gemini_api_key`; without it the explanation reads "unavailable". Reddit is Joshua's
  `src/reddit/on_demand.py` (copied from `origin/reddit-on-demand` with his `storage.py`, `arctic_client.py` and
  tests; saved posts plus Arctic Shift keyword search, which is often rate limited and then listed as skipped).
  It shares `src/analyze/cache.py`: entries carry `saved_at` (old `cached_at` entries still read) and ages are
  a timedelta or seconds. The worker needs `INDICATORLAB_DATA_URI` for the stored weekly counts. One-off checks: `python -m src.resolve NVDA us`,
  `python -m src.wiki_on_demand NVDA us [WEEK]`, `python -m src.analyze.metrics check AAPL MSFT` (live rule vs
  stored spike flags).

## Testing

- Unit tests live in `tests/` and run with:
  ```bash
  pytest                          # from the repo root
  pytest --cov=src --cov-report=term-missing
  ```
- Tests never touch the network: Wikimedia, MediaWiki and API data are mocked or built in memory.
- `notebooks/wikipedia.ipynb` asserts its data coverage (holdout split, date ranges) at the top.
- Before opening a PR: run `pytest` and `ruff check src/ tests/`, and run the `ds3-code-review` skill.

## Code style & conventions

- Follow PEP 8; lint with `ruff check src/ tests/`.
- Every public function/class in `src/` needs a docstring (what it does, params, return value).
- No magic numbers in logic: thresholds and windows live in `config.yaml` or as named constants.
- No hardcoded tickers, subreddits or Wikipedia languages inside functions: read them from `config.yaml`.
- Weeks are labelled by their Monday (Monday-Sunday weeks). Every output table has a `market` column.
- Holdout: research, spike studies and strategy tests use data before `holdout_start` (2026-11-01).
  Recent data lives in separate `*_recent` files and is only for the dashboard and spike checks.
- One spike rule for every source (`config.yaml` `spike`, past weeks only): `src/wiki_attention.flag_spikes`.

## Git / PR workflow

- One GitHub Issue per task/bug/feature.
- Work happens on your own branch (`wikipedia`, `reddit`, `india`, `jack`), never directly on `main`.
- Push with `git` from the command line (no web uploads). Small commits with clear messages,
  e.g. `wiki: fix z-score to use past weeks only`.
- Open a PR when ready; **only mentors/PMs approve and merge to `main`**
  — do not merge your own PR even if checks pass.
- Run the `ds3-code-review` skill before every push and say so in the PR description.

## Keeping this file up to date

**This is a standing instruction, not optional:** whenever you (the
agent) make a change that affects anything described above — adding a
feature, changing/adding a run or test command, restructuring folders,
adding a dependency, changing a convention — update the relevant section
of this AGENTS.md as part of the same change, before considering the
task done. Do this even if the person didn't explicitly ask you to.

- Keep edits factual and short — update the specific section that's now
  wrong, don't rewrite the whole file.
- If you're unsure whether something is worth documenting here, prefer
  documenting it — the cost of a stale file for the next teammate/agent
  is higher than a slightly-too-detailed one.
- If your change conflicts with something already written here (e.g. you
  changed the test command), fix the existing text rather than leaving
  both the old and new versions in.
- Mention in your summary to the user that you updated AGENTS.md, so
  they can sanity-check it before it lands in the PR.


## Things the agent should never do in this repo

- Never commit or hardcode secrets, API keys, or `.env` contents.
- Never push directly to `main` or merge a PR.
- Never delete or overwrite anything in `data/raw/`.
- Never commit data files, `__pycache__/`, `.xlsx` or notebook checkpoints.
- Never install packages beyond what's needed without calling it out and
  updating `requirements.txt`.
- Never use holdout data (on/after 2026-11-01) for research, spike studies or strategy tests.
- Never finish a task that changed structure/commands/conventions
  without also updating AGENTS.md — see "Keeping this file up to date"
  above.

## Useful context

- Week 2 tasks: `Indicator_Lab_Week_2_Tasks.pdf` (not in git). Wikipedia results: `docs/wikipedia/week2_report.md`.
- Page views: Wikimedia REST pageviews API (`user` agent, from 2015-07-01). An article's views include
  every redirect to it, so renamed articles keep their history.
- Matching stocks to articles (`config.yaml`, `wikipedia: {lang: title or [titles]}`): use the company's
  own article, never a product. A language may list several company articles; they are summed (GOOGL:
  `Alphabet_Inc.` + `Google`, the operating company with ~5x the views). Each title counts from the first
  full week after its first revision of `min_article_bytes`, so redirect years are skipped: META's data
  starts in late Nov 2019, when `Facebook, Inc.` stopped redirecting to the `Facebook` product article.
  `python -m src.wiki_titles` fails on a missing, redirect or disambiguation title.
- Reddit pipeline (Joshua): `docs/reddit/README.md`.
