# Indicator Lab handover

State as of December 1, 2026. Indicator Lab measures attention to stocks from two sources:
- Reddit: what people are saying.
- Wikipedia: who is looking things up.

It covers the S&P 500, NIFTY 100 and Hang Seng. Each source becomes one weekly table with one spike rule. Strategies built on these signals are tested against random baselines on a held-out test period.

## Where things are

| What | Where |
|---|---|
| Team dashboard (all markets, search, About) | https://main.d163d11hbc5nnd.amplifyapp.com (Amplify app `d163d11hbc5nnd`, branch `main`) |
| Joshua's dashboard (US + India history) | https://d2au8q59x7fud6.cloudfront.net (stack `indicatorlab-dashboard`) |
| API (FastAPI on Lambda) | https://emg4blveountmyr2ghpbxibrpe0zaehq.lambda-url.us-east-2.on.aws (`/health` lists table ages) |
| Shared data | `s3://indicatorlab-data` (us-east-2): `processed/` tables, `raw/`, `analyze/` search cache |
| Design doc | `docs/DESIGN_DOC.md` |
| AWS setup steps | `infra/README.md` |
| Agent and repo guide | `docs/AGENTS.md`, `AGENTS.md` |

## What runs on AWS (us-east-2)

| Job | Owner | Schedule | Writes | Alarm |
|---|---|---|---|---|
| `indicatorlab-wikipedia-daily` | James | 06:00 UTC daily | `raw/wikipedia/`, `processed/wiki_current.parquet`, `processed/wiki_weekly_recent.parquet` | `indicatorlab-wikipedia-daily-errors`, `-no-rows` |
| `indicatorlab-reddit-hourly` | Joshua | hourly | Reddit posts and state | `indicatorlab-reddit-hourly-errors`, `-no-posts` |
| Reddit publish / weekly | Joshua | 23:00 UTC daily / Mon 08:00 UTC | `processed/reddit_*` | `indicatorlab-reddit-publish-missed`, `-weekly-missed` |
| `indicatorlab-api` | James | on request | read only | — |
| `indicatorlab-analyze` (search worker) | James | on request | `analyze/` cache | — |
| HK live quotes (`indicatorlab-hk-live-lambda-*`) | Jack | HK trading sessions + heartbeat | DynamoDB `indicatorlab-live-hk`, `raw/live/hk/current/latest.json` | collector and ingestion alarms |
| `indicatorlab-hk-dashboard-data` | Jack | 10:30 UTC Mon–Fri | `processed/hk_dashboard/` | errors alarm |
| India live quotes (stack `indicatorlab-india-live`) | Jamal | 09:05–15:40 IST, ECS service + 1-minute watchdog | DynamoDB `indicatorlab-live-india` | stale-ingestion alarm, SNS `indicatorlab-india-alerts` |

- **Secrets** live in `.env` locally and in SSM on AWS (`/indicatorlab/gemini_api_key`). Lambda environment variables hold the Wikimedia contact and the India historical token. Never commit or print them.
- **Wikipedia job permissions:** its role (`indicatorlab-wikipedia-role`) may write only its three outputs. If the job gains a new output file, add that file to the role's `s3:PutObject` list and to `infra/README.md`. The job writes `wiki_current` first, so a missing permission still refreshes the hot list but fails the run. Check for the `wrote {...}` log line, not just the website.

## Refresh the team dashboard

The Amplify site is a static copy:
- Joshua's hosted page;
- our pages: Wikipedia, stock search, About, strategy upload, India pages;
- Joshua's Hong Kong pages.

India quotes are read live from the API. Everything else, including HK quotes, is fixed at build time. Rebuild before a demo:

```bash
aws s3 cp s3://indicatorlab-dashboard-sitebucket-a7kolzfzaadx build/team_dashboard_snapshot --recursive  # read only
.venv/bin/python -c "from pathlib import Path; from src.hk_dashboard.snapshot import SnapshotData; \
SnapshotData('s3://indicatorlab-data').write(Path('build/team_dashboard_snapshot'))"                 # HK pages
.venv/bin/python -m src.india_dashboard_snapshot build/team_dashboard_snapshot                         # India pages
.venv/bin/python -m src.wiki_dashboard_stage                                                           # -> build/team_dashboard_staging
```

Then deploy:
1. Zip `build/team_dashboard_staging`.
2. `aws amplify create-deployment --app-id d163d11hbc5nnd --branch-name main`.
3. `curl -T` the zip to the returned `zipUploadUrl`.
4. `aws amplify start-deployment ... --job-id <id>`.
5. Poll `aws amplify get-job`.

If Joshua's page changes, the staging script stops with "dashboard page changed" rather than ship a broken copy. If that happens, update the anchor constants in `src/wiki_dashboard_stage.py`.

**Market bar:** each market button switches the market of the current page (`?market=hk`, `?market=in`), and the chosen market stays as you move between tabs. India's Stock tab opens the stock search, `#stock/in/{TICKER}`.

## Research rules to keep

- **Research cutoff:** research data stops on Oct 31, 2026 (`holdout_start: 2026-11-01` in `config.yaml`). Later weeks are display only and shaded as live on charts.
- **Data split:** US Wikipedia train is 2016-06 to 2021-12 and test is 2022-01 to 2026-10. A strategy is chosen on train results and run once on test.
- **Spike rule** (`config.yaml` `spike`, `src/reddit/spike_rule.py`): a week is a spike when its count is at least 1.5× the median of the previous 8 weeks (the week itself excluded), and its robust z-score against earlier weeks is at least 2.
- **Minimum volume:** the search reports "not enough chatter" below 20 Reddit mentions or 2,000 Wikipedia views a week.
- **India strategy results** on the dashboard are Jamal's PROVISIONAL backtests, with final PM decisions pending. Keep that label.

## Open items

1. **Wikipedia alarm.** `indicatorlab-wikipedia-daily-errors` should return to OK after the Dec 2 06:00 UTC run. Runs failed Nov 30–Dec 1 on the missing permission, which was fixed Dec 1.
2. **India live quotes.** Collection was switched on Dec 1. Check after the first session, Dec 2 from 09:15 IST: `/live/india` should list quotes, and the stale-ingestion alarm should stay OK.
3. **Git.** Commit the `wikipedia` branch work, then open a new PR from `wikipedia` to `main`. PR #14 is already merged.
4. **Upstream.** Vibe-Trading PR #2352 (NIFTY 100 universe, Jamal) is merged. Jack's Hang Seng PR is open.
5. **Known limits:**
   - India and HK have no Reddit rows in the shared tables, because Arctic Shift often refuses keyword searches.
   - HK history charts are empty until the shared weekly tables get HK rows.
   - A first-time search of a busy spike week can take up to about 4 minutes.
