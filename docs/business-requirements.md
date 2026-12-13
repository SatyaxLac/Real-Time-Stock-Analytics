# Business Requirements Document (BRD)

**Project:** Real-Time Stock Market Analytics on Microsoft Fabric  
**Role Perspective:** Senior Business Analyst / Analytics Engineer  
**Status:** Validated & Production-Ready Portfolio Reference  

---

## 1. Executive Summary

Equity trading desks, market risk analysts, and portfolio managers require sub-minute visibility into intraday price movements, sector liquidity concentration, and bid-ask spread behavior. Traditional batch-oriented ETL pipelines (hourly or end-of-day refreshes) introduce latency that masks intraday volatility spikes and liquidity dry-ups.

This project implements an end-to-end **Real-Time Intelligence (RTI)** pipeline in **Microsoft Fabric** using **Eventstream**, **Eventhouse (KQL Database)**, **Medallion Architecture (Bronze → Silver → Gold)**, and **Power BI / KQL Real-Time Dashboards** to deliver continuously updated market microstructure KPIs.

---

## 2. Business Problem Statement

| Dimension | Current State (Batch Analytics) | Target State (Fabric Real-Time Analytics) |
| :--- | :--- | :--- |
| **Data Latency** | End-of-day or hourly batch refreshes | Sub-minute streaming ingestion & query serving |
| **Data Quality** | Raw feeds contain epoch timestamps, unstandardized sectors, and occasional malformed/crossed quotes | Automated Silver-layer Update Policy cleansing and validation on ingest |
| **Analytical Accuracy** | Ad-hoc queries risk double-counting cumulative volume or miscomputing returns/shares | Standardized Gold-layer KPIs (VWAP, chronological returns, basis-point spreads, true sector share) |
| **Cost / Capacity Governance** | Unbounded raw-table scans trigger Fabric Capacity Unit (CU) throttling | Materialized Views + bounded lookback windows reduce CU load on live dashboards |

---

## 3. Stakeholder Matrix

| Stakeholder | Primary Goals | Key Decisions Supported |
| :--- | :--- | :--- |
| **Equity / Market Analyst** | Track live ticker price action, VWAP, and intraday returns | Identify momentum shifts and sector rotation in real time |
| **Liquidity / Risk Manager** | Monitor bid-ask spreads (`spread_bps`) and order-book depth | Detect liquidity dry-ups or abnormal spread widening (`Z >= 2.5`) |
| **BI / Analytics Lead** | Maintain trustworthy, low-latency executive dashboards | Ensure KPI definitions are consistent across KQL and Power BI |
| **Data Platform / FinOps Owner** | Keep Microsoft Fabric CU utilization within capacity limits | Prevent Eventhouse query throttling during peak dashboard refreshes |

---

## 4. Functional Requirements

| ID | Requirement | Target Component | Priority |
| :--- | :--- | :--- | :--- |
| **FR-01** | Continuously ingest streaming stock tick events with ingestion timestamps. | Fabric Eventstream → `Stocks_Table` (Bronze) | Must Have |
| **FR-02** | Automatically cleanse incoming ticks: reject missing symbols, non-positive/NaN prices, negative volumes, and crossed quotes (`ask < bid`). | `Transform_BronzeToSilver()` + Update Policy | Must Have |
| **FR-03** | Convert raw Unix epoch millisecond timestamps (`lastSaleTime`) into human-readable UTC `datetime` values and standardize sector names. | `Stocks_Silver` | Must Have |
| **FR-04** | Compute market microstructure KPIs: Bid-Ask Spread, Spread (bps), Mid-Price, VWAP, Notional Trade Value, Sector Volume Share, and Chronological Price Return. | `kql/03_gold_analytics.kql` | Must Have |
| **FR-05** | Serve pre-aggregated latest-price and 1-minute OHLCV views for live dashboards. | `kql/04_materialized_views_and_alerts.kql` | Should Have |
| **FR-06** | Flag abnormal bid-ask spread widening (`spread_zscore >= 2.5` or `avg_spread_bps > 50`). | Gold Anomaly Query / Data Activator | Should Have |

---

## 5. Non-Functional Requirements

- **NFR-01 (Latency):** End-to-end ingestion-to-query availability under 60 seconds under normal Fabric capacity.
- **NFR-02 (Reproducibility):** Core Bronze → Silver → Gold logic and KPI definitions must be verifiable locally via an automated Python QA test suite (`validation/test_analytics_qa.py`) without requiring a live Fabric tenant.
- **NFR-03 (Capacity Governance):** Dashboard queries must enforce lookback windows (`_lookback = 1h`) and leverage Materialized Views to mitigate Fabric CU throttling.

---

## 6. User Stories & Acceptance Criteria

### US-01: Live Sector Concentration Monitoring
> *As a Market Analyst, I want to see each sector's exact percentage share of traded shares so I can identify where intraday liquidity is concentrated.*

- **Acceptance Criteria:**
  - **Given** valid cleansed trades in `Stocks_Silver` across multiple sectors,
  - **When** the Sector Share query (`Q3`) runs,
  - **Then** each sector's `pct_share` is calculated against the grand total via `toscalar(...)` and the sum of all sector shares equals `100.0%` (±0.05% rounding tolerance).

### US-02: Accurate Chronological Price Performance
> *As a Portfolio Manager, I want to measure true chronological price return separately from intraday volatility range so I can distinguish upward rallies from downward sell-offs.*

- **Acceptance Criteria:**
  - **Given** a symbol whose price declines from open to close within the lookback window,
  - **When** the Return & Volatility query (`Q4`) executes,
  - **Then** `pct_return` uses `arg_min(event_time, last_sale_price)` and `arg_max(event_time, last_sale_price)` and reports a **negative** percentage, while `intraday_range_pct` independently reports `(high - low) / low * 100`.

### US-03: Automated Data Quality Gate
> *As a QA Engineer, I want malformed ticks filtered out before reaching Gold analytics so corrupted prices or inverted quotes never distort executive KPIs.*

- **Acceptance Criteria:**
  - **Given** Bronze events containing empty symbols, negative or `NaN` prices, or `askPrice < bidPrice`,
  - **When** the Silver transformation executes,
  - **Then** 100% of invalid records are excluded from `Stocks_Silver` and traceable via Bronze quality profiling (`01_bronze_ingestion_checks.kql`).

---

## 7. Scope, Data Source Transparency & Assumptions

- **Data Source:** This project uses **Microsoft Fabric Eventstream's built-in Real-Time Stock Market sample stream** (simulated equity tickers: `NSFT` in Software Services, `BMZM` in Retailing, `HOOJ` in Media & Entertainment). Because the feed is simulated for real-time streaming demonstration, absolute volume scales and ticker symbols are illustrative; the architecture, KQL transformations, and financial KPIs are designed to transfer directly to live exchange feeds (e.g., IEX Cloud, Polygon.io, Alpaca, or Kafka market data topics).
- **Out of Scope:** Order execution / algorithmic trading, historical multi-year corporate action adjustments (splits/dividends), and real-money brokerage integration.
