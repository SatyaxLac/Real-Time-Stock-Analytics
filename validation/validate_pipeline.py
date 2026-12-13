"""Reproducible Bronze -> Silver -> Gold validation and KQL static QA script.

Uses only the Python standard library so any reviewer can reproduce the
Medallion pipeline validation locally without external dependencies or a
Microsoft Fabric subscription.

Usage:
    python validation/validate_pipeline.py
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import statistics
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DATA_PATH = ROOT / "data" / "sample_stock_events.jsonl"
KQL_DIR = ROOT / "kql"

SECTOR_MAP = {
    "softwareservices": "Software Services",
    "retailing": "Retailing",
    "mediaentertainment": "Media & Entertainment",
}


def parse_float(value: Any) -> float | None:
    """Safely parse a finite float, returning None on invalid/NaN/Inf values."""
    if value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def parse_int(value: Any) -> int | None:
    """Safely parse an integer."""
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def epoch_to_iso(epoch_value: int | None) -> str | None:
    """Convert Unix epoch (ms or s) into an ISO-8601 UTC timestamp string."""
    if epoch_value is None or epoch_value <= 0:
        return None
    seconds = epoch_value / 1000.0 if epoch_value > 1_000_000_000_000 else float(epoch_value)
    return datetime.fromtimestamp(seconds, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def load_bronze_events(path: Path = SAMPLE_DATA_PATH) -> list[dict[str, Any]]:
    """Load raw JSONL stock events representing the Bronze layer."""
    events: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return events


def transform_bronze_to_silver(
    bronze_events: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Mirror kql/02_silver_transformation.kql cleansing, enrichment, and deduplication."""
    silver: list[dict[str, Any]] = []
    rejects: dict[str, int] = defaultdict(int)
    seen_keys: set[tuple[str, str, str | None]] = set()

    for row in bronze_events:
        symbol = str(row.get("symbol") or "").strip().upper()
        if not symbol:
            rejects["missing_symbol"] += 1
            continue

        event_time_raw = row.get("current_time")
        if not event_time_raw:
            rejects["missing_event_time"] += 1
            continue
        try:
            event_dt = datetime.fromisoformat(str(event_time_raw).replace("Z", "+00:00"))
        except ValueError:
            rejects["invalid_event_time"] += 1
            continue

        price = parse_float(row.get("lastSalePrice"))
        if price is None or price <= 0:
            rejects["invalid_price"] += 1
            continue

        sale_size = parse_int(row.get("lastSaleSize"))
        bid_size = parse_int(row.get("bidSize"))
        ask_size = parse_int(row.get("askSize"))
        if (
            (sale_size is not None and sale_size < 0)
            or (bid_size is not None and bid_size < 0)
            or (ask_size is not None and ask_size < 0)
        ):
            rejects["negative_size"] += 1
            continue

        cum_volume = parse_int(row.get("volume"))
        if cum_volume is not None and cum_volume < 0:
            rejects["negative_volume"] += 1
            continue

        bid_price = parse_float(row.get("bidPrice"))
        ask_price = parse_float(row.get("askPrice"))
        if (bid_price is not None and bid_price <= 0) or (ask_price is not None and ask_price <= 0):
            rejects["invalid_quote_price"] += 1
            continue
        if bid_price is not None and ask_price is not None and ask_price < bid_price:
            rejects["inverted_quote"] += 1
            continue

        event_iso = event_dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        last_sale_iso = epoch_to_iso(parse_int(row.get("lastSaleTime")))
        dedup_key = (symbol, event_iso, last_sale_iso)
        if dedup_key in seen_keys:
            rejects["duplicate_event"] += 1
            continue
        seen_keys.add(dedup_key)

        sector_raw = str(row.get("sector") or "").strip().lower()
        sector = SECTOR_MAP.get(sector_raw, sector_raw)

        spread = round(ask_price - bid_price, 4) if (ask_price is not None and bid_price is not None) else None
        mid_price = round((ask_price + bid_price) / 2.0, 4) if (ask_price is not None and bid_price is not None) else None
        spread_bps = round((spread / mid_price) * 10000.0, 2) if (spread is not None and mid_price and mid_price > 0) else None
        notional = round(price * sale_size, 2) if sale_size is not None else None

        silver.append(
            {
                "event_time": event_dt,
                "event_time_iso": event_iso,
                "last_sale_time_iso": last_sale_iso,
                "symbol": symbol,
                "sector_raw": sector_raw,
                "sector": sector,
                "last_sale_price": price,
                "last_sale_size": sale_size or 0,
                "bid_price": bid_price,
                "bid_size": bid_size or 0,
                "ask_price": ask_price,
                "ask_size": ask_size or 0,
                "cumulative_volume": cum_volume or 0,
                "market_percent": parse_float(row.get("marketPercent")),
                "bid_ask_spread": spread,
                "mid_price": mid_price,
                "spread_bps": spread_bps,
                "notional_trade_value": notional,
            }
        )

    return silver, dict(rejects)


def detect_spread_anomalies(
    silver_rows: list[dict[str, Any]],
    min_baseline_ticks: int = 5,
    z_threshold: float = 2.5,
) -> list[dict[str, Any]]:
    """Mirror kql/03_gold_analytics.kql Q8 out-of-window Z-score spread anomaly detection.

    Uses strictly earlier ticks as the baseline for each symbol's latest tick
    (preventing spike self-contamination) and sample standard deviation (matching KQL stdev()).
    """
    by_symbol: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in silver_rows:
        if row["bid_ask_spread"] is not None:
            by_symbol[row["symbol"]].append(row)

    anomalies: list[dict[str, Any]] = []
    for symbol, rows in sorted(by_symbol.items()):
        rows_sorted = sorted(rows, key=lambda r: r["event_time"])
        if len(rows_sorted) <= min_baseline_ticks:
            continue
        baseline_spreads = [r["bid_ask_spread"] for r in rows_sorted[:-1]]
        latest = rows_sorted[-1]
        mean_spread = statistics.mean(baseline_spreads)
        std_spread = statistics.stdev(baseline_spreads)
        if std_spread <= 0:
            continue
        z_score = round((latest["bid_ask_spread"] - mean_spread) / std_spread, 2)
        if z_score >= z_threshold:
            anomalies.append(
                {
                    "event_time_iso": latest["event_time_iso"],
                    "symbol": symbol,
                    "sector": latest["sector"],
                    "bid_ask_spread": latest["bid_ask_spread"],
                    "mean_spread": round(mean_spread, 4),
                    "std_spread": round(std_spread, 4),
                    "spread_zscore": z_score,
                }
            )
    return sorted(anomalies, key=lambda item: item["spread_zscore"], reverse=True)


def compute_gold_metrics(silver_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Gold-layer KPIs matching kql/03_gold_analytics.kql."""
    # Q3: Sector share of traded shares
    grand_total_shares = sum(r["last_sale_size"] for r in silver_rows)
    sector_shares: dict[str, int] = defaultdict(int)
    for r in silver_rows:
        sector_shares[r["sector"]] += r["last_sale_size"]

    sector_share_rows = [
        {
            "sector": sector,
            "sector_shares": shares,
            "pct_share": round(100.0 * shares / grand_total_shares, 2) if grand_total_shares > 0 else 0.0,
        }
        for sector, shares in sorted(sector_shares.items(), key=lambda item: item[1], reverse=True)
    ]

    # Q4 & Q7: Symbol-level chronological return, intraday range, VWAP, spread
    by_symbol: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in silver_rows:
        by_symbol[r["symbol"]].append(r)

    symbol_metrics: list[dict[str, Any]] = []
    for symbol, rows in sorted(by_symbol.items()):
        rows_sorted = sorted(rows, key=lambda r: r["event_time"])
        open_price = rows_sorted[0]["last_sale_price"]
        close_price = rows_sorted[-1]["last_sale_price"]
        low_price = min(r["last_sale_price"] for r in rows_sorted)
        high_price = max(r["last_sale_price"] for r in rows_sorted)
        total_shares = sum(r["last_sale_size"] for r in rows_sorted)
        total_notional = sum(r["notional_trade_value"] or 0.0 for r in rows_sorted)
        spreads_bps = [r["spread_bps"] for r in rows_sorted if r["spread_bps"] is not None]

        symbol_metrics.append(
            {
                "symbol": symbol,
                "sector": rows_sorted[-1]["sector"],
                "tick_count": len(rows_sorted),
                "open_price": open_price,
                "close_price": close_price,
                "pct_return": round(((close_price - open_price) / open_price) * 100.0, 2),
                "intraday_range_pct": round(((high_price - low_price) / low_price) * 100.0, 2),
                "vwap": round(total_notional / total_shares, 2) if total_shares > 0 else None,
                "total_shares_traded": total_shares,
                "total_notional_usd": round(total_notional, 2),
                "avg_spread_bps": round(sum(spreads_bps) / len(spreads_bps), 2) if spreads_bps else None,
            }
        )

    # Q5 & Q6: Full 1-minute time series per symbol (safely averages non-null bid prices)
    minute_buckets: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in silver_rows:
        bucket = r["event_time"].strftime("%Y-%m-%dT%H:%M:00Z")
        minute_buckets[(bucket, r["symbol"])].append(r)

    time_series: list[dict[str, Any]] = []
    for (bucket, symbol), grp in sorted(minute_buckets.items()):
        valid_bids = [x["bid_price"] for x in grp if x["bid_price"] is not None]
        time_series.append(
            {
                "time_bucket": bucket,
                "symbol": symbol,
                "avg_price": round(sum(x["last_sale_price"] for x in grp) / len(grp), 2),
                "shares_traded": sum(x["last_sale_size"] for x in grp),
                "avg_bid_price": round(sum(valid_bids) / len(valid_bids), 2) if valid_bids else None,
                "total_bid_size": sum(x["bid_size"] for x in grp),
            }
        )

    anomalies = detect_spread_anomalies(silver_rows)

    return {
        "grand_total_shares": grand_total_shares,
        "sector_share": sector_share_rows,
        "symbol_metrics": symbol_metrics,
        "time_series": time_series,
        "spread_anomalies": anomalies,
    }


def run_kql_static_qa(kql_dir: Path = KQL_DIR) -> list[str]:
    """Static QA checks to ensure known audit defects never regress in KQL files."""
    issues: list[str] = []
    expected_files = [
        "01_bronze_ingestion_checks.kql",
        "02_silver_transformation.kql",
        "03_gold_analytics.kql",
        "04_materialized_views_and_alerts.kql",
    ]
    for fname in expected_files:
        fpath = kql_dir / fname
        if not fpath.exists():
            issues.append(f"Missing expected KQL script: {fname}")
            continue
        text = fpath.read_text(encoding="utf-8")
        code_only = "\n".join(line for line in text.splitlines() if not line.strip().startswith("//"))

        if re.search(r"total_volume\s*/\s*\(?\s*total_volume\s*\)?", code_only, re.IGNORECASE):
            issues.append(f"{fname}: Self-division bug detected (total_volume / total_volume).")
        if re.search(r"sum\s*\(\s*(?:todouble\s*\(\s*)?bid_?price\s*\)?\s*\)", code_only, re.IGNORECASE):
            issues.append(f"{fname}: Invalid aggregation sum(bidPrice) detected.")
        if fname == "01_bronze_ingestion_checks.kql":
            if "sort by ingestion_time_" in code_only:
                issues.append(f"{fname}: Unaliased bin(ingestion_time()) sorted by invalid ingestion_time_.")
        if fname == "02_silver_transformation.kql":
            if "unixtime_milliseconds_todatetime" not in code_only:
                issues.append(f"{fname}: Missing Unix epoch ms to datetime conversion.")
            if "policy update" not in code_only.lower():
                issues.append(f"{fname}: Missing KQL Update Policy for Bronze->Silver automation.")
        if fname == "03_gold_analytics.kql":
            if "arg_min(" not in code_only or "arg_max(" not in code_only:
                issues.append(f"{fname}: Missing chronological arg_min/arg_max return calculation.")
            if "toscalar(" not in code_only:
                issues.append(f"{fname}: Missing toscalar() grand-total denominator for pct_share.")
            if "iff(sum(last_sale_size) > 0" not in code_only:
                issues.append(f"{fname}: Missing VWAP zero-division guard.")
            if "between (ago(_lookback) .. ago(_eval_window))" not in code_only:
                issues.append(f"{fname}: Q8 Z-score baseline must exclude active evaluation window.")
    return issues


def main() -> int:
    bronze = load_bronze_events()
    silver, rejects = transform_bronze_to_silver(bronze)
    gold = compute_gold_metrics(silver)
    kql_issues = run_kql_static_qa()

    print("=== Real-Time Stock Analytics: Medallion Pipeline QA Validation ===")
    print(f"Bronze Records Loaded : {len(bronze)}")
    print(f"Silver Valid Records  : {len(silver)} ({round(100.0 * len(silver) / len(bronze), 2)}%)")
    print(f"Rejected/Deduped Rows : {sum(rejects.values())} -> {rejects}")
    print("\n--- Gold KPI: Sector Share of Traded Shares ---")
    for row in gold["sector_share"]:
        print(f"  {row['sector']:<24} | Shares: {row['sector_shares']:>6,} | Share: {row['pct_share']:>6.2f}%")

    print("\n--- Gold KPI: Symbol Performance, VWAP & Microstructure ---")
    for row in gold["symbol_metrics"]:
        print(
            f"  {row['symbol']:<5} ({row['sector']:<21}) | "
            f"Open: ${row['open_price']:>7.2f} -> Close: ${row['close_price']:>7.2f} | "
            f"Return: {row['pct_return']:>+6.2f}% | Range: {row['intraday_range_pct']:>5.2f}% | "
            f"VWAP: ${row['vwap']:>7.2f} | Avg Spread: {row['avg_spread_bps']:>5.2f} bps"
        )

    print(f"\n--- Gold KPI: 1-Minute Time Series Buckets Generated: {len(gold['time_series'])} ---")
    print(f"--- Gold KPI: Spread Anomalies Detected (Z >= 2.5): {len(gold['spread_anomalies'])} ---")
    for anom in gold["spread_anomalies"]:
        print(
            f"  [ALERT] {anom['event_time_iso']} | {anom['symbol']} ({anom['sector']}) | "
            f"Spread: ${anom['bid_ask_spread']:.2f} vs Baseline ${anom['mean_spread']:.2f} "
            f"(std=${anom['std_spread']:.2f}, Z={anom['spread_zscore']:.2f})"
        )

    if kql_issues:
        print("\n[FAIL] KQL Static QA Issues Found:")
        for issue in kql_issues:
            print(f"  - {issue}")
        return 1

    print("\n[PASS] All Bronze/Silver/Gold data validations and KQL static QA checks succeeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
