<div align="center">

# IndicatorLab

**Investigate what drew attention to a stock. Inspect the evidence. Test whether the signal held up.**

[![UC San Diego DS3 · Research project](docs/readme-assets/ds3_badge.png)](https://github.com/prs-016/indicatorlab)
[![Python 3.13 development environment](docs/readme-assets/python_badge.png)](#quick-start)
[![Markets · US, India and Hong Kong](docs/readme-assets/markets_badge.png)](#market-support)
[![NIFTY 100 · Merged upstream](docs/readme-assets/nifty_badge.png)](https://github.com/HKUDS/Vibe-Trading/pull/2352)

[Overview](#overview) · [Dashboard](#dashboard-and-demonstrations) · [Architecture](#architecture) · [AWS](#aws-integration-and-implementation) · [Research](#research-and-results) · [Quick start](#quick-start) · [Team](#team)

</div>

---

## Overview

A price chart can tell you when a stock moved. Understanding the move often means checking discussion threads, news and reference pages, then deciding whether the surge in attention was unusual for that company. IndicatorLab brings the attention measures and their supporting records into one workflow for investors, analysts and quantitative researchers.

The project tracks Reddit discussion and Wikipedia pageviews and edits alongside market prices. It uses financial sentiment to characterize the text and evaluates trading hypotheses against historical benchmarks, trading costs and randomized timing controls. An attention spike identifies a period worth investigating. A repeatable trading edge requires separate evidence.

## Key capabilities

| Capability | What you can do | Implementation status |
| --- | --- | --- |
| **Reddit attention** | Review weekly mentions, source coverage and top posts. Find company references using aliases, tickers, cashtags and context. | **On `main`** · pipeline, local dashboard and API. **Separate branch** · on-demand work on the [Reddit branch](https://github.com/prs-016/indicatorlab/tree/reddit-on-demand). |
| **Wikipedia attention** | Compare weekly views and edits, then inspect supporting revisions and summaries. | **On `main`** · India title registry. **Separate branch** · collection, analysis and shared dashboard on the [Wikipedia branch](https://github.com/prs-016/indicatorlab/tree/wikipedia). |
| **Financial sentiment** | Score positive, neutral and negative text with the shared FinBERT scorer. | **On `main`** · shared scorer. **Separate branch** · Wikipedia revision scoring on the Wikipedia branch. |
| **Market data and identity** | Resolve India stock symbols and handle market-specific input, calendars and quote timestamps. | **On `main`** · India resolver and collector code. **Separate branches** · Hong Kong tools. Hosted quote freshness requires a separate check. |
| **Research evaluation** | Compare frozen rules with a benchmark and matched randomized entries, and measure what changes when inputs are removed. | **On `main`** · published US study and provisional India evidence. **Separate branch** · published HK–US study. Comparable India input gaps remain documented. |
| **Evidence-linked explanations** | Summarize a spike from selected posts and edits, with reasons linked to their source IDs. | **Planned** · the Gemini workflow is specified. A validated production response and end-to-end integration were not verified. |

## Dashboard and demonstrations

The `main` branch includes a [local Reddit research dashboard](frontend/reddit_dashboard/) and [Reddit API](src/api/reddit_routes.py). James’s separate dashboard shows tracked-stock attention, price history, sentiment, and supporting posts and edits. Its source and startup instructions are on the [Wikipedia dashboard branch](https://github.com/prs-016/indicatorlab/blob/0f5001c32f529e39c895190dbc8fe8493aca54f0/frontend/dashboard/README.md). Jack’s [Hong Kong dashboard](https://github.com/prs-016/indicatorlab/blob/9f2a9c4390d0d021f05db197aad65e3a0fe1e4e9/docs/hk_dashboard.md) documents local launch, saved research and quote integration.

<div align="center">
  <img src="docs/readme-assets/oracle_spike.png" alt="Oracle, week of September 8, 2025: Wikipedia views were 9.6 times baseline and weekly abnormal return was plus 23 percent." width="90%">
  <br>
  <sub>Evidence graphic from a saved real-data API check. Oracle released earnings on September 9, 2025.</sub>
</div>

For a walkthrough, select **ORCL**, inspect the week of **September 8, 2025**, and compare the attention spike with the abnormal price move and dated issuer announcement. The two measurements were recorded in the same week. The saved case does not establish which event caused the attention or support a prediction about the next week. [Recorded API finding](https://github.com/prs-016/indicatorlab/blob/0f5001c32f529e39c895190dbc8fe8493aca54f0/docs/wikipedia/week3_report.md#3-api-built-locally-deploy-waits-for-the-aws-resources) · [Oracle earnings release](https://investor.oracle.com/investor-news/news-details/2025/Oracle-Announces-Fiscal-Year-2026-First-Quarter-Financial-Results/default.aspx)

A current hosted URL, a verified dashboard screenshot or recording, and a real citation-checked Gemini output were unavailable for this draft. The graphic above uses archived result values.

---

## Architecture

```mermaid
flowchart LR
    R["Reddit posts · Arctic Shift"] --> N["Normalize, match tickers<br/>and aggregate by week"]
    W["Wikimedia views, revisions and diffs"] --> N
    P["Historical prices"] --> E["Research evaluation<br/>Costs, benchmarks and timing controls"]
    Q["Market quote collectors"] -. "live writes unverified" .-> D["DynamoDB latest quotes<br/>S3 snapshots"]
    N --> A["Attention ratios and spike flags"]
    N --> F["FinBERT sentiment"]
    A --> T["Processed Parquet<br/>Local files or S3"]
    F --> T
    T --> E
    T --> API["FastAPI read endpoints"]
    D -. "live read integration unverified" .-> API
    S["Ticker selection and market identity"] --> UI["Dashboard · HTML and Chart.js"]
    API --> UI
    UI -. Selected evidence .-> G["Gemini explanation<br/>Specified workflow"]
```

The diagram covers the reviewed components across branches. Scheduled collection runs independently of browsing. Local research reads saved data, and cloud templates provide scheduled jobs, logging and alarms. Dotted paths identify the specified explanation workflow and unverified live-data integration.

<details>
<summary><strong>Storage, scheduling and deployment boundaries</strong></summary>

- **Tables and evidence.** Processed Parquet tables serve the API and historical research. Source IDs, revision timestamps and edit summaries support drill-down.
- **Quotes.** DynamoDB stores latest quotes, while S3 retains timestamped snapshots. Exchange timestamps describe the market observation. Receipt timestamps describe ingestion.
- **Cloud infrastructure.** Templates cover Reddit collection, scheduled jobs, monitoring, a static web origin, and the India Fargate collector. The India deployment template and validation are documented separately from runtime activation.

[Infrastructure index](infra/README.md) · [Reddit template](infra/reddit/template.yaml) · [India collector guide](https://github.com/prs-016/indicatorlab/blob/6ee9b2bbe5360fe5aca1143c38bedd2fc169927a/infra/india_live/README.md)

</details>

## AWS integration and implementation

IndicatorLab uses AWS to persist market evidence, run an India-market collection workload, monitor ingestion, and deliver a historical-data dashboard. **AWS is part of the implemented system**, rather than a proposed future integration; however, deploying infrastructure does not by itself prove a full live-data pipeline.

### AWS services and their roles

| AWS service | Purpose in IndicatorLab | Implementation boundary |
| --- | --- | --- |
| **Amazon ECS on Fargate** | Runs the containerized India NIFTY 100 market-quote collector without managing EC2 servers. | India service and ARM64 task definition deployed; collection is manually started for approved market sessions, not continuously enabled. |
| **Amazon ECR** | Stores the versioned collector image used by ECS. | Deployed image is pinned to a reviewed build, rather than pulled from an unreviewed `latest` tag. |
| **Amazon DynamoDB** | Holds normalized latest-quote records so an API can retrieve recent observations. | Table and write path provisioned; real-session quote ingestion still requires verification. |
| **Amazon S3** | Stores timestamped Parquet snapshots and separately approved historical datasets for reproducible analysis and dashboard reads. | Historical India dataset uploaded; live Parquet writes still require an open-session verification. |
| **AWS Lambda, EventBridge Scheduler** | Support watchdog checks and planned start/stop automation around the India trading session. | Monitoring infrastructure deployed; automated service schedules intentionally disabled pending end-to-end checks. |
| **Amazon CloudWatch and SNS** | Capture logs, monitor stale ingestion, and notify maintainers of failures. | Alert topic and notification test completed; a real stale-data incident remains to be verified. |
| **Amazon CloudFront** | Serves the web dashboard over HTTPS. | Historical-data dashboard deployed; it is clearly labeled *Historical Data — Not Live*. |
| **AWS CloudFormation and IAM** | Define reproducible AWS resources and restrict service identities to the resources they need. | Infrastructure-as-code templates and scoped roles exist in the repository. |

### Why this architecture

```mermaid
flowchart LR
    NSE["Authorized market-data source"] --> ECS["ECS/Fargate India collector"]
    ECR["ECR image"] --> ECS
    ECS -. "live writes unverified" .-> DB["DynamoDB latest quotes"]
    ECS -. "live writes unverified" .-> S3["S3 timestamped Parquet"]
    DB -. "live reads unverified" .-> API["Read-only API"]
    S3 -. "live reads unverified" .-> API
    API --> WEB["CloudFront dashboard"]
    ECS --> LOG["CloudWatch logs/metrics"]
    WATCH["Lambda watchdog"] --> LOG
    LOG --> SNS["SNS alerts"]
    SCHED["EventBridge Scheduler — disabled"] -.-> ECS
```

Fargate runs a Python collector without a standing virtual machine. DynamoDB fits **low-latency lookups** for a stock's recent quote, while S3 fits **durable historical snapshots** and Parquet research files; they serve different access patterns. CloudFront distributes the front end independently from collection. CloudFormation makes the infrastructure repeatable, and logs/alarms let the team detect failures. The dashboard and historical API can serve previously staged data even when the live collector is stopped. Dotted live-data paths remain unverified; the separate historical dashboard does not establish live quote delivery.

### Deployment and reproducibility

Start with the [infrastructure index](infra/README.md), [India deployment runbook](https://github.com/prs-016/indicatorlab/blob/6ee9b2bbe5360fe5aca1143c38bedd2fc169927a/infra/india_live/README.md), and [India CloudFormation template](https://github.com/prs-016/indicatorlab/blob/6ee9b2bbe5360fe5aca1143c38bedd2fc169927a/infra/india_live/template.yaml). The pinned Ohio runbook and template supersede the older Oregon instructions in this research checkout. They define the actual build inputs, parameters, AWS permissions, task behavior, schedules, and validation procedure; **use the runbook rather than inventing resource names or deploying a second stack**.

1. **Prepare** an AWS account and CLI profile with permissions for the stack's CloudFormation, IAM, ECS/Fargate, ECR, S3, DynamoDB, Lambda, CloudWatch, SNS, and EventBridge resources. Choose the target Region (the reviewed India deployment uses `us-east-2`). Obtain authorization and credentials for the chosen market-data provider. Never commit credentials.
2. **Build and publish** the documented Linux/ARM64 collector image to ECR. Use the reviewed universe, calendar, provider configuration, and a fixed image tag or digest. Follow the deployment runbook for exact commands and parameters.
3. **Deploy the CloudFormation template with execution disabled**: zero ECS desired tasks and disabled schedules. Inspect the change set and created resources before enabling anything. Provide an alert topic/subscription if using SNS monitoring.
4. **Validate safely** with local focused tests, CloudFormation validation, image/runtime checks, and AWS resource status. Only after approval, manually run the collector during an NSE trading session and confirm real quote rows in DynamoDB, corresponding Parquet objects in S3, read-only API responses, dashboard freshness, and alarm delivery. Do not report synthetic fixtures or market-closed log entries as proof of live ingestion.
5. **Enable recurring operation only after acceptance** of feed licensing, provider cadence, storage correctness, monitor behavior, and operating cost. Revert the ECS desired count to zero and keep schedules disabled when not in use.

For the reviewed Ohio environment, these **read-only** checks illustrate how to confirm the running configuration:

```bash
export AWS_PROFILE=Jamaal-IndicatorLab AWS_REGION=us-east-2 AWS_PAGER=""
aws cloudformation describe-stacks --stack-name indicatorlab-india-live \
  --query 'Stacks[0].StackStatus' --output text
aws ecs describe-services \
  --cluster indicatorlab-india-live-Cluster-CYTE6QC1GPGw \
  --services indicatorlab-india-live-Service-Z392PJgr9HuK \
  --query 'services[0].[desiredCount,runningCount,taskDefinition]' --output table
```

The existing India deployment has an ECS cluster/service and a published collector image. On November 30, a manual ECS start produced a **market-closed** log with `quotes=0`, and the service was stopped afterward. That confirmed task execution and session gating, **not** successful live quote ingestion. The separate historical India dashboard is available at [Historical India data](https://d2au8q59x7fud6.cloudfront.net/#india-history); its staged historical records are not live market prices. Availability and authentication can vary by deployment.

### Security, resource management, and cost

- **Credentials:** Use AWS profiles/roles and approved secret storage (such as Systems Manager Parameter Store SecureString) for provider tokens. Never put API tokens or AWS access keys in Git, browser responses, container images, or README examples.
- **Least privilege:** Separate task execution, quote writes, watchdog monitoring, and deployment roles. Restrict DynamoDB writes to the India table, S3 writes to the designated prefix, and log/metric access to appropriate resources. Keep historical data private and require authentication for protected APIs.
- **Resource controls:** Run the collector only within approved exchange sessions; keep ECS `desiredCount=0` and schedules disabled while testing. Use bounded retries, rate limits, watchdog alerts, and retention settings to prevent unnecessary work or storage growth.
- **Costs:** ECS Fargate compute time, CloudWatch logs, DynamoDB requests/storage, S3 objects/requests, data transfer, and API/CloudFront traffic can incur charges. Check AWS Cost Explorer/Budgets and stop idle services. **No measured monthly cost is claimed here**; costs depend on actual use, Region, and retention.

**AWS rubric evidence:** meaningful integration (deployed ECS, S3 historical storage, CloudFront); architectural rationale (collect → store → API → dashboard); security/resource controls (scoped IAM, secrets, zero-task safe state); and reproducibility (repository CloudFormation template, runbook, and validation commands). The remaining live-ingestion check is disclosed rather than represented as complete.

---

## Attention analysis and explanations

| Signal | Measurement | Interpretation |
| --- | --- | --- |
| **Reddit mentions** | Weekly matched posts in configured communities | How actively people discussed a company in the observed communities |
| **Wikipedia pageviews** | Weekly user views of mapped articles | How much readers sought information about the mapped entity |
| **Wikipedia edits** | Weekly revisions and available changed text | When and how the article changed |

The weekly Reddit attention pipeline on `main` and the tracked-series Wikipedia pipeline on the Wikipedia branch use the same configured spike rule. It compares each source with the median of its **previous eight weeks**. It combines an offset-smoothed ratio of at least **1.5×** with a robust deviation score of at least **2**, using earlier weeks to estimate typical variation. Missing or undefined comparisons do not generate a spike. [Reddit spike rule](src/reddit/spike_rule.py) · [Wikipedia spike rule](https://github.com/prs-016/indicatorlab/blob/0f5001c32f529e39c895190dbc8fe8493aca54f0/src/wiki_attention.py#L147-L170) · [Reddit pipeline](docs/reddit/README.md)

**FinBERT.** The pinned finance-tuned model returns positive, neutral and negative probabilities. A net score subtracts negative probability from positive probability. The shared scorer supports both sources. In a 49-item human-labeled Reddit comparison, FinBERT achieved **61.2% accuracy** and **0.597 macro F1**, versus **38.8%** and **0.383** for VADER. The sample is small, and positive recall for FinBERT was **46.7%**. [Shared scorer](src/sentiment/finbert_scorer.py) · [Saved evaluation rows](https://github.com/prs-016/indicatorlab/blob/fc620100e59c9949e610f4c4bc56b84e75983439/results/reddit/tables/human120_scorer_comparison.csv)

**Gemini.** The specified workflow passes a bounded set of posts, revisions and measured values, requires each proposed reason to cite a supplied evidence ID, and treats invalid output as unavailable. This remains a documented design. The reviewed dashboard’s evidence panels are the demonstrated path.

## Market support

| Market | Supported scope | Evidence boundary |
| --- | --- | --- |
| 🇺🇸 **United States** | Tracked-stock Reddit and Wikipedia research, price comparisons, SPY benchmarking and historical strategy evaluation. | Coverage varies by study and source. Selected study baskets differ from full historical index membership. |
| 🇮🇳 **India** | NSE/BSE normalization, NIFTY 100 registry, India-specific live collector and exchange-calendar inputs. | **100** company records, **88** exact English articles, **9** parent proxies, **2** group proxies, and **1** unavailable. Proxies are opt-in and represent broader corporate attention. |
| 🇭🇰 **Hong Kong** | HSI research, market-specific symbol handling, sessions, FX, costs and a dashboard integration. | [HK market and research branch](https://github.com/prs-016/indicatorlab/tree/1c96116da68a44defe93fa5e4203281bc6ec151f), with separate collector and dashboard branches. Three-market hosted integration is unverified. |

[India resolver handoff](docs/india_symbols_n1.md) · [India Wikipedia coverage](config/india_wiki_coverage.csv) · [Proxy evidence](config/india_wiki_identity_review.json) · [HK dashboard](https://github.com/prs-016/indicatorlab/blob/9f2a9c4390d0d021f05db197aad65e3a0fe1e4e9/docs/hk_dashboard.md)

## Research and results

The research freezes hypotheses, separates train from test chronologically, uses later-session execution, applies transaction costs, and compares net results with benchmarks and matched random timing. Rank information coefficient measures the relationship between score rank and subsequent return rank. Sharpe measures return per unit of volatility. Drop-one runs probe the importance of individual inputs.

The US, Hong Kong, and India studies use different datasets or evaluation periods, so the results should not be compared directly across studies.

| Study | Verified result | Interpretation |
| --- | --- | --- |
| **US WATM** | Train/test Sharpe **1.817 / 0.369**. Test SPY Sharpe **0.656**. Matched timing percentile fell from **98.5%** to **33.5%**. | **Drop.** Strong training timing did not persist. Test ended September 30, 2025. |
| **HK–US residual repair** | HK test Sharpe **0.371** vs **0.119** local benchmark. US test Sharpe **0.697** vs **0.719**. | Both failed a research gate. Test ended October 31, 2026 and included an earlier observed interval. |
| **India reconstruction and diagnostics** | The separate eight-stock package contains eight completed **provisional** portfolio diagnostics and two non-evaluable factors. The comparable later study accepted **0 of 1,496** recovered 2025 price rows. | The provisional evidence and the later blocked evaluation have different scopes. A comparable India result is unavailable for the latter study. |

<div align="center">
  <img src="docs/readme-assets/watm_timing_controls.png" alt="WATM training and test Sharpe against SPY and 200 randomized timing controls per split." width="90%">
  <br>
  <sub>Real historical evaluation and simulated matched timing controls. The same WATM rule went from well above most training controls to below most test controls.</sub>
</div>

<details>
<summary><strong>Study dates, comparability and evidence packages</strong></summary>

- **Frozen US study.** Training ran June 1, 2016–December 31, 2021. Testing ran January 1, 2022–September 30, 2025. The [portable study](india_research/submission/week3_complex_v1_2_20261123/README.md) includes [full metrics](india_research/submission/week3_complex_v1_2_20261123/market_results.csv), frozen rules, ablations, and **1,200** completed random-timing comparisons across three strategies and two splits. Use [research setup](docs/india_week3_research.md) to interpret or test the implementation.
- **HK–US extension.** Uses the same headline train dates and tests through October 31, 2026. The local HSI benchmark is a price index, while SPY is dividend-inclusive. FX marks, local costs, cash exposure, and session timing affect comparability. [Study report](https://github.com/prs-016/indicatorlab/blob/1c96116da68a44defe93fa5e4203281bc6ec151f/results/hk/week4/THREE_STRATEGY_REPORT.md) · [Result rows](https://github.com/prs-016/indicatorlab/blob/1c96116da68a44defe93fa5e4203281bc6ec151f/results/hk/week4/three_strategy_results.csv)
- **Original India research.** See the [portable report](india_research/submission/india_review_v1_20261101/report.md), [Strategy Log](india_research/submission/india_review_v1_20261101/strategy_log.md), [bundle guide](india_research/submission/india_review_v1_20261101/README.md), [methodology](docs/india_backtesting_methodology.md) and [code review](code_review.md). Licensed price data and local archives are excluded. The original verification script checks saved evidence without running backtests.

</details>

## Open-source contributions to Vibe-Trading

**Merged · NIFTY 100 Alpha Zoo benchmark.** [Upstream PR #2352](https://github.com/HKUDS/Vibe-Trading/pull/2352) adds selection of the official current NIFTY 100 universe through existing India market infrastructure. It supports API, CLI and frontend discovery, reports source and missing-data provenance, and labels OHLC4 as a proxy when observed VWAP is unavailable. A saved 2016–September 2025 benchmark returned prices for **97 of 100** names and evaluated **100** factors with one skipped. This is factor-benchmark evidence.

**Submitted · Hang Seng / HSI.** [Upstream PR #2287](https://github.com/HKUDS/Vibe-Trading/pull/2287) proposes the HSI universe, quote tools and HK market support. [Issue #2351](https://github.com/HKUDS/Vibe-Trading/issues/2351) tracks the broader cross-market benchmark design. [Attention extensions](docs/upstream/sentiment_attention_issue.md) are described separately as proposed work.

---

## Quick start

Use **Python 3.13** for the reviewed development setup. Run the following from a terminal with Git and Python available.

```bash
git clone https://github.com/prs-016/indicatorlab.git
cd indicatorlab
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

For optional integrations, initialize local environment settings with `cp -n .env.example .env`. Populate only the credentials your workflow requires. Keep `.env` outside version control. Market universes, ticker matching, research windows, and spike parameters are in [config.yaml](config.yaml). The offline tests and evidence verifier need no provider keys.

### Run the local Reddit dashboard

```bash
python -m src.reddit.dashboard_server --port 8765
```

Open [localhost:8765](http://localhost:8765). The dashboard reads saved outputs and may show empty panels in a fresh clone. Follow the [Reddit guide](docs/reddit/README.md#dashboard) for data sources and output locations. Starting the server does not start collection.

### Run the API on main

```bash
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Open [localhost:8000/docs](http://localhost:8000/docs). The `main` app mounts the Reddit routes. Set `INDICATORLAB_DATA_URI` to the directory containing approved processed Reddit tables to populate responses. The separate [Wikipedia dashboard instructions](https://github.com/prs-016/indicatorlab/blob/0f5001c32f529e39c895190dbc8fe8493aca54f0/frontend/dashboard/README.md#run-locally) cover James’s app, static frontend, and fixture startup.

### Verify the offline mapping and research evidence

```bash
python -B -m pytest tests/test_india_symbols.py tests/test_india_wiki_coverage.py tests/test_india_wikipedia_adapter.py -q
python -B india_research/submission/india_review_v1_20261101/verify_package.py
```

<details>
<summary><strong>Original-factor integration tests and archive prerequisites</strong></summary>

The original India factor tests use a separate Vibe-Trading checkout at commit `7f6908b7e1b95d971f4151bfaf2382e2ce9485cf`. Provide the path instead of copying its `src` package into IndicatorLab. Both repositories use that package name.

```bash
export VIBE_TRADING_ROOT=/path/to/vibe-Trading
VIBE_PYTHON="$PWD/.venv/bin/python" python -B -m pytest -v -p no:cacheprovider
```

Missing integration prerequisites cause documented skips. The original portable package validates saved metrics and hashes. Raw prices, full official archives and licensed research inputs are excluded. Archive-bound diagnostic and ingestion modules require their documented data and authorization. Read the [India bundle guide](india_research/submission/india_review_v1_20261101/README.md) and [Week 3 research instructions](docs/india_week3_research.md) before running them.

</details>

Agent/teammate guide: [`docs/AGENTS.md`](docs/AGENTS.md).

## Wikipedia attention (James)

Weekly Wikipedia page views and edits for the tracked stocks, with one spike rule shared with the Reddit
side, returns after spikes, edit-summary tags, a Wikipedia-only strategy and API routes.

```bash
cp .env.example .env              # set WIKIMEDIA_CONTACT to your email (Wikimedia requires a contact)
python -m src.wiki_pipeline       # pull views, edits and prices (cached), write data/shared/ tables
python -m src.wiki_titles         # check every configured title against Wikipedia and Wikidata
python -m src.wiki_strategy       # Wikipedia-only strategy vs SPY, equal weight and 200 random portfolios
python -m src.wiki_sentiment      # FinBERT sentiment of the text added to each article, returns tests
python -m src.wiki_complex        # Week 3 strategies S1-S3: IC, Sharpe vs SPY, random entry timing, drop-one, deflated Sharpe
python -m src.wiki_export         # attention records for the API: data/processed/wiki_*.parquet
jupyter lab notebooks/wikipedia.ipynb   # Week 2 results (Restart and Run All)
uvicorn src.api.main:app --reload # /health, /attention/{ticker}, /prices, /edits, /sentiment, /spikes, /hot, /live, /runs
python -m http.server 5173 -d frontend/dashboard   # dashboard v1 (see frontend/dashboard/README.md)
pytest                            # tests, no network needed
```

- **Source:** Wikimedia pageviews API (people only, from Jul 2015; each article counted with all its
  redirects) and the MediaWiki revisions and compare APIs (edit summaries, added text).
- **Matching:** each stock's company article(s) in `config.yaml`, counted from when the page became an
  article (META from late Nov 2019; GOOGL = `Alphabet_Inc.` + `Google`).
- **Spike rule:** baseline = median of the previous 8 weeks; abnormal = log((views + 1) / (baseline + 1));
  spike if views are at least 1.5x the baseline and the robust z-score of abnormal, against the median and
  MAD of *earlier* weeks only (26 needed), is at least 2. Weeks are labelled by their Monday.
- **Holdout:** research uses data before `holdout_start` (2026-11-01); recent data sits in separate `*_recent` files.
  Strategy tests use the team split: train Jun 2016 to Dec 2021, test Jan 2022 to Oct 2026.
- **Sentiment:** FinBERT through the scorer shared with Reddit (`src/sentiment/finbert_scorer.py`).
- Results: [`docs/wikipedia/week2_report.md`](docs/wikipedia/week2_report.md),
  [`docs/wikipedia/week3_report.md`](docs/wikipedia/week3_report.md).

## Any-stock search (dashboard only)

The search bar on every dashboard page takes any US, India or Hong Kong ticker, tracked or not
(`NVDA`, `RELIANCE`, `500325`, `700`). It is for display: none of it feeds a research table or strategy.

```mermaid
flowchart LR
  P[Dashboard page] -- "POST /analyze" --> A[API Lambda]
  A -- cached result --> P
  A -- "async invoke" --> W[Worker Lambda<br/>FinBERT, yfinance, Gemini]
  W -- "analyze/... JSON" --> S[(S3 cache)]
  P -- "GET /analyze/{job_id} every 1.5 s" --> A
  A -- reads --> S
```

1. **Resolve** (`src/resolve.py`): the ticker becomes one `ResolvedStock` (company, Yahoo symbol, Wikipedia
   titles, subreddits). Tracked stocks come from our reviewed lists; others from Wikidata, then a Wikipedia
   search, then Yahoo. India stocks without their own article use the parent or group article Prakhar
   approved, labelled as such on the page (`wiki_proxy`); research never uses those.
2. **Part 1** (`src/analyze/job.py`, `metrics.py`): 104 weeks of Reddit posts (Joshua's
   `src/reddit/on_demand.py`), Wikipedia views (`src/wiki_on_demand.py`, plus the Hindi or Chinese article)
   and prices, with the live spike rule from `config.yaml` (`spike`: 1.5x the 8-week average).
3. **Part 2** for each spike week (newest 10, `analyze.max_spike_weeks`): the top 100 Reddit posts and the
   week's edits, scored with the shared FinBERT, plus a Gemini explanation.
4. **Cache:** everything under `analyze/` in `INDICATORLAB_DATA` (S3 on AWS, `data/` with
   `INDICATORLAB_CACHE=local`). Past spike weeks never expire once every source worked (one with a failed source is redone after 6 hours);
   the current week's numbers expire after 6 hours.

**Gemini rules** (`src/analyze/explain.py`, model in `config.yaml` `gemini.model`):
- It sees only the numbers, the posts and the edits we send, each with an id (`r1`, `e3`).
- Every driver must cite those ids. Unknown ids, no citation, invalid JSON or words of advice and price
  targets are rejected; it gets one retry with the error, and then the page says "unavailable".
- Bot edits, reverts and edits later reverted are listed on the page but never sent.
- The key is in `.env` locally and SSM `/indicatorlab/gemini_api_key` on AWS. It never reaches the browser.

**Run it locally:**

```bash
INDICATORLAB_CACHE=local CORS_ORIGINS=http://localhost:5173 uvicorn src.api.main:app --port 8000
python -m src.wiki_dashboard_stage --api http://127.0.0.1:8000   # needs build/team_dashboard_snapshot/
python -m http.server 5173 -d build/team_dashboard_staging --bind 127.0.0.1
# open http://localhost:5173/#stock/us/NVDA, or http://localhost:5173/#about
```

AWS setup (API and worker Lambdas, SSM key) is in [`infra/README.md`](infra/README.md) step 8b; the
architecture and its tradeoffs are in [`docs/DESIGN_DOC.md`](docs/DESIGN_DOC.md).

## Hong Kong in the shared website

Run `python -B -m src.hk_dashboard.launch --port 8879` and open
`http://127.0.0.1:8879/?market=hk#home`. On Jack's Mac,
`start_hk_dashboard.command` selects the existing Python environment.
See [HK dashboard setup and source boundaries](docs/hk_dashboard.md) for the
existing quote-service connection, display refresh commands, data mounts and
saved strategy results. US behavior and the India control are preserved.

For the shared CloudFront site, install `pip install -r requirements.txt`, then
build with `python -m src.reddit.dashboard_export --hk-root-uri s3://indicatorlab-data`.
This uses shared S3 records without a Mac quote API. See
[static export setup and limits](docs/hk_static_export.md). Building is separate
from publication; no AWS deployment is performed by the build.

## Technology stack

| Layer | Tools |
| --- | --- |
| Dashboard and API | HTML, JavaScript, Chart.js, FastAPI, Uvicorn |
| Acquisition | Arctic Shift, Wikimedia APIs, yfinance and shared Vibe-Trading market loaders |
| Storage and cloud | Parquet, Amazon S3, DynamoDB, ECS/Fargate, Lambda, CloudFormation, CloudFront, CloudWatch |
| Modeling and evaluation | ProsusAI FinBERT, Transformers, PyTorch, pandas, NumPy, SciPy, pytest |
| Planned explanations | Gemini with structured, source-ID-linked responses |

## Team

| Contributor | Project contributions |
| --- | --- |
| [Prakhar Shah](https://github.com/prs-016) | Project management, coordination and technical direction |
| [Joshua](https://github.com/Joshuaamm7) | Reddit ingestion and matching, shared FinBERT scorer, research and AWS pipeline |
| [James](https://github.com/james-mulyono) | Wikimedia collection and research, API integration and shared dashboard |
| [Jack](https://github.com/jaz024) | Hong Kong market integration, quote and dashboard tooling, HK–US portfolio research |
| [Jamaal C. Porchia](https://github.com/Jampip) | India market integration, NIFTY 100 benchmarking, live collector and backtesting research |

## Limitations and future development

- **Coverage and identity.** Reddit archive availability and ticker ambiguity affect counts. Wikipedia parent and group proxies describe broader attention, and multiple tickers can point to the same article.
- **Research comparability.** Current constituent lists introduce survivorship bias when applied historically. Fees, session calendars, FX availability and execution assumptions vary by market. Validated missing inputs are needed before making joint three-market performance claims.
- **Sentiment and explanation.** A finance-trained classifier can misread sarcasm and context. The Gemini integration needs real end-to-end evidence and citation checks.
- **Operational evidence.** Provider latency, missing quotes and market closures affect live freshness. Current hosted availability and full-roster cadence need deployment-specific verification.

## References and acknowledgments

- [Vibe-Trading](https://github.com/HKUDS/Vibe-Trading) and [NIFTY 100 Alpha Zoo contribution](https://github.com/HKUDS/Vibe-Trading/pull/2352)
- [Da, Engelberg & Gao, *In Search of Attention*](https://doi.org/10.1111/j.1540-6261.2011.01679.x)
- [Araci, *FinBERT*](https://arxiv.org/abs/1908.10063) and [ProsusAI model](https://huggingface.co/ProsusAI/finbert)
- [Wikimedia APIs](https://api.wikimedia.org/) and [Arctic Shift archive](https://arctic-shift.photon-reddit.com/)

Developed as a UC San Diego Data Science Student Society (DS3) student research project. Thanks to the DS3 program, project reviewers and the Vibe-Trading maintainers.

<details>
<summary><strong>Contributor workflow</strong></summary>

Use a feature branch and a reviewed pull request for proposed changes. Keep reusable code in `src/`, tests in `tests/`, explanations in `docs/`, and exploratory work in `notebooks/`. Keep raw archives, credentials and large generated files out of Git. See [repository guidance](AGENTS.md) and [DS3 review guidance](docs/codeReviewer.md).

</details>


<details>
<summary><strong>Original DS3 starter reference</strong></summary>

A clean starter template for data science and machine learning projects at UC San Diego's DS3.

## DS3 template reference

## What this template includes

- A sensible folder structure for notebooks, source code, data, and outputs
- A Python environment file for quick setup
- A .gitignore tailored for secrets, notebooks, and generated artifacts
- A small starter package and test example

## Suggested repository structure

```text
.
├── README.md
├── .env.example
├── .gitignore
├── requirements.txt
├── notebooks/
│   └── README.md
├── src/
│   ├── __init__.py
│   └── example.py
├── frontend/
│   └── README.md
├── infra/
│   └── README.md
├── data/
│   ├── raw/
│   └── processed/
├── results/
├── models/
└── tests/
```

- `frontend/` is for UI/UX code and web app assets.
- `infra/` is for deployment scripts, cloud config, and infrastructure as code for AWS/GCP.

## Quick start

1. Create a virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
   **.env files are generally not shared on GitHub; they are included here only as an example template.**
4. Start working in notebooks or in the src package.

## Repository guidelines

- Keep notebooks for exploration and visualization.
- Put reusable logic in src so notebooks stay readable.
- Do not commit secrets, API keys, or large data files.
- Use clear filenames and short, documented functions.
- Add tests for any core logic that will be reused.

## Git and GitHub workflow for DS3 projects

Using Git and GitHub well is just as important as writing good code. A clean workflow makes collaboration easier and helps the project stay organized.

### 1. Use GitHub Issues for tracking work

Create an Issue for each task, bug, experiment, or feature request. Keep each issue focused and include:

- a short title
- a clear description of the work
- acceptance criteria if relevant
- labels such as bug, enhancement, documentation, or blocked

Example workflow:
- one issue for data cleaning
- one issue for model training
- one issue for documentation updates

### 2. Use branches to separate work

Each person or feature should usually work in its own branch. This prevents people from overwriting each other's changes.

Common branch commands:

```bash
git branch
git checkout -b feature/my-task
git checkout main
git branch -d feature/my-task
```

What they mean:
- `git branch` shows existing branches
- `git checkout -b feature/my-task` creates and switches to a new branch
- `git checkout main` switches back to the main branch
- `git branch -d feature/my-task` deletes a branch after it is merged

### 3. Use pull requests to merge code into main

When work is complete, open a Pull Request (PR) from your branch into `main`. A PR is the place to review changes, discuss issues, and confirm everything is ready.

Important rule:
- Only project managers or mentors should approve pull requests.
- Students should contribute code, but approvals should be handled by the designated maintainers.

### 4. Basic Git commands and what they mean

```bash
git clone <repo-url>
git status
git add <file>
git add .
git commit -m "Describe your change"
git push origin <branch-name>
git log
git merge <branch-name>
git rebase <branch-name>
```

What they mean:
- `git clone` copies a repository from GitHub to your local machine
- `git status` shows which files changed and what branch you are on
- `git add` stages files for commit
- `git commit` saves staged changes with a message
- `git push` uploads your local commits to GitHub
- `git log` shows recent commit history
- `git merge` combines another branch into your current branch
- `git rebase` reapplies your commits on top of another branch and can help keep history cleaner

### 5. Recommended team habits

- Pull the latest changes before starting work
- Keep commits small and descriptive
- Avoid committing large data files or secrets
- Open a PR early for feedback, not only at the end
- Resolve merge conflicts carefully and communicate with the team

### 6. Example workflow

```bash
git checkout main
git pull origin main
git checkout -b feature/data-cleaning
git status
git add .
git commit -m "Add initial data cleaning script"
git push origin feature/data-cleaning
```

Then open a Pull Request on GitHub and wait for approval from the appropriate project manager or mentor.

## Notes for DS3 projects

This template is intentionally simple so students can focus on the science instead of setup. As projects grow, teams can add:

- experiment tracking
- model checkpoints
- deployment scripts
- cloud infrastructure (AWS/GCP) in `infra/`
- frontend UI/UX code in `frontend/`
- CI checks
- docs pages

</details>
