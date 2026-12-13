# Solution Architecture & Fabric Governance

## 1. End-to-End Medallion Architecture

```mermaid
flowchart LR
    A["Fabric Eventstream\n(Real-Time Stock Market Feed)"] --> B["Eventhouse Bronze\nStocks_Table (Raw Ticks)"]
    B -->|"KQL Update Policy\nTransform_BronzeToSilver()"| C["Eventhouse Silver\nStocks_Silver (Cleansed & Typed)"]
    C -->|"Materialized Views"| D1["LatestStockPrice_MV\n(O(1) Latest Snapshot)"]
    C -->|"Materialized Views"| D2["StockMetrics_1m_MV\n(1-Min OHLCV & Spreads)"]
    C -->|"Gold KQL Queries"| D3["Ad-Hoc & Anomaly Analytics\n(VWAP, Sector Share, Z-Score)"]
    D1 --> E["Power BI & Fabric\nReal-Time Dashboards"]
    D2 --> E
    D3 --> F["Data Activator / Alerts\n(Spread & Volatility Thresholds)"]
```

---

## 2. Layer Responsibilities

### Bronze Layer (`Stocks_Table`)
- **Purpose:** Immutable, append-only landing zone for raw JSON stock events from Microsoft Fabric Eventstream.
- **Monitoring (`kql/01_bronze_ingestion_checks.kql`):** Tracks hourly ingestion volume, P95 ingestion latency (`ingestion_time() - event_time`), duplicate event rates, and raw data quality defect percentages.

### Silver Layer (`Stocks_Silver`)
- **Purpose:** Single source of truth for cleansed, schema-enforced, enriched stock ticks.
- **Automation (`kql/02_silver_transformation.kql`):** Uses a native Eventhouse **KQL Update Policy** (`IsTransactional: true`) attached to `Stocks_Table`. As each micro-batch lands in Bronze, `Transform_BronzeToSilver()` automatically:
  1. Converts Unix epoch millisecond `lastSaleTime` values into UTC `datetime`.
  2. Standardizes ticker casing (`UPPER`) and human-readable sector labels.
  3. Filters out invalid records (empty symbol, `NaN`/negative price, negative volume, inverted `ask < bid` quotes).
  4. Enriches every tick with `bid_ask_spread`, `mid_price`, `spread_bps`, and `notional_trade_value`.

### Gold Layer (`kql/03_gold_analytics.kql` & `kql/04_materialized_views_and_alerts.kql`)
- **Purpose:** Business-ready KPIs and low-latency serving views for Power BI and Fabric Real-Time Dashboards.
- **Serving Optimization:**
  - `LatestStockPrice_MV`: Materialized View maintaining the latest tick per symbol for instant KPI cards.
  - `StockMetrics_1m_MV`: 1-minute pre-aggregated OHLCV, VWAP inputs, and spread metrics so dashboards query compact minute-bars instead of scanning millions of raw ticks.

---

## 3. Operational Observation: Fabric Capacity & FinOps Governance

During live execution in the Microsoft Fabric Trial workspace (`Central India` region, 425.4 MB uncompressed → 25.5 MB compressed at **~16.7x columnar compression**), the Eventhouse exhibited a **Capacity Exceeded / Query Throttling** alert (captured in [`assets/dashboards/fabric_eventhouse_overview.png`](../assets/dashboards/fabric_eventhouse_overview.png)).

### Root Cause & Architectural Remediation
1. **Unbounded Full-Table Scans:** Initial dashboard tiles queried raw `Stocks_Table` without a `where event_time >= ago(_lookback)` predicate.
2. **Repeated Raw Aggregations:** Multiple dashboard visuals re-scanned the entire Bronze table on every auto-refresh cycle.
3. **Fixes Implemented in Refactored KQL:**
   - Enforced explicit `_lookback = 1h` time predicates across all Gold queries (`03_gold_analytics.kql`).
   - Introduced **Materialized Views** (`04_materialized_views_and_alerts.kql`) so dashboards read pre-aggregated minute-level summaries instead of full tick histories.
   - Recommended configuring **Eventhouse retention & caching policies** (e.g., 7-day hot cache, 30-day retention) and setting dashboard auto-refresh intervals to 30–60 seconds rather than continuous polling on F2/Trial capacities.
