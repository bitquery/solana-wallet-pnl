"""Small builders for hand-made trades."""

from wallet_pnl.events import USDC, USDT, WSOL, Trade

WALLET = "Wallet1111111111111111111111111111111111111"
OTHER = "Other11111111111111111111111111111111111111"
X = "TokenX"
Y = "TokenY"
Z = "TokenZ"


def trade(
    side: str,
    base: str,
    base_amount: float,
    usd: float,
    *,
    quote: str = WSOL,
    quote_amount: float = 1.0,
    ts: int = 1_794_355_200_600_000_000,  # unix nanoseconds, 2026-11-11
    tx: str = "tx1",
    tx_index: int = 0,
    trade_index: int = 0,
    fee_payer: str = WALLET,
    fee_sol: float = 0.0,
    base_usd: float = None,
) -> Trade:
    """A trade by WALLET. `usd` is the quote-side USD value; the base side matches it unless given."""
    return Trade(
        trader=WALLET,
        side=side,
        base_token=base,
        quote_token=quote,
        base_amount=base_amount,
        quote_amount=quote_amount,
        base_usd=usd if base_usd is None else base_usd,
        quote_usd=usd,
        timestamp_ns=ts,
        tx_index=tx_index,
        trade_index=trade_index,
        tx_hash=tx,
        fee_payer=fee_payer,
        fee_sol=fee_sol,
    )


__all__ = ["trade", "WALLET", "OTHER", "X", "Y", "Z", "WSOL", "USDC", "USDT"]
