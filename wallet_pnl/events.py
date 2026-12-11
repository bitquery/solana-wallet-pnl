"""Turn DEX trade rows into position events.

A trade row says what the trader did to the BASE token of a pair (Buy or Sell).
The quote token moves the other way. Cash assets (SOL, WSOL, USDC, USDT) are
never positions: they are the money that profit is counted in. Every non-cash
side of a row becomes one event:

- base side:  Buy  -> +base_amount at a cost of `usd`
              Sell -> -base_amount for proceeds of `usd`
- quote side (only when the quote is not cash): the opposite direction,
  with quote_amount and the same `usd`.

`usd` is the row's quote-side USD value, or the base-side value when the
quote-side value is 0.
"""

from dataclasses import dataclass
from typing import FrozenSet, Iterable, List

WSOL = "So11111111111111111111111111111111111111112"
NATIVE_SOL = ""  # native SOL carries an empty address in the trades table
SYSTEM_PROGRAM_SOL = "11111111111111111111111111111111"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"

SOL_ADDRESSES: FrozenSet[str] = frozenset({WSOL, NATIVE_SOL, SYSTEM_PROGRAM_SOL})
CASH_ASSETS: FrozenSet[str] = SOL_ADDRESSES | {USDC, USDT}

BUY = "Buy"
SELL = "Sell"


@dataclass(frozen=True)
class Trade:
    """One DEX trade row, as the trader's action on the base token."""

    trader: str
    side: str  # "Buy" or "Sell", the trader's action on the base token
    base_token: str
    quote_token: str
    base_amount: float
    quote_amount: float
    base_usd: float
    quote_usd: float
    timestamp_ns: int  # unix nanoseconds, as Block_Timestamp in the trades table
    tx_index: int  # position of the transaction in its block
    trade_index: int  # position of the trade in its transaction
    tx_hash: str
    fee_payer: str
    fee_sol: float  # transaction fee in SOL, repeated on every row of the transaction

    def __post_init__(self) -> None:
        if self.side not in (BUY, SELL):
            raise ValueError(f"side must be 'Buy' or 'Sell', got {self.side!r}")
        for name in ("base_amount", "quote_amount", "base_usd", "quote_usd", "fee_sol"):
            value = getattr(self, name)
            if not value >= 0:  # also rejects NaN
                raise ValueError(f"{name} must be >= 0, got {value!r} in {self.tx_hash}")


@dataclass(frozen=True)
class Event:
    """A change in one token position. quantity > 0 is a buy, < 0 a sell."""

    token: str
    quantity: float
    usd: float  # cost of a buy or proceeds of a sell, always >= 0
    timestamp_ns: int
    tx_index: int
    trade_index: int

    @property
    def is_buy(self) -> bool:
        return self.quantity > 0


def trade_usd(trade: Trade) -> float:
    """USD value of a trade: the quote side, or the base side when the quote side is 0."""
    return trade.quote_usd if trade.quote_usd != 0 else trade.base_usd


def to_events(trades: Iterable[Trade], cash_assets: FrozenSet[str] = CASH_ASSETS) -> List[Event]:
    """Normalise trades into position events, ordered by time, tx index and trade index.

    One event per non-cash side of each trade. A row with two cash sides
    (for example the WSOL to USDT hop of a routed swap) makes no event.
    A side with a zero amount moves no position and makes no event.
    """
    events = []
    for t in trades:
        usd = trade_usd(t)
        base_sign = 1.0 if t.side == BUY else -1.0
        if t.base_token not in cash_assets and t.base_amount > 0:
            events.append(Event(t.base_token, base_sign * t.base_amount, usd, t.timestamp_ns, t.tx_index, t.trade_index))
        if t.quote_token not in cash_assets and t.quote_amount > 0:
            events.append(Event(t.quote_token, -base_sign * t.quote_amount, usd, t.timestamp_ns, t.tx_index, t.trade_index))
    # sorted() is stable, so the base event of a row stays ahead of its quote event.
    return sorted(events, key=lambda e: (e.timestamp_ns, e.tx_index, e.trade_index))
