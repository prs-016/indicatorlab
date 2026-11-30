# N6 Strategy Log — WATM_v1_2

On **November 30, 2026**, the project owner authorized selecting an existing
India strategy. The original team deadline was November 22. This is the
repository's Strategy Log entry for the late decision. The external shared sheet
has not been updated. Previously observed test results constrain claims of
independent holdout validation, even though they did not enter the ranking.

## Selection evidence

The comparable archived candidate results are the **US training split** of the
[Week 3 market results](../week3_complex_v1_2_20261123/market_results.csv).
The corresponding India training rows are unavailable. Older provisional India
studies used different baskets or protocols and are unsuitable for this ranking.

| Candidate | Training entries | Net Sharpe | Timing-null percentile |
|---|---:|---:|---:|
| **WATM_v1_2** | **202** | **1.8173** | **98.5%** |
| WVB_v1_2 | 15 | 0.3693 | 62.0% |
| WCR_v1_2 | 3 | −0.5658 | 1.5% |

WATM was the only candidate to meet the frozen minimum of 30 training entries
and the 90th-percentile timing-null threshold. Its original fee-inclusive
accounting, replay, and Vibe India cost binding are already implemented.
These are selection grounds, with India performance still unmeasured.

## Frozen strategy

Source commit `3a9a3d01fbfd94af2bc2624ce7a3f844a268858b`. The
[canonical freeze](../../reports/week3_wiki_frozen_20261117_v1_2/rules.json) and
[implementation](../../../src/india_week3_wiki_strategies.py) remain authoritative.
The [configuration](evaluation_config.json) binds them by SHA-256 and records
the exact N6 inputs. The [Strategy Log row](strategy_log.tsv) is portable.

- **Decision and entry.** At Tuesday 00:00 UTC, use prior closes with prices published by
  the decision. Require the benchmark close above SMA200. Require each
  candidate's prior close above SMA50, positive skip-month momentum
  (`close[t-21] / close[t-126] - 1`), and valid ATR20 risk. Rank descending
  momentum, then ticker. Select at most two long positions.
- **Attention.** Compute the existing Monday–Sunday UTC weekly Wikipedia
  ratio and robust z features using the frozen warm-up, lag and baseline. Require
  usable ratio/z for at least `ceil(0.8 × N)` roster names. With 100 names that
  means 80. Hold cash below coverage. Median robust z at least 2 scales
  target weights by 0.5. Otherwise use the full requested weights.
- **Size and limits.** Stop distance is `max(2%, 2 × ATR20 / close)` at
  decision time. Distances over 10% are ineligible. Requested position
  weight is `min(50%, 1% / stop distance) × attention multiplier`. Use
  fee-inclusive pretrade NAV, whole shares, available cash, no
  leverage and at most two positions. When same-close buys exceed available
  funds after sell fees, use the frozen proportional funding rule.
- **Execution and exit.** Fill at eligible closes strictly after the
  information used. New entry targets expire after the frozen two-session
  opportunity and require five remaining sessions. Weekly loss of regime,
  eligibility, coverage, or top-two selection exits the position. There is
  no fixed maximum holding duration. Initial stop is the cost-adjusted
  fill times one minus the decision distance. The stop never loosens and
  trails the highest completed close minus twice the ATR frozen at entry.
  A breach is acted on at a later close. Exit orders take precedence and
  same-close stop re-entry is forbidden. Start both splits in cash and
  liquidate at their final eligible closes including costs.
- **Costs.** Use Vibe's pinned `IndiaEquityEngine` with no fee or slippage
  overrides. The native defaults are 0 brokerage, 0.1% bilateral STT,
  0.00297% exchange charges, 0.0001% SEBI fee, 0.015% buy-side stamp duty,
  18% GST on brokerage/exchange/SEBI fees, zero flat DP charge, and
  0.1% slippage. The original India bindings call this model directly.

## Evaluation configuration and readiness

Use NIFTY 100 with the checked roster, `^NSEI`, and both INR and USD
valuations. Preserve the July 2015–May 2016 price warm-up, training June 1,
2016–December 31, 2021, and test January 1, 2022–October 31, 2026. The
timing control still uses 200 runs (seeds 42–241), and the four frozen
predictive deletions and existing KEEP/DROP thresholds are unchanged.

This configuration records the requested N6 evaluation scope. It does not
claim the existing Week 3 entry points can run it unchanged. They enforce
the archived eight-name India basket and the September 2025 test endpoint.
Before execution, reuse the frozen decision and accounting functions behind
an explicit N6 scope binding. Do not edit the older freeze or silently
relax its validation. The original policy requires explicit starting INR
capital and did not freeze an India amount. The config leaves that input
unset pending an approved figure.

See the [readiness record](../../../docs/india_n6_readiness.md) for the
remaining input dependencies. No historical evaluation was run.
