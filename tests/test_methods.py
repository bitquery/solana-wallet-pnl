import unittest

from wallet_pnl.events import USDT, WSOL, to_events
from wallet_pnl.methods import (
    OpenPosition,
    average_cost,
    fifo,
    in_window_tokens,
    net_cash_flow,
    only_tokens,
    unrealized,
)
from wallet_pnl.naive import routing_stats

from .helpers import USDC, X, Y, Z, trade


def events_of(*rows):
    return to_events(list(rows))


class RoundTrip(unittest.TestCase):
    # Buy 100 X for $50, sell 100 X for $80.
    # A = 80 - 50 = 30. B: avg cost 0.50, 80 - 0.50*100 = 30. C: one lot, 80 - 50 = 30.
    def setUp(self):
        self.events = events_of(
            trade("Buy", X, 100, usd=50.0, ts=1, tx="t1"),
            trade("Sell", X, 100, usd=80.0, ts=2, tx="t2"),
        )

    def test_all_three_methods_agree(self):
        self.assertAlmostEqual(net_cash_flow(self.events), 30.0)
        self.assertAlmostEqual(average_cost(self.events).realized, 30.0)
        self.assertAlmostEqual(fifo(self.events).realized, 30.0)

    def test_nothing_is_left_open(self):
        self.assertEqual(average_cost(self.events).open_positions, {})
        self.assertEqual(fifo(self.events).open_positions, {})


class TwoBuysThenPartialSell(unittest.TestCase):
    # Buy 100 X for $100 ($1 each), buy 100 X for $300 ($3 each), sell 100 X for $250.
    # A = 250 - 100 - 300 = -150.
    # B: avg cost (100 + 300) / 200 = $2; realized 250 - 2*100 = 50; open 100 X at cost 200.
    # C: the first lot goes first; realized 250 - 100 = 150; open 100 X at cost 300.
    def setUp(self):
        self.events = events_of(
            trade("Buy", X, 100, usd=100.0, ts=1, tx="t1"),
            trade("Buy", X, 100, usd=300.0, ts=2, tx="t2"),
            trade("Sell", X, 100, usd=250.0, ts=3, tx="t3"),
        )

    def test_net_cash_flow(self):
        self.assertAlmostEqual(net_cash_flow(self.events), -150.0)

    def test_average_cost(self):
        result = average_cost(self.events)
        self.assertAlmostEqual(result.realized, 50.0)
        self.assertEqual(result.open_positions, {X: OpenPosition(quantity=100.0, cost=200.0)})

    def test_fifo(self):
        result = fifo(self.events)
        self.assertAlmostEqual(result.realized, 150.0)
        self.assertEqual(result.open_positions, {X: OpenPosition(quantity=100.0, cost=300.0)})


class SellWithNoBuy(unittest.TestCase):
    def test_sell_with_no_prior_buy_is_unknown_cost(self):
        # Sell 100 X for $40 with no buy in the window.
        # A counts the $40. B and C realise 0 and put $40 in unknown_cost_proceeds.
        events = events_of(trade("Sell", X, 100, usd=40.0))
        self.assertAlmostEqual(net_cash_flow(events), 40.0)
        for method in (average_cost, fifo):
            result = method(events)
            self.assertAlmostEqual(result.realized, 0.0)
            self.assertAlmostEqual(result.unknown_cost_proceeds, 40.0)
            self.assertEqual(result.unknown_cost_tokens, frozenset({X}))

    def test_sell_above_holding_splits_the_proceeds(self):
        # Buy 50 X for $10, sell 100 X for $40.
        # matched = 50: realized = 40 * 50/100 - 10 = 10; unknown = 40 * 50/100 = 20.
        events = events_of(
            trade("Buy", X, 50, usd=10.0, ts=1, tx="t1"),
            trade("Sell", X, 100, usd=40.0, ts=2, tx="t2"),
        )
        self.assertAlmostEqual(net_cash_flow(events), 30.0)
        for method in (average_cost, fifo):
            result = method(events)
            self.assertAlmostEqual(result.realized, 10.0)
            self.assertAlmostEqual(result.unknown_cost_proceeds, 20.0)
            self.assertEqual(len(result.unknown_cost_tokens), 1)
            self.assertEqual(result.open_positions, {})


class RoundingTolerance(unittest.TestCase):
    # Buy 1,000,000 X for $100. Sell for $150 a quantity just above what is held.
    def events_selling(self, sold):
        return events_of(
            trade("Buy", X, 1_000_000, usd=100.0, ts=1, tx="t1"),
            trade("Sell", X, sold, usd=150.0, ts=2, tx="t2"),
        )

    def test_tiny_excess_is_fully_matched(self):
        # Over by 0.5 of 1,000,000.5: relative excess 5e-7 <= 1e-5 (default).
        # Whole sell matched: realized 150 - 100 = 50, no unknown cost, nothing left open.
        events = self.events_selling(1_000_000.5)
        for method in (average_cost, fifo):
            result = method(events)
            self.assertAlmostEqual(result.realized, 50.0)
            self.assertEqual(result.unknown_cost_proceeds, 0.0)
            self.assertEqual(result.unknown_cost_tokens, frozenset())
            self.assertEqual(result.open_positions, {})
        self.assertEqual(in_window_tokens(events), {X})

    def test_larger_excess_still_has_unknown_cost(self):
        # Over by 1,000 of 1,001,000: relative excess ~1e-3 > 1e-5.
        # unknown = 150 * 1,000 / 1,001,000; realized = 150 - unknown - 100.
        events = self.events_selling(1_001_000)
        unknown = 150.0 * 1_000 / 1_001_000
        for method in (average_cost, fifo):
            result = method(events)
            self.assertAlmostEqual(result.unknown_cost_proceeds, unknown)
            self.assertAlmostEqual(result.realized, 150.0 - unknown - 100.0)
            self.assertEqual(result.unknown_cost_tokens, frozenset({X}))
        self.assertEqual(in_window_tokens(events), set())

    def test_zero_tolerance_keeps_the_strict_rule(self):
        # Same 5e-7 excess, tolerance 0: the 0.5 extra tokens have unknown cost.
        events = self.events_selling(1_000_000.5)
        unknown = 150.0 * 0.5 / 1_000_000.5
        for method in (average_cost, fifo):
            result = method(events, dust_tolerance=0.0)
            self.assertAlmostEqual(result.unknown_cost_proceeds, unknown)
            self.assertEqual(result.unknown_cost_tokens, frozenset({X}))
        self.assertEqual(in_window_tokens(events, dust_tolerance=0.0), set())


class TokenQuotedTrade(unittest.TestCase):
    def test_both_sides_are_positions(self):
        # Buy 1,000 Y with 10 X ($20). Earlier: bought 10 X for $15. Later: sell 1,000 Y for $26.
        # X: bought $15, sold $20 -> +5. Y: bought $20, sold $26 -> +6. Total 11 for A, B and C.
        events = events_of(
            trade("Buy", X, 10, usd=15.0, ts=1, tx="t1"),
            trade("Buy", Y, 1000, usd=20.0, quote=X, quote_amount=10, ts=2, tx="t2"),
            trade("Sell", Y, 1000, usd=26.0, ts=3, tx="t3"),
        )
        self.assertEqual(len(events), 4)
        self.assertAlmostEqual(net_cash_flow(events), 11.0)
        self.assertAlmostEqual(average_cost(events).realized, 11.0)
        self.assertAlmostEqual(fifo(events).realized, 11.0)


class RoutedSwap(unittest.TestCase):
    # One transaction, three hops: sell 1,000 X for 2 WSOL, sell 2 WSOL for 300 USDT,
    # buy 300 USDC with 300 USDT. Each hop is worth $300.
    def setUp(self):
        self.rows = [
            trade("Sell", X, 1000, usd=300.0, quote=WSOL, quote_amount=2, tx="t9", trade_index=0),
            trade("Sell", WSOL, 2, usd=300.0, quote=USDT, quote_amount=300, tx="t9", trade_index=1),
            trade("Buy", USDC, 300, usd=300.0, quote=USDT, quote_amount=300, tx="t9", trade_index=2),
        ]

    def test_cash_hops_are_not_positions(self):
        events = to_events(self.rows)
        self.assertEqual([(e.token, e.quantity, e.usd) for e in events], [(X, -1000, 300.0)])
        self.assertAlmostEqual(net_cash_flow(events), 300.0)

    def test_counted_once_per_transaction(self):
        # rows 3, one transaction with 2+ rows; volume 900 per row, 300 per transaction.
        stats = routing_stats(self.rows)
        self.assertEqual((stats.rows, stats.txs, stats.multi_row_txs), (3, 1, 1))
        self.assertFalse(hasattr(stats, "user_swaps"))
        self.assertAlmostEqual(stats.volume_usd_rows, 900.0)
        self.assertAlmostEqual(stats.volume_usd_txs, 300.0)

    def test_single_row_transactions_are_not_multi_row(self):
        rows = self.rows + [trade("Buy", X, 5, usd=1.0, tx="t10")]
        stats = routing_stats(rows)
        self.assertEqual((stats.rows, stats.txs, stats.multi_row_txs), (4, 2, 1))


class OpenPositionAtEnd(unittest.TestCase):
    # Buy 100 X for $50; buy 100 Y for $30; sell 100 Y for $45.
    # Realized 15 (Y). Open: 100 X at cost 50.
    # With X at $0.80: unrealized = 80 - 50 = 30. Without a price, X is reported, not guessed.
    def setUp(self):
        self.events = events_of(
            trade("Buy", X, 100, usd=50.0, ts=1, tx="t1"),
            trade("Buy", Y, 100, usd=30.0, ts=2, tx="t2"),
            trade("Sell", Y, 100, usd=45.0, ts=3, tx="t3"),
        )

    def test_open_position_is_returned(self):
        for method in (average_cost, fifo):
            result = method(self.events)
            self.assertAlmostEqual(result.realized, 15.0)
            self.assertEqual(result.open_positions, {X: OpenPosition(quantity=100.0, cost=50.0)})

    def test_unrealized_uses_the_price_map(self):
        value, no_price = unrealized(average_cost(self.events), {X: 0.80})
        self.assertAlmostEqual(value, 30.0)
        self.assertEqual(no_price, [])

    def test_missing_price_is_reported_not_invented(self):
        value, no_price = unrealized(average_cost(self.events), {})
        self.assertAlmostEqual(value, 0.0)
        self.assertEqual(no_price, [X])


class InWindowPositions(unittest.TestCase):
    # X: buy $10, sell $25        -> in window, +15
    # Y: sell $40 first           -> out (first event is a sell)
    # Z: buy 10 for $5, sell 20 for $30 -> out (unknown-cost sell)
    def setUp(self):
        self.events = events_of(
            trade("Buy", X, 10, usd=10.0, ts=1, tx="t1"),
            trade("Sell", Y, 5, usd=40.0, ts=2, tx="t2"),
            trade("Buy", Z, 10, usd=5.0, ts=3, tx="t3"),
            trade("Sell", X, 10, usd=25.0, ts=4, tx="t4"),
            trade("Sell", Z, 20, usd=30.0, ts=5, tx="t5"),
            trade("Buy", Y, 5, usd=35.0, ts=6, tx="t6"),
        )

    def test_only_tokens_opened_and_closed_inside_the_window(self):
        self.assertEqual(in_window_tokens(self.events), {X})

    def test_methods_on_in_window_positions(self):
        events = only_tokens(self.events, in_window_tokens(self.events))
        self.assertAlmostEqual(net_cash_flow(events), 15.0)
        self.assertAlmostEqual(average_cost(events).realized, 15.0)
        self.assertAlmostEqual(fifo(events).realized, 15.0)


if __name__ == "__main__":
    unittest.main()
