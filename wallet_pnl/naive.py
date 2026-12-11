"""Shortcuts that look right and give wrong numbers. Kept to measure how wrong."""

import struct
from dataclasses import dataclass
from typing import Dict, Iterable

from .events import BUY, Event, Trade, trade_usd
from .methods import average_cost


@dataclass(frozen=True)
class RoutingStats:
    rows: int
    txs: int
    multi_row_txs: int  # transactions with 2 or more rows (routed or multi-swap)
    volume_usd_rows: float  # every row counted: a 3-hop swap counts 3 times
    volume_usd_txs: float  # the largest row of each transaction


def naive_row_cash_flow(trades: Iterable[Trade]) -> float:
    """What a quick leaderboard query does: USD of Sell rows minus USD of Buy rows.

    Uses the row's side and base token only. Cash bases (a WSOL hop) count,
    the quote side of a token-quoted row is ignored. Same USD value per row as
    the real methods, so the gap comes from the row handling alone.
    """
    return sum(-trade_usd(t) if t.side == BUY else trade_usd(t) for t in trades)


def naive_zero_cost(events: Iterable[Event]) -> float:
    """Method B, but tokens with no buy in the window are treated as free: all their proceeds are profit."""
    result = average_cost(events)
    return result.realized + result.unknown_cost_proceeds


def routing_stats(trades: Iterable[Trade]) -> RoutingStats:
    """Rows vs transactions, and volume counted per row vs per transaction."""
    rows = 0
    volume_rows = 0.0
    largest_by_tx: Dict[str, float] = {}
    rows_by_tx: Dict[str, int] = {}
    for t in trades:
        usd = trade_usd(t)
        rows += 1
        volume_rows += usd
        largest_by_tx[t.tx_hash] = max(usd, largest_by_tx.get(t.tx_hash, 0.0))
        rows_by_tx[t.tx_hash] = rows_by_tx.get(t.tx_hash, 0) + 1
    multi_row = sum(1 for n in rows_by_tx.values() if n >= 2)
    return RoutingStats(rows, len(rows_by_tx), multi_row, volume_rows, sum(largest_by_tx.values()))


def float32(x: float) -> float:
    """x as a Float32 column would store it."""
    return struct.unpack("f", struct.pack("f", x))[0]


def float32_sum(amounts: Iterable[float]) -> float:
    """Sum in Float32: every amount and every partial sum is rounded to Float32."""
    total = 0.0
    for a in amounts:
        total = float32(total + float32(a))
    return total
