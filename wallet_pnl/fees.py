"""Transaction fees in USD.

The trades table repeats the transaction fee (in SOL) on every row of a
transaction. A wallet pays it once per transaction, and only when it is the
fee payer: a relayer or bot that pays the fee is not the wallet's cost.
"""

import statistics
from collections import defaultdict
from datetime import datetime, timezone
from typing import Callable, Dict, Iterable, List, Mapping, Tuple, Union

from .events import SOL_ADDRESSES, Trade

# A SOL price in USD, either as a function of unix time in nanoseconds or as a map of UTC day -> price.
SolPrice = Union[Callable[[int], float], Mapping[str, float]]


def utc_day(timestamp_ns: int) -> str:
    """The UTC calendar day of a unix timestamp in nanoseconds, as 'YYYY-MM-DD'."""
    return datetime.fromtimestamp(timestamp_ns // 1_000_000_000, tz=timezone.utc).date().isoformat()


def fee_sol_by_tx(trades: Iterable[Trade]) -> Dict[str, Tuple[int, float]]:
    """Fee in SOL per transaction hash, as (timestamp_ns, fee), where the trader paid the fee."""
    fees: Dict[str, Tuple[int, float]] = {}
    for t in trades:
        if t.fee_payer == t.trader and t.tx_hash not in fees:
            fees[t.tx_hash] = (t.timestamp_ns, t.fee_sol)
    return fees


def fees_usd(trades: Iterable[Trade], sol_price: SolPrice) -> float:
    """Fees the wallet paid, in USD. A day missing from a price map raises KeyError."""
    if isinstance(sol_price, Mapping):
        prices = sol_price
        price_at: Callable[[int], float] = lambda ts: prices[utc_day(ts)]
    else:
        price_at = sol_price
    return sum(fee * price_at(ts) for ts, fee in fee_sol_by_tx(trades).values())


def daily_sol_price(trades: Iterable[Trade]) -> Dict[str, float]:
    """SOL price per UTC day: the median of quote_usd / quote_amount over SOL- or WSOL-quoted rows.

    Rows with a zero amount or a zero USD value are skipped.
    """
    by_day: Dict[str, List[float]] = defaultdict(list)
    for t in trades:
        if t.quote_token in SOL_ADDRESSES and t.quote_amount > 0 and t.quote_usd > 0:
            by_day[utc_day(t.timestamp_ns)].append(t.quote_usd / t.quote_amount)
    return {day: statistics.median(values) for day, values in sorted(by_day.items())}
