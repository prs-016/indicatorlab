# Indicator Lab: Design Document

DS3 Projects, Fall 2026. Team: Joshua Huang (Reddit, FinBERT, shared AWS), James Mulyono (Wikipedia, API,
any-stock search), Jamal (India), Jack Gui (Hong Kong). Diagrams are Mermaid and render on GitHub.

## 1. System Overview

Indicator Lab measures **retail attention** to stocks and shows it next to price. Attention is how much people
are talking about a company (Reddit posts) and reading or rewriting its encyclopedia entry (Wikipedia
pageviews and edits). The system covers three markets: the US (S&P 500), India (NIFTY 100) and Hong Kong
(Hang Seng Index).

It has two jobs:

1. **Research data.** Scheduled pipelines collect Reddit posts and Wikipedia activity, score their tone with
   FinBERT, and turn them into one shared weekly table per source. Every week is cut off at
   **Oct 31, 2026**, so research never sees later data.
2. **A public dashboard.** A web page shows the tracked stocks, live India and Hong Kong quotes, and an
   **any-stock search**. You type any ticker in any of the three markets. **Part 1** shows whether attention is
   above its normal level now, and marks every past spike week. For a spike week, **Part 2** shows the posts
   and edits behind it, scored by FinBERT, plus a short Gemini explanation that may only cite that evidence.

**Why it matters.** Retail attention moves prices: meme-stock squeezes, earnings-week chatter, edit wars on a
CEO's page. But it is scattered across sites that don't share a format, a ticker convention or a time zone.
Indicator Lab puts it in one place, in one weekly unit, with one spike definition across three markets. And it
answers the question a reader actually has: "people are suddenly talking about this stock; why?"

**Scope.** A working proof of concept: research pipelines, a REST API and a hosted dashboard on AWS. It isn't a
trading product and gives no advice.

## 2. Architecture

```mermaid
flowchart LR
    subgraph Sources
        AS[Arctic Shift<br/>Reddit archive]
        WM[Wikimedia APIs<br/>pageviews, revisions, diffs]
        WD[Wikidata<br/>ticker to company]
        YF[Yahoo Finance<br/>prices, quotes]
    end

    subgraph Pipelines["Scheduled pipelines (AWS)"]
        RH[Reddit hourly<br/>Lambda]
        RW[Reddit weekly<br/>Fargate task]
        WK[Wikipedia daily<br/>Lambda]
        IL[India live<br/>Fargate collector]
        HL[HK live<br/>collector]
    end

    subgraph Storage
        S3[(S3 indicatorlab-data<br/>raw/ processed/ analyze/)]
        DDB[(DynamoDB<br/>live-india, live-hk)]
        SSM[(SSM<br/>API keys)]
    end

    FB[[FinBERT<br/>shared scorer]]
    API[API Lambda<br/>FastAPI + Function URL]
    WRK[Search worker Lambda<br/>FinBERT + Gemini]
    GEM[Gemini Flash-Lite]
    UI[Dashboard<br/>static HTML + Chart.js]

    AS --> RH & RW
    WM --> WK
    YF --> IL & HL
    RH & RW --> FB
    WK --> FB
    FB --> S3
    RH & RW & WK --> S3
    IL & HL --> DDB
    S3 & DDB --> API
    API -- job --> WRK
    WRK --> S3
    WRK --> GEM
    WD & WM & AS & YF -. on demand .-> WRK
    SSM -.-> API & WRK
    UI <--> API
```

**Major components and owners**

| Component | What it does | Code | Owner |
|---|---|---|---|
| Reddit pipeline | Collects 33 subreddits, matches tickers, scores posts, builds weekly tables | `src/reddit/`, `infra/reddit/` | Joshua |
| Shared FinBERT scorer | One sentiment model for every text source, cached by text and model version | `src/sentiment/finbert_scorer.py` | Joshua (from James's Wikipedia classifier) |
| Wikipedia pipeline | Daily pageviews, edits and edit text for every tracked stock | `src/wiki_*.py`, `infra/wikipedia/` | James |
| Ticker resolver | Turns any typed ticker in any market into one `ResolvedStock` | `src/resolve.py`, `src/markets/` | James, with India rules from Jamal and HK rules from Jack |
| API | Serves research tables, live quotes and the any-stock search | `src/api/`, `infra/api/` | James (Reddit routes: Joshua) |
| Any-stock search | Part 1 metrics, Part 2 evidence, Gemini explanation, job runner and cache | `src/analyze/`, `src/wiki_on_demand.py`, `src/reddit/on_demand.py` | James, Joshua |
| India data and live feed | NIFTY 100 symbols, Wikipedia title ledger, live quote collector | `src/markets/india_symbols.py`, `src/india_wikipedia_mapping.py`, `infra/india_live/` | Jamal |
| Hong Kong data and live feed | HSI symbols and titles, live quote collector, live view | `src/markets/hk_symbols.py`, `src/hk/`, `infra/hk_live/` | Jack |
| Dashboard | Home, This week, Stock, Spikes, Data status, Wikipedia view, search | `frontend/` | Joshua (shell), James (Wikipedia view and search) |
| Shared AWS stack | Bucket, live tables, budget, team permissions | `infra/shared/` | Joshua |

## 3. Data Pipeline, Stage by Stage

The research pipeline and the any-stock search share one set of stages. They differ in where the input comes
from: the research pipeline reads stored archives on a schedule, the search fetches on demand.

```mermaid
flowchart TB
    T[Typed ticker + market] --> R{Stage 1<br/>Resolve}
    R -- unknown --> X[404 unknown_ticker<br/>with suggestions]
    R -- ResolvedStock --> C
    subgraph C[Stage 2: Collect, in parallel]
        C1[Reddit weekly counts]
        C2[Wikipedia weekly views<br/>English + Hindi or Chinese]
        C3[Weekly prices + index]
    end
    C --> M[Stage 3<br/>Part 1 metrics<br/>baseline, ratio, z, spike flags]
    M --> S{Spike weeks?}
    S -- no --> OUT
    S -- yes --> E[Stage 4<br/>Spike-week evidence<br/>top posts + edits]
    E --> F[Stage 5<br/>FinBERT sentiment]
    F --> G[Stage 6<br/>Gemini explanation<br/>validated against evidence]
    G --> OUT[Stage 7<br/>Cached result to dashboard]
```

**Stage 1: Resolve the ticker (`src/resolve.py`)**
- *Input:* what the user typed (`nvda`, `RELIANCE`, `500325`, `700`) and a market (`us`, `in`, `hk`).
- *Output:* a `ResolvedStock`: canonical ticker, Yahoo symbol (`NVDA`, `RELIANCE.NS`, `0700.HK`), company
  name, aliases, Wikipedia titles per language, subreddits, and two flags: `tracked` and `ambiguous_name`.
- *How:* tracked stocks come from our stored lists first (fast, reviewed by hand). Anything else goes through
  Wikidata (ticker to company), then a Wikipedia search, then Yahoo. India rules are Jamal's: NSE and BSE
  formats, his reviewed title ledger, and India subreddits. Hong Kong rules are Jack's: four-digit codes and
  ADR aliases. A Wikidata match must also share the company name. This rejects ABB Group, the Swiss parent,
  for the NSE-listed ABB India. On the dashboard only, 11 India companies with no article of their own show
  the parent or group article our mentor approved (Siemens for Siemens Ltd.), labelled "parent company
  article"; the research tables keep exact titles only. Names that are ordinary words (Apple, Target, Titan) set `ambiguous_name`,
  which makes Reddit matching stricter.

**Stage 2: Collect the weekly series**
- *Input:* the `ResolvedStock`.
- *Output:* one weekly series per source in a shared format:
  `{"source", "weeks": [{"week", "count", "days_covered"}]}`. Each series has 104 full weeks plus the current
  partial week. Weeks start Monday 00:00 UTC, and missing weeks are filled with 0, never dropped.
- **Reddit (Joshua):** posts the team already stores (33 subreddits, from 2016) are matched locally with no
  network call. Other subreddits fall back to Arctic Shift keyword search, with a time limit and resumable
  caching. A subreddit is counted only once its search is complete, and the page lists the ones it covered.
  - *Matching:* a post in a company's own subreddit counts for that company. Other posts need a cashtag, the
    upper-case ticker or a company-name rule with exclusions ("Big Apple", "Amazon rainforest", "Nikola
    Tesla"). India uses qualified forms such as `NSE:TCS`.
  - *Completeness:* a subreddit-week counts only when all 7 UTC days are fully downloaded; otherwise its
    metrics stay empty rather than 0, so missing data never looks like quiet weeks.
- **Wikipedia (James):** daily human pageviews from the Wikimedia API, counting the article's redirects too.
  For India and Hong Kong, the Hindi or Chinese article is fetched as a second series.
- **Prices:** weekly closes for the stock and its index (SPY, NIFTY 50, Hang Seng) from Yahoo Finance.

**Stage 3: Part 1 metrics (`src/analyze/metrics.py`)**
- *Input:* the weekly series.
- *Output:* per week: baseline, ratio, z-score, spike flag and a `research_grade` flag. For the source as a
  whole: current ratio, weeks above normal, a 4-week trend, and a one-line summary.
- *Rule (from `config.yaml`):*
  - **Baseline:** the mean of the previous 8 full weeks.
  - **Spike:** a week is a spike when its count is at least 1.5× the baseline.
  - **Floor:** a source below 20 Reddit posts or 2,000 Wikipedia views a week returns
    `not_enough_chatter` and gets no spike flags.
  - **The current partial week:** compared per day, so a Tuesday isn't measured against full weeks.
  - **Research grade:** weeks after Oct 31, 2026 are flagged as live data for display only.

**Stage 4: Spike-week evidence (Part 2)**
- *Input:* one spike week.
- *Output:* that week's top 100 Reddit posts (Joshua's `reddit_spike_posts`) and every Wikipedia edit to the
  article (James's `wiki_spike_edits`), with the added text of each edit. Bot edits, reverts and edits that
  were later undone are marked on the page and left out of what Gemini reads.

**Stage 5: Sentiment (shared FinBERT scorer)**
- *Input:* post texts and added edit sentences.
- *Output:* positive, neutral and negative probabilities per text, and the counts behind the split bars on the
  page.
- *Model:* ProsusAI/finbert at a pinned revision, baked into the container image, so runs never download it.
  Scores are cached by text hash and model version.

**Stage 6: Explanation (`src/analyze/explain.py`)**
- *Input:* the week's numbers and the top 40 posts and 20 edits, each given an id (`r3`, `w12`).
- *Output:* a summary sentence and up to four reasons. Each reason cites evidence ids, which the page turns
  into clickable chips that scroll to the cited post or edit.
- See section 5 for how the answer is checked.

**Stage 7: Cache and display**
- *Input:* the assembled result.
- *Output:* JSON in S3 under `analyze/`, which the dashboard polls and draws.
- *Cache lifetimes:*

| Key | Lifetime |
|---|---|
| `analyze/resolve/{market}/{TICKER}.json` | 30 days |
| `analyze/wiki_views/{lang}/{title}.json` | 24 hours |
| `analyze/result/{market}/{TICKER}.json` | 6 hours |
| `analyze/part2/{market}/{TICKER}/{week}.json` | forever for finished, complete weeks; 6 hours for the current week |
| `analyze/jobs/{job_id}.json` | job state, read by the polling page |

## 4. Data Sources and Storage

| Source | What we take | Access | Known limits |
|---|---|---|---|
| Arctic Shift | Reddit submissions from 33 subreddits, 2016 onward | Public archive API, paged by day | Keyword search is paced; scores are snapshots taken soon after posting |
| Wikimedia pageviews | Daily human views per article and its redirects | REST API with a contact User-Agent | Starts Jul 2015; renamed articles need their redirects merged |
| MediaWiki revisions and compare | Edit history, summaries, added text | Action API | Busy weeks have hundreds of edits; diffs are cached per revision pair |
| Wikidata | Ticker to company and article for untracked stocks | SPARQL / API | Listing data isn't proof of identity, so names are cross-checked |
| Yahoo Finance | Daily prices, index levels, live India quotes | `yfinance` | Vendor adjustments change history; raw price CSVs are never committed |
| Hong Kong reference data (Jack) | Live quotes (Tencent), board lots (HKEX securities list), HKD exchange rates (HKMA) | Public endpoints | Unofficial quote feed; lists and rates are refreshed and dated |
| Hand-reviewed lists | S&P 500, NIFTY 100 and HSI members, their Wikipedia titles and aliases | `config/` | India titles carry evidence and validity dates; 11 companies without their own article use an approved parent or group article (search only), 1 has none |

**Stored records (S3 `indicatorlab-data`, DynamoDB)**

```mermaid
erDiagram
    RESOLVED_STOCK ||--o{ ATTENTION_WEEK : "has weekly rows"
    RESOLVED_STOCK ||--o| LIVE_QUOTE : "latest quote (IN, HK)"
    RESOLVED_STOCK ||--o{ SPIKE_WEEK_PART2 : "per spike week"
    SPIKE_WEEK_PART2 ||--o{ EVIDENCE : "posts and edits"

    RESOLVED_STOCK {
        string ticker
        string market "us | in | hk"
        string yf_symbol "NVDA, RELIANCE.NS, 0700.HK"
        string name
        list aliases
        map wiki "en, hi, zh titles"
        map subreddits
        bool tracked
        bool ambiguous_name
    }
    ATTENTION_WEEK {
        string ticker
        string market
        string source "reddit | wikipedia | wiki_hi | wiki_zh"
        date week "Monday, UTC"
        float value
        float baseline
        float ratio
        bool spike
        float sentiment_pos
        float sentiment_neg
        float sentiment_neu
        int n_scored
    }
    LIVE_QUOTE {
        string symbol "partition key"
        float price
        float change_pct
        int volume
        string ts_exchange
        string ts_received
        string source
    }
    SPIKE_WEEK_PART2 {
        date week
        map reddit "split, posts"
        map wikipedia "split, edits"
        map price "stock vs index return"
        bool research_grade
        map explanation "status, summary, drivers, model"
    }
    EVIDENCE {
        string id "r1..r40, w1..w20"
        string text
        string url
        string label "positive | neutral | negative"
    }
```

The bucket is versioned, encrypted and blocks all public access. S3 layout: `raw/` holds what the sources returned (Reddit by date, Wikipedia by date, live snapshots).
`processed/` holds the weekly research tables, split into research weeks and `*_recent` display weeks at the
Oct 31 cutoff. `analyze/` is the search cache. Raw data is never overwritten; reruns write new files.

## 5. Any-Stock Search: Request Flow and the Gemini Step

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as API Lambda
    participant S3 as S3 cache
    participant W as Worker Lambda
    participant G as Gemini

    U->>A: POST /analyze {ticker, market}
    A->>A: resolve() (404 if unknown)
    A->>S3: fresh result?
    alt cached and fresh
        A-->>U: 200 full result
    else
        A->>S3: write job (queued)
        A->>W: invoke (async)
        A-->>U: 202 {job_id}
        loop every 1.5 s
            U->>A: GET /analyze/{job_id}
            A->>S3: read job
            A-->>U: status, progress, step
        end
        W->>W: collect, Part 1 metrics, newest spike week
        W->>W: FinBERT on posts and edits
        W->>G: numbers + evidence (structured output)
        G-->>W: summary + reasons citing ids
        W->>W: validate (one retry)
        W->>S3: result + job done
        U->>A: GET /analyze/{job_id}
        A-->>U: done + result
    end
    U->>A: click an older spike week
    A->>W: invoke (sync)
    W-->>A: Part 2 for that week (cached)
    A-->>U: Part 2
```

**The explanation is constrained, not free text.**
- **Fixed format:** Gemini must return a fixed JSON schema (summary, up to 4 reasons, evidence ids) at
  temperature 0.2.
- **Checked before it reaches the page.** The answer is rejected if it:
  - cites an id that wasn't in the evidence;
  - gives advice ("buy", "sell", "you should");
  - names a price target.
- **One retry,** with the validation error added to the prompt. If the retry fails too, the page says the
  explanation is unavailable instead of showing it.
- **Rate limits:** a token bucket keeps calls at 5 a minute. A 429 or 503 from Gemini marks the explanation
  "queued", and the page retries it.
- **Disclaimer:** every explanation ends with "Not financial advice. Explanation generated by Gemini from the
  posts shown."

## 6. Design Rationale and Tradeoffs

| Decision | Why | What we gave up |
|---|---|---|
| **One weekly unit, Monday 00:00 UTC, for every source and market** | Reddit, Wikipedia and three exchanges can be compared and joined directly, and the same spike rule applies to all of them | Intraday bursts are averaged away; a Friday spike and a Monday spike look the same |
| **Spike = ratio to the stock's own trailing baseline**, not a raw count | A small company's spike and Nvidia's spike become comparable; the rule is easy to explain on a chart | Needs 8 weeks of history; a stock that is always talked about rarely "spikes" |
| **A minimum baseline before calling spikes** (20 posts, 2,000 views a week) | Going from 2 to 5 posts is a 2.5× "spike" that means nothing | Small and foreign-language stocks often show "not enough chatter" |
| **One shared FinBERT scorer**, pinned revision | Every source's sentiment is on the same scale and reproducible. Chosen by a rule fixed in advance (highest macro-F1): on 49 hand-labelled posts, macro-F1 0.597 and accuracy 61%, against 0.383 and 39% for VADER | A finance-news model reading Reddit slang |
| **Reddit from Arctic Shift, not the official API** | Full history from 2016; Reddit's own listings only reach back about 1,000 posts per subreddit, so they can't backfill years | Archived scores; keyword search is paced, so the page shows which subreddits it covered |
| **Gemini only for the explanation**, with evidence ids and validation | It summarises 100+ texts into a readable "why"; ids make every claim checkable on the page | A model can still pick the wrong emphasis; that is why the evidence sits next to it |
| **Gemini Flash-Lite instead of Flash** | Answers in about 3 s on the free tier and passes every validation check | Shorter, plainer explanations |
| **API on Lambda + Function URL** | App Runner stopped taking new customers on Apr 30, 2026; ECS Express needs a load balancer (about $25/month); Lambda fits the $20 team budget and gives HTTPS free | Cold starts (up to about 10 s) and a 15-minute ceiling |
| **A separate worker Lambda for search jobs** | Lambda freezes background threads once it answers, so the API can't keep working after returning a job id; the API image also stays small (no torch) | Two images to build; job state must live in S3, not memory |
| **Job state and results in S3, polled by the page** | Any API instance can answer any poll; a crash leaves a readable state ("timeout" after 5 minutes) instead of a hung page | Polling adds about 1.5 s of latency and some requests |
| **Static dashboard (one HTML file + Chart.js)** | Hosts anywhere, no build step; one router serves every view | Hand-written DOM code instead of a framework |
| **Live quotes in DynamoDB, one item per symbol** | The API reads every current quote in one scan; writers overwrite in place | Only the latest quote; history goes to S3 snapshots |
| **Research cutoff at Oct 31, 2026, enforced in data files and flags** | Nothing after the cutoff can leak into research; live weeks are visibly marked on every chart | Two copies of each table (research and recent) |

**Improvements along the way**

- **India Wikipedia titles** come from Jamal's evidence ledger, which records which title is current, rather
  than from the newest dated title.
- **Hindi and Chinese titles** are percent-encoded in S3 cache keys, so every language works as a file path.
- **Reddit counts** read the team's stored posts first and use keyword search only for the rest, which is
  faster and covers more.

## 7. Deployment (AWS, us-east-2)

```mermaid
flowchart TB
    subgraph Scheduled
        EB1[EventBridge hourly] --> RH[Lambda reddit-hourly<br/>3 GB, 15 min]
        EB2[EventBridge Mon 08:00 UTC] --> RW[Fargate reddit-weekly<br/>2 vCPU, 16 GB]
        EB3[EventBridge 06:00 UTC] --> WD[Lambda wikipedia-daily<br/>1 GB, 15 min]
        EB4[Scheduler NSE session] --> IL[Fargate india-live]
    end
    subgraph Serving
        FURL[Function URL] --> API[Lambda indicatorlab-api<br/>1 GB, 120 s]
        API --> WK[Lambda indicatorlab-analyze<br/>3 GB, 10 min, FinBERT baked in]
        CDN[Amplify hosting] --> PAGE[Dashboard HTML<br/>main.d163d11hbc5nnd.amplifyapp.com]
    end
    RH & RW & WD & WK --> S3[(S3 indicatorlab-data)]
    IL --> DDB[(DynamoDB live tables)]
    API --> S3 & DDB
    API & WK --> SSM[(SSM SecureStrings)]
    RH & WD --> CW[CloudWatch alarms] --> SNS[SNS email]
    BUD[AWS Budget $20/month] -.-> SNS
```

- Every image is built for arm64 (cheaper on Lambda) and pushed to its own ECR repository.
- **Least privilege.** Each role can write only its own prefix. The daily Wikipedia job writes only
  `raw/wikipedia/` and its table. The search writes only `analyze/`. The India collector writes only its table
  and snapshot prefix.
- **Alarms.**
  - Reddit: an hourly run errors, two hours in a row produce no posts, or the weekly run fails.
  - Wikipedia: no rows are written for a day; a missing run also alarms.
  - India live: a stale-ingestion alarm.
- **Status, Nov 27.**
  - The Reddit, Wikipedia, API and search worker functions are live.
  - The India live collector is deployed but inactive, pending a supervised trading-session check.
  - The HK live collector runs locally; its AWS deploy is still to do.

## 8. Testing and Evaluation

| What | How | Where |
|---|---|---|
| Offline unit and integration tests | Synthetic fixtures and mocked HTTP; no network in the suite; 1,214 pass on the merged branch (Nov 29), 353 in India's review package | `tests/` |
| Look-ahead and cutoff | Tests assert that no research row is dated on or after Nov 1, 2026, and that the baseline never includes the week itself | `tests/test_wiki_*`, `tests/test_api_dashboard.py` |
| Spike metrics | Hand-computed cases: partial weeks, flat series, the minimum baseline | `tests/test_analyze_metrics.py` |
| Gemini validation | Made-up ids, advice wording, price targets, 429/503 handling, no key | `tests/test_analyze_explain.py` |
| Resolver | Every market's spellings, unknown tickers, the ABB parent rejected, Wikidata fallback | `tests/test_resolve.py`, `tests/test_india_symbols.py` |
| Sentiment quality | 120-post sample labelled by hand and by Claude Opus; FinBERT and VADER graded against both, with confidence intervals. Opus agreed with the humans at kappa 0.456 (46 posts), below the 0.6 bar set in advance, so the headline uses the 49 human labels | `results/reddit/tables/human120_*` |
| Ticker-matching precision | Hand-checked sample of matched posts | Reddit Week 2 match check |
| End to end on AWS | Real searches: NVDA, RELIANCE and 700 return spike weeks, FinBERT-scored edits and validated explanations | Section 5 flow |

## 9. Safety and Ethical Guardrails

- **Not financial advice.** No buy or sell signals, price targets or recommendations, in the explanation or
  anywhere else on the page. The validator rejects advice wording, and a disclaimer sits under every
  explanation.
- **Grounded explanations only.** Gemini sees only the week's posts and edits, and must cite them by id.
  Uncited or unknown ids fail validation.
- **Research and live data kept apart.** Weeks after Oct 31, 2026 carry `research_grade: false`, are shaded
  "live, display only" on every chart, and never feed research tables.
- **Secrets.** Keys live only in a local `.env` and in AWS SSM SecureStrings (`/indicatorlab/...`). The
  browser only ever talks to our API, so no key reaches the page. `.env` is never committed.
- **Respecting sources.**
  - We never scrape sites whose terms forbid it (no NSE scraping).
  - Wikimedia calls carry a contact User-Agent and back off on 429.
  - Arctic Shift requests are spaced and retried with backoff.
  - Missing days are never counted as zero activity.
- **Licensing.** Wikipedia text is CC BY-SA 4.0, and the FinBERT weights at our pinned revision are
  CC BY-NC-SA 4.0 (non-commercial). Our outputs are for non-commercial research and education.
- **Privacy.** Reddit and Wikipedia usernames are not shown on the page. Posts and edits are linked to their
  source rather than republished in full.
- **Cost control.** A $20 monthly AWS budget with alerts at 80% and 100%. Gemini stays on a free-tier model
  with a rate limit. Results are cached so repeat searches cost nothing.

## 10. Limitations and Future Work

- **Reddit for untracked stocks** relies on keyword search, so coverage is lighter for small and non-US
  stocks; the page shows which subreddits were covered.
- **Wikipedia is a proxy** for retail attention. It mixes investors with students and fans, and non-English
  articles are often too small to call spikes.
- **FinBERT** was trained on financial news, not Reddit. On 49 human labels it reached 61% accuracy and
  macro-F1 0.597, so the page shows its sentiment next to the posts themselves.
- **Live India and Hong Kong quotes** are built and tested; the India collector goes live after a supervised
  trading-session check.
- **Next steps:**
  - pre-warm the cache for popular stocks;
  - stream progress instead of polling;
  - add point-in-time index membership;
  - fine-tune FinBERT on labelled Reddit and Wikipedia text.
