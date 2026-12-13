# Real-Time Stock Market Analytics — Microsoft Fabric (Medallion Architecture)

[![QA Validation Suite](https://github.com/SatyaxLac/Real-Time-Stock-Analytics/actions/workflows/qa.yml/badge.svg)](https://github.com/SatyaxLac/Real-Time-Stock-Analytics/actions/workflows/qa.yml)

An end-to-end **Real-Time Intelligence (RTI)** and **Business Analytics** solution built on **Microsoft Fabric** using **Eventstream**, **Eventhouse (KQL Database)**, **KQL Update Policies & Materialized Views**, and **Power BI / Real-Time Dashboards**.

Designed with a production-minded **Medallion Architecture (Bronze → Silver → Gold)**, formal Business Analyst documentation, FinOps capacity optimization, and a zero-dependency local Python QA test suite so every transformation and KPI can be reproduced and verified offline.

---

## Business Problem & Objectives

Market analysts and liquidity risk teams need sub-minute visibility into intraday price movement, sector trading concentration, and bid-ask spread behavior. Traditional batch pipelines introduce latency that hides intraday volatility and liquidity stress.

**Project Goals:**
1. **Real-Time Ingestion & Quality Gating:** Stream stock tick events via Fabric Eventstream into Eventhouse (`Bronze`) and automatically cleanse, standardize, and enrich records into `Silver` using a KQL Update Policy.
2. **Accurate Financial Microstructure KPIs:** Compute VWAP, chronological price return, intraday volatility range, sector volume share, bid-ask spread (in basis points), and spread anomaly Z-scores in `Gold`.
3. **Low-Latency & Cost-Governed Serving:** Pre-aggregate latest-price and 1-minute OHLCV Materialized Views to power live dashboards while minimizing Microsoft Fabric Capacity Unit (CU) throttling.
4. **End-to-End QA & Reproducibility:** Back every KQL business rule with formal requirements, a KPI/Data Dictionary, an audit report, and automated regression tests.

> **Data Source Transparency:** This implementation uses **Microsoft Fabric Eventstream's built-in Real-Time Stock Market sample feed** (simulated tickers: `NSFT` — Software Services, `BMZM` — Retailing, `HOOJ` — Media & Entertainment). All pipeline architecture, KQL transformations, and financial KPIs are designed to transfer directly to live exchange feeds (e.g., IEX Cloud, Polygon.io, Alpaca, or Kafka market data streams).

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

## Key Analytical Insights & QA Improvements

- **Liquidity Concentration:** `NSFT` (Software Services) dominated intraday trading share at **~77.9%** of activity, followed by `BMZM` (Retailing, **~14.9%**) and `HOOJ` (Media & Entertainment, **~7.2%**).
- **Price vs. Liquidity Divergence:** `BMZM` traded at the highest average share price (~$2,288), while `NSFT` commanded the highest share liquidity at a lower unit price (~$348) — demonstrating why **VWAP** and **Notional Trade Value** (`price × shares`) are essential alongside raw share counts.
- **Rigorous QA & Audit Remediation:** A full Senior BA / Data Analyst / QA audit uncovered and resolved **12 defects** across KQL logic, statistical anomaly detection, Python validation edge cases, and BI visual aggregations. Full details are documented in [`docs/qa-audit-report.md`](docs/qa-audit-report.md).

### Actionable Business Decision Playbook

| Observed Signal / KPI | Threshold / Trigger | Recommended Business Action |
| :--- | :--- | :--- |
| **Spread Widening Anomaly (`Q8`)** | `spread_zscore >= 2.5` or `avg_spread_bps > 50` | Pause market-order execution for the affected ticker; switch to limit orders and alert liquidity risk desk |
| **Sector Concentration (`Q3`)** | Single sector share `> 70%` of traded shares | Review intraday portfolio exposure and rebalance sector hedging limits |
| **VWAP Divergence (`Q2`/`Q7`)** | Spot `last_sale_price` deviates significantly from `VWAP` | Benchmark execution quality against VWAP to minimize slippage on institutional blocks |
| **Fabric CU Throttling** | Eventhouse capacity alert / P95 latency spike | Route dashboard tiles exclusively through `LatestStockPrice_MV` and `StockMetrics_1m_MV` with `_lookback = 1h` |

---

## Repository Structure

```text
Real-Time-Stock-Analytics/
├── README.md                                # Project overview, visuals, insights & quickstart
├── LICENSE                                  # MIT License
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
