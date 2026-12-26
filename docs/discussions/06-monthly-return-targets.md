# 6. Monthly return targets

Can any strategy make 5% or 10% a month? This topic took the most testing.

**Short answer:** no. Nothing tested reached 5% a month reliably. One plain trend rule made about 1 to 3% a month before tax, depending on the markets. Smart money setups, pairs, blends and 5x leverage did not beat it.

> Backtests on past prices, before tax unless stated. Not a promise, and not personal advice. Claude is not a licensed adviser.

Full tables are in the result files: [strategy-test-results.md](../strategy-test-results.md), [daily-chart-results.md](../daily-chart-results.md) and [daily-chart-monthly-returns.csv](../daily-chart-monthly-returns.csv).

## Questions covered

1. "How accurate is the backtesting that you did before? Would any of these strategies give me a 5% monthly return?"
2. "Give me a strategy for making at least 5-10% a month, on gold/silver or crypto or NSE/BSE."
3. "I need the simplest answer. There are different asset classes: crypto, gold/silver, NSE. I want to create a strategy for a 5% monthly return after tax and fees. Which can I use? Should I use smart money concepts instead of creating my own strategies, and what would be the monthly return? Should I use quantitative finance instead, and if yes, how, and what would be the monthly return?"
4. "Smart money concepts and quant trading: have you run this on Fable, or are you using the earlier data?"
5. "Rerun this on BTC, ETH, gold, silver, Nifty for the past few years. Tell me all details with monthly and yearly return. I think if we test some strategies or use a combination of all these concepts, we could find something. Check some of the most logical strategies from each group, like smart money, quant, or some of the biggest blogs, make a few combining pairs, and give me the result of each in detail."
6. "Try with daily charts. What happens if you use 5x leverage on all trades? Tell me the year- and month-wise profit of each pair, and cumulative. In the pairs, combine all quant, all smart money and pairs with proper weightage in each group: in a trade, how much would each of them impact?"

## 1. How accurate are the backtests?

The calculations hold up. But they describe the past, so expect less in real trading.

| Check | Result |
|---|---|
| Does it accidentally use future prices? | No, 12 random checks found none |
| Same result on Bybit's futures prices (2021 to 2026)? | Yes for the five rules, no for the vote |
| Breakout rebuilt separately from scratch | 112 of about 120 trades matched; $130 against $136 a year |
| Trading costs doubled | Breakout falls from $209 to $198 a year |
| Entering and exiting 1 hour late | Almost no change |
| 4H candles starting at a different hour | Breakout ranges from $163 to $254 a year |

- With luck counted, breakout's $209 a year could really be anywhere from about $75 to $366.
- **None of this has been compared with real or demo trades yet.**

**Does any give 5% a month?** No. 5% a month is about 80% a year. At 1% risk per trade:

| | Average month since 2018 | Since 2022 |
|---|---|---|
| BTC strategies | 0.9% to 2.0% | 0.8% to 1.4% |
| ETH strategies | 0.7% to 1.6% | 0.3% to 1.0% |

Raising the risk on the BTC breakout:

| Risk per trade | Average month | Worst drop | Average month since 2022 |
|---|---|---|---|
| 1% | 1.6% | -19% | 1.2% |
| 2% | 2.8% | -32% | 2.2% |
| 3% | 3.9% | -41% | 3.0% |
| 5% | 5.5% | **-55%** | 4.3% |
| 10% | 7.6% | **-75%** | 5.7% |

After a 55% loss you need a 122% gain just to get back to the start.

## 2. The search for 5 to 10% a month

| Market | Best result, average month since 2022 | Problem |
|---|---|---|
| **BTC + ETH trend** | **2.1% at 1% risk, 3.7% at 3% risk** | Drops of 20% to 50% |
| 25 crypto coins | about 1.8% | 64% drop, because coins fall together |
| Buying the strongest coins weekly | under 1% | Made about 4.5% since 2020, then faded |
| Gold + silver trend | 0.5% to 0.7% at 1% risk | Much weaker before 2022 |
| NSE | about 1% | Came from holding funds, not trading |

The strongest was EMA 20/50 on BTC and ETH, 4-hour chart. What more risk did to it:

| Risk per trade | Average month since 2022 | Worst drop | Chance of averaging 5% a month for a year | Chance of 10% |
|---|---|---|---|---|
| **1%** | 2.1% | -20% | 9% | 0% |
| 2% | 3.2% | -37% | 31% | 5% |
| 3% | 3.7% | -50% | 38% | 13% |
| 5% | 2.4% | -71% | 34% | 14% |
| 10% | -3.3% | -98% | 19% | 8% |

**Past about 3% risk, you earn less, not more.** Big losses take too long to recover. To keep 5% a month after 31.2% tax, you would need about 7.3% before it.

## 3. Smart money and quant

- **Smart money (FVG, order blocks, sweeps):** 15 of 18 BTC versions lost money after fees. The other three made a small, unproven profit. Expected return is about zero or slightly negative.
- **Quant:** the trend rules already are quant. It means writing rules as numbers, testing them and controlling risk.

After-tax estimates given then, since 2022 at 1% risk:

| Market | Approach | Per month after tax and fees |
|---|---|---|
| **BTC + ETH + gold** | EMA 20/50 on 4H | **about 2.0%** |
| BTC + ETH only | Same | about 1.4% |
| Gold alone | Same | about 0.6% |
| Silver alone | Same | about 0.2% |
| NSE | Holding index and gold funds | about 1% |

## 4. Was that rerun after the model change?

No. That answer used the earlier saved results. The smart money tests covered BTC only at that point, and there was no separate quant test. The next question fixed this with a fresh rebuild.

## 5. The five-market rerun

Everything was rebuilt from scratch: 33 strategies and pairs on BTC, ETH, gold, silver and Nifty, January 2022 to December 2026, 1% risk. Silver 4H starts in October 2024 and Nifty 1H in March 2024.

**Average month** (a selection; the rest is in [strategy-test-results.md](../strategy-test-results.md))

| Group | Strategy | BTC 4H | ETH 4H | Gold 4H | Silver 4H | Nifty 1H |
|---|---|---|---|---|---|---|
| Quant | **EMA 20/50** | +1.31% | +1.03% | +0.96% | +0.21% | +0.19% |
| Quant | Momentum | +0.60% | +1.39% | +1.22% | +0.47% | -0.35% |
| Quant | RSI2 dip buying | -0.26% | -0.23% | -0.26% | +0.02% | -1.10% |
| Popular | Supertrend | +0.87% | +0.29% | +0.55% | +0.60% | +0.27% |
| Smart money | Fair value gap | -0.20% | -0.22% | -0.44% | +0.61% | -1.03% |
| Smart money | Order block | -1.51% | -1.49% | -1.01% | -0.73% | -2.24% |
| Smart money | Liquidity sweep | -2.34% | -2.00% | -4.40% | -2.71% | -6.02% |
| Smart money | Full ICT model | +0.08% | +0.16% | +0.16% | -0.12% | -0.15% |
| Pair | FVG + EMA trend | -0.01% | +0.23% | +0.44% | +0.08% | -0.61% |
| Pair | Vote 3 of 5 trend rules | +1.09% | +0.81% | +0.87% | +0.46% | +0.44% |

- EMA 20/50 was profitable on all 10 market and chart combinations.
- Smart money setups made about nothing before fees, so fees turned them into losses.
- No pair beat plain EMA 20/50.

**The one combination that helped** was one rule on several markets. EMA 20/50 on BTC, ETH and gold together, 1% risk each:

| | Result |
|---|---|
| Average month | 3.18% before tax, about 2.2% after |
| By year | 2022: -2%, 2023: +79%, 2024: +70%, 2025: +25%, 2026: +74% |
| Worst drop | -23% |
| Months in profit | 55% |

A figure of 4.3% a month also appeared, from picking a different rule for each market. It was chosen with hindsight over only two years, so it should not be trusted.

## 6. Daily charts, blends and 5x leverage

Five markets traded together, January 2022 to December 2026, 1% risk per trade.

**Daily charts made less than 4-hour charts.** Plain EMA 20/50 made +83% with a 27% drop over five years, about 1% a month. The best pair that did not depend on one year was the 3 of 5 vote, at +61% with a 20% drop.

**Blends were steadier, not richer.** Each strategy trades on its own and gets a share of the 1% risk.

| Blend | 2022 | 2023 | 2024 | 2025 | 2026 | Cumulative | Worst drop |
|---|---|---|---|---|---|---|---|
| All quant | -3% | +1% | +12% | +25% | +3% | +40% | -19% |
| All popular | 0% | +5% | +1% | +14% | +11% | +36% | -15% |
| All smart money | -1% | -13% | -7% | -10% | -4% | **-31%** | -32% |
| All pairs | +2% | -6% | +13% | +10% | -4% | +14% | -14% |
| Everything, 25% per group | 0% | -3% | +5% | +9% | +2% | +12% | -12% |
| **Everything, weighted by past results** | 0% | +3% | +5% | +15% | +12% | **+39%** | -13% |

**How much each group affects a trade.** Weights were set from 2011 to 2021 results only.

| Group | Weight | Risk on ₹93,000 | Profit share, 2022 to 2026 |
|---|---|---|---|
| Popular | 46% | ₹428 | +16.1 points |
| Pairs | 28% | ₹260 | +11.9 points |
| Quant | 13% | ₹121 | +9.1 points |
| Smart money | 13% | ₹121 | +0.4 points |

FVG, order block and liquidity sweep got zero weight, because they lost in 2011 to 2021.

**5x leverage on every trade wiped out most accounts.** Every trade was 5 times the account with the same stops.

| Strategy | BTC | ETH | Gold | Silver | Nifty |
|---|---|---|---|---|---|
| EMA 20/50 | lost all, Oct 2025 | lost all, Oct 2022 | +142%, drop -62% | -93% | -13% |
| Vote 3 of 5 | lost all, Sep 2024 | lost all, Jul 2024 | +163%, drop -55% | lost all, Apr 2025 | -49% |
| All smart money | -97% | lost all, Nov 2026 | -48% | -77% | -76% |
| Weighted blend | -49% | -83% | +101%, drop -55% | lost all, Jan 2026 | -58% |

The weighted blend, with the account split across the five markets:

| Leverage | Cumulative | Worst drop |
|---|---|---|
| 1x | +33% | -20% |
| 2x | +44% | -44% |
| 3x | +22% | -61% |
| 5x | -38% | -79% |

- More leverage stopped helping after about 2x.
- Setting 5x on the exchange changes nothing by itself. If you keep 1% risk per trade, it only lowers the margin you need.

Every pair's year-by-year and month-by-month table is in [daily-chart-results.md](../daily-chart-results.md).

## What was decided

- Claude's advice: do not plan on 5% a month. Plan for about 1 to 2%, with many losing months.
- The user's decision after this: do not merge everything into one system. Start with one or a few strategies. See [EMA 20/50 and Breakout 55/20](07-ema-20-50-and-breakout-55-20.md).

## What changed along the way

- The 3 of 5 vote was no longer recommended as the main system on BTC after the accuracy checks.
- "About 1% a month" was the figure for single rules. It rose to about 2 to 3% for one rule across two or three markets.
- BTC + ETH + gold was 2.94% a month in the earlier test and 3.18% in the rebuild.

## Limits of the evidence

- None of the 238 results with enough trades was clearly beyond luck over five years.
- Trend rules on gold lost money from 2018 to 2021, so gold's result leans on its recent strong run.
- Session timing (London and New York hours), which many smart money traders use, was not tested.
- The 5x blend figures use daily closing prices. Real results would be somewhat worse.
- Tax on crypto futures is unsettled.

---
[Index](README.md) · Previous: [Markets, tax and fees](05-markets-tax-and-fees.md) · Next: [EMA 20/50 and Breakout 55/20](07-ema-20-50-and-breakout-55-20.md)
