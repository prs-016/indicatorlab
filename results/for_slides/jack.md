# Five advanced HK strategies without momentum

Train: 2016-06-01 to 2021-12-31. Test: 2022-01-01 to 2026-10-31. Dated 95-name roster; long-only, after modeled fees and board lots.

This is the user's new exploratory study, not a verified November 22 team-final selection. Earlier test history was already observed; membership/lot assumptions and incomplete historical trial dispersion prevent a certified live-trading conclusion.

| Strategy | IC | Sharpe HKD | Sharpe USD | Random percentile | Keep/drop |
|---|---:|---:|---:|---:|---|
| PCA residual reversal | 0.0027 | -0.377 | -0.381 | 55.5 | DROP |
| Shrinkage minimum variance | 0.0697 | 0.799 | 0.791 | 100.0 | DROP |
| Downside-risk balance | 0.0427 | 0.917 | 0.905 | 100.0 | DROP |
| Liquidity quality | 0.0344 | 0.690 | 0.681 | 100.0 | DROP |
| Overnight-gap reversal | 0.0162 | -0.277 | -0.282 | 78.5 | DROP |

Full details: [HK report](../final/hk/REPORT.md).

The three-market test-period sample has USD Sharpe 0.918, using 40% US / 30% India / 30% HK with native costs and causal FX. It is provisional: 10 US / 10 India / 95 HK names, retrospective roster, adjustment-unit assumptions, and India's B3 session hook still require review. It is not the team-final or a full S&P 500/NIFTY 100 run.

[HK equity](../final/hk/equity_curve.png) · [random controls](../final/hk/random_baseline.png) · [cross-market equity](../final/cross_market/equity_curve.png).

Tencent's November 12 measurement: median last-trade age 10.63s, p95 86.58s; not a latency guarantee. No AWS deployment or broker order was performed.
