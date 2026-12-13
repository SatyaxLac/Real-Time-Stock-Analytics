# QA & Analytics Audit Report

**Audit Scope:** Full code review, analytical logic verification, data visualization critique, and repository hygiene assessment of the initial Real-Time Stock Analytics project.  
**Audit Roles:** Senior Business Analyst, Data Analyst, QA Engineer, GitHub Portfolio Reviewer.

---

## Summary of Findings

| Defect ID | Severity | Area | Summary | Status |
| :--- | :--- | :--- | :--- | :--- |
| **QA-01** | **Critical** | Gold KQL | `pct_share` divided `total_volume` by itself, always returning `100%` per sector | **Fixed & Tested** |
| **QA-02** | **Critical** | Gold KQL | `pct_change` used `min(price)` / `max(price)` instead of chronological open/close | **Fixed & Tested** |
| **QA-03** | **High** | Gold KQL | `top 5 by avg_price desc` truncated the 1-minute live price trend chart to 5 points | **Fixed & Tested** |
| **QA-04** | **High** | Silver KQL | `SilverLayer.kql` only contained exploratory checks (`count`, `getschema`) with no cleansing/transformation | **Fixed & Tested** |
| **QA-05** | **High** | BI / Analytics | Power BI visual summed `bidPrice` (`SUM(bidPrice)` up to 80K) and plotted raw Unix epoch timestamps | **Fixed & Documented** |
| **QA-06** | **Medium** | Gold KQL | Duplicate queries (3x sector avg price, 2x top 10 volume) and inconsistent type casting | **Fixed** |
| **QA-07** | **Medium** | Portfolio / Repo | Double file extension (`Rt StockAnalysis.pdf.pdf`), redundant PDF export, unembedded screenshots, generic AI phrasing in README, no reproducibility | **Fixed** |
| **QA-08** | **High** | Bronze KQL | Unaliased `bin(ingestion_time(), 15m)` sorted by invalid column `ingestion_time_`, plus double-counted `ValidRowPct` formula | **Fixed & Tested** |
| **QA-09** | **Medium** | Silver KQL | Missing null/non-positive guard on `lastSaleTime`, missing `> 0` / `isfinite()` checks on `bid_price`/`ask_price`, and no cross-batch deduplication view | **Fixed & Tested** |
| **QA-10** | **Medium** | Gold KQL | VWAP calculation lacked `sum(last_sale_size) > 0` zero-division guard | **Fixed & Tested** |
| **QA-11** | **High** | Statistics / KQL | `Q8` Z-score baseline overlapped the active 5-minute evaluation window (spike self-contamination) and lacked a minimum sample size (`>= 5`) | **Fixed & Tested** |
| **QA-12** | **Medium** | Python QA | `avg_bid_price` divided by total bucket length instead of non-null bid count; sample data lacked duplicate & spread-anomaly test cases | **Fixed & Tested** |

---

## Detailed Root-Cause Analysis & Fixes

### QA-01 (Critical): Sector Volume Share Always Evaluated to 100%
- **Before (`GoldLayer.kql`, line 53):**
  ```kql
  | summarize total_volume = sum(todouble(volume)) by sector
  | extend pct_share = 100.0 * total_volume /(total_volume)
  ```
- **Impact:** Every sector reported `pct_share = 100.0`, making the metric completely invalid.
- **After (`kql/03_gold_analytics.kql`, Q3):** Computes the grand total via `toscalar(...)` before dividing each sector's traded shares, guaranteeing all sector shares sum to `100.0%`.
- **Verification:** Covered by `test_sector_share_sums_to_100_percent` in `validation/test_analytics_qa.py`.

### QA-02 (Critical): Non-Directional Price Gain Formula
- **Before (`GoldLayer.kql`, lines 66–67):**
  ```kql
  | summarize first_price = min(price), last_price = max(price) by sector
  | extend pct_change = ((last_price - first_price) / first_price) * 100
  ```
- **Impact:** Always produced a positive number even when a stock crashed, because `max(price) >= min(price)`.
- **After (`kql/03_gold_analytics.kql`, Q4):** Uses chronological `arg_min(event_time, last_sale_price)` and `arg_max(event_time, last_sale_price)` for directional `pct_return`, and separates `intraday_range_pct` as a distinct volatility metric.
- **Verification:** Covered by `test_chronological_return_captures_negative_moves` in `validation/test_analytics_qa.py`.

### QA-03 (High): Truncated Time-Series Trend
- **Before (`GoldLayer.kql`, lines 47–48):**
  ```kql
  | summarize avg_price = avg(price) by bin(current_time, 1m), symbol
  | top 5 by avg_price desc
  ```
- **Impact:** Returned only the 5 single-minute rows with the highest price across all symbols (visible in `kql_price_trend.png` showing only 5 data points for `BMZM`).
- **After (`kql/03_gold_analytics.kql`, Q5):** Preserves all 1-minute buckets per symbol sorted chronologically (`sort by time_bucket asc, symbol asc`).
- **Verification:** Covered by `test_time_series_not_truncated_to_top_5`.

### QA-04 (High): Missing Silver-Layer Transformation Logic
- **Before (`SilverLayer.kql`):** Contained only `count`, hourly ingestion count, and `getschema`.
- **After (`kql/01_bronze_ingestion_checks.kql` & `kql/02_silver_transformation.kql`):** Separated Bronze health/DQ profiling from a true Silver layer featuring typed schema creation, Unix epoch ms → UTC `datetime` conversion, sector normalization, invalid-tick filtering, microstructure enrichment (`spread_bps`, `notional_trade_value`), and an automated KQL Update Policy.

### QA-05 (High): Invalid `SUM(bidPrice)` Aggregation & Raw Epoch Axis
- **Finding:** In `powerbi_realtime_dashboard.png`, the visual *"Sum of bidPrice by lastSaleTime"* summed stock prices up to 80K and displayed raw Unix epoch values (`1761818260K`) on the X-axis. The original README misinterpreted this as *"institutional trading activity"*.
- **Remediation:** Replaced with `avg(bid_price)`, `sum(bid_size)`, and `notional_bid_usd = sum(bid_price * bid_size)` in `Q6`, converted `lastSaleTime` to UTC `datetime` in Silver, and corrected the analytical narrative in `README.md` and `docs/kpi-and-data-dictionary.md`.

### QA-06 & QA-07 (Medium): Code Deduplication & Repository Hygiene
- Consolidated 11 redundant Gold queries into 8 clean, parameterized, business-aligned queries + 2 Materialized Views.
- Standardized folder and file names (`assets/dashboards/`, `kql/`, `docs/`, `data/`, `validation/`), removed double `.pdf.pdf` extension, added `.gitignore`, MIT `LICENSE`, sample dataset, and automated Python QA test suite.
