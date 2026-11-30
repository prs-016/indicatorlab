# Code Review — HK final-week additions

Reviewed: November 29, 2026, America/Los_Angeles.
Scope: `src/hk_final/`, its three test modules, four additive B6 Python files,
HSI loader/registration refresh and the derived HK reports. Existing India/US
implementations were checked for compatibility, not rewritten. This uses the
repository's `docs/codeReviewer.md` checklist; Jack's instruction to preserve
the shared `code_review.md` determines this report's location.

## Summary

The additions follow the existing source/test/results structure and separate
upstream engine code from local empirical reports. No must-fix defect remains
in the tested scope. Important scientific and acceptance limitations remain;
neither local passes nor positive sample Sharpe certify an investable strategy.

The weekly ledger initially trimmed midweek gains against a fixed dollar level.
That defect was corrected to retain only the outstanding weekly transfer
budget, with regressions for midweek profits and an inverse-FX path. The
accepted native/sample outputs were produced after the correction. Frozen
strategy TEST paths were not tuned or repeated.

## Repo structure

| DS3 element | Present and used |
|---|---|
| Reusable source and tests | `src/hk_final/`, `tests/test_hk_final*.py` |
| Dependency setup | `requirements.txt`, including `exchange-calendars` |
| Results and slides | `results/final/`, `results/cross_market/`, `results/for_slides/jack.md` |
| Private vendor data | Kept under ignored local `data/hk_final/`; no `.npz` files in the publication index |
| Existing UI/infra/India | Preserved; no unrelated app or deployment edits |
| Vibe contribution structure | `agent/backtest/`, `agent/tests/`, public documentation under `wiki/docs/` |

## Test coverage

IndicatorLab: **1,009 passed / 84 skipped**, 35 warnings. HK fixtures exercise
HK-only/missing-market reports, hand-computed decay, null denominators,
nonfinite values, actual B4 index loading, path containment, preservation of
Jamal's scaffold, prior-input schedules, calendar rejection and the actual
India `SessionCalendar` special-session/unknown-date contract.

B6: **15 passed**, covering weight validation, single-market delegation, FX
causality/constant-rate equivalence, holiday mismatch, cash conservation,
three currencies, flow-free contribution attribution, native India costs and
settlement, HK lots/duty, midweek profits and unknown future targets. The
broader native-engine/annualisation selection passed 91 tests. No line-coverage
percentage was measured.

HSI refresh: **1,248 backend passed / 23 skipped**, **1,089 frontend passed**,
TypeScript and production build passed. Source count/membership rejection,
cache isolation, canonical symbols, API/CLI/tool maps, NIFTY coexistence and
UI registration are covered. The only NIFTY test change permits the additional
HSI description token while preserving its old-text and exact-set assertions.

The broad Vibe suite recorded 23,727 passed / 190 skipped / 90 failures-errors
initially. Isolated dependencies, current editable source and native loopback
permissions resolved 76, skipped 12, and left two baseline failures. Both
reproduce on unchanged upstream `2c4f208e`: custom-provider CLI missing `typer`,
and the alignment performance gate (baseline 474.99 ms versus 50 ms). Those
sources are unchanged by B6. This is **not** a single green full-suite run.
Remote platform/hash-lock CI remains to be run after publication.

Black/Ruff pass for the new HK and B6 modules and six standalone HSI files.
Black formatting of shared HSI registration/test files is restricted to new
ranges to avoid reformatting upstream. Both Vibe safety-gate runs passed, with
the existing `providers/settings.py` environment-pop warning. Staged whitespace
and publication checks must also pass before the local final commits.

## Findings

### `src/hk_final/three_market.py` (lines 216–241) — India sessions

**Issue:** Historical calendar acceptance. **Severity:** Should fix before
claiming joint B3/B6 acceptance.

The existing reviewed India map begins after the research cutoff. The saved
sample's regular-weekday approximation cannot establish historical special
sessions. The optional shared strict-calendar hook is implemented/tested;
Jamal must supply/review a historical map and FX publication contract. The
saved samples remain marked provisional. No result should be silently replaced.

### `src/hk_final/compare.py` (lines 144–155, 252–283) — report inputs

**Issue:** Missing shared empirical inputs. **Severity:** Should fix before
claiming completed B5 comparison.

The actual B4 format is accepted, including truncation metadata, and existing
India/US cells are preserved. No matched real three-market attention-factor
output or complete trial ledger was located. Long-only portfolio Sharpe must
not fill the long-short field; absent empirical fields remain null.

### `src/hk_final/package.py` (lines 75–90) — DSR reporting

**Issue:** Approximate historical search correction. **Severity:** Should fix
before claiming calibrated significance.

The 391 known invocations are conservatively counted, but dispersion for all
earlier trials is unavailable. The report labels DSR exploratory/approximate,
retains original results and never upgrades any DROP. A complete ledger or
new independently preregistered future sample is needed for stronger claims.

### `wiki/docs/hsi-universe-policy.md` (lines 106–124) in the HSI PR

**Issue:** Constituent source/reference disagreement. **Severity:** Should fix
before presenting a real full-period HSI benchmark as usable.

The November 29 smoke observes 85 names versus the dated 95-name reference,
with only 84 overlapping. Strict v4 rejection is deliberate; same-count swaps
also reject. Price coverage was not attempted in that production run. A
maintainer must decide the source/reference policy against dated evidence.

## Checklist for Jack and the team

- [ ] Obtain Jamal's reviewed historical NSE calendar and agree FX timing.
- [ ] Attach actual matched B4/B5 factor/return inputs and full trial ledger.
- [ ] Keep approximate statistics, adjustment/lot and survivorship disclosures.
- [ ] Resolve the production HSI roster/reference policy with maintainers.
- [ ] Push feature branches, obtain CI/reviews, and update the existing HSI PR.
- [ ] Obtain separate team approval before any AWS deployment.
