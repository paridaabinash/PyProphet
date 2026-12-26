# 2. Old bot review: PyProphet

PyProphet was the user's earlier fixed-strategy BTC bot. Version 2 (v2) was 1-minute scalping. Version 3 (v3) used 5-minute and 15-minute swing setups.

**Short answer:** do not reuse its strategies. They had no edge even before fees, and fast trading with tight stops made the fees very heavy. Keep its replay engine, trade logging and habit of writing predictions first.

> Backtests on past prices, before tax. Not a promise, and not personal advice. Claude is not a licensed adviser.

## Questions covered

1. "I had tried a fixed-strategy bot before and it did not work, maybe because the strategy was not good enough. Can you check PyProphet? It has the code and strategy. If we go with BTC here, should I follow these strategies, or try new ones, or try NSE/BSE Indian stocks because of crypto fees/vulnerability and taxes? I need both answers in detail."
2. "What was I using in v3 vs trend following? Give me a clear difference."
3. "Before that, can you try my PyProphet strategy on this, and what would be the result?" (asked after the five-market tests)

The NSE/BSE half of question 1 is in [Markets, tax and fees](05-markets-tax-and-fees.md).

## 1. Should the PyProphet strategies be reused?

**No.** The real v3 code was run on four years of BTC data, December 2022 to December 2026.

| | v2 (1-minute scalping) | v3 (sweep, trend and range setups) |
|---|---|---|
| Data | 248 recorded trades, 32 hours | 1,431 trades, 4 years |
| Average per trade before fees | +0.014% | **-0.025%** |
| Fee per trade | 0.09% | 0.09% |
| Total on 100 USDT trades | -$18.79 | **-$164** |

- v2 may have had a tiny edge, but fees were about six times bigger.
- v3 won 34% of trades and needed about 46%. All three setups lost.
- The last fix did nothing. Runs 26, 27 and 28 contain exactly the same 61 trades.

**The main cause was speed.** Here is one simple rule (the Turtle 20/10 breakout) on BTC, changing only the candle size:

| Candle | Trades | Result per trade after fees |
|---|---|---|
| 15 min | 7,027 | -0.23R |
| 1 hour | 1,801 | -0.04R |
| 4 hour | 436 | +0.07R |
| **Daily** | 65 | **+0.40R** |

R is the amount risked per trade. The current Gemini bot has the same weakness: 15-minute signals with tight stops.

## 2. v3 against trend following

**v3 bet that price would turn around, and got out within hours. Trend following bets that a move will continue, and stays in for days or weeks.**

| | v3 | Trend following (4H breakout) |
|---|---|---|
| Main idea | Price pokes past a recent high or low, then snaps back | Price breaks a recent high and keeps going |
| Buys when | A 15-minute candle dips below a recent low and closes back above it | A 4H candle closes above the highest price of the last 55 candles |
| Typical stop | 0.4% away | 2.4% away |
| Takes profit | Mostly a fixed target, 1.5 to 3.5 times the risk | No target; sells after a close below the 20-candle low |
| Time limit | 1 to 8 hours | None |

Same period, $1,000 in every trade, same 0.15% cost:

| | v3 | Trend following |
|---|---|---|
| Trades per year | 356 | 15 |
| **Winning trades** | **33%** | **33%** |
| Average win | +0.6% | +11.1% |
| Average loss | -0.6% | -2.6% |
| Costs as a share of the risk | 37% | 6% |
| **Total result** | **-$2,497** | **+$1,152** |

Both win equally often. v3 lost because its wins were the same size as its losses, and costs took over a third of the risk.

At this point the trend rule was still "buys only". That changed later. See [Strategy basics](03-strategy-basics.md).

## 3. PyProphet on five markets

The real v3 code, with the same 1% risk and fees as the other tests.

| Market | Period | Trades | Total with fees | Total without fees | Average per trade, no fees |
|---|---|---|---|---|---|
| BTC | Dec 2022 to Dec 2026 | 1,431 | -100% | -57% | -0.05R |
| ETH | Dec 2022 to Dec 2026 | 1,576 | -100% | -60% | -0.05R |
| Gold (PAXG token) | Dec 2022 to Dec 2026 | 1,084 | -98% | -55% | -0.07R |
| Gold (Bybit contract) | May to Dec 2026 | 249 | -60% | -6% | -0.03R |
| Silver (Bybit contract) | May to Dec 2026 | 267 | -50% | +51% | +0.17R |
| Nifty | 7 weeks | 2 | not enough data | | |

Year by year, with fees:

| Market | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|
| BTC | -94% | -77% | -65% | -69% |
| ETH | -87% | -85% | -68% | -72% |
| Gold (PAXG token) | -62% | -84% | -55% | -38% |

**Why it loses**

- Stops are very tight, about 0.3 to 0.5% from entry. A 1% risk then means a position 2 to 3.5 times the account.
- Fees eat about a third of the risk on every trade, with 270 to 400 trades a year.
- Only a third of trades win, and the wins are too small even with zero fees.

## What this led to

- Claude's advice: do not revive or tune the v2 and v3 setups. Use slower rules with wider stops and small risk.
- The user moved on to the EMA 20/50 and Breakout 55/20 rules. See [EMA 20/50 and Breakout 55/20](07-ema-20-50-and-breakout-55-20.md).

## Limits of the evidence

- The replay matched 53 of the 61 recorded trades. The other 8 are unexplained.
- The win rate is given as 34% in the first answer and 33% in the second. The first test used a 0.09% cost and the second 0.15%, which may explain it.
- v2 cannot be tested over a longer period, because it needs order-book data.
- Silver has only seven months of 5-minute prices. It was positive before fees, but that is too short to trust.
- Gold uses a gold token (PAXG), not MCX or spot gold.
- Nifty could not be tested. Free 5-minute history is only 60 days.

---
[Index](README.md) · Previous: [AI and models](01-ai-and-models-in-trading.md) · Next: [Strategy basics](03-strategy-basics.md)
