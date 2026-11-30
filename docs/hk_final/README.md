# Jack's final-week implementation

Start with [STATUS.md](STATUS.md) for completed work and remaining acceptance,
[PUBLICATION.md](PUBLICATION.md) for exact push/PR instructions, and
[the strategy report](../../results/final/hk/REPORT.md) for the results.

Run `python -m src.hk_final.verify` to check public hashes and USD accounting
without executing a strategy.

The November 29 request authorizes K4-K7. The user then requested five advanced
strategies without momentum instead of identifying the team's selected strategy.
The new study is explicitly exploratory; it does not retroactively satisfy a
November 22 team preregistration or claim a new untouched holdout.

## Reproduce safely

Install `pip install -r requirements.txt`. The source archive is the existing
Jack research checkout; the Vibe agent directory is the separate B6 worktree.
Pass their actual paths rather than relying on a particular Mac layout.

```bash
python -m pytest tests/test_hk_final_compare.py tests/test_hk_final_research.py -q
python -m src.hk_final.study register --source PATH_TO_JACK_RESEARCH --vibe-agent PATH_TO_VIBE_AGENT --output NEW_PRIVATE_RUN_DIRECTORY
python -m src.hk_final.study run --source PATH_TO_JACK_RESEARCH --vibe-agent PATH_TO_VIBE_AGENT --output SAME_PRIVATE_RUN_DIRECTORY
python src/hk_final/native_worker.py --vibe-agent PATH_TO_VIBE_AGENT --study SAME_PRIVATE_RUN_DIRECTORY --output NEW_CONFIRMATION_DIRECTORY
```

The completed run must not be repeated merely to change a result. The runner
refuses an execution-started registration. Registration records fixed formulas,
cutoffs, fees, lots, limitations, input/source hashes and the source commit.
Train-only selection is written before the first test calculation. Native
confirmation consumes those frozen target weights; it does not select rules.
Do not commit private `.npz` price/target arrays or original Yahoo histories.

## K4 comparison interface

`python -m src.hk_final.compare B4.json --output REPORT_PREFIX` consumes the
guide's `universes` B4 shape and returns B5 `hk`, `decay_vs_us.hk` and
`deflated_sharpe.hk` fields. Missing or failed markets stay null. Scalar decay
is the HK/US IC-mean ratio; `decay_metrics_vs_us` also gives the four individual
ratios. Zero US denominators stay null. The upstream multiple-testing function
is used only with daily returns and an explicitly complete trial ledger.

The five-strategy study is long-only. Its Sharpes cannot be relabelled
long-short factor Sharpes, so those B5 fields remain null until actual B4
long-short results arrive from the shared runner. The provided HK-only adapter
output is a handoff, not an invented US/India comparison.

## Research and market conventions

- The cached Yahoo OHLCV histories cover the 95-name operational HSI snapshot.
  IPO availability and missing bars remain missing. Current membership applied
  historically creates survivorship bias. No historical index-membership claim.
- Adjusted closes form features; saved nominal split-adjusted opens/closes and
  separate dividend cash form the execution book. Retrieval-time adjustment
  vintages and current-lot historical assumptions limit as-traded precision.
- Weekly signals use only observations before the execution day. The study is
  long-only, capped at 10% per name with a 95% maximum invested budget. Native
  engine confirmation preserves its own reduction/open planning and costs.
- HKD-per-USD conversion divides local equity. A dated FX close is conservatively
  usable from next UTC midnight; this is a documented research assumption, not
  verified provider publication-time evidence. No peg or future backfill is used.
- Stamp duty is bilateral and rounded up to whole HKD: 0.10% before August 1,
  2021; 0.13% through November 16, 2023; 0.10% thereafter. Other charges preserve
  the existing Vibe cost model. Personal taxes and unknown broker extras are not
  represented as an all-in cost quote.
- Board lots come from the earlier dated local reference. No copy is added to
  the upstream B6 patch; the operator supplies a table. Redistribution permission
  for the third-party table is not asserted.
- The earlier Tencent measurement on November 12 observed median last-trade age
  10.63 seconds and p95 86.58 seconds across 11,400 observations. It is dated
  evidence, not today's latency or a subminute guarantee. The feed is separate
  from historical research inputs.
- HK severe-weather trading changed September 23, 2024. Historical pre-reform
  exceptions need B3 evidence; post-reform weather alone is not a market closure.
  Calendar/session hooks cannot replace a missing or suspended execution bar.

## Review and publication

Keep the B6 engine patch separate from HSI universe and quotes. Jamal owns the
India calendar/interface acceptance and B5 upstream report scaffold; these
modules prepare compatible interfaces without editing his branch. PR review,
remote CI, team messages and AWS acceptance are separate facts. Nothing here
deploys a service or places a broker order. Only maintainers merge main.

## Shared interfaces located on November 29

The available 16 team branches were searched read-only; see branch_interface_search.json. The existing B4 proposal in docs/upstream/B4_output_schema.md uses index-v1 plus per-universe native IC envelopes. The adapter accepts that format as well as the final guide envelope, reports truncated top-lists, and leaves absent portfolio Sharpes null. Use --existing-report JAMAL_B5.json to fill only HK fields of his scaffold.

The actual India SessionCalendar in src/live/india.py is supported through --india-calendar REVIEWED_HISTORY.json in the three-market command. It retains explicit special sessions and unknown-date errors. The currently published reviewed map starts November 24, 2026 and ends December 31, 2026; it cannot cover the research period ending October 31. Historical NSE sessions/FX publication semantics still need the owner review. Existing real samples use a disclosed observed-bar regular-hours approximation and are provisional; unknown weekend sessions are excluded. No India implementation was edited.

The calendar supplement excludes three empty, closed-session HSI vendor placeholders from TRAIN lookbacks and proves every TEST target unchanged. Original results and preregistration remain available. New TEST portfolios were not rerun.
