# Real-Time Stock Market Analytics — Microsoft Fabric (Medallion Architecture)

[![QA Validation Suite](https://github.com/SatyaxLac/Real-Time-Stock-Analytics/actions/workflows/qa.yml/badge.svg)](https://github.com/SatyaxLac/Real-Time-Stock-Analytics/actions/workflows/qa.yml)

An end-to-end **Real-Time Intelligence (RTI)** and **Business Analytics** solution built on **Microsoft Fabric** using **Eventstream**, **Eventhouse (KQL Database)**, **KQL Update Policies & Materialized Views**, and **Power BI / Real-Time Dashboards**.

Designed with a production-minded **Medallion Architecture (Bronze → Silver → Gold)**, formal Business Analyst documentation, FinOps capacity optimization, and a zero-dependency local Python QA test suite so every transformation and KPI can be reproduced and verified offline.

---

## Business Problem, Background & Objectives

In electronic equity markets, intraday liquidity, sector rotation, and bid-ask spreads shift within seconds. Batch-oriented analytics (hourly or end-of-day refreshes) leave market analysts, execution desks, and risk managers blind to intraday slippage and spread widening, while unvalidated streaming feeds risk silent KPI corruption and cloud compute throttling.

**Project Objectives:**
1. **Sub-Minute Streaming Pipeline:** Ingest stock ticks via Fabric Eventstream into Eventhouse (`Bronze`) and automatically cleanse, standardize, and enrich records into `Silver` using a transactional KQL Update Policy.
2. **Institutional Microstructure KPIs:** Standardize VWAP, chronological return, intraday volatility range, sector share (strictly summing to `100%`), basis-point spreads, notional bid depth, and out-of-window Z-score spread anomaly detection in `Gold`.
3. **Capacity-Governed Serving:** Pre-aggregate latest-price, deduplicated, and 1-minute OHLCV Materialized Views to power live dashboards while mitigating Microsoft Fabric Capacity Unit (CU) throttling.
4. **End-to-End QA & Offline Reproducibility:** Back every KQL rule with a formal BRD, KPI/Data Dictionary, QA Audit Report, and automated Python CI regression tests.

### Key Business Questions Answered

| Business Question | Core KPI(s) | KQL Query / View | Decision Enabled |
| :--- | :--- | :--- | :--- |
| What is the latest price, spread, and activity per ticker? | `last_sale_price`, `spread_bps`, `cumulative_volume` | `Q1` / `LatestStockPrice_MV` | Live desk situational awareness |
| Where is intraday trading liquidity concentrated by sector? | `pct_share`, `total_shares_traded`, `total_notional_usd` | `Q2`, `Q3` | Sector concentration & hedging review |
| Which stocks gained/lost value chronologically vs. simply swung widely? | `pct_return` vs. `intraday_range_pct` | `Q4` | Distinguish directional trend from volatility |
| How do unit price and share liquidity diverge across tickers? | `vwap`, `avg_price`, `total_notional_usd` | `Q2`, `Q7` | Dollar-weighted execution benchmarking |
| How are buyer demand and quote pricing evolving minute by minute? | `avg_bid_price`, `total_bid_size`, `notional_bid_usd` | `Q5`, `Q6` / `StockMetrics_1m_MV` | Track real order-book demand safely |
| Which tickers are experiencing abnormal spread widening (liquidity stress)? | `spread_zscore` (out-of-window), `avg_spread_bps` | `Q8` / Alert Query | Switch market orders to limit orders early |

> **Data Source & Scope Transparency:** This project uses **Microsoft Fabric Eventstream's built-in Real-Time Stock Market sample feed** (3 simulated tickers: `NSFT` — Software Services, `BMZM` — Retailing, `HOOJ` — Media & Entertainment) plus a 21-row synthetic JSONL dataset for local QA testing. Stakeholder personas and alert thresholds are modeled on standard equity analytics workflows rather than a specific live client SLA. All pipeline architecture, KQL transformations, and KPIs transfer directly to live Level-1 exchange feeds (e.g., Polygon.io, Alpaca, IEX Cloud, or Kafka).

---

## Architecture Overview

```mermaid
flowchart LR
    A["Fabric Eventstream\n(Stock Market Stream)"] --> B["Bronze: Stocks_Table\n(Raw JSON Ticks)"]
    B -->|"KQL Update Policy\nTransform_BronzeToSilver()"| C["Silver: Stocks_Silver\n(Cleansed, Typed & Enriched)"]
    C --> D1["Gold Materialized Views\nLatestStockPrice_MV & StockMetrics_1m_MV"]
    C --> D2["Gold KQL Analytics\nVWAP, Sector Share, Returns, Z-Score"]
    D1 --> E["Power BI & Fabric\nReal-Time Dashboards"]
    D2 --> F["Data Activator Alerts\n(Spread > 50 bps / Z >= 2.5)"]
```

| Layer / Component | Tool / Artifact | Responsibility |
| :--- | :--- | :--- |
| **Ingestion** | Microsoft Fabric Eventstream | Continuous streaming ingestion of stock tick events |
| **Bronze Layer** | `Stocks_Table` + [`01_bronze_ingestion_checks.kql`](kql/01_bronze_ingestion_checks.kql) | Raw landing, throughput monitoring, P95 latency & data quality profiling |
| **Silver Layer** | `Stocks_Silver` + [`02_silver_transformation.kql`](kql/02_silver_transformation.kql) | Automated Update Policy: Unix epoch ms → UTC `datetime`, sector normalization, bad-tick filtering, spread/mid-price/notional enrichment |
| **Gold Layer** | [`03_gold_analytics.kql`](kql/03_gold_analytics.kql) & [`04_materialized_views_and_alerts.kql`](kql/04_materialized_views_and_alerts.kql) | Business KPIs (VWAP, chronological return, sector share, Z-score anomalies) + Materialized Views for CU optimization |
| **Visualization** | Power BI & Fabric Real-Time Dashboards | Interactive price trends, volume concentration, and sector comparisons |
| **QA & Validation** | [`validation/validate_pipeline.py`](validation/validate_pipeline.py) & [`test_analytics_qa.py`](validation/test_analytics_qa.py) | Local reproducible Medallion simulation + KQL static regression checks |

---

## Dashboard & Platform Showcase

> **Note on Visuals:** The screenshots below were captured from the initial Microsoft Fabric workspace prototype. Following the formal QA audit (see [`docs/qa-audit-report.md`](docs/qa-audit-report.md)), all underlying KQL transformations and dashboard queries (`SUM(bidPrice)` → `AVG(bid_price)` & `notional_bid_usd`, Unix epoch → UTC `datetime`, `pct_share`, chronological `pct_return`, and full time-series trends) have been refactored and verified in [`kql/`](kql/) and [`validation/`](validation/).

### Power BI Real-Time Stock Analytics Dashboard
![Power BI Real-Time Stock Analytics Dashboard](assets/dashboards/powerbi_realtime_dashboard.png)

### Fabric Eventhouse Real-Time Dashboard Visuals
| Trading Volume & Sector Avg Price | Price Trend & Latest Tick Snapshot |
| :---: | :---: |
| ![Trading Volume and Avg Price](assets/dashboards/kql_trading_volume.png) | ![Price Trend and Recent Price](assets/dashboards/kql_price_trend.png) |

| Sector Contribution & Price vs. Volume | Sector Open/Close & Price Range |
| :---: | :---: |
| ![Sector Contribution and Price vs Volume](assets/dashboards/kql_price_vs_volume.png) | ![Sector Price vs Gain](assets/dashboards/kql_sector_price_vs_gain.png) |

### Fabric Eventhouse Storage & Capacity Governance
![Microsoft Fabric Eventhouse Overview](assets/dashboards/fabric_eventhouse_overview.png)
*Operational takeaway: Eventhouse achieved **~16.7x columnar compression** (425.4 MB uncompressed → 25.5 MB compressed). Observing capacity throttling under raw-table dashboard polling directly motivated adding bounded lookback windows (`_lookback = 1h`) and pre-aggregated Materialized Views (`04_materialized_views_and_alerts.kql`). See [`docs/architecture.md`](docs/architecture.md) for details.*

---

## Observed Findings, Recommendations & Supported Impact

To keep the business case rigorous and transparent, **actual observed findings** are separated from **proposed recommendations and supported expected impact** (no unverified financial ROI percentages are fabricated):

### Actual Observed Findings
- **Sector Liquidity Concentration (Fabric Run):** `NSFT` (Software Services) accounted for **~77.9%** of trading activity, followed by `BMZM` (Retailing, **~14.9%**) and `HOOJ` (Media & Entertainment, **~7.2%**).
- **Price vs. Volume Divergence (Fabric Run):** `BMZM` traded at the highest unit price (`~$2,288` avg), while `NSFT` dominated share volume at a much lower unit price (`~$348` avg) — demonstrating why **VWAP** and **Notional Trade Value** (`price × shares`) are required to avoid volume-only distortion.
- **Storage Compression & Compute Bottleneck (Fabric Run):** Eventhouse achieved **~16.7× columnar compression** (`425.4 MB` → `25.5 MB`), but unbounded raw-table dashboard polling triggered a **Capacity Exceeded / Query Throttling** alert on the Fabric Trial capacity.
- **Automated Quality & Anomaly Verification (Local QA Suite):** On the 21-tick validation sample, the Silver gate blocked 100% of injected defects (4 malformed ticks + 1 duplicate), and out-of-window `Q8` Z-score detection flagged the injected `NSFT` `\$2.50` spread widening (`Z = 28.86` vs. `\$0.36` baseline mean).

### Data-Driven Business Recommendations & Supported Expected Impact

| Signal / Observed Finding | Recommended Business Action | Supported Expected Impact |
| :--- | :--- | :--- |
| **Spread Widening (`Q8`: `Z >= 2.5` or `> 50 bps`)** | Alert risk/execution desk via Data Activator; pause market orders and route via limit orders | Reduces execution slippage risk during sudden liquidity dry-ups (mechanism verified on sample anomaly) |
| **Price-Volume Divergence (`NSFT` vs. `BMZM`)** | Report **VWAP** and **Notional Trade Value** alongside share counts on executive views | Prevents capital allocation and hedging decisions from being skewed by low unit-price, high-share-count tickers |
| **Sector Concentration (`> 70%` in one sector)** | Flag concentration threshold for intraday portfolio risk & sector hedging review | Improves visibility into single-sector liquidity dependence |
| **Fabric CU Throttling on Raw Scans** | Bind dashboards exclusively to `LatestStockPrice_MV` & `StockMetrics_1m_MV` with `_lookback = 1h` | Eliminates repeated raw-table scans on auto-refresh cycles, stabilizing live dashboard latency on lower Fabric SKUs |

---

## Limitations & Future Improvement Opportunities

- **Limitations:** Uses Microsoft Fabric's simulated 3-ticker Level-1 stream (no Level-2 order-book depth); legacy prototype screenshots in `assets/dashboards/` predate the KQL refactor and await re-capture in a live Fabric workspace.
- **Next Steps:**
  1. Connect Eventstream to a live multi-ticker market feed (e.g., Polygon.io, Alpaca, or IEX Cloud) for real equity coverage and rolling beta/correlation analytics.
  2. Re-publish and re-capture the Power BI report bound to `StockMetrics_1m_MV` and `LatestStockPrice_MV` (adding the PBIP/DAX model to the repository).
  3. Wire `04_materialized_views_and_alerts.kql` to **Fabric Data Activator (Reflex)** for automated Teams/email spread-stress notifications.

---

## Repository Structure

```text
Real-Time-Stock-Analytics/
├── .github/
│   └── workflows/
│       └── qa.yml                           # GitHub Actions CI for automated QA tests
├── README.md                                # Project overview, visuals, insights & quickstart
├── LICENSE                                  # MIT License
├── requirements.txt                         # Python dependency specification (stdlib-only)
├── .gitignore                               # Standard Python/OS/IDE exclusions
├── docs/
│   ├── business-requirements.md             # BRD: business problem, stakeholders, FR/NFRs, user stories
│   ├── kpi-and-data-dictionary.md           # Bronze/Silver/Gold schemas, KPI formulas & analytical guardrails
│   ├── architecture.md                      # Medallion architecture, Update Policies & Fabric FinOps governance
│   └── qa-audit-report.md                   # Defect log, root-cause analysis & verification evidence
├── kql/
│   ├── 01_bronze_ingestion_checks.kql       # Bronze health, throughput, latency & data quality profiling
│   ├── 02_silver_transformation.kql         # Silver schema, cleansing function & real-time Update Policy
│   ├── 03_gold_analytics.kql                # Production Gold KQL queries (VWAP, returns, sector share, Z-score)
│   └── 04_materialized_views_and_alerts.kql # Materialized Views & Data Activator alert query
├── data/
│   └── sample_stock_events.jsonl            # Synthetic Fabric stock stream sample (includes malformed edge cases)
├── validation/
│   ├── validate_pipeline.py                 # Zero-dependency Python Medallion simulator & KQL static QA
│   └── test_analytics_qa.py                 # Automated unittest regression suite
└── assets/
    └── dashboards/                          # Power BI & Fabric Eventhouse dashboard screenshots (PNG)
```

---

## How to Reproduce & Validate Locally

No Microsoft Fabric subscription or external Python packages are required to validate the data pipeline logic and KQL static QA checks locally (Python 3.10+ standard library only):

```bash
# 1. Clone the repository
git clone https://github.com/SatyaxLac/Real-Time-Stock-Analytics.git
cd Real-Time-Stock-Analytics

# 2. Run the Bronze -> Silver -> Gold validation & KQL static QA report
python validation/validate_pipeline.py

# 3. Run the automated QA regression test suite
python -m unittest discover -s validation -v
```

### Deploying to Microsoft Fabric
1. Create a **Fabric Eventstream** using the built-in **Stock Market** sample stream (or connect a live market-data Event Hub/Kafka source) and route it to an **Eventhouse KQL Database** table named `Stocks_Table`.
2. Execute [`kql/01_bronze_ingestion_checks.kql`](kql/01_bronze_ingestion_checks.kql) to verify ingestion throughput and data quality.
3. Run [`kql/02_silver_transformation.kql`](kql/02_silver_transformation.kql) to create `Stocks_Silver` and attach the automated `Transform_BronzeToSilver()` Update Policy.
4. Run [`kql/04_materialized_views_and_alerts.kql`](kql/04_materialized_views_and_alerts.kql) to deploy `LatestStockPrice_MV` and `StockMetrics_1m_MV`.
5. Connect **Power BI (DirectQuery)** or a **Fabric Real-Time Dashboard** to the Materialized Views and Gold queries in [`kql/03_gold_analytics.kql`](kql/03_gold_analytics.kql).

---

## Documentation Index

- **[Business Requirements Document (BRD)](docs/business-requirements.md)** — Stakeholders, requirements, user stories, and acceptance criteria.
- **[KPI & Data Dictionary](docs/kpi-and-data-dictionary.md)** — Schema lineage, financial KPI formulas, and analytical guardrails.
- **[Architecture & Fabric Governance](docs/architecture.md)** — Medallion design, Update Policies, Materialized Views, and CU throttling mitigation.
- **[QA & Analytics Audit Report](docs/qa-audit-report.md)** — Complete defect log with before/after KQL fixes and test coverage.

---

## Author

**SatyaxLac**  
*Business Analytics | Real-Time Data Engineering | Microsoft Fabric & Power BI*
