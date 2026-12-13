# Real-Time Stock Market Analytics on Microsoft Fabric

[![QA Validation Suite](https://github.com/SatyaxLac/Real-Time-Stock-Analytics/actions/workflows/qa.yml/badge.svg)](https://github.com/SatyaxLac/Real-Time-Stock-Analytics/actions/workflows/qa.yml)
![Microsoft Fabric](https://img.shields.io/badge/Microsoft_Fabric-Real--Time_Intelligence-0078D4?logo=microsoft&logoColor=white)
![KQL](https://img.shields.io/badge/Query_Language-KQL-2B579A)
![Power BI](https://img.shields.io/badge/BI-Power_BI-F2C811?logo=powerbi&logoColor=black)
![Python](https://img.shields.io/badge/Python-3.10%2B_stdlib-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

---

## 1. Executive Summary

This project implements an end-to-end **Real-Time Intelligence (RTI)** and **Business Analytics** pipeline in **Microsoft Fabric** using **Eventstream**, **Eventhouse (KQL Database)**, **Medallion Architecture (`Bronze → Silver → Gold`)**, **Materialized Views**, and **Power BI / Fabric Real-Time Dashboards**.

It transforms streaming stock market tick events into standardized financial microstructure KPIs—including **VWAP**, **chronological price return**, **intraday volatility range**, **sector volume share**, **basis-point bid-ask spreads**, and **out-of-window Z-score spread anomaly alerts**. Every business rule and KQL transformation is backed by formal Business Analyst documentation and a zero-dependency Python QA regression suite (`9/9` tests passing in GitHub Actions CI) so any reviewer can reproduce and verify the pipeline offline.

---

## 2. Business Problem

In electronic equity markets, intraday liquidity, sector rotation, and bid-ask spreads can shift within seconds. Relying on traditional batch ETL pipelines (hourly or end-of-day refreshes) creates three operational challenges for market analysts, execution desks, and risk teams:

1. **Decision Latency:** Intraday price reversals and liquidity dry-ups occur and resolve between batch runs, leaving desks to react after execution slippage has already occurred.
2. **Silent Data Quality & Metric Distortion:** Raw streaming market feeds contain Unix epoch timestamps, unstandardized sector slugs, duplicate micro-batch events, and occasional malformed or crossed quotes (`ask < bid`). Without an automated cleansing gate, BI dashboards can easily misreport KPIs (e.g., summing prices across ticks or double-counting cumulative volume).
3. **Cloud Compute Throttling:** Direct dashboard polling against raw streaming tables triggers repeated full-table scans, risking capacity throttling on constrained cloud SKUs (observed directly as a Fabric Capacity Exceeded alert during initial prototyping).

---

## 3. Project Objectives

| ID | Objective | Measurable Outcome |
| :--- | :--- | :--- |
| **OBJ-01** | Build a continuous streaming analytics pipeline in Microsoft Fabric | End-to-end Eventstream → Eventhouse (`Bronze → Silver → Gold`) ingestion and query serving |
| **OBJ-02** | Automate data quality enforcement on ingest | KQL Update Policy filtering malformed ticks, crossed quotes, and duplicates before Gold analytics |
| **OBJ-03** | Standardize accurate financial microstructure KPIs | Formally documented VWAP, chronological return, intraday range, sector share (`100%` sum), `spread_bps`, and Z-score anomalies |
| **OBJ-04** | Govern Fabric Capacity Unit (CU) usage | Pre-aggregated Materialized Views (`LatestStockPrice_MV`, `StockMetrics_1m_MV`) + bounded `_lookback` windows |
| **OBJ-05** | Guarantee offline reproducibility and regression safety | Zero-dependency Python validator + `9/9` automated QA unit tests running in CI |

---

## 4. Business Questions

| # | Business Question | Primary KPI(s) | KQL Implementation | Decision Enabled |
| :--- | :--- | :--- | :--- | :--- |
| **BQ-1** | What is the latest price, spread, and trading activity for each active ticker? | `last_sale_price`, `spread_bps`, `cumulative_volume` | [`03_gold_analytics.kql`](kql/03_gold_analytics.kql) (`Q1`) / `LatestStockPrice_MV` | Immediate live desk situational awareness |
| **BQ-2** | Where is intraday trading liquidity concentrated across sectors? | `pct_share`, `total_shares_traded`, `total_notional_usd` | [`03_gold_analytics.kql`](kql/03_gold_analytics.kql) (`Q2`, `Q3`) | Sector concentration & portfolio hedging review |
| **BQ-3** | Which tickers gained or lost value chronologically versus simply swinging widely? | `pct_return` vs. `intraday_range_pct` | [`03_gold_analytics.kql`](kql/03_gold_analytics.kql) (`Q4`) | Separate directional trends from non-directional volatility |
| **BQ-4** | How do share price and share liquidity diverge across tickers? | `vwap`, `avg_price`, `total_notional_usd` | [`03_gold_analytics.kql`](kql/03_gold_analytics.kql) (`Q2`, `Q7`) | Dollar-weighted execution benchmarking |
| **BQ-5** | How are average bid prices and buyer demand depth evolving minute by minute? | `avg_bid_price`, `total_bid_size`, `notional_bid_usd` | [`03_gold_analytics.kql`](kql/03_gold_analytics.kql) (`Q5`, `Q6`) / `StockMetrics_1m_MV` | Track order-book demand without summing prices |
| **BQ-6** | Are any tickers experiencing abnormal bid-ask spread widening? | `spread_zscore` (out-of-window), `avg_spread_bps` | [`03_gold_analytics.kql`](kql/03_gold_analytics.kql) (`Q8`) / Alert Query | Early liquidity-stress alerting before slippage escalates |

---

## 5. Dataset Description and Source

- **Primary Streaming Source:** **Microsoft Fabric Eventstream's built-in Real-Time Stock Market sample stream**—a simulated Level-1 equity feed covering three tickers across three sectors: `NSFT` (`softwareservices`), `BMZM` (`retailing`), and `HOOJ` (`mediaentertainment`).
- **Offline Validation Dataset:** [`data/sample_stock_events.jsonl`](data/sample_stock_events.jsonl) contains 21 synthetic tick events mirroring the exact Fabric schema (`symbol`, `sector`, `lastSalePrice`, `lastSaleSize`, `bidPrice`, `bidSize`, `askPrice`, `askSize`, `volume`, `marketPercent`, `lastSaleTime` in Unix epoch milliseconds, and `current_time` in UTC ISO-8601), intentionally including 4 malformed ticks, 1 exact duplicate, and 1 spread-widening anomaly to exercise all QA gates.
- **Transparency Note:** Because the underlying feed is simulated for streaming architecture demonstration, absolute dollar volumes and ticker symbols are illustrative; the schema, KQL pipeline, and microstructure KPIs transfer directly to live Level-1 market feeds (e.g., Polygon.io, Alpaca, IEX Cloud, or Kafka).

---

## 6. Tools and Technologies

| Layer / Domain | Technology / Tool | Role in Project |
| :--- | :--- | :--- |
| **Streaming Ingestion** | Microsoft Fabric Eventstream | Continuous ingestion of real-time stock tick events |
| **Real-Time Storage & Compute** | Microsoft Fabric Eventhouse (KQL Database) | Columnar time-series storage, Update Policies, and Materialized Views |
| **Query & Transformation** | Kusto Query Language (KQL) | Bronze profiling, Silver cleansing, Gold KPIs, and anomaly detection |
| **Visualization** | Power BI & Fabric Real-Time Dashboards | Interactive price trends, volume share, and sector performance views |
| **Validation & CI** | Python 3.10+ (stdlib) & GitHub Actions | Local Medallion simulation, KQL static QA checks, and automated `unittest` CI |

---

## 7. Project Workflow

```mermaid
flowchart LR
    A["Fabric Eventstream\n(Stock Market Stream)"] --> B["Bronze: Stocks_Table\n(Raw JSON Ticks)"]
    B -->|"KQL Update Policy\nTransform_BronzeToSilver()"| C["Silver: Stocks_Silver\n(Cleansed, Typed & Enriched)"]
    C --> D0["Stocks_Silver_Dedup_MV\n(Cross-Batch Deduplication)"]
    C --> D1["Gold Materialized Views\nLatestStockPrice_MV & StockMetrics_1m_MV"]
    C --> D2["Gold KQL Analytics\nVWAP, Sector Share, Returns, Z-Score"]
    D1 --> E["Power BI & Fabric\nReal-Time Dashboards"]
    D2 --> F["Data Activator Alerts\n(Spread > 50 bps / Z >= 2.5)"]
```

---

## 8. Data Cleaning and Preprocessing

Implemented automatically on ingest via the `Transform_BronzeToSilver()` KQL Update Policy in [`kql/02_silver_transformation.kql`](kql/02_silver_transformation.kql) and mirrored in [`validation/validate_pipeline.py`](validation/validate_pipeline.py):

1. **Timestamp Standardization:** Converts raw Unix epoch millisecond values (`lastSaleTime`, e.g., `1761818260000`) into UTC `datetime` via `unixtime_milliseconds_todatetime()`, guarding null and non-positive values.
2. **Schema & Domain Normalization:** Uppercases and trims `symbol`; maps lowercase sector slugs (`softwareservices`, `retailing`, `mediaentertainment`) to BI-ready Title Case labels.
3. **Quality Filtering:** Rejects records with missing symbols, null timestamps, non-finite or non-positive prices (`lastSalePrice`, `bidPrice`, `askPrice`), negative share sizes/volumes, or crossed/inverted quotes (`askPrice < bidPrice`).
4. **Cross-Batch Deduplication:** Deduplicates ticks by `(symbol, event_time, last_sale_time)` via `Stocks_Silver_Dedup_MV` in [`kql/04_materialized_views_and_alerts.kql`](kql/04_materialized_views_and_alerts.kql).
5. **Microstructure Enrichment:** Computes `bid_ask_spread`, `mid_price`, `spread_bps`, and `notional_trade_value` (`last_sale_price * last_sale_size`) at the tick grain.

---

## 9. Analysis Methodology

1. **Bronze Profiling (`01_bronze_ingestion_checks.kql`):** Monitors hourly ingestion counts, P95 ingestion latency (`ingestion_time() - event_time`), duplicate occurrences, and composite row validity (`ValidRowPct`).
2. **Silver Cleansing (`02_silver_transformation.kql`):** Enforces transactional schema validation and enrichment before data reaches analytical consumers.
3. **Gold Analytical Modeling (`03_gold_analytics.kql` & `04_materialized_views_and_alerts.kql`):**
   - Uses `toscalar()` grand totals for exact sector share denominators.
   - Uses chronological `arg_min(event_time, last_sale_price)` and `arg_max(event_time, last_sale_price)` for directional returns, separate from `min`/`max` intraday range.
   - Guards VWAP against zero-volume division and isolates `Q8` Z-score baselines (`between (ago(_lookback) .. ago(_eval_window))`, `baseline_ticks >= 5`) to prevent spike self-contamination.
4. **Independent QA Verification (`validation/`):** Cross-checks all Medallion transformations and static KQL regression rules locally and in GitHub Actions CI.

---

## 10. Key Performance Indicators

Full definitions, formulas, and analytical guardrails are documented in [`docs/kpi-and-data-dictionary.md`](docs/kpi-and-data-dictionary.md).

| KPI | Definition / Formula | Analytical Purpose |
| :--- | :--- | :--- |
| **VWAP** | `sum(last_sale_price * last_sale_size) / sum(last_sale_size)` | Volume-weighted execution benchmark per symbol and sector |
| **Sector Volume Share (%)** | `100.0 * sector_shares / toscalar(grand_total_shares)` | Intraday liquidity concentration (strictly sums to `100.0%`) |
| **Chronological Return (%)** | `((close_price - open_price) / open_price) * 100` | Directional gain or loss across the lookback window |
| **Intraday Volatility Range (%)** | `((high_price - low_price) / low_price) * 100` | Non-directional amplitude of price fluctuation |
| **Average Spread (bps)** | `avg(((ask_price - bid_price) / mid_price) * 10000)` | Scale-free liquidity cost in basis points (`100 bps = 1%`) |
| **Notional Bid Depth (USD)** | `sum(bid_price * bid_size)` | Dollar-weighted resting buyer demand (replaces invalid `SUM(bidPrice)`) |
| **Spread Anomaly Z-Score** | `(bid_ask_spread - mean_spread) / std_spread` | Out-of-window liquidity stress signal (`Z >= 2.5`) |

---

## 11. Dashboard Preview

> **Prototype Transparency Note:** The screenshots below were captured from the initial Microsoft Fabric workspace prototype. Following the formal QA audit documented in [`docs/qa-audit-report.md`](docs/qa-audit-report.md), all underlying KQL transformations and dashboard queries (`SUM(bidPrice)` → `AVG(bid_price)` & `notional_bid_usd`, Unix epoch → UTC `datetime`, `pct_share`, chronological `pct_return`, and full time-series trends) have been refactored and verified in [`kql/`](kql/) and [`validation/`](validation/).

### Power BI Real-Time Stock Analytics Dashboard
![Power BI Real-Time Stock Analytics Dashboard](assets/dashboards/powerbi_realtime_dashboard.png)

### Fabric Eventhouse Real-Time Dashboard Visuals
| Trading Volume & Sector Avg Price | Price Trend & Latest Tick Snapshot |
| :---: | :---: |
| ![Trading Volume and Avg Price](assets/dashboards/kql_trading_volume.png) | ![Price Trend and Recent Price](assets/dashboards/kql_price_trend.png) |

| Sector Contribution & Price vs. Volume | Sector Open/Close & Price Range |
| :---: | :---: |
| ![Sector Contribution and Price vs Volume](assets/dashboards/kql_price_vs_volume.png) | ![Sector Price vs Gain](assets/dashboards/kql_sector_price_vs_gain.png) |

### Fabric Eventhouse Storage & Capacity Overview
![Microsoft Fabric Eventhouse Overview](assets/dashboards/fabric_eventhouse_overview.png)

---

## 12. Key Findings and Insights

All findings below are strictly separated into **observed Fabric workspace metrics** and **verified local QA validation outputs**:

- **Sector Liquidity Concentration (Observed in Fabric Run):** `NSFT` (Software Services) accounted for **~77.9%** of trading activity, followed by `BMZM` (Retailing, **~14.9%**) and `HOOJ` (Media & Entertainment, **~7.2%**).
- **Price vs. Volume Divergence (Observed in Fabric Run):** `BMZM` traded at the highest average unit price (`~$2,288`) with moderate share volume, while `NSFT` dominated share volume at a lower unit price (`~$348`). Evaluating liquidity on share count alone masks dollar-weighted exposure.
- **High Columnar Compression & Throttling Bottleneck (Observed in Fabric Run):** Eventhouse compressed `425.4 MB` of raw ticks down to `25.5 MB` (**~16.7× compression**), while unbounded raw-table dashboard polling triggered a **Capacity Exceeded / Query Throttling** alert on the Fabric Trial capacity.
- **Verified Silver Quality Gate & Anomaly Detection (Local QA Run on 21-Tick Sample):**
  - Silver filtering retained `16/21` valid ticks (`76.19%`) and blocked `5` invalid/duplicate records (`1` missing symbol, `2` invalid/NaN prices, `1` inverted quote, `1` exact duplicate).
  - Chronological return accurately captured both positive (`NSFT`: `+3.42%`, `HOOJ`: `+0.95%`) and negative (`BMZM`: `-0.58%`) moves.
  - Out-of-window `Q8` Z-score detection flagged `NSFT`'s `$2.50` spread widening (`Z = 28.86` against a `$0.36` baseline mean and `$0.07` sample standard deviation).

---

## 13. Actionable Business Recommendations

| Observed Signal / Trigger | Recommended Action | Target Stakeholder |
| :--- | :--- | :--- |
| **Spread Widening (`Q8`: `Z >= 2.5` or `> 50 bps`)** | Trigger Data Activator alert; pause market orders on the affected ticker and route via limit orders | Liquidity / Risk Manager |
| **Price–Volume Divergence (`NSFT` vs. `BMZM`)** | Report **VWAP** and **Notional Trade Value** alongside share counts on executive dashboards | Equity / Market Analyst |
| **Sector Concentration (`> 70%` in one sector)** | Flag single-sector concentration for intraday hedging and portfolio exposure review | Portfolio / Risk Team |
| **Fabric CU Throttling on Raw Scans** | Bind all live dashboard tiles to `LatestStockPrice_MV` and `StockMetrics_1m_MV` with `_lookback = 1h` | Data Platform / FinOps Owner |

---

## 14. Business Impact and Value

*No unverified financial ROI percentages are claimed. Expected operational value is grounded strictly in observed system behavior and verified pipeline mechanics:*

- **Mitigated Cloud Compute Throttling:** Moving recurring dashboard refreshes from raw Bronze scans to pre-aggregated Materialized Views directly addresses the Fabric CU throttling observed during prototyping.
- **Higher Executive Trust in Real-Time KPIs:** Automated Silver cleansing (`Transform_BronzeToSilver()`) and 12 remediated QA defects prevent silent metric distortion (such as invalid `SUM(bidPrice)` totals, `100%` self-divided sector shares, and always-positive `min/max` returns).
- **Faster Risk Visibility:** Separating directional returns from volatility range and isolating out-of-window spread Z-scores gives analysts cleaner intraday signals than batch end-of-day reports.

---

## 15. Repository Structure

```text
Real-Time-Stock-Analytics/
├── .github/workflows/qa.yml                 # GitHub Actions CI for automated QA validation
├── assets/dashboards/                       # Power BI & Fabric Eventhouse screenshots (PNG)
├── data/sample_stock_events.jsonl           # 21-tick synthetic sample dataset (with edge cases)
├── docs/
│   ├── architecture.md                      # Medallion architecture, Update Policies & FinOps
│   ├── business-requirements.md             # BRD, stakeholders, business questions & business case
│   ├── kpi-and-data-dictionary.md           # Schema lineage, KPI formulas & analytical guardrails
│   └── qa-audit-report.md                   # Complete 12-defect audit log & before/after fixes
├── kql/
│   ├── 01_bronze_ingestion_checks.kql       # Bronze health, latency, duplicates & data quality
│   ├── 02_silver_transformation.kql         # Silver schema, cleansing function & Update Policy
│   ├── 03_gold_analytics.kql                # Production Gold KPIs (VWAP, share, returns, Z-score)
│   └── 04_materialized_views_and_alerts.kql # Deduplication & serving Materialized Views + alerts
├── validation/
│   ├── validate_pipeline.py                 # Zero-dependency Medallion simulator & KQL static QA
│   └── test_analytics_qa.py                 # 9-test automated unittest regression suite
├── README.md                                # Project documentation
├── requirements.txt                         # Python 3.10+ stdlib dependency specification
├── LICENSE                                  # MIT License
└── .gitignore                               # Standard Python, OS, and IDE exclusions
```

---

## 16. Installation and Execution Instructions

### Local Reproducibility & QA Verification (No Cloud Account Required)

Requires **Python 3.10+** (standard library only; no third-party packages required):

```bash
# 1. Clone the repository
git clone https://github.com/SatyaxLac/Real-Time-Stock-Analytics.git
cd Real-Time-Stock-Analytics

# 2. (Optional) Standard dependency check
pip install -r requirements.txt

# 3. Run the Bronze -> Silver -> Gold validation report & KQL static QA
python validation/validate_pipeline.py

# 4. Run the automated 9-test QA regression suite
python -m unittest discover -s validation -v
```

### Deploying to Microsoft Fabric
1. Create a **Fabric Eventstream** using the built-in **Stock Market** sample stream (or connect a live Event Hub/Kafka feed) routing into an Eventhouse KQL table named `Stocks_Table`.
2. Run [`kql/01_bronze_ingestion_checks.kql`](kql/01_bronze_ingestion_checks.kql) to verify ingestion throughput, latency, and raw data quality.
3. Execute [`kql/02_silver_transformation.kql`](kql/02_silver_transformation.kql) to create `Stocks_Silver` and attach the automated `Transform_BronzeToSilver()` Update Policy.
4. Execute [`kql/04_materialized_views_and_alerts.kql`](kql/04_materialized_views_and_alerts.kql) to deploy `Stocks_Silver_Dedup_MV`, `LatestStockPrice_MV`, and `StockMetrics_1m_MV`.
5. Connect **Power BI (DirectQuery)** or a **Fabric Real-Time Dashboard** to the Materialized Views and Gold queries in [`kql/03_gold_analytics.kql`](kql/03_gold_analytics.kql).

---

## 17. Limitations

- **Simulated Sample Feed:** Built on Microsoft Fabric's 3-ticker simulated Stock Market stream; absolute volume scales and ticker behavior are illustrative and not intended for live investment decisions.
- **Level-1 Quotes Only:** Captures top-of-book bid/ask quotes rather than full Level-2 order-book depth.
- **Legacy Prototype Visuals:** Embedded dashboard screenshots in `assets/dashboards/` predate the KQL refactor and await re-capture in a live Fabric workspace against the new Materialized Views.

---

## 18. Future Improvements

1. **Live Market Data Connector:** Replace the sample stream with a live multi-ticker WebSocket/Kafka producer (e.g., Polygon.io, Alpaca, or IEX Cloud) to support real equity coverage and cross-sector correlation/beta analysis.
2. **Refactored Power BI Asset & PBIP Export:** Re-capture the Power BI report bound to `StockMetrics_1m_MV` and `LatestStockPrice_MV` (with UTC axes, `AVG(bid_price)` / `notional_bid_usd`, and dual-axis formatting) and commit the Power BI Project (`.pbip`) metadata.
3. **Automated Alerting Integration:** Wire `04_materialized_views_and_alerts.kql` to **Microsoft Fabric Data Activator (Reflex)** for automated Teams/email notifications on spread-stress anomalies.

---

## 19. Author Information

- **GitHub:** [SatyaxLac](https://github.com/SatyaxLac)
- **Repository:** [Real-Time-Stock-Analytics](https://github.com/SatyaxLac/Real-Time-Stock-Analytics)
- **License:** [MIT License](LICENSE)
