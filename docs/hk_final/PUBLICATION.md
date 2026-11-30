# Push the prepared feature branches

These commands publish local commits. They do not merge main or deploy AWS.
The new work is in `Desktop/hk/final-week`, separate from the earlier dashboard,
collector and Vibe fork. The existing dashboard PR #11 and collector draft PR
#12 are already open; do not create duplicates.

## 1. Research and final-week reports: IndicatorLab

```bash
cd '/Users/jackgui/Desktop/hk/final-week/indicatorlab'
git status --short --branch
git push -u origin feat/hk-final-k4-k7
```

Open a PR in `prs-016/indicatorlab`, base **main**, compare
**feat/hk-final-k4-k7**. Suggested title:

`research(hk): add final-week comparison adapter and non-momentum study`

Suggested description:

```text
Adds Jack's HK B4/B5 adapter, five preregistered advanced non-momentum studies,
native confirmations, derived plots/metrics and slide notes. The adapter accepts
the team's B4 index/native IC format, preserves existing US/India report cells,
and leaves missing long-short/DSR fields null.

Five exploratory long-only HK tests use the dated 95-name operational roster,
2022-01-01 through 2026-10-31, stamp duty and board lots. All five are DROP under
the frozen gates. The strongest USD Sharpe is 0.905; native Sharpe differences
are all below 0.01. Original registration/results and a TRAIN-only calendar
correction are retained. This replaces Jack's unavailable team-final rules
under his explicit request; it is not a verified Nov22 team selection.

Also saves provisional native 40/30/30 US/India/HK demonstrations for 2016–Oct
2026 and the test period. These use 10 US/10 India/95 HK names. Historical NSE
sessions, adjusted-price cash-unit comparability and FX timing need team review.
Current live SessionCalendar coverage starts after the research cutoff.

Install: pip install -r requirements.txt (exchange-calendars required).
Validation: 1009 passed, 84 skipped; scoped Black/Ruff; saved artifact hashes and
USD accounting verified by python -m src.hk_final.verify. Original prices,
India/US source, shared code_review.md and existing dashboard/infra are unchanged.
See docs/hk_final/STATUS.md and REVIEW.md for unresolved B4/B5 inputs, roster
policy and remote acceptance. No raw vendor prices or private NPZ arrays added.
```

## 2. Cross-market engine: Vibe-Trading fork

```bash
cd '/Users/jackgui/Desktop/hk/final-week/Vibe-Trading'
git status --short --branch
git push -u origin feat/cross-market-us-in-hk
```

Open a **draft PR** with base **HKUDS/Vibe-Trading:main**, head
**jaz024/Vibe-Trading:feat/cross-market-us-in-hk**. Title:

`feat(backtest): add opt-in USD portfolios across US, India and HK`

Suggested description/design note:

```text
Adds an opt-in daily long-only USD portfolio API using independent native
equity engines. Config: markets={us:{weight:0.4},in:{weight:0.3},hk:{weight:0.3}},
rebalance=weekly, base_currency=USD. Positive finite weights must sum to one.

A UTC event union executes each sleeve only at its own calendar-approved open.
Closed sleeves hold their last mark. Weekly transfer budgets use only marks
available at the first event of that week; donors must free native cash before
recipients can use it at their next open. No borrowing against later US sales.
FX is local-units-per-USD indexed by availability time, prior quotes only;
missing/stale FX fails. Native India settlement/costs remain unchanged; optional
HK dated bilateral duty and supplied lots are isolated in a separate adapter.

Output: daily USD equity, native/USD sleeve values, signed FX transfers and
flow-free contribution to return. No forced off-hours terminal liquidation.
FX spreads, hedging, personal taxes and live broker execution are not modeled.
Existing single-market pipelines, Composite, providers, MCP and frontend stay
unchanged. This PR is separate from HSI universe PR #2287 and live quotes.

Real illustrative sample, 2016-01-01–2026-10-31: 10 US/10 India/95 HK names,
USD Sharpe 1.293, return 480.43%, initial USD1m. Separate 2022–Oct2026 sample:
Sharpe 0.918, return 71.63%. These are provisional, not full historical index
portfolios or a certified final strategy. India's reviewed live calendar starts
after the research cutoff; historical NSE map/FX timing and Jamal's hook
acceptance remain pending. Price-adjustment and current historical-lot limits
are documented in wiki/docs/cross-market-portfolio-mode.md.

Validation: 15 new portfolio tests pass; broader native-engine selection 91
passes; Black/Ruff and repository safety gates pass. Broad-suite retries leave
two failures also reproduced on unchanged upstream 2c4f208e: custom-provider
CLI NameError: typer and an alignment timing gate (baseline 474.99ms vs50ms).
No remote CI claim. No cloud deployment, external server, credentials or orders.
Rollback: revert the additive modules, tests and README/wiki links.
```

Add the design note to the existing cross-market issue after team coordination;
the exact issue URL was not established here. Do not open a duplicate blindly.

## 3. Update existing HSI PR #2287

The existing fork checkout has the signed-off current-main merge; earlier
quote/market-layer branches are retained separately.

```bash
cd '/Users/jackgui/Desktop/hk/Forked VT/Vibe-Trading'
git status --short --branch
git push origin feat/hk-market-support
```

This updates https://github.com/HKUDS/Vibe-Trading/pull/2287. Do not open another
HSI PR. Replace its outdated title with:

`feat(alpha): add strict HSI universe and registration`

Suggested replacement description/review reply:

```text
Refreshed against upstream 2c4f208e, preserving the merged NIFTY100 loader,
API/CLI/tool registrations, frontend selection logic and translations. The
final diff contains HSI universe/registration only. Quote collector, MCP quote
tools and market/FX/board-lot engine changes are separate follow-ups.

Wikipedia remains primary. strict_dated_reference_v4 rejects both count and
same-count membership mismatches before any price-cache access; equal-count
swaps cannot proceed merely with degraded=true. Review must reconcile official
effective-date evidence and the dated95 reference before a new set is eligible.

Dated real smoke: Nov29 LA / Nov30 UTC, requested2016-01-01–2026-10-31.
Wikipedia revision1377881667 returned85 names, overlap84/95,11 missing and
unexpected0881.HK. Production rejected before prices; price coverage is NOT
MEASURED and no successful full-period HSI benchmark is claimed. The prior
explicit95-name diagnostic retains95/95 histories for Nov2–24 only; it is not a
production fallback. Both sanitized checks and policy are in wiki/docs/.

Local validation:1248 backend passed,23 skipped;1089 frontend passed;
TypeScript/production build passed; safety gates, scoped Ruff/Black and staged
whitespace passed. Platform/hash-lock CI and maintainer review remain pending.
No deployment or broker operations. Signed-off-by trailers only.
```

## Team handoff

Copy [TEAM_HANDOFF.txt](TEAM_HANDOFF.txt) after publishing the branches. Ask
Jamal for the exact historical calendar/B3/B5 paths if they are on another
private branch. AWS stays deferred until the operator approves cost/deployment;
do not create keys or paste account passwords for these local deliverables.
