import math
import unittest

from wallet_pnl.events import USDT, WSOL, to_events
from wallet_pnl.methods import average_cost, net_cash_flow
from wallet_pnl.naive import float32, float32_sum, naive_row_cash_flow, naive_zero_cost

from .helpers import USDC, X, Y, trade


class NaiveRowCashFlow(unittest.TestCase):
    def test_routed_sell_is_counted_twice(self):
        # Sell 1,000 X for 2 WSOL ($150), then 2 WSOL for 150 USDC ($150), one transaction.
        # Naive: both rows are "Sell" -> +300. Method A: only X is a position -> +150.
        rows = [
            trade("Sell", X, 1000, usd=150.0, quote=WSOL, quote_amount=2, tx="t", trade_index=0),
            trade("Sell", WSOL, 2, usd=150.0, quote=USDC, quote_amount=150, tx="t", trade_index=1),
        ]
        self.assertAlmostEqual(naive_row_cash_flow(rows), 300.0)
        self.assertAlmostEqual(net_cash_flow(to_events(rows)), 150.0)

    def test_token_quoted_row_ignores_the_quote_side(self):
        # Buy 10 X for $15, then buy 1,000 Y paying 10 X ($20).
        # Naive: two buys -> -35. Method A: -15 - 20 + 20 (X sold) = -15.
        rows = [
            trade("Buy", X, 10, usd=15.0, ts=1, tx="t1"),
            trade("Buy", Y, 1000, usd=20.0, quote=X, quote_amount=10, ts=2, tx="t2"),
        ]
        self.assertAlmostEqual(naive_row_cash_flow(rows), -35.0)
        self.assertAlmostEqual(net_cash_flow(to_events(rows)), -15.0)

    def test_cash_base_rows_are_included(self):
        # Buy 1 WSOL with 150 USDT: no position, but the naive sum counts -150.
        rows = [trade("Buy", WSOL, 1, usd=150.0, quote=USDT, quote_amount=150)]
        self.assertAlmostEqual(naive_row_cash_flow(rows), -150.0)
        self.assertAlmostEqual(net_cash_flow(to_events(rows)), 0.0)


class NaiveZeroCost(unittest.TestCase):
    def test_unknown_cost_sell_becomes_profit(self):
        # Buy 50 X for $10, sell 100 X for $40.
        # Method B: realized 10, unknown 20. Zero-cost shortcut: 10 + 20 = 30.
        events = to_events([
            trade("Buy", X, 50, usd=10.0, ts=1, tx="t1"),
            trade("Sell", X, 100, usd=40.0, ts=2, tx="t2"),
        ])
        self.assertAlmostEqual(average_cost(events).realized, 10.0)
        self.assertAlmostEqual(naive_zero_cost(events), 30.0)


class Float32Amounts(unittest.TestCase):
    def test_large_amount_is_rounded_when_stored(self):
        # Between 2^26 and 2^27 a Float32 can only hold multiples of 8:
        # 123,456,789 is stored as 123,456,792, three tokens too many.
        self.assertEqual(float32(123_456_789.0), 123_456_792.0)

    def test_small_amounts_vanish_when_summed_in_float32(self):
        # 2^24 = 16,777,216 is where Float32 stops holding every whole number.
        # Adding 1 four times to 2^24 in Float32 rounds back to 2^24 each time (ties to even).
        # Float64 gives 16,777,220. Absolute error: 4 tokens.
        amounts = [16_777_216.0, 1.0, 1.0, 1.0, 1.0]
        self.assertEqual(float32_sum(amounts), 16_777_216.0)
        self.assertEqual(math.fsum(amounts), 16_777_220.0)
        self.assertEqual(math.fsum(amounts) - float32_sum(amounts), 4.0)


if __name__ == "__main__":
    unittest.main()
