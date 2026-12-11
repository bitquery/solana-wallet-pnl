"""Three ways to compute trading profit from position events.

All functions are pure: they take a list of events (see `events.to_events`)
for ONE wallet, ordered in time, and return numbers. Fees are not included;
see `fees.py`.

A. net_cash_flow: sell proceeds minus buy costs. Simple, and wrong whenever
   the wallet still holds tokens or sells tokens it did not buy in the window.
B. average_cost: each sell is matched against the average cost of what is held.
C. fifo: each sell is matched against the oldest lots first.

Unknown cost (B and C): when a sell is larger than the quantity held, the extra
quantity came from somewhere the trades do not show (a transfer, an airdrop,
a buy before the window). Its share of the proceeds is NOT profit: it goes to
`unknown_cost_proceeds`, and the token is listed in `unknown_cost_tokens`.

Rounding tolerance (B and C): amounts are stored as Float32, so selling a whole
position can look like selling a hair more than was bought. When the extra is
at most `dust_tolerance` of the sell (relative excess (sold - held) / sold),
the whole sell is matched and the position goes to zero. Above it, the
unknown-cost rule applies. `dust_tolerance=0` gives the strict rule.
"""

from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, FrozenSet, Iterable, List, Mapping, Set, Tuple

from .events import Event

DUST_TOLERANCE = 1e-5  # default relative excess treated as rounding


@dataclass(frozen=True)
class OpenPosition:
    quantity: float
    cost: float  # USD cost of the quantity still held


@dataclass(frozen=True)
class PnlResult:
    realized: float  # realized profit before fees, USD
    unknown_cost_proceeds: float  # proceeds of sold quantity the window shows no buy for
    open_positions: Dict[str, OpenPosition]
    unknown_cost_tokens: FrozenSet[str]


def net_cash_flow(events: Iterable[Event]) -> float:
    """Method A: sum of sell proceeds minus sum of buy costs."""
    return sum(-e.usd if e.is_buy else e.usd for e in events)


def _split_sell(event: Event, held: float, dust_tolerance: float) -> Tuple[float, float, float]:
    """Split a sell into (matched quantity, proceeds for it, proceeds with unknown cost).

    matched = min(sold, held). Proceeds are shared in proportion to quantity.
    If the sell exceeds the holding by a relative excess of at most
    dust_tolerance, the excess is rounding: all of the holding is matched
    and all of the proceeds go to it.
    """
    sold = -event.quantity
    if sold <= held:
        return sold, event.usd, 0.0  # fully covered: no rounding into a false unknown share
    if held > 0 and (sold - held) / sold <= dust_tolerance:
        return held, event.usd, 0.0
    matched = max(held, 0.0)
    matched_proceeds = event.usd * matched / sold
    return matched, matched_proceeds, event.usd - matched_proceeds


def average_cost(events: Iterable[Event], dust_tolerance: float = DUST_TOLERANCE) -> PnlResult:
    """Method B: realized profit = proceeds - average cost * matched quantity."""
    held: Dict[str, float] = {}
    cost: Dict[str, float] = {}
    realized = 0.0
    unknown_proceeds = 0.0
    unknown_tokens: Set[str] = set()

    for e in events:
        q, c = held.get(e.token, 0.0), cost.get(e.token, 0.0)
        if e.is_buy:
            held[e.token], cost[e.token] = q + e.quantity, c + e.usd
            continue
        matched, proceeds, unknown = _split_sell(e, q, dust_tolerance)
        if unknown > 0:
            unknown_proceeds += unknown
            unknown_tokens.add(e.token)
        if matched > 0:
            matched_cost = c * matched / q
            realized += proceeds - matched_cost
            held[e.token] = q - matched
            cost[e.token] = c - matched_cost if held[e.token] > 0 else 0.0

    open_positions = {t: OpenPosition(held[t], cost[t]) for t in held if held[t] > 0}
    return PnlResult(realized, unknown_proceeds, open_positions, frozenset(unknown_tokens))


def fifo(events: Iterable[Event], dust_tolerance: float = DUST_TOLERANCE) -> PnlResult:
    """Method C: realized profit = proceeds - cost of the oldest lots, first in first out."""
    lots: Dict[str, Deque[List[float]]] = {}  # token -> [[quantity, cost], ...], oldest first
    held: Dict[str, float] = {}
    realized = 0.0
    unknown_proceeds = 0.0
    unknown_tokens: Set[str] = set()

    for e in events:
        queue = lots.setdefault(e.token, deque())
        q = held.get(e.token, 0.0)
        if e.is_buy:
            queue.append([e.quantity, e.usd])
            held[e.token] = q + e.quantity
            continue
        matched, proceeds, unknown = _split_sell(e, q, dust_tolerance)
        if unknown > 0:
            unknown_proceeds += unknown
            unknown_tokens.add(e.token)
        if matched <= 0:
            continue
        matched_cost = 0.0
        remaining = matched
        while remaining > 0 and queue:
            lot = queue[0]
            take = min(remaining, lot[0])
            part_cost = lot[1] * take / lot[0]
            lot[0] -= take
            lot[1] -= part_cost
            matched_cost += part_cost
            remaining -= take
            if lot[0] <= 0:
                queue.popleft()
        realized += proceeds - matched_cost
        held[e.token] = q - matched
        if held[e.token] <= 0:
            queue.clear()  # drop floating-point dust left in the lots

    open_positions = {
        t: OpenPosition(held[t], sum(lot[1] for lot in lots[t])) for t in held if held[t] > 0
    }
    return PnlResult(realized, unknown_proceeds, open_positions, frozenset(unknown_tokens))


def unrealized(result: PnlResult, prices_usd: Mapping[str, float]) -> Tuple[float, List[str]]:
    """Unrealized profit of the open positions at the prices given.

    Returns (value - cost summed over tokens that have a price, tokens with no price).
    A token with no price is listed, never valued at zero.
    """
    total = 0.0
    no_price = []
    for token, pos in result.open_positions.items():
        if token in prices_usd:
            total += pos.quantity * prices_usd[token] - pos.cost
        else:
            no_price.append(token)
    return total, sorted(no_price)


def in_window_tokens(events: Iterable[Event], dust_tolerance: float = DUST_TOLERANCE) -> Set[str]:
    """Tokens whose first event in the window is a buy and that never have an unknown-cost sell."""
    events = list(events)
    first_is_buy: Dict[str, bool] = {}
    for e in events:
        first_is_buy.setdefault(e.token, e.is_buy)
    unknown = average_cost(events, dust_tolerance).unknown_cost_tokens
    return {t for t, is_buy in first_is_buy.items() if is_buy and t not in unknown}


def only_tokens(events: Iterable[Event], tokens: Set[str]) -> List[Event]:
    """The events of the given tokens, order kept."""
    return [e for e in events if e.token in tokens]
