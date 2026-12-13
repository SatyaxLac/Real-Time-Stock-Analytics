# Business Requirements Document (BRD) & Business Case

**Project:** Real-Time Stock Market Analytics on Microsoft Fabric  
**Role Perspective:** Senior Business Analyst / Analytics Engineer  
**Status:** Validated & Production-Ready Portfolio Reference  

---

## 1. Business Problem & Background

In electronic equity markets, intraday liquidity conditions, sector rotation, and bid-ask spreads can shift within seconds. When market analysts, execution desks, and liquidity risk teams rely on batch-oriented reporting (hourly or end-of-day refreshes), they face three operational blind spots:

1. **Decision Latency:** Intraday price reversals and sudden bid-ask spread widening occur and resolve before batch reports refresh, forcing teams to react after execution slippage has already happened.
2. **Inconsistent Metric Definitions & Data Quality Risk:** Raw streaming tick feeds commonly contain Unix epoch timestamps, unstandardized sector labels, duplicate micro-batch events, and occasional malformed or crossed quotes (`ask < bid`). Without an automated quality gate, ad-hoc BI visuals can easily distort KPIs (for example, summing stock prices instead of averaging them, or double-counting cumulative volume).
3. **Cloud Compute Cost & Throttling Risk:** Polling raw streaming tables directly from live BI dashboards triggers repeated full-table scans, which can exhaust cloud analytics capacity (observed directly as a Microsoft Fabric Capacity Exceeded / Query Throttling event during initial prototyping).

---

## 2. Project Objectives

| Objective ID | Objective | Success Criteria |
| :--- | :--- | :--- |
| **OBJ-01** | Deliver sub-minute market visibility via an end-to-end Microsoft Fabric Real-Time Intelligence (RTI) pipeline | Continuous Eventstream → Eventhouse (`Bronze → Silver → Gold`) flow with `< 60s` target latency under normal capacity |
| **OBJ-02** | Enforce automated data quality and schema standardization prior to analytics | 100% of malformed ticks (missing symbol, non-positive/NaN price, inverted quote) and duplicates blocked from Gold KPIs |
| **OBJ-03** | Standardize institutional-grade market microstructure KPIs | Formally defined VWAP, chronological return, intraday volatility range, sector share (summing to `100%`), basis-point spread, and out-of-window Z-score anomaly detection |
| **OBJ-04** | Govern Fabric Capacity Unit (CU) consumption on live dashboards | Pre-aggregated Materialized Views (`LatestStockPrice_MV`, `StockMetrics_1m_MV`) + bounded `_lookback` windows |
| **OBJ-05** | Provide full offline reproducibility and regression testing | Zero-dependency Python validation suite (`9/9` automated QA tests passing in CI) |

---

## 3. Stakeholders & Business Requirements

*Note: Stakeholder roles and alert thresholds below represent standard equity-market analytics personas modeled for this portfolio reference architecture, rather than contracted SLAs from a specific live client.*

| Stakeholder Persona | Primary Goals | Key Decisions Supported |
| :--- | :--- | :--- |
| **Equity / Market Analyst** | Track live ticker price direction, VWAP, and sector rotation | Distinguish genuine price momentum from intraday noise; benchmark execution against VWAP |
| **Liquidity / Risk Manager** | Monitor bid-ask spreads (`spread_bps`), notional bid depth, and spread spikes | Pause market orders or switch to limit orders during abnormal liquidity stress (`Z >= 2.5`) |
| **BI / Analytics Lead** | Maintain trustworthy, consistent executive dashboards | Guarantee identical KPI definitions across KQL Real-Time Dashboards and Power BI |
| **Data Platform / FinOps Owner** | Keep Microsoft Fabric CU utilization within capacity limits | Prevent Eventhouse throttling by serving dashboards from Materialized Views |

### Functional Requirements

| ID | Requirement | Target Component | Priority |
| :--- | :--- | :--- | :--- |
| **FR-01** | Continuously ingest streaming stock tick events with ingestion timestamps. | Fabric Eventstream → `Stocks_Table` (Bronze) | Must Have |
| **FR-02** | Automatically cleanse incoming ticks: reject missing symbols, non-positive/NaN prices, negative sizes/volumes, and crossed quotes (`ask < bid`). | `Transform_BronzeToSilver()` + Update Policy | Must Have |
| **FR-03** | Deduplicate ticks across ingestion micro-batches by `(symbol, event_time, last_sale_time)`. | `Stocks_Silver_Dedup_MV` | Must Have |
| **FR-04** | Convert Unix epoch millisecond timestamps (`lastSaleTime`) into UTC `datetime` and normalize sector labels. | `Stocks_Silver` | Must Have |
| **FR-05** | Compute VWAP, chronological return, intraday range, sector share, `spread_bps`, notional bid depth, and out-of-window spread Z-score. | `kql/03_gold_analytics.kql` | Must Have |
| **FR-06** | Serve pre-aggregated latest-price and 1-minute OHLCV views for live dashboards and alerting. | `kql/04_materialized_views_and_alerts.kql` | Should Have |

### Non-Functional Requirements
- **NFR-01 (Latency):** Target ingestion-to-query availability under 60 seconds under non-throttled capacity.
- **NFR-02 (Reproducibility):** Core Medallion logic and KQL static QA checks must run locally via Python stdlib with zero paid cloud dependencies.
- **NFR-03 (Capacity Governance):** All Gold queries must enforce explicit time lookback windows (`_lookback = 1h`) and prefer Materialized Views for recurring dashboard refreshes.

---

## 4. Key Business Questions (Mapped to KPIs & Queries)

| # | Business Question | Primary KPI(s) | KQL Implementation | Decision Enabled |
| :--- | :--- | :--- | :--- | :--- |
| **BQ-1** | What is the latest price, spread, and activity snapshot for each active ticker? | `last_sale_price`, `spread_bps`, `cumulative_volume` | `03_gold_analytics.kql` (`Q1`) / `LatestStockPrice_MV` | Immediate situational awareness on live desk KPI cards |
| **BQ-2** | Where is intraday trading liquidity concentrated across sectors? | `pct_share`, `total_shares_traded`, `total_notional_usd` | `03_gold_analytics.kql` (`Q2`, `Q3`) | Identify sector concentration risk and capital rotation |
| **BQ-3** | Which tickers gained or lost value chronologically versus simply experiencing wide intraday swings? | `pct_return` (directional) vs. `intraday_range_pct` (amplitude) | `03_gold_analytics.kql` (`Q4`) | Separate directional trend signals from non-directional volatility |
| **BQ-4** | How do unit price and share volume diverge across tickers, and what is the true execution benchmark? | `vwap` vs. `avg_price`, `total_notional_usd` | `03_gold_analytics.kql` (`Q2`, `Q7`) | Prevent volume-only bias toward lower-priced stocks |
| **BQ-5** | How are buyer demand and quote pricing evolving minute by minute? | `avg_bid_price`, `total_bid_size`, `notional_bid_usd` | `03_gold_analytics.kql` (`Q5`, `Q6`) / `StockMetrics_1m_MV` | Track genuine order-book demand without price-summing distortion |
| **BQ-6** | Are any tickers experiencing abnormal bid-ask spread widening indicating liquidity stress? | `spread_zscore` (out-of-window baseline), `avg_spread_bps` | `03_gold_analytics.kql` (`Q8`) / `04_materialized_views_and_alerts.kql` | Trigger real-time execution/risk alerts before slippage escalates |

---

## 5. Analysis Methodology

1. **Bronze Ingestion & Profiling (`01_bronze_ingestion_checks.kql`):** Land immutable raw JSON ticks and profile hourly throughput, P95 ingestion latency, duplicate keys, and composite data-quality pass rate (`ValidRowPct`).
2. **Automated Silver Cleansing (`02_silver_transformation.kql`):** Apply a transactional KQL Update Policy on ingest to cast types, convert epoch timestamps, standardize sector names, reject malformed/crossed quotes, and compute per-tick microstructure fields (`bid_ask_spread`, `mid_price`, `spread_bps`, `notional_trade_value`).
3. **Gold Analytical Modeling (`03_gold_analytics.kql` & `04_materialized_views_and_alerts.kql`):** Aggregate cleansed ticks into business KPIs using chronological `arg_min`/`arg_max`, `toscalar()` grand totals, zero-division guards, out-of-window Z-score anomaly detection, and Materialized Views.
4. **Independent QA & Verification (`validation/`):** Cross-check Bronze → Silver → Gold outputs and static KQL rules via an automated Python `unittest` suite (`9/9` tests passing) executed in GitHub Actions CI.

---

## 6. Observed Findings vs. Assumptions vs. Recommendations

To maintain analytical integrity, **observed facts** are strictly separated from **assumptions** and **proposed recommendations**:

### A. Actual Observed Findings
- **Fabric Workspace Run (Simulated Stock Market Stream):**
  - *Concentration:* `NSFT` (Software Services) accounted for `~77.9%` of trading activity, `BMZM` (Retailing) `~14.9%`, and `HOOJ` (Media & Entertainment) `~7.2%`.
  - *Price-Volume Divergence:* `BMZM` traded at the highest unit price (`~$2,288` avg) with moderate share volume, whereas `NSFT` traded at `~$348` avg while dominating share counts—confirming that raw share volume alone overstates dollar exposure in lower-priced equities.
  - *Storage Efficiency:* Fabric Eventhouse compressed `425.4 MB` of raw stock events down to `25.5 MB` (**`~16.7×` columnar compression**).
  - *Operational Bottleneck:* Polling raw Bronze tables from live dashboard visuals triggered a **Capacity Exceeded / Query Throttling** alert on the Fabric Trial capacity.
- **Local Reproducible QA Validation (`data/sample_stock_events.jsonl`, 21 ticks):**
  - The Silver quality gate accurately rejected `5/21` defective/duplicate rows (`1` missing symbol, `2` invalid/NaN prices, `1` inverted quote, `1` exact duplicate) while retaining `16` clean ticks (`76.19%`).
  - Out-of-window Z-score detection (`Q8`) flagged the injected `NSFT` `\$2.50` spread widening (`Z = 28.86` against a `\$0.36` baseline mean, `\$0.07` std).

### B. Explicit Assumptions
- The built-in Fabric Stock Market stream (`NSFT`, `BMZM`, `HOOJ`) mirrors the structural schema of Level-1 equity feeds (last sale, top-of-book bid/ask, sector), though its price/volume distributions are simulated.
- Alert thresholds (`spread_zscore >= 2.5`, `avg_spread_bps > 50`, `sector_share > 70%`) are standard configurable starting points that a live trading or risk team would calibrate against historical asset-class liquidity profiles.

### C. Data-Driven Recommendations & Supported Expected Impact
*(No unverified financial ROI figures are claimed; expected impacts are grounded strictly in observed system behavior and verified analytical mechanisms.)*

1. **Serve Dashboards Exclusively from Materialized Views (`LatestStockPrice_MV`, `StockMetrics_1m_MV`) with Bounded Lookbacks (`_lookback = 1h`):**
   - *Grounded In:* Observed Fabric Eventhouse CU throttling during raw-table dashboard polling.
   - *Expected Impact:* Reduces repeated full-table scans on live auto-refresh cycles, directly mitigating query throttling and stabilizing dashboard responsiveness on smaller Fabric SKUs (e.g., F2/Trial).
2. **Adopt VWAP & Notional Trade Value Alongside Share Volume in Executive Reporting:**
   - *Grounded In:* Observed price-volume divergence between `NSFT` (`~$348`, `77.9%` share activity) and `BMZM` (`~$2,288`, `14.9%` share activity).
   - *Expected Impact:* Gives analysts an accurate dollar-weighted view of market liquidity and execution quality, preventing capital-allocation or hedging decisions skewed by share price levels.
3. **Operationalize Automated Spread Anomaly Alerts (`Q8`) via Fabric Data Activator:**
   - *Grounded In:* Verified out-of-window Z-score detection catching abnormal spread widening without baseline contamination.
   - *Expected Impact:* Enables risk and execution teams to switch from market orders to limit orders during sudden liquidity dry-ups rather than discovering slippage post-trade.
4. **Enforce Silver Update Policy Quality Gating Before BI Consumption:**
   - *Grounded In:* Verified rejection of malformed prices, inverted quotes, and duplicate ticks in QA testing, plus remediation of the legacy `SUM(bidPrice)` and raw-epoch dashboard defects.
   - *Expected Impact:* Eliminates silent KPI corruption and builds executive trust in real-time reporting.

---

## 7. Data Sources, Limitations & Future Improvements

### Data Sources & Limitations
- **Simulated Feed:** Uses Microsoft Fabric Eventstream's built-in Real-Time Stock Market sample stream (`3` simulated tickers) plus a `21`-row synthetic JSONL validation dataset. Absolute dollar volumes and ticker trends are illustrative and cannot be used for real investment decisions.
- **Level-1 Quotes Only:** Captures top-of-book bid/ask (`bidPrice`/`bidSize`, `askPrice`/`askSize`) rather than full Level-2 order-book depth.
- **Legacy Prototype Visuals:** Embedded dashboard PNGs in `assets/dashboards/` were captured from the initial Fabric workspace prior to the KQL audit refactor (explicitly disclosed in `README.md` and `docs/qa-audit-report.md`).

### Future Improvement Opportunities
1. **Live Market Data Integration:** Swap the Eventstream sample source for a live WebSocket/Kafka producer (e.g., Polygon.io, Alpaca, or IEX Cloud) feeding multi-sector S&P 500 tickers.
2. **Re-Capture Refactored Power BI Report:** Re-publish the Power BI report bound to `StockMetrics_1m_MV` and `LatestStockPrice_MV` with UTC timestamps, `AVG(bid_price)` / `notional_bid_usd`, and dual-axis formatting, and include the `.pbix` / PBIP definition in the repo.
3. **Automated Alerting Workflow:** Connect `04_materialized_views_and_alerts.kql` to **Microsoft Fabric Data Activator (Reflex)** to trigger Teams/email alerts when `spread_zscore >= 2.5` or `avg_spread_bps > 50`.
4. **Benchmark & Risk Extensions:** Add rolling intraday beta, realized volatility, and cross-sector correlation once connected to a broader multi-ticker live feed.
