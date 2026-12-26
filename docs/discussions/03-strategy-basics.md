# 3. Strategy basics

Which kinds of strategy have evidence behind them, and how trend following works.

**Short answer:** pick number-based trend following on 4-hour candles, with a stop and about 1% risk. Trade both buys and sells. Skip fair value gaps (FVG), and do not use order flow for entries.

> Backtests on past prices, before tax unless stated. Not a promise, and not personal advice. Claude is not a licensed adviser.

## Questions covered

1. "Which trading algorithm will work for BTC: a pure number-based one, or a chart-based one where the bot will open the chart and analyze things? (Considering it has to be on the hourly, 4H or 1D chart.)"
2. "Why did you say this exact strategy, 'The one I'd use'? And are there more strategies that I should try?"
3. "Before randomly applying strategies that work in a book, let's clear up what kinds of proven strategies there are and which to pick. And should I consider FVG and order flow etc.?"
4. "Trend following: go through real past BTC trades, winners and losers, step by step."
5. "Trend following direction: why buys only? The trend can be towards the sell side."
6. "Remember, if we choose to do trend following we will use both buy and sell side. What is the difference between trend following and price action based trading? Show in detail."
7. "According to you, for trend following with an initial capital of $1,000, what would be the historical average profit and loss?"

Question 6 also asked about long-term BTC buying. That part is in [BTC cycles and category rotation](09-btc-cycles-and-category-rotation.md).

## 1. Number based or chart based?

**Number based.** A chart is a drawing of the same prices the bot can already read exactly. A picture gives estimated prices, answers that can change, and no cheap way to test nine years.

Eight common rules on BTC, 2017 to 2026, buying only, after costs. The score is return compared with how bumpy the ride was. Below 0 loses, higher is better.

| Algorithm | 1H | 4H | 1D |
|---|---|---|---|
| **Breakout, 55 candles** | 0.06 | **0.94** | 0.79 |
| **Breakout, 20 candles** | 0.26 | 0.63 | **0.98** |
| **Moving average cross, 20/50** | 0.83 | 0.84 | 0.89 |
| Momentum, 30 candles | -0.71 | 0.64 | 0.98 |
| MACD | -0.41 | 0.43 | 0.76 |
| Engulfing candle pattern | -1.42 | -0.14 | 0.66 |
| RSI reversal | -0.21 | -0.25 | 0.20 |
| Bollinger reversal | -0.48 | -0.38 | -0.01 |
| *Just holding BTC* | *0.57* | *0.56* | *0.56* |

- Trend following works best on BTC.
- Buying dips and selling peaks fails.
- Avoid 1H. Fees ruin most rules there.

## 2. Why the 55/20 breakout, and what else?

It was a sensible start, not "the best". The numbers 55 and 20 come from the published Turtle rules. A 40-candle version scored higher, but picking the winner after seeing results usually means picking luck.

**A mistake was fixed here.** The first test had no stop loss, although the advice was to risk 1% a trade. It was run again with a stop 2 ATR below entry. ATR is the average candle range.

| Risking 1% per trade, buys only | BTC | ETH |
|---|---|---|
| Trades since 2017 | 140 | 153 |
| Winning trades | 33% | 33% |
| Return per year | 17% | 10% |
| **Return per year, last 3 years** | **6%** | **10%** |
| Worst drop (closed trades) | 14% | 12% |

Other rules looked at:

| Strategy | Score | Last 3 years | Verdict given then |
|---|---|---|---|
| Same breakout, but smaller when BTC is volatile | 1.09 | 0.88 | Best upgrade |
| Buy dips in an uptrend, 1D | 0.34 | 0.54 | Called the best second strategy. **Later withdrawn** |
| Hold the stronger of BTC or ETH, 1D | 0.90 | 0.69 | Later, small size; 81% drop |
| Bollinger squeeze breakout, 4H | 0.99 | 0.51 | Optional |
| Keltner, Supertrend, ADX, 4H | 1.08, 0.78, 0.46 | about 0 | Skip |
| Buy at the same hour every day | -1.36 | -2.67 | Avoid |

## 3. Proven types, FVG and order flow

"Proven" should mean four things: there is a reason it pays, it worked across many markets and decades, it survives fees, and it kept working after people learned about it.

| Type | Evidence | Can you do it? |
|---|---|---|
| **Trend following** | [Strong across many markets](https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum), [positive in crypto](https://arxiv.org/abs/2009.12155v1) | **Yes** |
| Dip buying in an uptrend | Fair in stocks, weaker in BTC | Little profit at this account size |
| Collecting funding | Real, but only about 3% last year | Not worth it now |
| Ranking many stocks | Strong, but fading | Later, on NSE |
| Market making, arbitrage | Strong | No, big firms win |
| Chart concepts (FVG, order blocks, sweeps) | **Weak** | Easy to do, but unproven |

**FVG: no.** Basic versions on BTC since 2017, aiming for twice the risk, average per trade after costs:

| | 1H | 4H | 1D |
|---|---|---|---|
| FVG | -0.11% | -0.01% | -0.63% |
| Liquidity sweep | -0.17% | -0.09% | -0.56% |
| Order block | -0.15% | +0.15% | +0.61% (only 52 trades) |

- "Gaps get filled" is true but means little. On 1H, price returned to 82% of FVGs, and also to 80% of random levels the same distance away.
- The 4H order block result has lost since 2022 on BTC, and lost more on ETH.
- A bigger test later gave the same verdict on five markets. See [Monthly return targets](06-monthly-return-targets.md).

**Order flow: not for entries on 1H, 4H or 1D.** Buying pressure and price move together in the same candle (link of 0.29 to 0.38). The link with the *next* candle is about zero (-0.01 to 0.02). By the time the candle closes, the information is already in the price. The test used buy and sell volume only, not the full order book.

## 4. Real BTC trades, step by step

The answer came together with the v3 comparison in [Old bot review](02-old-bot-review-pyprophet.md). A private [trade replay page](https://claude.ai/artifact/NUPgEL1efhtRu24dN8Hjju) was made to click through signal, buy, hold and exit. These are backtest trades risking $10 each.

| Trade | Bought | Sold | Held | Result |
|---|---|---|---|---|
| Biggest winner since 2024 | $42,389 | $68,224 | 47 days | +$244.94 |
| Typical winner | $64,621 | $67,341 | 7 days | +$16.38 |
| Typical loser | $44,180 | $43,143 | 36 hours | -$10.83 |
| Winner that turned into a loser | $118,500 | $116,578 | 8 days | -$12.37 |

- **A few trades make all the money.** Of 140 buy trades since 2017, the best 10 made $1,813. The other 130 lost $155.
- **It has lost slightly since November 2024:** 32 buy trades, down $78 in total.

## 5. Why buys only?

**The user was right. "Buys only" was too strict.** The sell rule is the buy rule flipped. Results since 2017, $10 risk per trade, after costs:

| | BTC profit | BTC worst drop | ETH profit | ETH worst drop |
|---|---|---|---|---|
| Buys only | +$1,658 | -$142 | +$1,021 | -$129 |
| Sells only, every breakdown | +$199 | -$271 | +$124 | -$340 |
| **Buys, plus sells only below the 200-day average** | **+$2,019** | **-$127** | **+$1,179** | **-$157** |

- Sells work like insurance. They pay in big down years (2018, 2022, 2026) and cost money in most others.
- BTC has mostly gone up, and breakdowns often bounce.
- The sell side is not proven. There were only 73 filtered BTC sells. On ETH, filtered sells have lost $77 since 2022.

## 6. Trend following against price action

**Price action tries to predict the next move from candle shapes and levels. Trend following waits for a move to start, then rides it.**

| | Trend following | Price action |
|---|---|---|
| Entry | After the move has started | Near a turning point, before it is clear |
| Exit | When the trend breaks, no target | Usually a fixed target |
| Holding time | Days to weeks | Minutes to days |
| How it earns | Few big wins, many small losses | Many similar-sized wins and losses |
| For a bot | Easy, one exact rule | Hard to define exactly |
| Hardest part | Long losing stretches | Knowing which patterns really work |

Three classic patterns on BTC since 2017, average per trade after costs:

| Pattern | 1H | 4H | 1D |
|---|---|---|---|
| Pin bar at support/resistance | -0.19% | -0.20% | +0.13% |
| Engulfing at support/resistance | -0.18% | -0.02% | +0.13% |
| Inside bar breakout | -0.26% | -0.09% | -0.11% |

Two-sided trend following averaged about +2% per trade.

## 7. Average profit and loss on $1,000

The 4H breakout with buys and filtered sells, $10 risk per trade, BTC since August 2017, before tax.

| | Amount |
|---|---|
| Average per year | about $216 (about $18 a month) |
| Average per year since 2022 | about $145 |
| Trades per year | about 23 |
| Winning trades | 33% |
| Average win / average loss | +$49 / -$10 |
| Worst losing run | 13 in a row |

| 2017 (from Aug) | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|
| +$117 | +$212 | +$290 | +$695 | -$22 | +$43 | +$386 | +$228 | -$74 | +$143 |

- With profits left to build up, $1,000 became $6,021 with a 21% worst drop. Holding BTC gave $11,313 with an 84% drop.
- The 10 best trades made $1,935. The other 203 made only $84.
- Claude's own guess for the future was lower: perhaps $50 to $150 a year, with some losing years. That is a judgement, not a test result.
- If 31.2% tax applied to every winning trade with no relief for losses, $216 a year would become about $100.

## What was decided

- **If trend following is chosen, trade both buys and sells.** The user asked for this to be remembered.
- The filter "sell only below the 200-day average" was Claude's suggestion. The user has not confirmed it.
- The user picked trend following to study in detail. It was not a final choice at this point. The breakout was the first rule studied. The tentative main rule later became EMA 20/50. See [EMA 20/50 and Breakout 55/20](07-ema-20-50-and-breakout-55-20.md).

## What changed later

- **Dip buying is no longer the "best second strategy".** At $10 risk it earned only about $1 to $7 a year. See [Combining strategies](04-combining-strategies.md).
- **"Shorting made the trend rules worse, so buy only"** was replaced by the filtered sell rule above.

## Limits of the evidence

- The rule and the filter were chosen after seeing past results. Expect weaker results in future.
- Most of the profit came in earlier years. 2020 lifts the average a lot.
- Yearly figures differ a little between answers. For example, 2022 shows +$43 in one table and +$51 in another. The chat does not explain the gap.
- FVG and price action tests used basic versions. Traders often add judgement that a bot cannot copy.

---
[Index](README.md) · Previous: [Old bot review](02-old-bot-review-pyprophet.md) · Next: [Combining strategies](04-combining-strategies.md)
