# Jack's final-week status — November 29, 2026

The local HK implementation, five requested studies and derived exports are
prepared. Publication, shared-data acceptance, review and AWS deployment are
distinct tasks and are not marked complete by a local test.

| Task | Prepared locally | Still required for the guide's acceptance |
|---|---|---|
| K4: B5 HK comparison | Tested adapter supplies HK IC mean/IR, local/USD long-short Sharpe fields, decay and conditional deflated Sharpe; accepts the team's B4 index/native IC format and preserves Jamal's existing B5 scaffold. | Actual matched US/India/HK B4 factor outputs, portfolio returns and complete trial ledger; Jamal's B5 integration/review. The new strategies are long-only, so their long-short fields correctly remain null. |
| K5: B6 USD portfolio | Separate additive Vibe branch implements 40/30/30 weekly native sleeves, calendar hooks, causal FX, cash-only transfers, costs/lots, USD accounting and contribution attribution. Fifteen tests pass. A real 2016–October 2026 three-market sample is saved. | Push/open PR, agree historical NSE sessions and FX publication semantics with Jamal, remote CI and review. The 10-US/10-India/95-HK sample is provisional, not a full historical index panel. |
| K6: HK strategy tests | Five advanced non-momentum hypotheses registered before testing; TRAIN selection frozen first; one TEST evaluation each; random controls, ablations, HKD/USD reports and native confirmations saved. All five DROP under preset gates. | This follows Jack's replacement request. It does not establish that these were the team's November 22 selected rules. Team approval is needed if the original final-strategy requirement remains mandatory. |
| K7: wrap-up | HK report, plots, slide notes, provisional three-market test-period output, README conventions, publication drafts, review and HSI conflict resolution prepared. | Publish branches, address maintainer/team review, remote CI and shared integration. No AWS deployment or group message was sent. |

## Read the results

- [Five-strategy report](../../results/final/hk/REPORT.md): what each does, IC,
  Sharpe, keep/drop and interpretation.
- [HK metrics](../../results/final/hk/metrics.json) and
  [native confirmation](../../results/final/hk/native_confirmation.json).
- [Provisional three-market test-period metrics](../../results/final/cross_market/metrics.json):
  USD Sharpe 0.918; return 71.63%, from January 2022 through October 2026.
- [2016–October 2026 engine demonstration](../../results/cross_market/b6_demo/metrics.json):
  USD Sharpe 1.293; return 480.43%. It includes the training period and is an
  engineering illustration, not held-out final-strategy evidence.
- [Slide notes](../../results/for_slides/jack.md), [review](REVIEW.md) and
  [push/PR instructions](PUBLICATION.md).

Run `python -m src.hk_final.verify` from this repository to verify saved hashes
and USD accounting. That command does not download prices or run a backtest.

## What was found in the branches

All 16 available team branches, including main and India, were searched
read-only; evidence is in [branch_interface_search.json](branch_interface_search.json).
Main contains the actual India live `SessionCalendar` and B4 output proposal.
The reviewed calendar JSON covers November 24–December 31, 2026, after the
research period ending October 31. No completed historical B3/FX or B5 report
implementation was found in the searched branches. A private/unpushed
contribution may exist; request its exact path/commit rather than assuming it
does not exist.

The new adapter reuses that calendar class and can accept a reviewed historical
map with `--india-calendar`. It rejects unknown dates and retains special hours.
The accepted samples predate that map's coverage and therefore explicitly use
observed weekdays/regular hours and omit unverified weekend sessions. They
remain provisional. India source and branches were not changed.

## Existing deliverables and unresolved sources

Dashboard [PR #11](https://github.com/prs-016/indicatorlab/pull/11) and collector
[draft PR #12](https://github.com/prs-016/indicatorlab/pull/12) were already
pushed on November 26. Both merge-tree checks against main `aaeba14` were clean
on November 29. Neither fact means merged, deployed or live on CloudFront.
The existing collector targets us-east-2 and references the shared table;
deployment still needs the team's cost approval.

HSI [PR #2287](https://github.com/HKUDS/Vibe-Trading/pull/2287) has a local
current-main refresh preserving the now-upstream NIFTY 100 registration. It
remains universe/registration only, separate from quotes, fees and B6. The
November 29 real smoke still returns 85 Wikipedia names against the dated
95-name reference (84 overlap); it rejects before price access. Full-period
price coverage is not measured. Equal-count changed membership also rejects.
The earlier 95/95 price diagnostic covers November 2–24 only and is not a
successful HSI benchmark. Maintainers must reconcile the source/reference.

The study uses the explicitly dated operational 95-name snapshot, not the
rejected production Wikipedia universe. Retrospective membership, historical
current lots, price-adjustment vintages and approximate multiple-testing
calibration prevent treating its results as certified live-trading evidence.
Three empty closed-session vendor rows were audited in TRAIN only; the nominee
and all five TEST target paths stayed unchanged. Original outputs are retained.

## Local verification

- IndicatorLab full suite: **1,009 passed, 84 skipped**, 35 warnings.
- New B6 portfolio suite: **15 passed**; broader native/annualisation selection
  previously passed **91**.
- HSI refresh: **1,248 backend passed, 23 skipped**; **1,089 frontend passed**;
  TypeScript and production build passed.
- Black/Ruff checks cover the new HK/B6 modules. Repository safety gates and
  staged whitespace checks are recorded in REVIEW.md.
- Broad Vibe suite initially recorded 23,727 passes, 190 skips and 90
  failures/errors. Retrying only those with native loopback permissions and
  isolated missing dependencies resolved 76, skipped 12, and left **two**:
  an existing custom-provider CLI `typer` NameError and a 50 ms alignment timing
  gate. Both also fail on an unchanged `2c4f208e` source export (474.99 ms for
  the baseline timing check). No unrelated CLI/alignment code was changed.
  This is not a claim of one uninterrupted green full-suite run or remote CI.

New November 29 branches and the HSI refresh are **local**, not newly pushed.
Follow PUBLICATION.md for the precise branches; do not push main.
