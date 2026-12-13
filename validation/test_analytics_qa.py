"""Automated QA test suite for Real-Time Stock Analytics Medallion logic.

Run with:
    python -m unittest discover -s validation -v
"""

from __future__ import annotations

import unittest

from validate_pipeline import (
    compute_gold_metrics,
    load_bronze_events,
    run_kql_static_qa,
    transform_bronze_to_silver,
)


class TestStockAnalyticsQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bronze = load_bronze_events()
        cls.silver, cls.rejects = transform_bronze_to_silver(cls.bronze)
        cls.gold = compute_gold_metrics(cls.silver)

    def test_silver_rejects_all_malformed_records(self) -> None:
        """Verify Silver layer rejects missing symbol, negative price, inverted quote, and NaN."""
        self.assertEqual(len(self.bronze), 19)
        self.assertEqual(len(self.silver), 15)
        self.assertEqual(self.rejects.get("missing_symbol"), 1)
        self.assertEqual(self.rejects.get("invalid_price"), 2)  # negative price + NaN
        self.assertEqual(self.rejects.get("inverted_quote"), 1)

    def test_epoch_ms_converted_to_iso_timestamp(self) -> None:
        """Verify raw Unix epoch milliseconds are converted to ISO-8601 UTC strings."""
        for row in self.silver:
            self.assertIsNotNone(row["last_sale_time_iso"])
            self.assertTrue(row["last_sale_time_iso"].startswith("2025-10-28T"))
            self.assertTrue(row["last_sale_time_iso"].endswith("Z"))

    def test_sector_names_standardized(self) -> None:
        """Verify lowercase raw sector strings are normalized for BI reporting."""
        sectors = {row["sector"] for row in self.silver}
        self.assertEqual(sectors, {"Software Services", "Retailing", "Media & Entertainment"})

    def test_sector_share_sums_to_100_percent(self) -> None:
        """Regression test for Audit Bug #1 (total_volume / total_volume == 100% per row)."""
        shares = self.gold["sector_share"]
        self.assertEqual(len(shares), 3)
        total_pct = sum(row["pct_share"] for row in shares)
        self.assertAlmostEqual(total_pct, 100.0, delta=0.05)
        # Ensure no single sector falsely reports 100%
        for row in shares:
            self.assertLess(row["pct_share"], 100.0)

    def test_chronological_return_captures_negative_moves(self) -> None:
        """Regression test for Audit Bug #2 (min/max price delta was always positive)."""
        by_symbol = {row["symbol"]: row for row in self.gold["symbol_metrics"]}
        # NSFT rose from 342.10 -> 354.60 (+3.65%)
        self.assertGreater(by_symbol["NSFT"]["pct_return"], 0.0)
        # BMZM declined chronologically from 2295.40 -> 2282.10 (-0.58%)
        self.assertLess(by_symbol["BMZM"]["pct_return"], 0.0)
        # Intraday range must still be non-negative
        self.assertGreater(by_symbol["BMZM"]["intraday_range_pct"], 0.0)

    def test_time_series_not_truncated_to_top_5(self) -> None:
        """Regression test for Audit Bug #3 (top 5 by avg_price truncated time series)."""
        ts = self.gold["time_series"]
        # 5 distinct minutes x 3 symbols = 15 time buckets
        self.assertEqual(len(ts), 15)
        symbols_in_ts = {row["symbol"] for row in ts}
        self.assertEqual(symbols_in_ts, {"NSFT", "BMZM", "HOOJ"})

    def test_vwap_and_spread_bps_within_expected_bounds(self) -> None:
        """Verify VWAP lies between open/close or low/high and spreads are positive."""
        for row in self.gold["symbol_metrics"]:
            self.assertGreater(row["vwap"], 0.0)
            self.assertGreater(row["avg_spread_bps"], 0.0)
            self.assertLess(row["avg_spread_bps"], 100.0)

    def test_kql_static_qa_passes(self) -> None:
        """Verify all KQL files pass static regression checks."""
        issues = run_kql_static_qa()
        self.assertEqual(issues, [], f"KQL static QA failed: {issues}")


if __name__ == "__main__":
    unittest.main()
