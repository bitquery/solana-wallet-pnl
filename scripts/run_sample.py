"""Run every method on every wallet of a trades Parquet file and write one CSV row per wallet.

Usage:
    python scripts/run_sample.py [trades.parquet] [out_dir]

Defaults: data/sample/trades_1000.parquet and data/results. Needs duckdb.
The file must be sorted by Trader_Address (see wallet_pnl.load).
Main columns use the default rounding tolerance; *_tol0 columns use the strict rule.
"""

import csv
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from wallet_pnl.events import to_events  # noqa: E402
from wallet_pnl.fees import daily_sol_price, fees_usd  # noqa: E402
from wallet_pnl.load import iter_wallet_trades  # noqa: E402
from wallet_pnl.methods import (  # noqa: E402
    DUST_TOLERANCE, average_cost, fifo, in_window_tokens, net_cash_flow, only_tokens,
)
from wallet_pnl.naive import naive_row_cash_flow, naive_zero_cost, routing_stats  # noqa: E402

FIELDS = [
    "wallet", "rows", "txs", "multi_row_txs", "tokens", "volume_usd_rows", "volume_usd_txs",
    "A_all", "B_all", "C_all", "unknown_cost_proceeds", "tokens_unknown_cost",
    "A_inwin", "B_inwin", "C_inwin", "tokens_inwin",
    "naive_row_cash_flow", "naive_zero_cost", "fees_usd", "open_cost_usd",
    "sell_proceeds_usd", "buy_cost_usd",
    # the same unknown-cost and in-window figures with the strict rule (dust_tolerance=0)
    "unknown_cost_proceeds_tol0", "tokens_unknown_cost_tol0",
    "A_inwin_tol0", "B_inwin_tol0", "C_inwin_tol0", "tokens_inwin_tol0",
    "band",
]


def band(rows: int) -> str:
    """Activity band by row count: up to 200, up to 2,000, above 2,000."""
    if rows <= 200:
        return "20-200"
    if rows <= 2000:
        return "200-2000"
    return "2000+"


def in_window_figures(events, dust_tolerance: float) -> dict:
    """A, B and C on in-window positions only, plus the token count."""
    tokens = in_window_tokens(events, dust_tolerance)
    inwin_events = only_tokens(events, tokens)
    return {
        "A": net_cash_flow(inwin_events),
        "B": average_cost(inwin_events, dust_tolerance).realized,
        "C": fifo(inwin_events, dust_tolerance).realized,
        "tokens": len(tokens),
    }


def wallet_row(wallet, trades, sol_price_by_day) -> dict:
    events = to_events(trades)
    b = average_cost(events)
    c = fifo(events)
    b_strict = average_cost(events, dust_tolerance=0.0)
    inwin = in_window_figures(events, DUST_TOLERANCE)
    inwin_strict = in_window_figures(events, 0.0)
    stats = routing_stats(trades)
    return {
        "wallet": wallet,
        "rows": stats.rows,
        "txs": stats.txs,
        "multi_row_txs": stats.multi_row_txs,
        "tokens": len({e.token for e in events}),
        "volume_usd_rows": stats.volume_usd_rows,
        "volume_usd_txs": stats.volume_usd_txs,
        "A_all": net_cash_flow(events),
        "B_all": b.realized,
        "C_all": c.realized,
        "unknown_cost_proceeds": b.unknown_cost_proceeds,
        "tokens_unknown_cost": len(b.unknown_cost_tokens),
        "A_inwin": inwin["A"],
        "B_inwin": inwin["B"],
        "C_inwin": inwin["C"],
        "tokens_inwin": inwin["tokens"],
        "naive_row_cash_flow": naive_row_cash_flow(trades),
        "naive_zero_cost": naive_zero_cost(events),
        "fees_usd": fees_usd(trades, sol_price_by_day),
        "open_cost_usd": sum(p.cost for p in b.open_positions.values()),
        "sell_proceeds_usd": sum(e.usd for e in events if not e.is_buy),
        "buy_cost_usd": sum(e.usd for e in events if e.is_buy),
        "unknown_cost_proceeds_tol0": b_strict.unknown_cost_proceeds,
        "tokens_unknown_cost_tol0": len(b_strict.unknown_cost_tokens),
        "A_inwin_tol0": inwin_strict["A"],
        "B_inwin_tol0": inwin_strict["B"],
        "C_inwin_tol0": inwin_strict["C"],
        "tokens_inwin_tol0": inwin_strict["tokens"],
        "band": band(stats.rows),
    }


def main(parquet_path: str, out_dir: str) -> None:
    started = time.time()

    # Pass 1: SOL price per UTC day from every SOL-quoted row in the file.
    all_trades = (t for _, trades in iter_wallet_trades(parquet_path) for t in trades)
    sol_price_by_day = daily_sol_price(all_trades)
    print(f"SOL price for {len(sol_price_by_day)} days, {time.time() - started:.1f}s")

    # Pass 2: one wallet at a time.
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "per_wallet.csv")
    count = 0
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for wallet, trades in iter_wallet_trades(parquet_path):
            writer.writerow(wallet_row(wallet, trades, sol_price_by_day))
            count += 1
    print(f"{count} wallets -> {out_path}, {time.time() - started:.1f}s")


if __name__ == "__main__":
    args = sys.argv[1:]
    main(
        args[0] if len(args) > 0 else "data/sample/trades_1000.parquet",
        args[1] if len(args) > 1 else "data/results",
    )
