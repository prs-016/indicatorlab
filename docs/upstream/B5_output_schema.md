# B5 cross-market report

Run the report generator on a B4 envelope or the [B4 run index](B4_output_schema.md).
The two destination files must be new.

```bash
python -m src.cross_market_b5 /path/to/b4/index.json \
  --json /path/to/b5_report.json --markdown /path/to/b5_report.md
```

The JSON follows the Final Week guide's dashboard contract. This shape example
uses zeroes and nulls as schema placeholders.

```json
{
  "run_id": "example",
  "markets": ["us", "in", "hk"],
  "factors": [
    {
      "name": "example_factor",
      "us": {"ic_mean": 0, "ic_ir": 0, "ls_sharpe_local": null, "ls_sharpe_usd": null},
      "in": null,
      "hk": null,
      "decay_vs_us": {"in": null, "hk": null},
      "deflated_sharpe": {"us": null, "in": null, "hk": null}
    }
  ]
}
```

- A missing or failed factor-market pair is `null`. An observed pair can also
  have individual unavailable metrics. Native B4 IC output may lack costed
  long-short Sharpe. Use the real local/USD values supplied by B4 with B3.
- The dashboard's scalar decay is the signed IC mean ratio, market divided by
  US. Markdown includes the same ratio for all four metrics. Missing values
  and a zero or near-zero US denominator produce unavailable ratios.
- To calculate Deflated Sharpe, supply `--vibe-agent /path/to/Vibe-Trading/agent`
  and `--trial-ledger /path/to/ledger.json`. The ledger must attest completeness
  across all markets and variants searched with `complete: true`,
  `return_frequency: "daily"`, `n_trials`, and
  `per_observation_sharpes` of matching length. Each calculated factor-market
  pair also needs at least 30 finite, varying observations in
  `net_daily_returns_usd`. The generator calls Vibe-Trading's existing DSR
  implementation with the full ledger. Without those inputs the corresponding
  DSR is `null`.
- The report uses Jack's B4 reader and B5 calculation for all markets. A
  truncated B4 top list can leave valid factors absent from some market blocks.
  Markdown reports this for indexed B4 runs.
