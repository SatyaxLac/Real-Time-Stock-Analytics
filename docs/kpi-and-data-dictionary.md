# KPI & Data Dictionary

This document defines the physical schema across the **Bronze**, **Silver**, and **Gold** layers and formalizes all business KPI formulas, units, and analytical guardrails.

---

## 1. Data Lineage & Schema Dictionary

### Bronze Layer: `Stocks_Table` (Raw Eventstream Landing)

| Column | Raw Type | Description | Known Raw Data Issues |
| :--- | :--- | :--- | :--- |
| `symbol` | `string` | Stock ticker identifier (e.g., `NSFT`, `BMZM`, `HOOJ`) | May contain trailing whitespace or empty strings |
| `sector` | `string` | Industry sector slug (`softwareservices`, `retailing`, `mediaentertainment`) | Lowercase concatenated strings, not BI-friendly |
| `lastSalePrice` | `real` / `dynamic` | Most recent executed trade price | Requires `isfinite()` and `> 0` validation |
| `lastSaleSize` | `long` | Number of shares executed in the latest trade | Per-tick trade size |
| `bidPrice` | `real` | Highest current buyer bid price | Must be `<= askPrice` |
| `bidSize` | `long` | Shares demanded at the top bid price | Must be `>= 0` |
| `askPrice` | `real` | Lowest current seller ask price | Must be `>= bidPrice` |
| `askSize` | `long` | Shares offered at the top ask price | Must be `>= 0` |
| `volume` | `long` | Cumulative traded volume reported on the feed | **Caution:** Cumulative metric — summing across ticks inflates totals |
| `marketPercent` | `real` | Relative share of overall market volume | Fractional ratio |
| `lastSaleTime` | `long` | Trade timestamp in **Unix epoch milliseconds** (e.g., `1761818260000`) | Renders as raw numbers on BI axes unless converted |
| `current_time` | `datetime` / `string` | Event generation timestamp (UTC) | Primary event-time axis |

### Silver Layer: `Stocks_Silver` (Cleansed & Enriched via KQL Update Policy)

| Column | Type | Transformation / Business Rule |
| :--- | :--- | :--- |
| `event_time` | `datetime` | `todatetime(current_time)` — required non-null |
| `last_sale_time` | `datetime` | `unixtime_milliseconds_todatetime(tolong(lastSaleTime))` |
| `ingestion_time_utc` | `datetime` | Fabric Eventhouse `ingestion_time()` for latency SLA tracking |
| `symbol` | `string` | `toupper(trim(" ", tostring(symbol)))` — required non-empty |
| `sector` | `string` | Mapped to Title Case (`Software Services`, `Retailing`, `Media & Entertainment`) |
| `last_sale_price` | `real` | Validated `isfinite(price) and price > 0` |
| `bid_ask_spread` | `real` | `round(ask_price - bid_price, 4)` (validated `>= 0`) |
| `mid_price` | `real` | `round((ask_price + bid_price) / 2.0, 4)` |
| `spread_bps` | `real` | `round((bid_ask_spread / mid_price) * 10000.0, 2)` |
| `notional_trade_value` | `real` | `round(last_sale_price * last_sale_size, 2)` |

---

## 2. Formal KPI Dictionary (Gold Layer)

| KPI Name | Formula | Grain | Business Interpretation |
| :--- | :--- | :--- | :--- |
| **VWAP** (Volume-Weighted Average Price) | $\frac{\sum (\text{last\_sale\_price} \times \text{last\_sale\_size})}{\sum \text{last\_sale\_size}}$ | Symbol / Sector | True execution benchmark weighted by trade size; superior to simple average price |
| **Sector Volume Share (%)** | $\frac{\sum_{\text{sector}} \text{last\_sale\_size}}{\sum_{\text{all}} \text{last\_sale\_size}} \times 100$ | Sector | Measures liquidity concentration; all sectors strictly sum to `100.0%` |
| **Chronological Price Return (%)** | $\frac{\text{ClosePrice} - \text{OpenPrice}}{\text{OpenPrice}} \times 100$ | Symbol / Sector | Directional gain or loss from earliest (`arg_min`) to latest (`arg_max`) tick in window |
| **Intraday Volatility Range (%)** | $\frac{\text{HighPrice} - \text{LowPrice}}{\text{LowPrice}} \times 100$ | Symbol / Sector | Non-directional amplitude of price fluctuation during the window |
| **Average Bid-Ask Spread (bps)** | $\text{avg}\left(\frac{\text{ask\_price} - \text{bid\_price}}{\text{mid\_price}} \times 10000\right)$ | Symbol / Sector | Scale-free liquidity cost in basis points (100 bps = 1%). Lower = tighter, more liquid market |
| **Notional Bid Depth (USD)** | $\sum (\text{bid\_price} \times \text{bid\_size})$ | Time Bucket / Symbol | Dollar value of resting buyer demand; replaces invalid `SUM(bidPrice)` |
| **Spread Anomaly Z-Score** | $\frac{\text{bid\_ask\_spread} - \mu_{\text{spread}}}{\sigma_{\text{spread}}}$ | Tick / Symbol | Flags abnormal spread widening (`Z >= 2.5`) signaling liquidity stress |

---

## 3. Critical Analytical Guardrails

1. **Never sum stock prices (`SUM(bidPrice)`):** Summing prices across ticks conflates price level with event arrival frequency. Always use `avg(bid_price)` for price level and `sum(bid_size)` or `sum(bid_price * bid_size)` for demand magnitude.
2. **Differentiate per-tick `lastSaleSize` vs. cumulative `volume`:** In streaming market feeds, `volume` is often a running session total. Summing `volume` across thousands of ticks inflates totals into hundreds of billions. Use `sum(last_sale_size)` for interval trading activity and `max(cumulative_volume)` or `arg_max(event_time, cumulative_volume)` for cumulative session volume.
3. **Never use `min`/`max` for directional price return:** `(max - min) / min` is always positive and measures range, not return. Always use chronological `arg_min(event_time, price)` and `arg_max(event_time, price)`.
