"""Read trade rows from a Parquet file (needs the optional duckdb package).

The file holds the columns of `queries/wallet_trades.sql`, sorted by
Trader_Address, Block_Timestamp, TransactionHeader_Index, TradeIndex.
"""

from typing import Iterator, List, Mapping, Optional, Tuple

from .events import Trade

COLUMNS = (
    "Trader_Address",
    "Side",
    "Pair_Token_Address",
    "Pair_QuoteToken_Address",
    "Amounts_Base",
    "Amounts_Quote",
    "AmountsInUsd_Base",
    "AmountsInUsd_Quote",
    "Block_Timestamp",
    "TransactionHeader_Index",
    "TradeIndex",
    "TransactionHeader_Hash",
    "TransactionHeader_FeePayer",
    "TransactionHeader_Fee",
)


def row_to_trade(row: Mapping[str, object]) -> Trade:
    """Build a Trade from one row keyed by the column names above."""
    return Trade(
        trader=str(row["Trader_Address"]),
        side=str(row["Side"]),
        base_token=str(row["Pair_Token_Address"]),
        quote_token=str(row["Pair_QuoteToken_Address"]),
        base_amount=float(row["Amounts_Base"]),
        quote_amount=float(row["Amounts_Quote"]),
        base_usd=float(row["AmountsInUsd_Base"]),
        quote_usd=float(row["AmountsInUsd_Quote"]),
        timestamp_ns=int(row["Block_Timestamp"]),
        tx_index=int(row["TransactionHeader_Index"]),
        trade_index=int(row["TradeIndex"]),
        tx_hash=str(row["TransactionHeader_Hash"]),
        fee_payer=str(row["TransactionHeader_FeePayer"]),
        fee_sol=float(row["TransactionHeader_Fee"]),
    )


def iter_wallet_trades(parquet_path: str, batch_size: int = 100_000) -> Iterator[Tuple[str, List[Trade]]]:
    """Yield (wallet, trades) one wallet at a time, reading the file in its stored order.

    Raises ValueError if a wallet appears again after another wallet, which
    means the file is not sorted by Trader_Address.
    """
    import duckdb  # optional dependency, imported only when the loader is used

    con = duckdb.connect()
    sql = f"SELECT {', '.join(COLUMNS)} FROM read_parquet(?)"
    cursor = con.execute(sql, [parquet_path])
    seen = set()
    wallet: Optional[str] = None
    trades: List[Trade] = []
    while True:
        batch = cursor.fetchmany(batch_size)
        if not batch:
            break
        for values in batch:
            trade = row_to_trade(dict(zip(COLUMNS, values)))
            if trade.trader != wallet:
                if wallet is not None:
                    yield wallet, trades
                if trade.trader in seen:
                    raise ValueError(f"file is not sorted by wallet: {trade.trader} appears twice")
                seen.add(trade.trader)
                wallet, trades = trade.trader, []
            trades.append(trade)
    if wallet is not None:
        yield wallet, trades
    con.close()
