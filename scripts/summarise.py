"""Summarise per_wallet.csv into summary.json: how often the methods disagree.

Usage:
    python scripts/summarise.py [results_dir]

Default: data/results. Reads per_wallet.csv, writes summary.json there.

Rule: the gap between two profit figures X and Y is
abs(X - Y) / max(abs(X), abs(Y)). The wallet "differs" when the gap is above
0.10 AND abs(X - Y) is at least $10.
"""

import csv
import json
import os
import statistics
import sys
from typing import Callable, Dict, List

GAP = 0.10
MIN_DOLLARS = 10.0
BANDS = ("20-200", "200-2000", "2000+")
NUMERIC = (
    "rows", "txs", "multi_row_txs", "A_all", "B_all", "C_all", "A_inwin", "B_inwin", "C_inwin",
    "unknown_cost_proceeds", "tokens_unknown_cost", "naive_row_cash_flow", "naive_zero_cost",
    "fees_usd", "open_cost_usd", "sell_proceeds_usd", "buy_cost_usd",
    "tokens_unknown_cost_tol0", "A_inwin_tol0", "B_inwin_tol0", "C_inwin_tol0",
)


def differs(x: float, y: float) -> bool:
    diff = abs(x - y)
    if diff < MIN_DOLLARS:
        return False
    return diff / max(abs(x), abs(y)) > GAP


def share(wallets: List[dict], test: Callable[[dict], bool]) -> Dict[str, float]:
    hits = sum(1 for w in wallets if test(w))
    return {"wallets": hits, "of": len(wallets), "share": round(hits / len(wallets), 4) if wallets else None}


def p90(values: List[float]) -> float:
    return statistics.quantiles(values, n=10, method="inclusive")[8]


def tolerance_block(wallets: List[dict], suffix: str) -> dict:
    """Unknown-cost and in-window figures for one rounding tolerance (suffix '' or '_tol0')."""
    return {
        "any_unknown_cost_sell": share(wallets, lambda w: w["tokens_unknown_cost" + suffix] > 0),
        "tokens_flagged_unknown_cost": int(sum(w["tokens_unknown_cost" + suffix] for w in wallets)),
        "A_vs_B_differ_inwin": share(wallets, lambda w: differs(w["A_inwin" + suffix], w["B_inwin" + suffix])),
        "B_vs_C_differ_inwin": share(wallets, lambda w: differs(w["B_inwin" + suffix], w["C_inwin" + suffix])),
    }


def median_or_none(values: List[float], digits: int = 4) -> dict:
    return {"value": round(statistics.median(values), digits) if values else None, "wallets": len(values)}


def summarise(wallets: List[dict]) -> dict:
    with_unknown = [w for w in wallets if w["tokens_unknown_cost"] > 0 and w["sell_proceeds_usd"] > 0]
    unknown_shares = [w["unknown_cost_proceeds"] / w["sell_proceeds_usd"] for w in with_unknown]
    rows_per_tx = [w["rows"] / w["txs"] for w in wallets]
    txs = sum(w["txs"] for w in wallets)
    multi = sum(w["multi_row_txs"] for w in wallets)
    with_buys = [w for w in wallets if w["buy_cost_usd"] > 0]
    with_b = [w for w in wallets if w["B_all"] != 0]
    fee_shares = [w["fees_usd"] / abs(w["B_all"]) for w in with_b]
    return {
        "wallets": len(wallets),
        "A_vs_B_differ_all": share(wallets, lambda w: differs(w["A_all"], w["B_all"])),
        "A_vs_B_differ_inwin": share(wallets, lambda w: differs(w["A_inwin"], w["B_inwin"])),
        "B_vs_C_differ_all": share(wallets, lambda w: differs(w["B_all"], w["C_all"])),
        "B_vs_C_differ_inwin": share(wallets, lambda w: differs(w["B_inwin"], w["C_inwin"])),
        "A_vs_B_opposite_sign_all": share(wallets, lambda w: w["A_all"] * w["B_all"] < 0),
        "A_vs_B_opposite_sign_inwin": share(wallets, lambda w: w["A_inwin"] * w["B_inwin"] < 0),
        "A_negative_B_positive": share(wallets, lambda w: w["A_all"] < 0 < w["B_all"]),
        "A_positive_B_negative": share(wallets, lambda w: w["B_all"] < 0 < w["A_all"]),
        "any_unknown_cost_sell": share(wallets, lambda w: w["tokens_unknown_cost"] > 0),
        "median_unknown_cost_share_of_sell_proceeds": median_or_none(unknown_shares),
        "naive_row_cash_flow_differs_from_A": share(wallets, lambda w: differs(w["naive_row_cash_flow"], w["A_all"])),
        "naive_zero_cost_differs_from_B": share(wallets, lambda w: differs(w["naive_zero_cost"], w["B_all"])),
        "rows_per_tx": {
            "median": round(statistics.median(rows_per_tx), 3),
            "p90": round(p90(rows_per_tx), 3) if len(rows_per_tx) > 1 else None,
            "wallets": len(rows_per_tx),
        },
        "txs_with_2plus_rows": {"txs": int(multi), "of": int(txs), "share": round(multi / txs, 4) if txs else None},
        "median_fees_share_of_abs_B": median_or_none(fee_shares),
        "median_open_cost_share_of_buy_cost": median_or_none(
            [w["open_cost_usd"] / w["buy_cost_usd"] for w in with_buys]
        ),
        "tolerance_side_by_side": {
            "tol_1e-5": tolerance_block(wallets, ""),
            "tol_0": tolerance_block(wallets, "_tol0"),
        },
    }


def main(results_dir: str) -> None:
    with open(os.path.join(results_dir, "per_wallet.csv"), newline="") as f:
        wallets = [{**row, **{k: float(row[k]) for k in NUMERIC}} for row in csv.DictReader(f)]
    summary = {
        "rule": f"gap = abs(X-Y)/max(abs(X),abs(Y)); differs when gap > {GAP} and abs(X-Y) >= {MIN_DOLLARS} USD",
        "all": summarise(wallets),
        "bands": {b: summarise([w for w in wallets if w["band"] == b]) for b in BANDS},
    }
    out_path = os.path.join(results_dir, "summary.json")
    with open(out_path, "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))
    print(f"-> {out_path}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/results")
