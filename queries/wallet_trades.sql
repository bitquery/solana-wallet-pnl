-- One wallet's Solana DEX trades for a date range, one row per trade (per pool hop).
-- Parameters (ClickHouse query parameters):
--   {wallet:String}     the trader address
--   {date_from:Date}    first UTC day, inclusive
--   {date_to:Date}      last UTC day, inclusive
-- Side is the trader's action on the BASE token (Pair_Token_*).
-- TransactionHeader_Fee is in SOL, per transaction, repeated on every row of that transaction.
SELECT
    Block_Time,
    Block_Timestamp,
    Trader_Address,
    Side,
    Pair_Token_Address,
    Pair_Token_Symbol,
    Pair_Token_IsNative,
    Pair_QuoteToken_Address,
    Pair_QuoteToken_Symbol,
    Amounts_Base,
    Amounts_Quote,
    AmountsInUsd_Base,
    AmountsInUsd_Quote,
    Price,
    PriceInUsd,
    TransactionHeader_Hash,
    TransactionHeader_Index,
    TransactionHeader_FeePayer,
    TransactionHeader_Sender,
    TransactionHeader_Fee,
    TradeIndex,
    Pair_Market_Protocol,
    Pair_Market_ProtocolFamily,
    Pair_Market_Program,
    Pair_Pool_Address,
    Supply_FullyDilutedValuationUsd
FROM trading_rt.trades_by_trader_address
WHERE Trader_Address = {wallet:String}
  AND Block_Date >= {date_from:Date}
  AND Block_Date <= {date_to:Date}
  AND Pair_Token_Network = 'Solana'
ORDER BY Block_Timestamp, TransactionHeader_Index, TradeIndex
