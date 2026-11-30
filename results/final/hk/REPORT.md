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

IC is diagnostic for the risk-allocation models; it does not establish a market-neutral trading edge. There were 200 random stock-selection controls for each strategy/split (2,000 controls total) and two drop-one/allocation ablations per strategy. No parameters were selected on TEST.

All five remain DROP under the frozen confidence/risk gates. This does not mean every strategy lost money. The positive risk portfolios fail the exploratory deflated-Sharpe threshold; liquidity quality also exceeds the drawdown limit.

## PCA residual reversal

Buy unusually negative short-horizon residuals after removing three common PCA risk components; this is contrarian, long-only selection, not a market-neutral arbitrage book.

The rank signal was nearly zero, while frequent basket changes incurred HK costs. Removing PCA did better in training, so extra model complexity did not establish an edge.

Frozen gate outcome: negative training Sharpe; did not beat HSI risk-adjusted return; below the 90th random-control percentile; did not clear the exploratory search correction; drawdown exceeded 30 percent.

## Shrinkage minimum variance

Allocate to liquid stocks using a long-only, capped minimum-variance portfolio with Ledoit-Wolf covariance shrinkage; no past-return trend is rewarded.

Risk reduction performed well versus random stock selection. However, equal-weighting did better in training and the result did not clear the conservative search correction. A risk allocator is not automatically a return-prediction alpha.

Frozen gate outcome: did not clear the exploratory search correction.

## Downside-risk balance

Prefer stocks with smaller historical tail losses and balance their downside risk; the allocation uses downside deviation rather than a momentum forecast.

Defensive exposure gave the strongest risk-adjusted result and beat the random controls. The downside-versus-total-volatility ablation added little in training, and statistical evidence still fell below the frozen confidence gate.

Frozen gate outcome: did not clear the exploratory search correction.

## Liquidity quality

Prefer low price-impact and high-low spread proxies with smaller tail risk; this is a liquidity-quality portfolio, not a return-trend rule.

Liquid defensive stocks outperformed random selection, but losses were still too deep for the drawdown gate. Removing the spread proxy improved training Sharpe, so its extra signal was not clearly useful.

Frozen gate outcome: did not clear the exploratory search correction; drawdown exceeded 30 percent.

## Overnight-gap reversal

Buy stocks with unusually negative recent overnight gaps after removing market exposure, expecting partial reversal rather than continuation.

The small positive rank correlation did not become profitable net portfolio returns. Repeated reallocation, costs and negative information continuing after gaps are plausible explanations; these are hypotheses, not proven causal attribution.

Frozen gate outcome: did not beat HSI risk-adjusted return; below the 90th random-control percentile; did not clear the exploratory search correction; drawdown exceeded 30 percent.

## Verification and limitations

All five native Vibe Sharpe differences are below 0.01 (the guide allows 0.1). The original source commit is e4f299cb0ed81033bd035bb03ed9a41f9da2d27a. Source and input digests were registered before evaluation; the train nominee was saved before TEST.

The calendar supplement removes three empty vendor rows on closed pre-2022 dates for a TRAIN-only recheck. Downside-risk balance remains the nominee, and all five TEST target paths match exactly. Original results are retained, not silently replaced. Post-validation DSR conservatively counts 391 known invocations but remains approximate because prior trial dispersion is incomplete.

HKD-per-USD observations are used forward-only under an explicit next-UTC-day availability assumption. Current lots used historically and retrieval-time adjusted histories create additional limitations. Modeled fees exclude unverified broker extras and personal taxes.

Method references: [Avellaneda and Lee](https://math.nyu.edu/~avellane/AvellanedaLeeStatArb20090616.pdf), [Ledoit and Wolf](https://ledoit.net/honey.pdf), [Corwin and Schultz](https://doi.org/10.1111/j.1540-6261.2012.01729.x). These are simplified long-only research variants, not exact replications or claims about any firm's proprietary strategies.
