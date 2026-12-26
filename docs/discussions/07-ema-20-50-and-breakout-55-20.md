# 7. EMA 20/50 and Breakout 55/20

The two rules that held up best: how they work, what leverage does, whether better entries and exits help, and the recommendation.

**Short answer:** the tentative choice is EMA 20/50 on the 4-hour chart at 1% risk, on BTC first and gold second. An early-entry version of Breakout 55/20 is scored on paper beside it. No entry or exit tweak gave a reliable 10 to 20% gain.

> Backtests on past prices, after fees and before tax. Not a promise, and not personal advice. Claude is not a licensed adviser.

Every trade in the missed-run test is in [missed-run-per-trade.csv](../missed-run-per-trade.csv).

## Questions covered

1. "I don't want to combine/merge all of them. I want a strategy or strategies and a pair to start with. In India trading BTC is a little complex, and fees and tax are to be managed after. Can you tell me what was the verdict and what would you recommend?"
2. "EMA 20/50 on the 4-hour chart and Breakout 55/20: can you explain in detail how they work? If I start with $1,000 with 2x leverage and 5x leverage, what is the output on BTC, ETH, gold, silver, Nifty?"
3. "Keeping the core algorithm, can we tweak the entry and exit point? I want to see how much run we missed on each trade. I want maybe a 10-20% difference in BTC, and proportionally on all asset classes according to volume. Can we tweak the entry and exit on the same trades, and how?"
4. A follow-up passed on from a side chat, in the user's words: "I meant the earlier entry before the confirmation... And for exits, instead of a fixed strategy, if we look for reversals..." and "I don't mean tighter exits. I meant a bigger run of the trade, so that when the reversal is confirmed, then we exit."
5. "So which should I go with now, as your recommendation? Show me with that algo what the per-year return would be on all asset classes."

## 1. The verdict

One plain trend rule is the only thing that held up.

- **Main rule:** EMA 20/50 on the 4-hour chart, buying and selling, 1% risk. It was the only rule profitable on all 10 market and chart combinations.
- **Second rule to score beside it:** Breakout 55/20, profitable on 9 of 10.
- **A pair, if wanted:** the 3 of 5 trend vote. It held up across markets but did not beat plain EMA 20/50.
- **Market:** BTCUSDT first, because the bot already trades it in demo. Gold (XAUUSDT on Bybit) second.

EMA 20/50, 2022 to 2026:

| | BTC alone | BTC and gold together |
|---|---|---|
| Average month, before tax | 1.3% | 2.3% |
| Average month on ₹93,000 | ₹1,220 | ₹2,113 |
| Worst drop | -17% | -16% |
| Losing years | 2022 (-6%), 2025 (-11%) | none |
| Trades a year | 31 | 47 |
| Winning trades | 25% | 25 to 29% |

At the 31.2% crypto tax rate, 2.3% becomes about 1.6% a month.

## 2. How the rules work

**EMA 20/50 (4-hour candles)**

- The 20 EMA is the average close of about the last 3 days, weighted to recent candles. The 50 EMA covers about 8 days.
- **Buy** when a candle closes with the 20 EMA above the 50 EMA after being below it. Enter at the next candle's open.
- **Sell short** when the 20 EMA crosses below the 50 EMA, but only if price is under its 200-day average.
- **Stop:** 2 ATR from entry. ATR is the average candle range over the last 20 candles. The stop does not move.
- **Exit** when the averages cross back, or the stop is hit. After a stop, wait for the next fresh cross.

**Breakout 55/20 (4-hour candles)**

- **Buy** when a candle closes above the highest high of the previous 55 candles (about 9 days).
- **Exit a buy** when a candle closes below the lowest low of the previous 20 candles (about 3 days), or the stop is hit.
- **Sell short** is the mirror image, only under the 200-day average.
- **Stop:** the same 2 ATR.

EMA 20/50 enters earlier and trades more on BTC (31 a year against 21). Breakout wins a little more often (33% against 25%).

**Two real BTC trades with EMA 20/50**

| | Winner | Loser |
|---|---|---|
| Entry | Buy 4 Jan 2023 at 16,863 | Buy 21 Oct 2026 at 83,500 |
| Stop | 16,670 | 81,951 |
| Exit | 6 Feb 2023 at 22,878 | Next day at 81,951 (stop hit) |
| Price move | +35.7% | -1.9% |
| At 1% risk | +$300 | -$11 |
| At 2x | +$710 | -$40 |
| At 5x | +$1,776 | -$100 |

Most trades look like the loser. The longest losing run on BTC was 8 trades for EMA and 9 for Breakout.

## 3. $1,000 at 1% risk, 2x and 5x

At 1% risk each trade risks $10. At 2x and 5x every position is 2 or 5 times the account, with the same stops. The worst drop is in brackets. Silver starts in October 2024 and Nifty (1-hour chart) in March 2024. The others start in January 2022.

**EMA 20/50**

| Market | 1% risk | 2x | 5x |
|---|---|---|---|
| BTC | $2,180 (-17%) | $3,153 (-67%) | $236 (-98%) |
| ETH | $1,845 (-18%) | $671 (-77%) | lost all, Dec 2022 |
| Gold | $1,766 (-20%) | $2,283 (-56%) | $4,308 (-85%) |
| Silver | $1,059 (-25%) | $774 (-75%) | $166 (-96%) |
| Nifty | $1,054 (-30%) | $1,070 (-39%) | $977 (-72%) |

**Breakout 55/20**

| Market | 1% risk | 2x | 5x |
|---|---|---|---|
| BTC | $1,997 (-12%) | $8,520 (-52%) | $13,191 (-84%) |
| ETH | $1,286 (-17%) | $289 (-86%) | lost all, Apr 2025 |
| Gold | $1,088 (-17%) | $880 (-47%) | $511 (-78%) |
| Silver | $1,101 (-12%) | $1,421 (-55%) | $1,000 (-86%) |
| Nifty | $1,014 (-19%) | $986 (-28%) | $873 (-58%) |

- 1% risk made money on every market for both rules.
- 2x helped on some markets and hurt on others.
- 5x had two big winners, but both fell about 85% on the way. You cannot know in advance which market will be the lucky one.
- One Nifty futures lot is about ₹16.4 lakh, so the Nifty rows cannot be traded with $1,000.

## 4. First round of tweaks: how much run was missed?

The missed run was measured on all **894 trades** (both rules, five markets). About 26 tweaks per rule were then tested.

**Typical winning trade with EMA 20/50.** "Whole move" runs from the lowest price in the 10 days before entry to the best price during the trade.

| Market | Whole move | Missed before entry | Given back before exit | Share caught |
|---|---|---|---|---|
| BTC | 23% | 7.8% | 7.6% | 31% |
| ETH | 37% | 10.4% | 11.0% | 34% |
| Gold | 13% | 2.8% | 4.9% | 35% |
| Silver | 18% | 5.2% | 7.7% | 19% |
| Nifty | 6% | 2.2% | 2.0% | 26% |

Breakout 55/20 catches 21 to 26% of the move.

**What the tweaks did on BTC** ($1,000 start, 2022 to 2026). "Markets better" is out of the five markets. "Earlier years" checks BTC, ETH and gold in 2018 to 2021.

| Rule | Tweak | BTC ends at | Markets better | Earlier years better |
|---|---|---|---|---|
| EMA | **Base rule** | **$2,180** | | |
| EMA | Enter earlier (10/30 EMA cross) | $2,188 | 2 of 5 | 2 of 3 |
| EMA | Wait for a pullback to the 20 EMA | $1,006 | 2 of 5 | 1 of 3 |
| EMA | Trailing stop 4 ATR behind the best price | $1,778 | 2 of 5 | 1 of 3 |
| EMA | Sell half at 3 times the risk | $1,552 | 1 of 5 | 0 of 3 |
| EMA | Move stop to entry after 2 times the risk | $1,974 | 3 of 5 | 3 of 3 |
| Breakout | **Base rule** | **$1,997** | | |
| Breakout | Wait for a retest of the broken level | $1,181 | 0 of 5 | 0 of 3 |
| Breakout | Trailing stop 4 ATR behind the best price | $1,938 | 1 of 5 | 1 of 3 |
| Breakout | Sell half at 3 times the risk | $1,704 | 1 of 5 | 1 of 3 |
| Breakout | Move stop to entry after 2 times the risk | $2,058 | 3 of 5 | 3 of 3 |
| Breakout | That stop move, plus a limit order 0.25 ATR better (market after 2 candles) | $2,055 | 5 of 5 | 3 of 3 |

**Why they fail**

- Waiting for a better price misses the biggest winners. They run away without pulling back.
- Tighter exits cut the few trades that pay for everything. On BTC with EMA 20/50, the top 3 trades made 72 of the 90 units of profit.
- A 10 to 20% difference is smaller than one big trade, so a backtest cannot tell it from luck.

**What 10 to 20% would take.** Every entry and exit would need to be 0.1 ATR better. That gives +15% profit on BTC with EMA 20/50 and +13% with Breakout. Claude read "according to volume" as "according to how much each market moves". 0.1 ATR is 0.14% of price on BTC, 0.18% on ETH, 0.06% on gold, 0.14% on silver and 0.03% on Nifty. Halving trading costs adds 6 to 8% on BTC.

## 5. Second round: earlier entries and exits on a confirmed reversal

The first round did not test what the user meant. About 100 new versions were run on the same markets with the same costs.

A "swing low" is a candle whose low is lower than the candles on each side of it (3, 5 or 10 candles). A "lower high" is a swing high below the one before it.

**Breakout 55/20** (base: $1,997 on BTC)

| Version | BTC ends at | Markets better | Earlier years better |
|---|---|---|---|
| Early entry: first higher low after a 55-candle low | $2,121 | 5 of 5 | 2 of 3 |
| Early entry: first close above the last lower high | $2,008 | 4 of 5 | 2 of 3 |
| Exit only on lower high, then close below swing low | $1,945 | 1 of 5 | 3 of 3 |
| Hold past the 20-candle low until a swing low (10) breaks | $2,475 | 3 of 5 | 1 of 3 |
| Always exit on the 55-candle low instead | $2,317 | 3 of 5 | 2 of 3 |
| No 2 ATR stop (6 ATR safety only), exit on swing-low break | $1,957 | 3 of 5 | 2 of 3 |
| **Early entry (close above lower high) + hold until swing low (10) breaks** | **$2,435** | **4 of 5** | **3 of 3** |

**EMA 20/50** (base: $2,180 on BTC)

| Version | BTC ends at | Markets better | Earlier years better |
|---|---|---|---|
| Early entry: first higher low after a 55-candle low | $2,089 | 2 of 5 | 2 of 3 |
| Early entry: first close above the last lower high | $2,335 | 3 of 5 | 2 of 3 |
| Exit only on lower high, then close below swing low | $1,774 | 1 of 5 | 1 of 3 |
| Hold past the cross back until a swing low (10) breaks | $2,356 | 2 of 5 | 1 of 3 |
| Slower exit (50/100 EMA cross) once up 5 times the risk | $2,273 | 3 of 5 | 2 of 3 |
| No 2 ATR stop (6 ATR safety only), exit on swing-low break | $1,993 | 1 of 5 | 2 of 3 |

- Letting trades run longer helped BTC in 2022 to 2026, but hurt elsewhere. With EMA 20/50, ETH fell from +1.03% a month to about zero.
- Early entries are right about 4 times in 10. On BTC Breakout, 49 of 122 early entries became the real trade.
- **No gain is beyond luck.** After this many tries a real edge would need a score above about 3. The best of the 100 scored 2.4.

**Taken from it:** keep the base exit on EMA 20/50. The bold Breakout version is worth scoring on paper beside the base rule. It is a candidate, not a replacement.

## 6. Recommendation and per-year returns

Per year at 1% risk per trade, after fees and before tax.

**Main rule: EMA 20/50, buys and sells**

| Market | 2022 | 2023 | 2024 | 2025 | 2026 | Total | Worst drop |
|---|---|---|---|---|---|---|---|
| BTC | -6% | +45% | +20% | -11% | +51% | +118% | -17% |
| ETH | -4% | +12% | +29% | +14% | +18% | +84% | -18% |
| Gold | +10% | +13% | +13% | +25% | +1% | +77% | -20% |
| Silver | | | -1% | +6% | +1% | +6% | -25% |
| Nifty | | | -2% | +1% | +6% | +5% | -30% |
| BTC + gold together | +3% | +64% | +34% | +11% | +52% | +283% | -16% |

**Second rule on paper: Breakout with early entry and reversal exit**

| Market | 2022 | 2023 | 2024 | 2025 | 2026 | Total | Worst drop |
|---|---|---|---|---|---|---|---|
| BTC | 0% | +47% | +35% | -3% | +26% | +143% | -15% |
| ETH | -6% | +6% | +22% | +2% | +11% | +39% | -15% |
| Gold | +1% | +4% | -3% | +17% | -6% | +11% | -14% |
| Silver | | | -2% | -1% | +3% | 0% | -15% |
| Nifty | | | -1% | -6% | +11% | +4% | -16% |
| BTC + gold together | +1% | +52% | +31% | +14% | +18% | +170% | -16% |

**Earlier years as a check**

| Rule and market | 2018 | 2019 | 2020 | 2021 |
|---|---|---|---|---|
| EMA 20/50, BTC | +25% | +29% | +72% | -1% |
| EMA 20/50, ETH | +29% | +8% | +64% | +35% |
| EMA 20/50, gold | -17% | -1% | -14% | -3% |
| New Breakout, BTC | +24% | +38% | +72% | 0% |
| New Breakout, ETH | +28% | +4% | +41% | -4% |
| New Breakout, gold | +6% | -1% | 0% | -12% |

## What was decided

- **Tentative choice.** The user said: "now remember this choice, maybe we will go with it."
  - Main: EMA 20/50, 4-hour, buys and sells, 1% risk, BTC first and gold second.
  - Second, on paper: Breakout 55/20 with entry on the first close above the last lower high (swing of 3 candles), held until a swing low (10 candles) breaks.
- No tight trailing stops, no selling half early, no faster exits. The user does not want these.
- Nothing has been built yet.

## Limits of the evidence

- None of the results was clearly beyond luck over five years.
- **Gold is the weak point.** EMA 20/50 on gold lost in all four years from 2018 to 2021.
- The new Breakout version was picked out of about 100 versions. It beat EMA 20/50 on BTC only.
- Silver and Nifty rows are too short to trust.
- **Two sources differ on one tweak.** For the stop move plus limit order on Breakout ($1,997 to $2,055), the chat answer says about 3% on BTC profit and the saved note says about 6%. The gain is about 3% of the final account value and about 6% of the profit.
- A chat recap once said 724 trades were measured. The correct number is 894.
- MCX rupee prices were not tested.

---
[Index](README.md) · Previous: [Monthly return targets](06-monthly-return-targets.md) · Next: [Trading vs holding vs funds](08-trading-vs-holding-vs-funds.md)
