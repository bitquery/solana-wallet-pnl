# Solana wallet PnL: net cash flow, average cost and FIFO in Python

Three ways to compute the profit and loss (PnL) of a Solana wallet from its DEX trades, as small tested Python functions. The package has no dependencies.

We ran the three methods on 1,000 Solana wallets, on their trades from 11 November to 10 December 2026. Net cash flow and average cost gave different answers for 74% of the wallets. For 28%, one method showed a profit, and the other showed a loss.

The full write-up is on the Bitquery blog: [How to Calculate Solana Wallet PnL: 3 Methods, Code, Pros and Cons](https://bitquery.io/blog/solana-wallet-pnl-methods).

![Scatter chart of 1,000 Solana wallets: profit by net cash flow against profit by average cost. 281 wallets have a profit by one method and a loss by the other.](docs/pnl-method-gap.png)

## Install

```bash
pip install "git+https://github.com/bitquery/solana-wallet-pnl"
```

Python 3.9 or later. The Parquet loader and the sample scripts also need the `duckdb` package.

## Quick start

```python
from wallet_pnl.load import row_to_trade
from wallet_pnl.events import to_events
from wallet_pnl.methods import net_cash_flow, average_cost, fifo

trades = [row_to_trade(row) for row in rows]   # rows: dicts keyed by column name
events = to_events(trades)

b, c = average_cost(events), fifo(events)
print(net_cash_flow(events))        # method A
print(b.realized)                   # method B
print(c.realized)                   # method C
print(b.unknown_cost_proceeds)      # sales of tokens with no purchase in the data
print(b.open_positions)             # tokens still held, with their cost
```

The `rows` come from the query in [`queries/wallet_trades.sql`](queries/wallet_trades.sql). Run it through the [Bitquery MCP server](https://bitquery.io/products/bitquery-mcp-server) with the `execute_sql` tool, or on your own ClickHouse.

## The three PnL methods

A wallet buys 100 tokens at $1, buys 100 more at $3, and sells 100 at $4.

| Method | Rule | Profit |
| --- | --- | --- |
| Net cash flow | Dollars from sells minus dollars spent on buys | $0 |
| Average cost | A sold token costs the average price of the tokens held | $200 |
| FIFO | A sold token costs the price of the oldest purchase left | $300 |

SOL, wrapped SOL, USDC and USDT count as cash. A swap between two of them creates no position. To change this, pass your own set as the `cash_assets` argument of `to_events`.

## Realized and unrealized PnL

The functions `average_cost` and `fifo` return realized profit and the open positions. For unrealized profit, pass current prices:

```python
from wallet_pnl.methods import unrealized

value, missing = unrealized(b, {"<token mint>": 0.0123})
```

The list `missing` holds the tokens that have no price. The function does not guess a price.

## What the package handles

- **Tokens with no purchase in the data.** Their sale proceeds go to `unknown_cost_proceeds`. They do not count as profit.
- **Routed swaps.** A trade row is one pool hop. Hops between cash tokens create no position.
- **Rows with two non-cash tokens.** Such a row becomes a buy of one token and a sell of the other.
- **32-bit float amounts.** A sell that exceeds the held amount by up to one part in 100,000 counts as fully matched. Change the limit with `dust_tolerance`.
- **Fees.** The module `wallet_pnl.fees` counts the fee one time per transaction, and only when the trader paid it.

## Results on 1,000 wallets

| Wallets by trade rows | Wallets | Net cash flow and average cost disagree | Sign changes | Average cost and FIFO disagree |
| --- | --- | --- | --- | --- |
| 20 to 200 | 611 | 71% | 27% | 5% |
| 201 to 2,000 | 314 | 79% | 28% | 11% |
| More than 2,000 | 75 | 81% | 37% | 25% |
| All | 1,000 | 74% | 28% | 8% |

Two figures disagree when they are $10 or more apart and the gap is more than 10% of the larger figure. The wallet list is in [`data/wallets_1000.txt`](data/wallets_1000.txt) and the figures for each wallet are in [`data/per_wallet.csv`](data/per_wallet.csv).

## Run the tests

```bash
python -m unittest discover -s tests -t .
```

45 tests. Each known trap has a test with a hand-made case.

## Run the methods on your own trades

```bash
python scripts/run_sample.py trades.parquet out/
```

The Parquet file needs the columns of `queries/wallet_trades.sql`, sorted by `Trader_Address`. The script writes one CSV row per wallet.

## FAQ

### Which PnL method should a wallet tracker use?

Average cost for realized profit. Show unrealized profit, fees and the proceeds with unknown cost next to it.

### What is the difference between FIFO and average cost?

FIFO gives each sold token the price of the oldest purchase left. Average cost gives it the average price of all tokens held. The two differed for 8% of the wallets we tested.

### Does this work on other chains?

The methods work on any list of buys and sells. The loader and the list of cash tokens are for Solana. We tested Solana only.

## Limits

- The sample covers 30 days and one slice of Solana wallets.
- Profit is in US dollars, from the USD value on each trade row.
- The package does not fetch prices or trades.
- Builder tips are not in the trade rows.

## Links

- [The guide on the Bitquery blog](https://bitquery.io/blog/solana-wallet-pnl-methods)
- [Bitquery MCP server](https://bitquery.io/products/bitquery-mcp-server)
- [Solana DEX API](https://bitquery.io/products/solana-dex-api)
- [Solana DEX trades and pools in the Data Store](https://bitquery.io/datastore/datasets/solana-dex-all)

## License

MIT
