import unittest

from wallet_pnl.events import NATIVE_SOL
from wallet_pnl.fees import daily_sol_price, fee_sol_by_tx, fees_usd, utc_day

from .helpers import OTHER, USDC, X, trade

NS = 1_000_000_000  # the table's Block_Timestamp is unix nanoseconds
DAY1 = 0  # 1970-01-01 00:00 UTC
DAY2 = 86_400 * NS  # 1970-01-02 00:00 UTC


class UtcDay(unittest.TestCase):
    def test_day_boundaries(self):
        self.assertEqual(utc_day(0), "1970-01-01")
        self.assertEqual(utc_day(86_400 * NS - 1), "1970-01-01")
        self.assertEqual(utc_day(86_400 * NS), "1970-01-02")
        self.assertEqual(utc_day(1_794_355_200_600_000_000), "2026-11-11")


class Fees(unittest.TestCase):
    # tx "a": two rows (a two-hop swap), fee 0.01 SOL repeated on both rows, paid by the wallet.
    # tx "b": fee 0.02 SOL paid by another account (a relayer) -> not the wallet's cost.
    # SOL at $200: fees = 0.01 * 200 = $2, counted once.
    def setUp(self):
        self.rows = [
            trade("Buy", X, 10, usd=5.0, tx="a", trade_index=0, fee_sol=0.01, ts=DAY1),
            trade("Sell", X, 10, usd=5.0, tx="a", trade_index=1, fee_sol=0.01, ts=DAY1),
            trade("Buy", X, 10, usd=5.0, tx="b", fee_sol=0.02, fee_payer=OTHER, ts=DAY1),
        ]

    def test_fee_counted_once_per_transaction_and_only_for_the_payer(self):
        self.assertEqual(fee_sol_by_tx(self.rows), {"a": (DAY1, 0.01)})

    def test_fee_in_usd_with_a_price_function(self):
        self.assertAlmostEqual(fees_usd(self.rows, lambda ts_ns: 200.0), 2.0)

    def test_fee_in_usd_with_a_price_by_day(self):
        self.assertAlmostEqual(fees_usd(self.rows, {"1970-01-01": 200.0}), 2.0)

    def test_missing_day_price_fails_loudly(self):
        with self.assertRaises(KeyError):
            fees_usd(self.rows, {"1970-01-02": 200.0})


class DailySolPrice(unittest.TestCase):
    def test_median_of_sol_quoted_rows_per_day(self):
        # Day 1, SOL-quoted rows: $100/1 SOL, $420/2 SOL = 210, $190/1 SOL -> median 190.
        # A USDC-quoted row is ignored. Day 2: one native-SOL row, $300/2 SOL = 150.
        rows = [
            trade("Buy", X, 1, usd=100.0, quote_amount=1, ts=DAY1),
            trade("Buy", X, 1, usd=420.0, quote_amount=2, ts=DAY1 + 10 * NS),
            trade("Buy", X, 1, usd=190.0, quote_amount=1, ts=DAY1 + 20 * NS),
            trade("Buy", X, 1, usd=999.0, quote=USDC, quote_amount=1, ts=DAY1 + 30 * NS),
            trade("Buy", X, 1, usd=300.0, quote=NATIVE_SOL, quote_amount=2, ts=DAY2),
        ]
        self.assertEqual(daily_sol_price(rows), {"1970-01-01": 190.0, "1970-01-02": 150.0})

    def test_rows_with_zero_amount_or_value_are_skipped(self):
        rows = [
            trade("Buy", X, 1, usd=0.0, quote_amount=1, ts=DAY1),
            trade("Buy", X, 1, usd=50.0, quote_amount=0, ts=DAY1),
            trade("Buy", X, 1, usd=120.0, quote_amount=1, ts=DAY1),
        ]
        self.assertEqual(daily_sol_price(rows), {"1970-01-01": 120.0})


if __name__ == "__main__":
    unittest.main()
