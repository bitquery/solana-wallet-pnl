import unittest

from wallet_pnl.events import NATIVE_SOL, USDC, USDT, WSOL, Trade, to_events, trade_usd

from .helpers import WALLET, X, trade

CATE = "TokenCATE"
CATEGIVING = "TokenCATEGIVING"


class TradeUsd(unittest.TestCase):
    def test_quote_side_value_is_used(self):
        self.assertEqual(trade_usd(trade("Buy", X, 100, usd=50.0, base_usd=50.4)), 50.0)

    def test_base_side_is_the_fallback_when_quote_side_is_zero(self):
        self.assertEqual(trade_usd(trade("Buy", X, 100, usd=0.0, base_usd=7.0)), 7.0)


class ToEvents(unittest.TestCase):
    def test_buy_against_cash_is_one_event(self):
        events = to_events([trade("Buy", X, 100, usd=50.0)])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].token, X)
        self.assertEqual(events[0].quantity, 100)
        self.assertEqual(events[0].usd, 50.0)

    def test_sell_is_a_negative_quantity(self):
        events = to_events([trade("Sell", X, 100, usd=80.0)])
        self.assertEqual(events[0].quantity, -100)
        self.assertEqual(events[0].usd, 80.0)

    def test_token_quoted_buy_is_a_buy_of_base_and_a_sell_of_quote(self):
        # Buy 1,000 CATEGIVING paying 10 CATE, worth $20:
        #   CATEGIVING +1,000 at cost $20, CATE -10 for proceeds $20.
        events = to_events([trade("Buy", CATEGIVING, 1000, usd=20.0, quote=CATE, quote_amount=10)])
        self.assertEqual(
            [(e.token, e.quantity, e.usd) for e in events],
            [(CATEGIVING, 1000, 20.0), (CATE, -10, 20.0)],
        )

    def test_token_quoted_sell_is_a_sell_of_base_and_a_buy_of_quote(self):
        events = to_events([trade("Sell", CATEGIVING, 1000, usd=20.0, quote=CATE, quote_amount=10)])
        self.assertEqual(
            [(e.token, e.quantity, e.usd) for e in events],
            [(CATEGIVING, -1000, 20.0), (CATE, 10, 20.0)],
        )

    def test_cash_to_cash_row_makes_no_event(self):
        # Sell WSOL for USDT, buy USDC with USDT, native SOL as quote: all cash.
        rows = [
            trade("Sell", WSOL, 2, usd=300.0, quote=USDT, quote_amount=300),
            trade("Buy", USDC, 300, usd=300.0, quote=USDT, quote_amount=300),
            trade("Buy", WSOL, 1, usd=150.0, quote=NATIVE_SOL, quote_amount=1),
        ]
        self.assertEqual(to_events(rows), [])

    def test_cash_set_is_a_parameter(self):
        events = to_events([trade("Buy", X, 100, usd=50.0, quote=USDC)], cash_assets=frozenset({X}))
        self.assertEqual([(e.token, e.quantity) for e in events], [(USDC, -1.0)])

    def test_events_are_ordered_by_time_then_tx_index_then_trade_index(self):
        rows = [
            trade("Sell", X, 1, usd=1.0, ts=200, tx_index=0, trade_index=0),
            trade("Buy", X, 3, usd=1.0, ts=100, tx_index=5, trade_index=1),
            trade("Buy", X, 2, usd=1.0, ts=100, tx_index=5, trade_index=0),
            trade("Buy", X, 4, usd=1.0, ts=100, tx_index=2, trade_index=9),
        ]
        self.assertEqual([e.quantity for e in to_events(rows)], [4, 2, 3, -1])


class TradeValidation(unittest.TestCase):
    def test_unknown_side_is_rejected(self):
        with self.assertRaises(ValueError):
            Trade(WALLET, "buy", X, WSOL, 1, 1, 1, 1, 0, 0, 0, "tx", WALLET, 0.0)

    def test_negative_or_nan_amount_is_rejected(self):
        with self.assertRaises(ValueError):
            trade("Buy", X, -5, usd=1.0)
        with self.assertRaises(ValueError):
            trade("Buy", X, 5, usd=float("nan"))

    def test_zero_amount_side_makes_no_event(self):
        self.assertEqual(to_events([trade("Sell", X, 0, usd=3.0)]), [])


if __name__ == "__main__":
    unittest.main()
