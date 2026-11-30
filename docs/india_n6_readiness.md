# Final Week N6 India evaluation readiness

**Status as of November 30, 2026 — blocked before holdout execution.**

The Final Week guide (page 23) calls for the team's November 22 selection,
frozen in the shared Strategy Log before testing. The owner subsequently authorized a late choice, recorded in the
[November 30 Strategy Log](../india_research/submission/n6_20261130/README.md).
The requested train split is
June 1, 2016–December 31, 2021. The test split is January 1, 2022–October 31,
2026, with NIFTY 100, `^NSEI`, INR and USD. The evidence below establishes what
can be reused and what must be supplied before the one held-out evaluation.

## Strategy and data evidence

| Input | Verified evidence | Required for N6 |
|---|---|---|
| Frozen selection | The original November 22 decision was unavailable. The owner authorized the November 30 selection of WATM_v1_2 from archived US training results. | Use the pinned WATM source and configuration; record the late choice and prior test exposure with any eventual evaluation. |
| NIFTY 100 prices | The Vibe-Trading review archive `nifty100_prakhar_review_20261113T003733Z` has a hash-verified OHLCV panel. The close panel has 2,408 dates and 216,770 observed closes for 97 of 100 requested stocks, January 1, 2016–September 30, 2025. The archive identifies TATACAP.NS, TMCV.NS and VAML.NS as unreturned for that window and documents missing cells and unresolved data-quality flags. | An authorized, provenance-checked NIFTY 100 panel through the October 2026 cutoff, including the fields required by the frozen strategy and reviewed treatment of listing gaps, missing sessions and corporate actions. |
| Benchmark and USD | The longest dated standalone local `^NSEI` archive checked ends September 30, 2025. The B3 converter accepts availability-stamped INR-per-USD rates. No matching, reviewed full-horizon benchmark and FX bundle was found for a NIFTY 100 N6 run. | Matched `^NSEI` and FX series through the test cutoff, with calendar alignment and a causal FX availability convention. |
| Similar results | Jack's published B6 demonstration records a provisional 10-US/10-India/95-HK cross-market sample through October 2026. Earlier Week 3 reports contain shorter studies. | Those reports establish neither the frozen N6 selection nor an N6 evaluation of NIFTY 100. |

- [Merged Week 3 evidence and frozen rules](../india_research/submission/week3_complex_v1_2_20261123/README.md)
- [Earlier Strategy Log registration status](../india_research/submission/week3_complex_v1_2_20261123/registration_status.json)
- [Vibe-Trading NIFTY 100 implementation and review](https://github.com/HKUDS/Vibe-Trading/pull/2352)
- [B3 calendar, causal FX and native costs](https://github.com/HKUDS/Vibe-Trading/pull/2448)
- [Jack's provisional sample and scope](https://github.com/prs-016/indicatorlab/blob/d477a34b26faab07f9907c128c5aaef2e2c7ce86/docs/hk_final/STATUS.md)

## Held-out execution and dashboard artifacts

Use the pinned WATM strategy, the Vibe India engine and the B3 market layer.
Execution still needs an explicit N6 scope binding for the existing runner,
which enforces the old India basket and 2025 cutoff, plus approved starting
INR cash. Supply hash-verified prices and the benchmark from the warm-up
through the test cutoff, a reviewed NSE calendar and aligned INR/USD rates,
and eligible point-in-time Wikipedia inputs. The frozen attention gate
requires usable history for at least 80 of the 100 names at a decision; do
not replace missing inputs with synthetic values. Use the completed
trial ledger for Deflated Sharpe and the frozen randomization and ablation
protocols. Evaluate KEEP/DROP against the strategy log and report any native
Vibe Sharpe difference above 0.1. Confirm the production US artifact layout with
the dashboard owner before publishing the corresponding India artifacts.

No held-out run or Vibe verification run was executed. Metrics, the KEEP/DROP
decision, and the Vibe Sharpe comparison are pending. The five required
`results/final/in/` artifacts are intentionally absent until a genuine run
produces them. No existing results or raw price data were added or changed.

Offline validation passed for the existing Week 3 framework and market
adapter (42 passed, 2 skipped). The five archived Vibe OHLCV files matched
their recorded SHA-256 hashes. These checks do not validate a holdout result.
