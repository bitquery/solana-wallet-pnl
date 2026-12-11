import os
import tempfile
import unittest

from wallet_pnl.events import Trade

try:
    import duckdb
except ImportError:  # duckdb is optional
    duckdb = None


@unittest.skipIf(duckdb is None, "duckdb is not installed")
class IterWalletTrades(unittest.TestCase):
    def test_reads_rows_grouped_by_wallet_in_file_order(self):
        from wallet_pnl.load import iter_wallet_trades

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.parquet")
            duckdb.sql(
                """
                COPY (
                  SELECT * FROM (VALUES
                    ('A', 'Buy',  'X', 'So11111111111111111111111111111111111111112', 10.0::FLOAT, 1.0::FLOAT, 5.0::FLOAT, 5.0::FLOAT, 100::BIGINT, 1::UINTEGER, 0::UINTEGER, 'h1', 'A', 0.00001::DOUBLE),
                    ('A', 'Sell', 'X', 'So11111111111111111111111111111111111111112', 10.0::FLOAT, 2.0::FLOAT, 9.0::FLOAT, 9.0::FLOAT, 200::BIGINT, 1::UINTEGER, 0::UINTEGER, 'h2', 'A', 0.00001::DOUBLE),
                    ('B', 'Buy',  'Y', '', 3.0::FLOAT, 1.0::FLOAT, 2.0::FLOAT, 2.0::FLOAT, 150::BIGINT, 4::UINTEGER, 2::UINTEGER, 'h3', 'P', 0.00002::DOUBLE)
                  ) AS v(Trader_Address, Side, Pair_Token_Address, Pair_QuoteToken_Address,
                         Amounts_Base, Amounts_Quote, AmountsInUsd_Base, AmountsInUsd_Quote,
                         Block_Timestamp, TransactionHeader_Index, TradeIndex,
                         TransactionHeader_Hash, TransactionHeader_FeePayer, TransactionHeader_Fee)
                ) TO '"""
                + path.replace("'", "''")
                + "' (FORMAT PARQUET)"
            )
            groups = list(iter_wallet_trades(path, batch_size=2))

        self.assertEqual([w for w, _ in groups], ["A", "B"])
        self.assertEqual(len(groups[0][1]), 2)
        first = groups[0][1][0]
        self.assertIsInstance(first, Trade)
        self.assertEqual((first.side, first.base_token, first.base_amount, first.quote_usd), ("Buy", "X", 10.0, 5.0))
        last = groups[1][1][0]
        self.assertEqual((last.quote_token, last.tx_index, last.trade_index, last.fee_payer), ("", 4, 2, "P"))


if __name__ == "__main__":
    unittest.main()
