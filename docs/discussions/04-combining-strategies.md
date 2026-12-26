# 4. Combining strategies

Can a second strategy back up trend following, and does it help to trade only when several strategies agree?

**Short answer:** voting works only among similar trend rules. It helped on ETH, but it has no clear edge over the simple breakout on BTC. No perfect partner exists. Running the same rule on another market helped most.

> Backtests on past prices, before tax. Not a promise, and not personal advice. Claude is not a licensed adviser.

## Questions covered

1. "What if I have another strategy to back up the trend following?"
2. "I want a strategy that will complement trend following. Read all the trading-related books and blogs and see which will perfectly complement it or come close. I was thinking of some kind of check: for example, take the 5 best strategies, and if 2 or 3 or more out of 5 give a signal, then go for the trade."
3. "I will do that. I will run multiple strategies in parallel with the existing one and keep individual scores. But before that, can you run the test individually on the 5 strategies you have said, and compare them with trend following with $1,000 capital?"

## 1. A backup for trend following

A real backup makes money on its own, earns at different times, and earns enough to matter.

$1,000 account, 2018 to 2026. Total risk stays at $10, split $5 for trend and $5 for the backup:

| Setup | Profit per year | Worst drop | Losing years |
|---|---|---|---|
| Trend on BTC only, $10 | $212 | -$259 | 2 of 9 |
| Trend on BTC only, $5 | $106 | -$130 | 2 of 9 |
| **+ Same rule on ETH** | **$170** | **-$178** | **1 of 9** |
| + Gold breakout, 1D | $113 | -$136 | 1 of 9 |
| + Buying dips, 1D | $107 | -$131 | 2 of 9 |
| + Range trading when there is no trend | $87 | -$145 | 3 of 9 |
| + PyProphet v3 (data from Dec 2022) | -$30 | -$1,039 | 6 of 9 |

- ETH added the most, but it often moves with BTC. It has not improved results relative to the drops since 2022.
- **Dip buying was wrongly called the best second strategy earlier.** It earns only about $1 to $7 a year at $10 risk.
- **Do not switch to the backup after losses.** Pausing after 3 losses in a row skipped trades worth $953. Yearly profit fell from $212 to $106.
- The real backup is small size. Risking 1% is what lets the account survive 13 losses in a row.

## 2. The voting idea: trade when 2 or 3 of 5 agree

Claude read search summaries of the main books and blogs, not every book. The ideas were then tested on BTC and ETH.

**The five rules in the vote**

1. Breakout: above the 55-candle high
2. Averages: 20 EMA above the 50 EMA
3. Momentum: price higher than 30 days ago
4. Daily MACD: above its signal line
5. Supertrend: pointing up

Sells are the reverse, only below the 200-day average. $1,000 account, $10 risk per trade, 2018 to 2026:

| Rule | BTC per year | BTC worst drop | ETH per year | ETH worst drop |
|---|---|---|---|---|
| Breakout alone | $209 | -$252 | $101 | -$182 |
| 2 of 5 agree | $239 | -$311 | $196 | -$277 |
| **3 of 5 agree** | **$231** | **-$219** | **$215** | **-$188** |
| 4 of 5 agree | $201 | -$257 | $171 | -$173 |
| 5 of 5 agree | $129 | -$136 | $97 | -$155 |
| All 5 trade separately, $2 each | $220 | -$200 | $151 | -$120 |

- Waiting for all 5 is too late. Much of the move is already gone.
- All 56 groups of 5 from 8 trend rules were tried. Voting 3 of 5 gave more profit for each dollar of drop than breakout alone in 82% of groups on BTC and 100% on ETH.
- **Do not mix different kinds in the vote.** Trend following buys when price rises. Dip buying buys when it falls. They cancel out. In a mixed group, 3 of 5 made only $125 a year on BTC and all 5 never agreed once.
- So similar strategies can vote, and a different strategy should run on its own.

**This was corrected later.** The 3 of 5 vote was first suggested as the main system. A check then showed its BTC result was partly lucky candle timing. Across four candle start times it ties with the simple breakout at about $200 a year. On Bybit prices it did worse, at $66 against $136. It still did better on ETH. See [Monthly return targets](06-monthly-return-targets.md).

**The closest partner: collecting funding.** You own $500 of BTC and short $500 of BTC futures, and collect the fee buyers usually pay sellers.

- It made money every year since 2020 before tax, with a worst drop of $8.
- It made about $32 a year since 2022 and just $14 in 2026. It needs its own $1,000.
- It is not worth doing now. Look again if funding goes above about 10% a year. It is about 3% today.

## 3. The five rules, each on its own

$1,000 account, $10 risk per trade, January 2018 to December 2026. Buys, plus sells below the 200-day average.

**BTC**

| Strategy | Profit per year | Worst drop | Wins | Avg win / loss | Trades per year | Per year since 2022 |
|---|---|---|---|---|---|---|
| **Breakout** | $209 | -$252 | 33% | +$50 / -$9 | 20 | $164 |
| EMA 20/50 | $236 | -$312 | 25% | +$66 / -$9 | 25 | **$194** |
| 30-day momentum | **$315** | -$518 | 30% | +$41 / -$6 | 37 | $129 |
| Daily MACD | $123 | -$207 | 31% | +$44 / -$10 | 17 | $138 |
| Supertrend | $217 | **-$185** | 30% | +$46 / -$9 | 31 | $153 |
| *3 of 5 vote* | $231 | -$219 | 26% | +$48 / -$8 | 35 | $145 |

**ETH**

| Strategy | Profit per year | Worst drop | Per year since 2022 |
|---|---|---|---|
| **Breakout** | $101 | -$182 | $63 |
| EMA 20/50 | $200 | -$241 | **$140** |
| 30-day momentum | $194 | -$250 | $133 |
| Daily MACD | $96 | -$296 | $51 |
| Supertrend | $162 | -$234 | $77 |
| *3 of 5 vote* | **$215** | -$188 | $133 |

**BTC profit by year**

| Year | Breakout | EMA | Momentum | MACD | Supertrend | Vote |
|---|---|---|---|---|---|---|
| 2018 | $220 | $241 | $172 | $16 | $284 | $241 |
| 2019 | $119 | $303 | $627 | $10 | $329 | $364 |
| 2020 | $724 | $660 | $1,029 | $315 | $398 | $705 |
| 2021 | -$4 | -$57 | $361 | $69 | $179 | $40 |
| 2022 | $43 | -$25 | -$41 | $87 | -$84 | -$25 |
| 2023 | $396 | $466 | $373 | $385 | $484 | $366 |
| 2024 | $248 | $244 | $62 | $132 | $124 | $238 |
| 2025 | -$33 | -$76 | -$43 | -$13 | $72 | -$171 |
| 2026 | $159 | $361 | $290 | $97 | $161 | $312 |

- No single winner is proven. The gaps are small enough to be luck.
- They often win and lose together. All five at $10 each on BTC made about $1,100 a year, but the worst drop was $924.

## What was decided

- **Run several strategies beside the Gemini bot in demo, with a separate score for each.** Not built yet.
- **Later the user narrowed this:** "I don't want to combine/merge all of them. I want a strategy or strategies and a pair to start with." See [EMA 20/50 and Breakout 55/20](07-ema-20-50-and-breakout-55-20.md).

## Before running them in parallel

1. They cannot share the current Bybit setup. The bot holds one BTC position at a time, so one strategy's sell would close another's buy. Each needs its own paper score or sub-account.
2. Give each the same $1,000 and $10 risk, including Gemini.
3. These rules make only 17 to 37 trades a year on BTC. Use demo mainly to check that live trades match the backtest.

## Limits of the evidence

- Many combinations were tested on the same data, so some look good by luck.
- Worst drops depend on how they are counted. The drops above include open losses. Some earlier working figures used closed trades only and look smaller.
- Funding figures start in April 2020, and 2021 was unusually high.

---
[Index](README.md) · Previous: [Strategy basics](03-strategy-basics.md) · Next: [Markets, tax and fees](05-markets-tax-and-fees.md)
