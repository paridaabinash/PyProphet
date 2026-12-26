# Strategy test results: smart money, quant, popular rules and combined pairs

Tested on 25 December 2026. These are backtests on past prices, before tax. They are evidence, not a promise and not personal investment advice.

## Short answer

- **No single strategy or pair reached 5% a month** on any market at 1% risk per trade.
- **Trend rules were the only group that made money on most markets.** The 20/50 EMA rule was profitable on all 10 market and chart combinations.
- **Smart money setups made about nothing before fees and lost after fees.** Adding a trend filter moved them to about zero.
- **Pairs did not beat the plain trend rules.** The useful combination was one trend rule across several markets.

## How it was tested

| Item | Setting |
|---|---|
| Account | Starts fresh at the beginning of each period, profits and losses compound |
| Risk | 1% of the account per trade, at most 5 times the account in one position |
| Fees per round trip | BTC and ETH 0.15%, gold 0.10%, silver 0.15%, Nifty 0.08% |
| Holding cost per year | BTC and ETH 11%, gold and silver 5%, Nifty 6% (buyers pay, sellers receive) |
| Main period | January 2022 to December 2026 |
| Shorter periods | Silver 4H from October 2024 and Nifty 1H from March 2024, because older intraday prices were not available |
| Earlier check | 2018 to 2021, where prices exist |
| Sells | Trend rules sell only when the market is below its 200-day average. Smart money setups trade both ways |

Prices: BTC and ETH from Binance, gold 4H from a joined series (spot gold to March 2022, a gold token to August 2024, gold futures after), silver and Nifty from Yahoo. Gold and silver are world prices, not MCX rupee prices. Nifty is the index, which needs futures to trade both ways; one lot is about Rs 16.4 lakh.

## The strategies


**Quant**

| Strategy | Rule |
|---|---|
| EMA 20/50 | Buy when the 20 EMA is above the 50 EMA, sell when below. Stop 2 ATR. |
| Breakout 55/20 | Buy a close above the 55-candle high, exit below the 20-candle low. Stop 2 ATR. |
| Momentum 180 | Buy when price is above its level 180 candles ago. Stop 2 ATR. |
| RSI2 dip buying | Buy when 2-period RSI is under 10 and price is above its 200-candle average; exit above the 5-candle average. Stop 3 ATR. |
| Bollinger fade | Buy a close under the lower band (20, 2), exit at the middle. Stop 3 ATR. |

**Popular**

| Strategy | Rule |
|---|---|
| Supertrend | Follow Supertrend (10, 3). Stop 2 ATR. |
| MACD cross | Buy when MACD (12, 26, 9) is above its signal line. Stop 2 ATR. |
| Golden cross 50/200 | Buy when the 50 average is above the 200 average. Stop 2 ATR. |
| Ichimoku cloud | Buy above the cloud with the fast line above the slow line. Stop 2 ATR. |
| Turtle 20/10 | Buy a close above the 20-candle high, exit below the 10-candle low. Stop 2 ATR. |
| Turn of the month | Daily only. Hold from the 5th-last trading day of a month to the 2nd day of the next. |

**Smart money**

| Strategy | Rule |
|---|---|
| FVG | Three-candle gap of at least 0.25 ATR. Limit order at the near edge, stop beyond the first two candles, target 2 times the risk. |
| Order block | A candle closes through the last swing. Limit order at the last opposite candle before it, stop beyond that candle, target 2 times the risk. |
| Liquidity sweep | A candle takes the 20-candle low or high and closes back inside. Enter next open, stop beyond the wick, target 2 times the risk. |
| ICT sweep+shift+FVG | A sweep in the last 12 candles, then a gap candle that closes through the last small swing. Limit at the gap, stop beyond the sweep, target 2 times the risk. |
| Break of structure | Buy a close above the last swing high, reverse on a close below the last swing low. Stop at the opposite swing. |

**Pair**

| Strategy | Rule |
|---|---|
| FVG + EMA trend | FVG trades only in the direction of the 20/50 EMA. |
| Order block + EMA trend | Order block trades only in the direction of the 20/50 EMA. |
| Sweep + EMA trend | Sweep trades only in the direction of the 20/50 EMA. |
| ICT model + EMA trend | ICT model trades only in the direction of the 20/50 EMA. |
| FVG + break of structure | FVG trades only in the direction of the last structure break. |
| Sweep + break of structure | Sweep trades only in the direction of the last structure break. |
| EMA trend + RSI2 pullback | In an EMA uptrend, enter on a 2-period RSI dip under 10; exit when the EMA trend ends. |
| Breakout + Supertrend agree | Trade only when Breakout 55/20 and Supertrend point the same way. |
| EMA + MACD agree | Trade only when EMA 20/50 and MACD point the same way. |
| Vote 3 of 5 trend rules | Trade when 3 of EMA, Breakout, Momentum, MACD and Supertrend agree. |
| Sweep entry + trend exit | Enter on a sweep in the trend direction, stop beyond the wick, hold until the EMA trend ends. |

**Side by side:** two strategies run at the same time on one market, each at half risk (0.5%).


## Overview: average month for every strategy and market

Before tax, 1% risk per trade.

| Group | Strategy | BTC 4H | ETH 4H | GOLD 4H | SILVER 4H | NIFTY 1H | BTC 1D | ETH 1D | GOLD 1D | SILVER 1D | NIFTY 1D | Markets in profit |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +1.31% | +1.03% | +0.96% | +0.21% | +0.19% | +0.35% | +0.22% | +0.27% | +0.17% | +0.09% | 10 of 10 |
| Quant | Breakout 55/20 | +1.16% | +0.42% | +0.14% | +0.36% | +0.07% | +0.19% | +0.35% | +0.30% | +0.31% | -0.09% | 9 of 10 |
| Quant | Momentum 180 | +0.60% | +1.39% | +1.22% | +0.47% | -0.35% | +0.59% | -0.12% | +0.37% | +0.23% | -0.25% | 7 of 10 |
| Quant | RSI2 dip buying | -0.26% | -0.23% | -0.26% | +0.02% | -1.10% | +0.07% | -0.06% | -0.03% | -0.10% | -0.06% | 2 of 10 |
| Quant | Bollinger fade | -0.66% | -0.40% | -0.69% | -0.32% | -0.76% | +0.06% | -0.15% | -0.21% | +0.11% | +0.11% | 3 of 10 |
| Popular | Supertrend | +0.87% | +0.29% | +0.55% | +0.60% | +0.27% | +0.11% | +0.32% | +0.12% | -0.09% | -0.04% | 8 of 10 |
| Popular | MACD cross | +0.51% | +0.99% | -0.15% | +0.10% | +0.69% | +0.30% | +0.25% | +0.12% | -0.06% | +0.10% | 8 of 10 |
| Popular | Golden cross 50/200 | +0.66% | +0.94% | +0.36% | +0.03% | -0.55% | +0.09% | +0.05% | -0.09% | +0.29% | +0.03% | 8 of 10 |
| Popular | Ichimoku cloud | +0.74% | +0.74% | +0.48% | +0.20% | +0.34% | +0.29% | +0.31% | +0.28% | +0.00% | -0.04% | 9 of 10 |
| Popular | Turtle 20/10 | +0.89% | +0.56% | +0.48% | -0.08% | -0.21% | +0.36% | +0.19% | +0.13% | -0.06% | -0.16% | 6 of 10 |
| Popular | Turn of the month | – | – | – | – | – | -0.02% | -0.04% | +0.07% | +0.02% | +0.09% | 3 of 5 |
| Smart money | FVG | -0.20% | -0.22% | -0.44% | +0.61% | -1.03% | -0.36% | +0.05% | -0.02% | -0.18% | -0.03% | 2 of 10 |
| Smart money | Order block | -1.51% | -1.49% | -1.01% | -0.73% | -2.24% | +0.02% | -0.27% | -0.35% | -0.73% | -0.07% | 1 of 10 |
| Smart money | Liquidity sweep | -2.34% | -2.00% | -4.40% | -2.71% | -6.02% | -0.48% | -0.29% | -0.67% | -0.00% | -0.05% | 0 of 10 |
| Smart money | ICT sweep+shift+FVG | +0.08% | +0.16% | +0.16% | -0.12% | -0.15% | -0.10% | -0.12% | +0.04% | +0.06% | -0.18% | 5 of 10 |
| Smart money | Break of structure | +0.78% | +0.67% | +0.41% | +0.21% | -0.15% | +0.31% | +0.32% | +0.04% | -0.12% | -0.18% | 7 of 10 |
| Pair | FVG + EMA trend | -0.01% | +0.23% | +0.44% | +0.08% | -0.61% | -0.19% | -0.07% | +0.27% | -0.08% | +0.00% | 5 of 10 |
| Pair | Order block + EMA trend | -0.49% | -0.70% | -0.49% | -0.23% | -1.43% | +0.01% | -0.24% | -0.03% | -0.14% | -0.19% | 1 of 10 |
| Pair | Sweep + EMA trend | -0.28% | +0.09% | -0.86% | -0.10% | -1.26% | -0.05% | -0.31% | -0.04% | -0.04% | +0.10% | 2 of 10 |
| Pair | ICT model + EMA trend | +0.11% | +0.03% | +0.10% | +0.01% | -0.10% | -0.05% | -0.03% | +0.13% | -0.03% | -0.07% | 5 of 10 |
| Pair | FVG + break of structure | -0.22% | -0.67% | -0.07% | +0.48% | -1.64% | -0.39% | +0.08% | +0.23% | -0.27% | -0.04% | 3 of 10 |
| Pair | Sweep + break of structure | -0.15% | -0.27% | -0.41% | -0.02% | -0.72% | +0.09% | -0.05% | -0.02% | +0.01% | -0.24% | 2 of 10 |
| Pair | EMA trend + RSI2 pullback | +0.68% | +0.68% | +0.59% | +0.23% | -0.79% | +0.20% | -0.03% | +0.36% | +0.18% | -0.20% | 7 of 10 |
| Pair | Breakout + Supertrend agree | +1.09% | +0.39% | +0.07% | +0.31% | +0.17% | +0.22% | +0.30% | +0.14% | -0.01% | -0.07% | 8 of 10 |
| Pair | EMA + MACD agree | +0.74% | +0.71% | +0.23% | +0.12% | +0.55% | +0.17% | +0.17% | +0.12% | -0.02% | +0.05% | 9 of 10 |
| Pair | Vote 3 of 5 trend rules | +1.09% | +0.81% | +0.87% | +0.46% | +0.44% | +0.23% | +0.21% | +0.23% | +0.19% | -0.02% | 9 of 10 |
| Pair | Sweep entry + trend exit | +0.55% | +0.45% | +0.24% | +0.47% | -2.27% | +0.59% | -0.16% | +0.73% | -0.22% | +0.16% | 7 of 10 |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | +0.57% | +0.44% | +0.37% | +0.13% | -0.43% | +0.22% | +0.08% | +0.13% | +0.05% | +0.01% | 9 of 10 |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | -0.43% | -0.40% | -1.91% | -1.21% | -4.39% | -0.05% | -0.02% | -0.18% | +0.10% | +0.03% | 2 of 10 |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | +0.75% | +0.64% | +0.58% | +0.07% | +0.05% | +0.13% | +0.05% | +0.16% | +0.12% | -0.04% | 9 of 10 |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | +0.38% | +0.36% | +0.16% | -0.03% | -0.25% | +0.21% | +0.04% | +0.04% | +0.15% | +0.10% | 8 of 10 |
| Side by side | Breakout 55/20 beside Order block (half risk each) | -0.13% | -0.50% | -0.44% | -0.17% | -1.26% | +0.11% | +0.05% | -0.02% | -0.19% | -0.07% | 2 of 10 |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | +0.35% | +0.23% | -0.18% | +0.27% | -0.75% | +0.03% | +0.01% | +0.04% | -0.06% | +0.03% | 7 of 10 |
|  | (just holding) | +0.08% | -1.45% | +1.16% | +1.14% | +0.38% | +0.05% | -1.46% | +1.19% | +1.05% | +0.61% | 8 of 10 |

## Averages by group

| Group | Results | Average month | Share in profit | Average month 2018 to 2021 |
|---|---:|---:|---:|---:|
| Quant | 50 | +0.14% | 62% | +0.34% |
| Popular | 55 | +0.24% | 76% | +0.59% |
| Smart money | 50 | -0.54% | 30% | -1.00% |
| Pair | 110 | +0.01% | 53% | +0.09% |
| Side by side | 60 | -0.10% | 62% | +0.13% |

## One strategy across several markets

Each market gets 1% risk per trade, so total risk is higher than on one market.


**BTC+ETH+GOLD 4H, 1% each, 2022+**

| Strategy | Average month | 2022 | 2023 | 2024 | 2025 | 2026 | Worst drop | Months in profit | Worst month | Months of 5% or more |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| EMA 20/50 | +3.18% | -2% | +79% | +70% | +25% | +74% | -23% | 55% | -10% | 32% |
| Momentum 180 | +3.08% | +8% | +50% | +33% | +52% | +87% | -27% | 52% | -10% | 43% |
| Vote 3 of 5 trend rules | +2.63% | -0% | +75% | +65% | +6% | +54% | -24% | 60% | -16% | 30% |
| EMA trend + RSI2 pullback | +1.86% | -15% | +45% | +44% | +33% | +26% | -31% | 47% | -10% | 23% |
| Golden cross 50/200 | +1.86% | +7% | +9% | +47% | +24% | +42% | -30% | 43% | -13% | 25% |
| Ichimoku cloud | +1.85% | +3% | +64% | +42% | +11% | +12% | -39% | 58% | -11% | 27% |
| Turtle 20/10 | +1.82% | -7% | +91% | +44% | +4% | +11% | -26% | 48% | -13% | 23% |
| Break of structure | +1.77% | -22% | +71% | +85% | -2% | +18% | -33% | 50% | -13% | 28% |
| Breakout 55/20 | +1.66% | -0% | +59% | +48% | +5% | +8% | -20% | 48% | -7% | 20% |
| EMA + MACD agree | +1.61% | -5% | +32% | +14% | +32% | +38% | -27% | 55% | -15% | 23% |
| Supertrend | +1.59% | -5% | +78% | +20% | -4% | +32% | -32% | 38% | -11% | 25% |
| Breakout + Supertrend agree | +1.48% | -3% | +52% | +30% | +8% | +16% | -22% | 45% | -9% | 20% |
| MACD cross | +1.22% | -9% | +27% | +30% | +22% | +13% | -31% | 52% | -22% | 28% |
| Sweep entry + trend exit | +1.03% | -19% | -37% | +53% | +65% | +43% | -63% | 42% | -17% | 28% |
| FVG + EMA trend | +0.62% | -6% | +41% | +2% | +5% | +3% | -22% | 48% | -15% | 20% |
| ICT sweep+shift+FVG | +0.40% | +1% | -3% | +12% | +5% | +11% | -14% | 47% | -5% | 5% |
| ICT model + EMA trend | +0.24% | -2% | +1% | -1% | +4% | +13% | -11% | 50% | -5% | 2% |
| RSI2 dip buying | -0.76% | -9% | -11% | -13% | -7% | -2% | -42% | 37% | -6% | 0% |
| Sweep + break of structure | -0.84% | -12% | -20% | +2% | -5% | -11% | -41% | 45% | -9% | 7% |
| FVG | -0.89% | +14% | -15% | -19% | +4% | -28% | -60% | 50% | -17% | 18% |
| FVG + break of structure | -0.99% | -24% | +2% | -16% | +3% | -18% | -51% | 43% | -16% | 15% |
| Sweep + EMA trend | -1.06% | -21% | -19% | -17% | -3% | +3% | -54% | 40% | -14% | 10% |
| Order block + EMA trend | -1.68% | -12% | -26% | -28% | -13% | -11% | -70% | 37% | -12% | 10% |
| Bollinger fade | -1.75% | -24% | -23% | -30% | -16% | +2% | -69% | 28% | -8% | 3% |
| Order block | -3.98% | -32% | -42% | -31% | -53% | -31% | -92% | 23% | -18% | 13% |
| Liquidity sweep | -8.59% | -62% | -64% | -70% | -74% | -56% | -100% | 30% | -33% | 8% |

**all five intraday, 1% each, Oct 2024+**

| Strategy | Average month | 2024 | 2025 | 2026 | Worst drop | Months in profit | Worst month | Months of 5% or more |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Momentum 180 | +3.83% | -14% | +67% | +89% | -21% | 67% | -10% | 44% |
| EMA 20/50 | +3.50% | +3% | +34% | +82% | -43% | 56% | -16% | 41% |
| EMA + MACD agree | +3.15% | +11% | +58% | +31% | -37% | 63% | -24% | 37% |
| MACD cross | +2.67% | +18% | +84% | -6% | -38% | 56% | -28% | 41% |
| Vote 3 of 5 trend rules | +2.59% | -4% | +24% | +66% | -31% | 59% | -17% | 33% |
| Supertrend | +2.03% | -4% | +32% | +34% | -27% | 48% | -12% | 37% |
| Break of structure | +1.19% | +11% | +13% | +10% | -36% | 44% | -15% | 30% |
| Ichimoku cloud | +1.19% | +3% | +32% | +1% | -52% | 48% | -19% | 41% |
| Breakout + Supertrend agree | +1.09% | -4% | +9% | +27% | -25% | 56% | -11% | 26% |
| Golden cross 50/200 | +1.01% | -20% | +17% | +39% | -32% | 44% | -13% | 30% |
| EMA trend + RSI2 pullback | +0.93% | -17% | +32% | +17% | -29% | 48% | -16% | 33% |
| ICT model + EMA trend | +0.55% | +5% | -5% | +16% | -10% | 48% | -4% | 4% |
| Sweep entry + trend exit | +0.52% | -16% | +29% | +6% | -48% | 48% | -22% | 41% |
| Turtle 20/10 | +0.51% | +3% | +7% | +4% | -42% | 52% | -16% | 26% |
| Breakout 55/20 | +0.42% | -8% | +6% | +15% | -30% | 52% | -9% | 22% |
| ICT sweep+shift+FVG | +0.26% | +8% | -8% | +8% | -13% | 56% | -5% | 4% |
| FVG + EMA trend | +0.05% | -2% | +2% | +2% | -28% | 48% | -14% | 30% |
| FVG | -1.12% | +3% | +9% | -34% | -43% | 44% | -19% | 22% |
| Sweep + break of structure | -1.37% | -6% | -17% | -12% | -37% | 41% | -9% | 4% |
| Sweep + EMA trend | -1.64% | -11% | -19% | -10% | -45% | 33% | -9% | 7% |
| RSI2 dip buying | -1.69% | -10% | -24% | -7% | -39% | 26% | -7% | 0% |
| FVG + break of structure | -1.90% | -8% | -11% | -26% | -44% | 37% | -17% | 26% |
| Bollinger fade | -2.12% | -14% | -27% | -10% | -48% | 15% | -13% | 7% |
| Order block + EMA trend | -2.77% | -13% | -28% | -25% | -56% | 26% | -10% | 4% |
| Order block | -6.98% | -19% | -65% | -49% | -87% | 26% | -24% | 7% |
| Liquidity sweep | -16.24% | -46% | -94% | -73% | -99% | 7% | -36% | 4% |

**all five daily, 1% each, 2022+**

| Strategy | Average month | 2022 | 2023 | 2024 | 2025 | 2026 | Worst drop | Months in profit | Worst month | Months of 5% or more |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| EMA 20/50 | +1.01% | -1% | +8% | +9% | +40% | +12% | -27% | 48% | -17% | 23% |
| Breakout 55/20 | +1.00% | -3% | -1% | +21% | +40% | +12% | -26% | 52% | -14% | 17% |
| Sweep entry + trend exit | +0.97% | +12% | -24% | +169% | +27% | -39% | -43% | 48% | -15% | 27% |
| Ichimoku cloud | +0.82% | -1% | +7% | +4% | +19% | +25% | -16% | 60% | -5% | 17% |
| Vote 3 of 5 trend rules | +0.80% | +3% | +3% | +5% | +22% | +18% | -20% | 48% | -10% | 18% |
| Momentum 180 | +0.70% | -2% | -0% | +17% | +42% | -7% | -39% | 55% | -16% | 23% |
| MACD cross | +0.68% | -1% | +14% | -1% | +11% | +21% | -20% | 60% | -8% | 13% |
| Breakout + Supertrend agree | +0.55% | -7% | +3% | +7% | +15% | +18% | -16% | 48% | -7% | 12% |
| EMA + MACD agree | +0.46% | -2% | +4% | -5% | +14% | +18% | -18% | 55% | -7% | 8% |
| EMA trend + RSI2 pullback | +0.43% | -9% | -4% | +21% | +43% | -15% | -36% | 53% | -19% | 13% |
| Turtle 20/10 | +0.42% | +3% | +5% | -5% | -0% | +26% | -26% | 47% | -9% | 15% |
| Supertrend | +0.39% | +2% | -1% | -3% | +5% | +21% | -22% | 53% | -8% | 10% |
| Golden cross 50/200 | +0.36% | -4% | -0% | +11% | +46% | -19% | -42% | 48% | -14% | 20% |
| Break of structure | +0.33% | -1% | +1% | +0% | -5% | +29% | -23% | 55% | -7% | 12% |
| ICT model + EMA trend | -0.05% | +2% | -2% | +1% | -1% | -3% | -6% | 47% | -3% | 0% |
| FVG + EMA trend | -0.08% | -3% | -4% | -6% | +10% | -2% | -21% | 48% | -6% | 5% |
| Bollinger fade | -0.09% | -7% | +3% | +8% | +4% | -11% | -14% | 47% | -4% | 0% |
| RSI2 dip buying | -0.17% | -5% | -6% | -2% | +3% | +1% | -16% | 55% | -4% | 0% |
| Sweep + break of structure | -0.21% | +2% | -11% | +7% | -6% | -4% | -16% | 30% | -6% | 0% |
| ICT sweep+shift+FVG | -0.30% | +0% | -2% | -2% | -6% | -8% | -19% | 38% | -4% | 0% |
| Sweep + EMA trend | -0.35% | +10% | -18% | +13% | +10% | -27% | -29% | 43% | -6% | 5% |
| FVG + break of structure | -0.39% | +8% | -4% | -12% | -16% | +4% | -38% | 52% | -13% | 5% |
| FVG | -0.54% | +8% | -13% | -13% | -6% | -5% | -38% | 37% | -14% | 12% |
| Order block + EMA trend | -0.60% | +3% | -15% | -11% | -6% | -5% | -42% | 33% | -6% | 5% |
| Order block | -1.39% | -10% | -31% | -9% | -30% | +9% | -63% | 33% | -13% | 5% |
| Liquidity sweep | -1.50% | -4% | -18% | -15% | -4% | -37% | -63% | 45% | -11% | 10% |

## Month by month for the leading setups

Before tax. Each market at 1% risk per trade.

**EMA 20/50 on BTC, ETH and gold together (4H)**

| Year | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec | Year total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2022 | -3.4% | -1.7% | -0.6% | +1.9% | +5.2% | -1.1% | +0.7% | +9.3% | -5.1% | +2.0% | -5.0% | -3.2% | -2% |
| 2023 | +55.0% | -5.9% | +7.5% | +2.1% | -3.7% | +4.4% | -2.2% | -8.3% | -1.5% | +19.7% | +5.4% | -0.3% | +79% |
| 2024 | -2.5% | +34.4% | +20.2% | -1.6% | +3.8% | -3.7% | +1.1% | -5.8% | +6.1% | -0.4% | +12.6% | -3.4% | +70% |
| 2025 | -7.9% | -3.3% | +4.3% | +0.6% | +10.7% | -6.7% | +14.7% | +3.6% | +13.0% | +0.2% | +6.3% | -9.3% | +25% |
| 2026 | +22.3% | +6.6% | -10.3% | -2.8% | +0.9% | +1.5% | -7.6% | +37.5% | -0.1% | +1.2% | +10.6% | +5.4% | +74% |

**EMA 20/50 on BTC alone (4H)**

| Year | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec | Year total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2022 | +0.0% | -1.8% | -2.6% | +1.3% | +3.4% | +4.7% | -3.6% | +2.2% | -4.5% | -1.1% | -2.7% | -1.0% | -6% |
| 2023 | +30.6% | -2.2% | +3.7% | +0.2% | -2.4% | +3.7% | -1.8% | -3.1% | -2.0% | +8.9% | +3.9% | +2.7% | +45% |
| 2024 | -0.7% | +17.4% | +3.2% | -3.3% | -1.4% | -0.6% | +1.2% | -6.0% | +3.1% | +1.3% | +7.2% | -1.5% | +20% |
| 2025 | -1.9% | -1.1% | -3.6% | +1.3% | +2.8% | -2.1% | +1.2% | +0.1% | -0.3% | -4.5% | +5.3% | -8.5% | -11% |
| 2026 | +8.6% | +6.7% | -2.2% | +3.0% | +1.1% | +2.4% | -2.3% | +15.7% | +0.5% | -1.7% | +3.7% | +7.5% | +51% |

**Best smart money result: ICT sweep+shift+FVG on BTC, ETH and gold together (4H)**

| Year | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec | Year total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2022 | -0.1% | -1.3% | -1.9% | +0.8% | -3.2% | +6.2% | +2.4% | -0.0% | -0.8% | +0.3% | -1.6% | +0.3% | +1% |
| 2023 | -0.6% | -2.2% | -2.1% | -0.4% | -4.5% | +4.4% | -2.7% | -1.7% | -0.5% | +1.9% | +2.2% | +3.9% | -3% |
| 2024 | +0.3% | -0.7% | +1.7% | -0.4% | -2.9% | +4.0% | +2.7% | -2.0% | -0.4% | +2.8% | +5.9% | +0.6% | +12% |
| 2025 | -3.3% | +4.4% | -1.0% | -0.9% | +3.2% | +2.2% | -2.1% | +1.2% | -0.1% | -1.0% | +4.0% | -1.6% | +5% |
| 2026 | +2.6% | -0.7% | -0.8% | +0.8% | +2.1% | +3.5% | -2.0% | -2.9% | +0.8% | +6.7% | -0.4% | +0.8% | +11% |

**Best pair with a smart money setup: FVG + EMA trend on BTC, ETH and gold together (4H)**

| Year | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec | Year total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2022 | -3.6% | -5.2% | +3.4% | -1.3% | +2.5% | -0.0% | -1.5% | +8.5% | -3.0% | -1.4% | +3.5% | -7.0% | -6% |
| 2023 | +13.6% | -3.3% | +3.2% | -3.8% | +2.4% | +4.8% | +4.3% | -6.6% | +1.2% | +8.5% | +3.0% | +8.9% | +41% |
| 2024 | -6.2% | +17.1% | -2.0% | -7.1% | -0.6% | -2.4% | -4.2% | -6.0% | +7.4% | -4.1% | +9.2% | +3.4% | +2% |
| 2025 | -1.0% | +3.1% | +0.6% | -6.7% | +9.2% | -2.0% | +2.3% | -0.5% | +2.9% | -1.5% | +6.8% | -7.1% | +5% |
| 2026 | +7.7% | +4.5% | -4.5% | -1.2% | -0.0% | +8.5% | -14.7% | -3.2% | +0.9% | -1.4% | +5.0% | +3.1% | +3% |

## Every strategy on every market

Year columns are the return for that calendar year. The first year of a shorter period is a part year.


### BTC, 4H chart, from January 2022

| Group | Strategy | Average month | 2022 | 2023 | 2024 | 2025 | 2026 | Total | Worst drop | Best month | Worst month | Trades a year | Wins | Average month 2018 to 2021 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +1.31% | -6% | +45% | +20% | -11% | +51% | +118% | -17% | +31% | -8% | 31 | 25% | +2.12% |
| Quant | Breakout 55/20 | +1.16% | +5% | +40% | +24% | -5% | +15% | +100% | -12% | +31% | -4% | 21 | 33% | +1.90% |
| Quant | Momentum 180 | +0.60% | -3% | +32% | -0% | -9% | +23% | +43% | -31% | +28% | -7% | 56 | 28% | +3.01% |
| Quant | RSI2 dip buying | -0.26% | -6% | -2% | -3% | -4% | -1% | -15% | -19% | +3% | -3% | 93 | 62% | -0.24% |
| Quant | Bollinger fade | -0.66% | -13% | -8% | -14% | -0% | -1% | -33% | -35% | +5% | -5% | 76 | 58% | -0.87% |
| Popular | Supertrend | +0.87% | -8% | +48% | +10% | +3% | +9% | +68% | -16% | +29% | -8% | 41 | 28% | +2.08% |
| Popular | MACD cross | +0.51% | -5% | +29% | +5% | -11% | +19% | +35% | -18% | +17% | -10% | 125 | 31% | +1.12% |
| Popular | Golden cross 50/200 | +0.66% | -4% | +17% | +17% | +1% | +12% | +48% | -18% | +26% | -6% | 12 | 18% | +2.55% |
| Popular | Ichimoku cloud | +0.74% | -5% | +35% | +20% | -6% | +8% | +55% | -21% | +20% | -6% | 81 | 27% | +1.40% |
| Popular | Turtle 20/10 | +0.89% | -6% | +59% | +17% | -3% | +0% | +69% | -19% | +30% | -7% | 46 | 29% | +1.99% |
| Smart money | FVG | -0.20% | -5% | -2% | +6% | -8% | -2% | -11% | -21% | +7% | -7% | 68 | 35% | +0.34% |
| Smart money | Order block | -1.51% | -11% | -22% | +2% | -38% | -8% | -60% | -60% | +8% | -13% | 95 | 32% | -2.40% |
| Smart money | Liquidity sweep | -2.34% | -33% | -2% | -6% | -43% | -31% | -76% | -76% | +8% | -17% | 162 | 34% | -2.35% |
| Smart money | ICT sweep+shift+FVG | +0.08% | +2% | -9% | +7% | +4% | +2% | +5% | -12% | +4% | -4% | 18 | 36% | -0.27% |
| Smart money | Break of structure | +0.78% | -6% | +42% | +35% | -10% | -1% | +59% | -20% | +28% | -11% | 76 | 33% | +2.11% |
| Pair | FVG + EMA trend | -0.01% | -12% | +9% | +1% | -5% | +9% | -0% | -14% | +7% | -5% | 49 | 37% | +0.06% |
| Pair | Order block + EMA trend | -0.49% | -2% | -10% | -1% | -13% | -2% | -25% | -35% | +6% | -7% | 52 | 35% | -1.13% |
| Pair | Sweep + EMA trend | -0.28% | -16% | +5% | -7% | +3% | -0% | -15% | -21% | +8% | -12% | 47 | 38% | -0.74% |
| Pair | ICT model + EMA trend | +0.11% | +2% | -2% | +4% | +2% | +1% | +7% | -6% | +3% | -3% | 8 | 41% | -0.12% |
| Pair | FVG + break of structure | -0.22% | -19% | +3% | +2% | +0% | +3% | -12% | -27% | +8% | -7% | 64 | 35% | +0.30% |
| Pair | Sweep + break of structure | -0.15% | -9% | +1% | +5% | +2% | -8% | -9% | -13% | +4% | -7% | 19 | 35% | -0.10% |
| Pair | EMA trend + RSI2 pullback | +0.68% | -12% | +33% | +13% | -6% | +21% | +50% | -21% | +33% | -5% | 39 | 28% | +0.38% |
| Pair | Breakout + Supertrend agree | +1.09% | +8% | +38% | +18% | -2% | +12% | +91% | -11% | +31% | -4% | 25 | 32% | +1.31% |
| Pair | EMA + MACD agree | +0.74% | -6% | +25% | +5% | -4% | +32% | +56% | -14% | +19% | -8% | 81 | 33% | +0.87% |
| Pair | Vote 3 of 5 trend rules | +1.09% | -8% | +50% | +20% | -8% | +26% | +91% | -18% | +27% | -10% | 58 | 25% | +2.07% |
| Pair | Sweep entry + trend exit | +0.55% | -28% | -10% | +37% | +2% | +54% | +38% | -42% | +44% | -14% | 36 | 19% | +1.17% |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | +0.57% | -6% | +21% | +8% | -8% | +23% | +41% | -13% | +15% | -3% | – | – | +1.02% |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | -0.43% | -20% | +22% | +7% | -29% | +4% | -23% | -38% | +8% | -9% | – | – | -0.01% |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | +0.75% | -2% | +17% | +14% | -4% | +25% | +56% | -9% | +14% | -5% | – | – | +1.01% |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | +0.38% | -10% | +18% | +2% | -6% | +23% | +26% | -14% | +14% | -4% | – | – | +0.71% |
| Side by side | Breakout 55/20 beside Order block (half risk each) | -0.13% | -3% | +6% | +14% | -23% | +3% | -7% | -27% | +16% | -7% | – | – | -0.20% |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | +0.35% | -12% | +26% | +2% | +3% | +5% | +23% | -16% | +13% | -7% | – | – | +0.73% |
|  | (just holding) | +0.08% | -65% | +156% | +121% | -6% | -44% | +5% | -67% | – | – | – | – | – |

### ETH, 4H chart, from January 2022

| Group | Strategy | Average month | 2022 | 2023 | 2024 | 2025 | 2026 | Total | Worst drop | Best month | Worst month | Trades a year | Wins | Average month 2018 to 2021 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +1.03% | -4% | +12% | +29% | +14% | +18% | +84% | -18% | +18% | -6% | 34 | 23% | +2.37% |
| Quant | Breakout 55/20 | +0.42% | -2% | +11% | +26% | -7% | +1% | +29% | -17% | +16% | -4% | 24 | 25% | +1.14% |
| Quant | Momentum 180 | +1.39% | +6% | +20% | +19% | +19% | +26% | +128% | -21% | +19% | -11% | 54 | 28% | +2.29% |
| Quant | RSI2 dip buying | -0.23% | -0% | -6% | -8% | +1% | +0% | -13% | -18% | +3% | -3% | 103 | 65% | -0.20% |
| Quant | Bollinger fade | -0.40% | -7% | -2% | -14% | -4% | +5% | -21% | -28% | +5% | -3% | 81 | 63% | -0.97% |
| Popular | Supertrend | +0.29% | +0% | +11% | +13% | -17% | +15% | +19% | -24% | +17% | -5% | 43 | 25% | +2.66% |
| Popular | MACD cross | +0.99% | +15% | +7% | +23% | +15% | +4% | +80% | -22% | +14% | -11% | 129 | 33% | +1.37% |
| Popular | Golden cross 50/200 | +0.94% | +1% | +1% | +12% | +28% | +20% | +75% | -16% | +15% | -5% | 10 | 25% | +0.89% |
| Popular | Ichimoku cloud | +0.74% | +5% | +18% | +17% | -1% | +8% | +55% | -19% | +16% | -6% | 80 | 24% | +2.56% |
| Popular | Turtle 20/10 | +0.56% | +0% | +11% | +19% | -8% | +14% | +39% | -18% | +16% | -7% | 50 | 24% | +1.28% |
| Smart money | FVG | -0.22% | +14% | -17% | -5% | +17% | -16% | -12% | -32% | +8% | -7% | 64 | 34% | -0.30% |
| Smart money | Order block | -1.49% | -16% | -26% | -12% | -12% | -14% | -59% | -62% | +7% | -9% | 91 | 31% | -1.55% |
| Smart money | Liquidity sweep | -2.00% | -14% | -17% | -47% | -14% | -9% | -70% | -77% | +16% | -22% | 174 | 33% | -0.87% |
| Smart money | ICT sweep+shift+FVG | +0.16% | -3% | +6% | -0% | +1% | +6% | +10% | -7% | +5% | -3% | 17 | 38% | +0.00% |
| Smart money | Break of structure | +0.67% | -10% | +13% | +43% | -11% | +16% | +49% | -21% | +19% | -10% | 77 | 30% | +1.18% |
| Pair | FVG + EMA trend | +0.23% | -0% | +11% | +1% | +7% | -4% | +14% | -15% | +10% | -7% | 44 | 38% | +0.43% |
| Pair | Order block + EMA trend | -0.70% | -7% | -12% | -18% | -4% | +1% | -34% | -50% | +7% | -7% | 50 | 32% | -0.98% |
| Pair | Sweep + EMA trend | +0.09% | -1% | -3% | -5% | +9% | +6% | +6% | -22% | +8% | -7% | 51 | 39% | +0.17% |
| Pair | ICT model + EMA trend | +0.03% | -3% | +3% | -3% | -0% | +6% | +2% | -8% | +3% | -2% | 8 | 36% | +0.19% |
| Pair | FVG + break of structure | -0.67% | -8% | -5% | -11% | +3% | -16% | -33% | -39% | +9% | -8% | 60 | 31% | -0.53% |
| Pair | Sweep + break of structure | -0.27% | -6% | -1% | +1% | -2% | -6% | -15% | -18% | +6% | -7% | 25 | 34% | -0.10% |
| Pair | EMA trend + RSI2 pullback | +0.68% | +6% | +9% | +9% | +12% | +6% | +50% | -20% | +19% | -5% | 43 | 30% | +0.74% |
| Pair | Breakout + Supertrend agree | +0.39% | -2% | +10% | +17% | -2% | +4% | +26% | -14% | +16% | -3% | 26 | 25% | +1.31% |
| Pair | EMA + MACD agree | +0.71% | +7% | +5% | +12% | +15% | +6% | +53% | -17% | +12% | -7% | 83 | 33% | +1.22% |
| Pair | Vote 3 of 5 trend rules | +0.81% | -2% | +8% | +36% | -9% | +23% | +61% | -18% | +18% | -8% | 54 | 23% | +2.53% |
| Pair | Sweep entry + trend exit | +0.45% | +16% | -12% | -5% | +24% | +9% | +31% | -48% | +24% | -8% | 38 | 19% | +0.44% |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | +0.44% | -2% | +3% | +10% | +8% | +9% | +30% | -11% | +10% | -3% | – | – | +1.14% |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | -0.40% | -8% | -3% | -16% | +0% | +5% | -21% | -36% | +6% | -7% | – | – | +0.85% |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | +0.64% | -3% | +9% | +14% | +8% | +13% | +46% | -12% | +10% | -4% | – | – | +1.25% |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | +0.36% | -5% | +5% | +6% | +5% | +12% | +24% | -9% | +10% | -3% | – | – | +0.76% |
| Side by side | Breakout 55/20 beside Order block (half risk each) | -0.50% | -9% | -9% | +6% | -9% | -6% | -26% | -32% | +8% | -6% | – | – | -0.18% |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | +0.23% | +0% | +4% | +4% | -5% | +11% | +15% | -15% | +8% | -4% | – | – | +1.47% |
|  | (just holding) | -1.45% | -68% | +91% | +46% | -11% | -47% | -58% | -76% | – | – | – | – | – |

### GOLD, 4H chart, from January 2022

| Group | Strategy | Average month | 2022 | 2023 | 2024 | 2025 | 2026 | Total | Worst drop | Best month | Worst month | Trades a year | Wins | Average month 2018 to 2021 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +0.96% | +10% | +13% | +13% | +25% | +1% | +77% | -20% | +13% | -5% | 17 | 29% | -0.76% |
| Quant | Breakout 55/20 | +0.14% | -3% | +4% | -4% | +19% | -6% | +9% | -17% | +12% | -3% | 14 | 30% | -0.19% |
| Quant | Momentum 180 | +1.22% | +6% | -3% | +15% | +42% | +24% | +106% | -13% | +14% | -5% | 24 | 30% | +0.28% |
| Quant | RSI2 dip buying | -0.26% | -4% | -4% | -3% | -3% | -1% | -15% | -16% | +2% | -3% | 71 | 59% | -0.78% |
| Quant | Bollinger fade | -0.69% | -6% | -15% | -4% | -12% | -2% | -34% | -37% | +3% | -4% | 52 | 54% | -0.39% |
| Popular | Supertrend | +0.55% | +4% | +10% | -2% | +13% | +9% | +39% | -11% | +9% | -5% | 22 | 35% | -0.69% |
| Popular | MACD cross | -0.15% | -15% | -7% | +2% | +22% | -7% | -8% | -27% | +7% | -5% | 79 | 33% | -0.23% |
| Popular | Golden cross 50/200 | +0.36% | +11% | -6% | +15% | -4% | +7% | +24% | -12% | +7% | -5% | 7 | 29% | +0.32% |
| Popular | Ichimoku cloud | +0.48% | +5% | +5% | +3% | +21% | -2% | +33% | -10% | +7% | -5% | 46 | 34% | -0.62% |
| Popular | Turtle 20/10 | +0.48% | -1% | +9% | +5% | +17% | -1% | +33% | -13% | +10% | -3% | 25 | 39% | -0.35% |
| Smart money | FVG | -0.44% | +6% | +4% | -19% | -3% | -12% | -23% | -32% | +6% | -8% | 55 | 34% | -0.86% |
| Smart money | Order block | -1.01% | -8% | +0% | -22% | -13% | -12% | -45% | -49% | +8% | -9% | 58 | 33% | -1.73% |
| Smart money | Liquidity sweep | -4.40% | -34% | -56% | -39% | -46% | -29% | -93% | -94% | +6% | -17% | 134 | 29% | -31.65% |
| Smart money | ICT sweep+shift+FVG | +0.16% | +2% | +0% | +5% | -0% | +3% | +10% | -7% | +3% | -2% | 7 | 44% | -0.30% |
| Smart money | Break of structure | +0.41% | -6% | +8% | -3% | +23% | +6% | +28% | -17% | +18% | -6% | 44 | 38% | -0.50% |
| Pair | FVG + EMA trend | +0.44% | +8% | +17% | +1% | +3% | -2% | +30% | -10% | +6% | -5% | 33 | 44% | -0.82% |
| Pair | Order block + EMA trend | -0.49% | -3% | -7% | -11% | +3% | -10% | -25% | -27% | +7% | -8% | 30 | 34% | -0.78% |
| Pair | Sweep + EMA trend | -0.86% | -4% | -21% | -6% | -14% | -2% | -40% | -43% | +3% | -6% | 28 | 29% | -0.82% |
| Pair | ICT model + EMA trend | +0.10% | -1% | -0% | -1% | +3% | +6% | +6% | -4% | +2% | -1% | 3 | 50% | -0.05% |
| Pair | FVG + break of structure | -0.07% | +3% | +5% | -8% | +0% | -4% | -4% | -16% | +8% | -6% | 48 | 37% | -1.04% |
| Pair | Sweep + break of structure | -0.41% | +3% | -20% | -3% | -5% | +3% | -22% | -32% | +4% | -5% | 20 | 34% | -0.63% |
| Pair | EMA trend + RSI2 pullback | +0.59% | -8% | +2% | +20% | +27% | -1% | +42% | -19% | +13% | -7% | 22 | 32% | -0.57% |
| Pair | Breakout + Supertrend agree | +0.07% | -8% | +2% | -4% | +14% | +1% | +4% | -13% | +9% | -3% | 17 | 32% | -0.31% |
| Pair | EMA + MACD agree | +0.23% | -4% | +1% | -2% | +20% | -0% | +15% | -16% | +6% | -5% | 53 | 35% | -0.32% |
| Pair | Vote 3 of 5 trend rules | +0.87% | +12% | +10% | +3% | +29% | +3% | +68% | -16% | +12% | -5% | 29 | 29% | -0.59% |
| Pair | Sweep entry + trend exit | +0.24% | +2% | -19% | +20% | +32% | -11% | +16% | -30% | +22% | -6% | 20 | 20% | +0.12% |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | +0.37% | +3% | +4% | +5% | +11% | -0% | +24% | -11% | +7% | -3% | – | – | -0.76% |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | -1.91% | -17% | -32% | -18% | -20% | -15% | -68% | -70% | +5% | -9% | – | – | -2.50% |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | +0.58% | +6% | +6% | +9% | +12% | +2% | +41% | -10% | +7% | -3% | – | – | -0.52% |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | +0.16% | +2% | -2% | +4% | +5% | -0% | +10% | -10% | +6% | -2% | – | – | -0.56% |
| Side by side | Breakout 55/20 beside Order block (half risk each) | -0.44% | -5% | +2% | -14% | +2% | -9% | -23% | -27% | +9% | -6% | – | – | -1.03% |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | -0.18% | +0% | -8% | -4% | -1% | +4% | -10% | -24% | +5% | -3% | – | – | -0.84% |
|  | (just holding) | +1.16% | -0% | +11% | +30% | +64% | -16% | +99% | -38% | – | – | – | – | – |

### SILVER, 4H chart, from October 2024

| Group | Strategy | Average month | 2024 | 2025 | 2026 | Total | Worst drop | Best month | Worst month | Trades a year | Wins | Average month 2018 to 2021 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +0.21% | -1% | +6% | +1% | +6% | -25% | +8% | -5% | 19 | 26% | – |
| Quant | Breakout 55/20 | +0.36% | -1% | +5% | +6% | +10% | -12% | +7% | -3% | 13 | 33% | – |
| Quant | Momentum 180 | +0.47% | -3% | +6% | +10% | +13% | -20% | +7% | -5% | 23 | 29% | – |
| Quant | RSI2 dip buying | +0.02% | +1% | -3% | +2% | +0% | -5% | +2% | -2% | 75 | 66% | – |
| Quant | Bollinger fade | -0.32% | -2% | -2% | -4% | -8% | -11% | +2% | -2% | 52 | 58% | – |
| Popular | Supertrend | +0.60% | -6% | +28% | -3% | +17% | -13% | +11% | -3% | 26 | 33% | – |
| Popular | MACD cross | +0.10% | -4% | +16% | -7% | +3% | -13% | +8% | -5% | 74 | 36% | – |
| Popular | Golden cross 50/200 | +0.03% | -2% | +7% | -4% | +1% | -15% | +11% | -3% | 7 | 13% | – |
| Popular | Ichimoku cloud | +0.20% | -0% | +8% | -3% | +5% | -15% | +8% | -4% | 46 | 31% | – |
| Popular | Turtle 20/10 | -0.08% | -3% | +4% | -2% | -2% | -13% | +7% | -4% | 28 | 25% | – |
| Smart money | FVG | +0.61% | +0% | +16% | +1% | +18% | -17% | +8% | -5% | 39 | 43% | – |
| Smart money | Order block | -0.73% | -12% | +2% | -8% | -18% | -19% | +8% | -6% | 65 | 33% | – |
| Smart money | Liquidity sweep | -2.71% | -21% | -24% | -19% | -52% | -53% | +4% | -15% | 142 | 33% | – |
| Smart money | ICT sweep+shift+FVG | -0.12% | +6% | -11% | +2% | -3% | -11% | +3% | -2% | 11 | 29% | – |
| Smart money | Break of structure | +0.21% | -1% | +9% | -2% | +6% | -9% | +6% | -4% | 51 | 39% | – |
| Pair | FVG + EMA trend | +0.08% | -5% | +5% | +3% | +2% | -18% | +6% | -4% | 38 | 36% | – |
| Pair | Order block + EMA trend | -0.23% | -8% | +2% | -0% | -6% | -11% | +6% | -5% | 31 | 34% | – |
| Pair | Sweep + EMA trend | -0.10% | -8% | +8% | -2% | -3% | -10% | +4% | -5% | 32 | 39% | – |
| Pair | ICT model + EMA trend | +0.01% | +2% | -6% | +5% | +0% | -7% | +2% | -2% | 5 | 36% | – |
| Pair | FVG + break of structure | +0.48% | -0% | +9% | +4% | +14% | -15% | +8% | -4% | 39 | 41% | – |
| Pair | Sweep + break of structure | -0.02% | -5% | +5% | -0% | -0% | -7% | +4% | -3% | 20 | 40% | – |
| Pair | EMA trend + RSI2 pullback | +0.23% | -5% | +12% | -1% | +6% | -21% | +11% | -4% | 28 | 23% | – |
| Pair | Breakout + Supertrend agree | +0.31% | -1% | +4% | +6% | +9% | -12% | +9% | -2% | 16 | 33% | – |
| Pair | EMA + MACD agree | +0.12% | +2% | +5% | -4% | +3% | -11% | +7% | -5% | 52 | 36% | – |
| Pair | Vote 3 of 5 trend rules | +0.46% | -2% | +12% | +3% | +13% | -12% | +7% | -4% | 31 | 29% | – |
| Pair | Sweep entry + trend exit | +0.47% | -7% | +27% | -4% | +13% | -33% | +16% | -5% | 23 | 17% | – |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | +0.13% | -0% | +2% | +2% | +4% | -15% | +4% | -2% | – | – | – |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | -1.21% | -12% | -10% | -9% | -28% | -29% | +6% | -8% | – | – | – |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | +0.07% | +2% | -2% | +2% | +2% | -14% | +4% | -3% | – | – | – |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | -0.03% | -2% | +2% | -1% | -1% | -15% | +3% | -2% | – | – | – |
| Side by side | Breakout 55/20 beside Order block (half risk each) | -0.17% | -7% | +4% | -1% | -4% | -10% | +5% | -3% | – | – | – |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | +0.27% | -7% | +18% | -2% | +7% | -10% | +6% | -3% | – | – | – |
|  | (just holding) | +1.14% | -7% | +142% | -40% | +35% | -67% | – | – | – | – | – |

### NIFTY, 1H chart, from March 2024

| Group | Strategy | Average month | 2024 | 2025 | 2026 | Total | Worst drop | Best month | Worst month | Trades a year | Wins | Average month 2018 to 2021 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +0.19% | -0% | +1% | +6% | +7% | -30% | +15% | -11% | 22 | 26% | – |
| Quant | Breakout 55/20 | +0.07% | +5% | -4% | +2% | +2% | -19% | +13% | -5% | 20 | 31% | – |
| Quant | Momentum 180 | -0.35% | -9% | +4% | -6% | -11% | -24% | +13% | -9% | 29 | 28% | – |
| Quant | RSI2 dip buying | -1.10% | -12% | -16% | -7% | -31% | -32% | +1% | -5% | 77 | 48% | – |
| Quant | Bollinger fade | -0.76% | -6% | -12% | -7% | -23% | -26% | +5% | -4% | 58 | 57% | – |
| Popular | Supertrend | +0.27% | -3% | +8% | +5% | +10% | -22% | +11% | -5% | 39 | 32% | – |
| Popular | MACD cross | +0.69% | +8% | +31% | -10% | +26% | -18% | +9% | -6% | 81 | 39% | – |
| Popular | Golden cross 50/200 | -0.55% | -8% | -13% | +3% | -17% | -30% | +13% | -9% | 10 | 11% | – |
| Popular | Ichimoku cloud | +0.34% | +8% | +10% | -6% | +12% | -26% | +12% | -5% | 51 | 29% | – |
| Popular | Turtle 20/10 | -0.21% | -4% | -0% | -3% | -7% | -29% | +10% | -8% | 40 | 34% | – |
| Smart money | FVG | -1.03% | -14% | -9% | -9% | -29% | -35% | +14% | -11% | 79 | 34% | – |
| Smart money | Order block | -2.24% | -21% | -27% | -20% | -54% | -55% | +7% | -11% | 69 | 27% | – |
| Smart money | Liquidity sweep | -6.02% | -47% | -69% | -24% | -88% | -89% | +6% | -26% | 171 | 33% | – |
| Smart money | ICT sweep+shift+FVG | -0.15% | +1% | -1% | -5% | -5% | -14% | +5% | -5% | 16 | 33% | – |
| Smart money | Break of structure | -0.15% | -7% | +7% | -4% | -5% | -16% | +12% | -8% | 64 | 36% | – |
| Pair | FVG + EMA trend | -0.61% | -9% | -8% | -3% | -19% | -25% | +8% | -6% | 38 | 35% | – |
| Pair | Order block + EMA trend | -1.43% | -11% | -19% | -15% | -38% | -39% | +5% | -7% | 34 | 25% | – |
| Pair | Sweep + EMA trend | -1.26% | -6% | -23% | -10% | -35% | -39% | +7% | -9% | 38 | 31% | – |
| Pair | ICT model + EMA trend | -0.10% | +2% | -3% | -2% | -3% | -10% | +2% | -2% | 7 | 33% | – |
| Pair | FVG + break of structure | -1.64% | -16% | -21% | -13% | -43% | -45% | +6% | -11% | 67 | 29% | – |
| Pair | Sweep + break of structure | -0.72% | -6% | -16% | -0% | -22% | -26% | +3% | -6% | 16 | 24% | – |
| Pair | EMA trend + RSI2 pullback | -0.79% | -10% | -11% | -5% | -23% | -34% | +15% | -6% | 32 | 24% | – |
| Pair | Breakout + Supertrend agree | +0.17% | +5% | -3% | +4% | +6% | -14% | +10% | -4% | 22 | 30% | – |
| Pair | EMA + MACD agree | +0.55% | +6% | +14% | -0% | +20% | -17% | +7% | -8% | 53 | 41% | – |
| Pair | Vote 3 of 5 trend rules | +0.44% | +4% | +5% | +6% | +16% | -20% | +14% | -9% | 41 | 32% | – |
| Pair | Sweep entry + trend exit | -2.27% | -5% | -37% | -23% | -54% | -57% | +16% | -20% | 30 | 14% | – |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | -0.43% | -6% | -8% | -0% | -14% | -26% | +8% | -6% | – | – | – |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | -4.39% | -40% | -57% | -15% | -78% | -80% | +8% | -16% | – | – | – |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | +0.05% | +0% | -0% | +1% | +2% | -18% | +8% | -5% | – | – | – |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | -0.25% | -3% | -5% | -0% | -8% | -21% | +7% | -4% | – | – | – |
| Side by side | Breakout 55/20 beside Order block (half risk each) | -1.26% | -11% | -20% | -8% | -35% | -39% | +5% | -10% | – | – | – |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | -0.75% | -7% | -14% | -4% | -23% | -31% | +8% | -8% | – | – | – |
|  | (just holding) | +0.38% | +7% | +10% | -3% | +14% | -17% | – | – | – | – | – |

### BTC, 1D chart, from January 2022

| Group | Strategy | Average month | 2022 | 2023 | 2024 | 2025 | 2026 | Total | Worst drop | Best month | Worst month | Trades a year | Wins | Average month 2018 to 2021 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +0.35% | +1% | +13% | +3% | -1% | +6% | +23% | -17% | +12% | -6% | 7 | 26% | +0.81% |
| Quant | Breakout 55/20 | +0.19% | +1% | +3% | +5% | -2% | +4% | +12% | -7% | +6% | -3% | 6 | 34% | +0.68% |
| Quant | Momentum 180 | +0.59% | +8% | +7% | +12% | +1% | +8% | +42% | -12% | +12% | -6% | 5 | 35% | +0.36% |
| Quant | RSI2 dip buying | +0.07% | +4% | +0% | +0% | -1% | +1% | +5% | -3% | +1% | -1% | 17 | 69% | -0.06% |
| Quant | Bollinger fade | +0.06% | -0% | +1% | +1% | +3% | -1% | +3% | -3% | +1% | -1% | 15 | 66% | -0.15% |
| Popular | Supertrend | +0.11% | -1% | +1% | +5% | -3% | +5% | +7% | -10% | +6% | -3% | 9 | 24% | +0.94% |
| Popular | MACD cross | +0.30% | -1% | +9% | +6% | -5% | +9% | +20% | -7% | +8% | -3% | 21 | 34% | +0.62% |
| Popular | Golden cross 50/200 | +0.09% | -1% | +1% | +10% | -5% | +1% | +6% | -9% | +9% | -5% | 3 | 23% | +0.47% |
| Popular | Ichimoku cloud | +0.29% | +1% | +7% | +5% | -3% | +8% | +19% | -9% | +6% | -3% | 14 | 24% | +1.15% |
| Popular | Turtle 20/10 | +0.36% | +1% | +8% | +5% | -1% | +10% | +24% | -9% | +8% | -3% | 9 | 39% | +1.32% |
| Popular | Turn of the month | -0.02% | +0% | +2% | +0% | -1% | -2% | -1% | -6% | +2% | -1% | 12 | 49% | +0.16% |
| Smart money | FVG | -0.36% | -9% | +0% | -2% | -4% | -6% | -19% | -21% | +2% | -3% | 14 | 25% | -0.22% |
| Smart money | Order block | +0.02% | -0% | -2% | +7% | -6% | +4% | +1% | -14% | +6% | -3% | 14 | 36% | -0.20% |
| Smart money | Liquidity sweep | -0.48% | -2% | -6% | -6% | +2% | -15% | -25% | -28% | +4% | -5% | 33 | 30% | -0.52% |
| Smart money | ICT sweep+shift+FVG | -0.10% | +4% | -2% | -3% | -4% | -1% | -6% | -9% | +2% | -2% | 3 | 21% | +0.00% |
| Smart money | Break of structure | +0.31% | +1% | +9% | +4% | -6% | +12% | +20% | -9% | +7% | -3% | 12 | 36% | +0.95% |
| Pair | FVG + EMA trend | -0.19% | -1% | +0% | -4% | -2% | -4% | -11% | -13% | +2% | -2% | 9 | 27% | -0.06% |
| Pair | Order block + EMA trend | +0.01% | +1% | +0% | -0% | -2% | +1% | +1% | -5% | +4% | -2% | 8 | 36% | -0.14% |
| Pair | Sweep + EMA trend | -0.05% | +4% | -1% | -3% | +4% | -7% | -3% | -12% | +4% | -3% | 12 | 34% | -0.14% |
| Pair | ICT model + EMA trend | -0.05% | +4% | -2% | -1% | -4% | -0% | -3% | -6% | +2% | -2% | 2 | 27% | -0.04% |
| Pair | FVG + break of structure | -0.39% | -6% | +0% | -5% | -5% | -7% | -21% | -22% | +2% | -3% | 13 | 23% | -0.19% |
| Pair | Sweep + break of structure | +0.09% | +2% | +4% | +3% | -2% | -1% | +6% | -6% | +4% | -3% | 3 | 47% | -0.03% |
| Pair | EMA trend + RSI2 pullback | +0.20% | -0% | +8% | +12% | -2% | -4% | +13% | -13% | +12% | -6% | 7 | 25% | +0.38% |
| Pair | Breakout + Supertrend agree | +0.22% | +1% | +4% | +7% | -2% | +4% | +14% | -7% | +6% | -3% | 6 | 33% | +0.41% |
| Pair | EMA + MACD agree | +0.17% | -1% | +5% | +3% | -2% | +6% | +10% | -6% | +4% | -2% | 15 | 35% | +0.66% |
| Pair | Vote 3 of 5 trend rules | +0.23% | +1% | +6% | +2% | -3% | +8% | +15% | -10% | +6% | -3% | 11 | 25% | +0.92% |
| Pair | Sweep entry + trend exit | +0.59% | +14% | +4% | +30% | +5% | -11% | +42% | -14% | +20% | -7% | 6 | 23% | -0.26% |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | +0.22% | +2% | +7% | +2% | -1% | +4% | +14% | -10% | +6% | -3% | – | – | +0.42% |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | -0.05% | -1% | +4% | -1% | +0% | -5% | -3% | -16% | +6% | -4% | – | – | +0.20% |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | +0.13% | +2% | +6% | +1% | -2% | +2% | +8% | -11% | +6% | -4% | – | – | +0.46% |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | +0.21% | +0% | +7% | +2% | +1% | +2% | +14% | -8% | +6% | -3% | – | – | +0.38% |
| Side by side | Breakout 55/20 beside Order block (half risk each) | +0.11% | +0% | +0% | +6% | -4% | +4% | +7% | -9% | +5% | -3% | – | – | +0.27% |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | +0.03% | +2% | -0% | +1% | +1% | -1% | +2% | -9% | +3% | -2% | – | – | +0.43% |
|  | (just holding) | +0.05% | -65% | +156% | +121% | -6% | -44% | +3% | -67% | – | – | – | – | – |

### ETH, 1D chart, from January 2022

| Group | Strategy | Average month | 2022 | 2023 | 2024 | 2025 | 2026 | Total | Worst drop | Best month | Worst month | Trades a year | Wins | Average month 2018 to 2021 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +0.22% | -2% | +5% | +3% | +0% | +7% | +14% | -13% | +9% | -6% | 7 | 41% | +0.80% |
| Quant | Breakout 55/20 | +0.35% | -1% | +4% | +9% | +7% | +3% | +23% | -9% | +10% | -3% | 5 | 56% | +0.86% |
| Quant | Momentum 180 | -0.12% | +5% | +1% | -4% | -6% | -2% | -7% | -24% | +9% | -8% | 13 | 28% | +1.59% |
| Quant | RSI2 dip buying | -0.06% | -1% | -1% | -3% | +2% | -1% | -3% | -5% | +1% | -1% | 16 | 63% | +0.01% |
| Quant | Bollinger fade | -0.15% | -3% | -0% | -1% | -1% | -4% | -9% | -9% | +2% | -1% | 12 | 53% | -0.14% |
| Popular | Supertrend | +0.32% | +4% | +2% | -2% | +5% | +10% | +21% | -10% | +4% | -3% | 8 | 49% | +0.72% |
| Popular | MACD cross | +0.25% | +3% | +4% | +3% | -2% | +7% | +16% | -8% | +5% | -4% | 22 | 37% | +0.56% |
| Popular | Golden cross 50/200 | +0.05% | +5% | -1% | -1% | +0% | -1% | +3% | -12% | +7% | -4% | 3 | 31% | +1.27% |
| Popular | Ichimoku cloud | +0.31% | +0% | +5% | -0% | +7% | +7% | +21% | -8% | +5% | -2% | 12 | 34% | +0.88% |
| Popular | Turtle 20/10 | +0.19% | -0% | +2% | +3% | +2% | +5% | +12% | -9% | +4% | -3% | 10 | 42% | +0.84% |
| Popular | Turn of the month | -0.04% | +1% | +2% | -2% | -2% | -2% | -3% | -6% | +1% | -2% | 12 | 46% | +0.27% |
| Smart money | FVG | +0.05% | +7% | -7% | -0% | +5% | -1% | +3% | -11% | +3% | -3% | 14 | 36% | +0.19% |
| Smart money | Order block | -0.27% | +1% | -9% | -0% | -8% | +2% | -15% | -22% | +5% | -3% | 15 | 27% | +0.01% |
| Smart money | Liquidity sweep | -0.29% | +6% | -0% | -4% | -5% | -12% | -16% | -27% | +4% | -5% | 34 | 32% | -0.44% |
| Smart money | ICT sweep+shift+FVG | -0.12% | -1% | -2% | +1% | -3% | -2% | -7% | -8% | +3% | -2% | 4 | 21% | +0.21% |
| Smart money | Break of structure | +0.32% | +5% | +1% | +13% | -1% | +2% | +21% | -8% | +8% | -3% | 13 | 38% | +0.86% |
| Pair | FVG + EMA trend | -0.07% | -5% | -3% | +3% | +1% | +1% | -4% | -11% | +3% | -3% | 9 | 32% | +0.25% |
| Pair | Order block + EMA trend | -0.24% | -2% | -5% | -6% | -0% | -1% | -13% | -19% | +2% | -3% | 8 | 24% | -0.06% |
| Pair | Sweep + EMA trend | -0.31% | -3% | -8% | -3% | -0% | -4% | -17% | -18% | +2% | -3% | 11 | 25% | +0.03% |
| Pair | ICT model + EMA trend | -0.03% | -3% | +1% | +1% | +1% | -1% | -2% | -6% | +3% | -1% | 2 | 30% | +0.14% |
| Pair | FVG + break of structure | +0.08% | +7% | -2% | +2% | -0% | -1% | +5% | -8% | +4% | -3% | 12 | 37% | +0.02% |
| Pair | Sweep + break of structure | -0.05% | -1% | -4% | +2% | +1% | -0% | -3% | -7% | +2% | -2% | 3 | 29% | -0.05% |
| Pair | EMA trend + RSI2 pullback | -0.03% | -3% | -1% | +1% | +2% | -1% | -2% | -11% | +6% | -4% | 8 | 26% | +1.04% |
| Pair | Breakout + Supertrend agree | +0.30% | -2% | +5% | +3% | +7% | +6% | +20% | -6% | +4% | -2% | 5 | 63% | +0.57% |
| Pair | EMA + MACD agree | +0.17% | +0% | +1% | +2% | +0% | +7% | +11% | -7% | +5% | -4% | 15 | 39% | +0.61% |
| Pair | Vote 3 of 5 trend rules | +0.21% | +2% | +2% | +2% | +2% | +5% | +13% | -14% | +10% | -4% | 11 | 37% | +0.99% |
| Pair | Sweep entry + trend exit | -0.16% | -7% | -2% | -1% | +12% | -11% | -9% | -19% | +10% | -6% | 8 | 12% | +0.56% |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | +0.08% | -2% | +2% | +0% | +1% | +3% | +5% | -8% | +5% | -3% | – | – | +0.45% |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | -0.02% | +2% | +3% | -1% | -2% | -3% | -1% | -12% | +3% | -4% | – | – | +0.23% |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | +0.05% | -1% | +1% | +2% | -2% | +2% | +3% | -9% | +6% | -3% | – | – | +0.55% |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | +0.04% | -2% | +3% | +1% | -0% | +1% | +2% | -8% | +4% | -3% | – | – | +0.38% |
| Side by side | Breakout 55/20 beside Order block (half risk each) | +0.05% | +0% | -3% | +4% | -1% | +2% | +3% | -9% | +5% | -2% | – | – | +0.47% |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | +0.01% | +1% | -3% | -2% | +2% | +3% | +1% | -8% | +2% | -2% | – | – | +0.39% |
|  | (just holding) | -1.46% | -68% | +91% | +46% | -11% | -47% | -59% | -74% | – | – | – | – | – |

### GOLD, 1D chart, from January 2022

| Group | Strategy | Average month | 2022 | 2023 | 2024 | 2025 | 2026 | Total | Worst drop | Best month | Worst month | Trades a year | Wins | Average month 2018 to 2021 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +0.27% | -1% | -4% | +0% | +20% | +2% | +17% | -10% | +5% | -8% | 2 | 25% | -0.06% |
| Quant | Breakout 55/20 | +0.30% | -1% | -4% | +9% | +13% | +3% | +19% | -8% | +4% | -5% | 3 | 36% | +0.03% |
| Quant | Momentum 180 | +0.37% | -5% | -2% | +8% | +27% | -2% | +25% | -17% | +6% | -8% | 7 | 40% | +0.24% |
| Quant | RSI2 dip buying | -0.03% | -1% | -2% | -1% | +2% | +0% | -2% | -5% | +1% | -1% | 8 | 56% | -0.01% |
| Quant | Bollinger fade | -0.21% | -4% | -1% | +2% | -4% | -5% | -12% | -12% | +2% | -1% | 7 | 43% | -0.07% |
| Popular | Supertrend | +0.12% | -4% | -0% | +3% | +2% | +7% | +7% | -6% | +3% | -2% | 5 | 44% | +0.08% |
| Popular | MACD cross | +0.12% | -1% | +3% | -0% | +9% | -2% | +8% | -6% | +4% | -2% | 14 | 37% | -0.15% |
| Popular | Golden cross 50/200 | -0.09% | -3% | -5% | +0% | +0% | +3% | -5% | -12% | +1% | -2% | 3 | 21% | +0.35% |
| Popular | Ichimoku cloud | +0.28% | -1% | -2% | +4% | +10% | +5% | +18% | -6% | +4% | -2% | 7 | 47% | +0.17% |
| Popular | Turtle 20/10 | +0.13% | +2% | -2% | +2% | +0% | +6% | +8% | -8% | +3% | -2% | 5 | 40% | +0.20% |
| Popular | Turn of the month | +0.07% | -1% | -0% | +3% | +4% | -2% | +4% | -4% | +2% | -1% | 12 | 51% | -0.08% |
| Smart money | FVG | -0.02% | +6% | -4% | -8% | +5% | +1% | -1% | -14% | +5% | -4% | 12 | 36% | -0.16% |
| Smart money | Order block | -0.35% | -4% | -9% | -4% | -2% | -1% | -19% | -20% | +4% | -3% | 11 | 25% | -0.23% |
| Smart money | Liquidity sweep | -0.67% | -11% | -8% | -5% | -8% | -6% | -33% | -35% | +2% | -5% | 26 | 28% | -0.15% |
| Smart money | ICT sweep+shift+FVG | +0.04% | +3% | +0% | -0% | +1% | -2% | +3% | -4% | +2% | -1% | 3 | 40% | -0.02% |
| Smart money | Break of structure | +0.04% | -1% | -5% | +0% | +2% | +5% | +2% | -8% | +3% | -2% | 7 | 25% | +0.08% |
| Pair | FVG + EMA trend | +0.27% | +4% | +1% | +2% | +8% | +2% | +17% | -5% | +5% | -3% | 10 | 47% | +0.01% |
| Pair | Order block + EMA trend | -0.03% | +3% | -5% | -0% | +2% | -1% | -2% | -8% | +3% | -2% | 7 | 35% | -0.33% |
| Pair | Sweep + EMA trend | -0.04% | +4% | -10% | +10% | +2% | -7% | -2% | -11% | +4% | -7% | 7 | 37% | +0.05% |
| Pair | ICT model + EMA trend | +0.13% | +4% | +1% | +2% | +2% | +0% | +8% | -2% | +2% | -1% | 1 | 83% | -0.06% |
| Pair | FVG + break of structure | +0.23% | +9% | +2% | -2% | +5% | +1% | +15% | -7% | +5% | -3% | 11 | 45% | +0.08% |
| Pair | Sweep + break of structure | -0.02% | +3% | -10% | +4% | +0% | +2% | -1% | -10% | +2% | -7% | 5 | 38% | -0.04% |
| Pair | EMA trend + RSI2 pullback | +0.36% | +1% | -1% | +9% | +15% | -0% | +24% | -9% | +5% | -7% | 3 | 36% | +0.04% |
| Pair | Breakout + Supertrend agree | +0.14% | -2% | -3% | +3% | +7% | +3% | +9% | -7% | +4% | -2% | 4 | 40% | +0.08% |
| Pair | EMA + MACD agree | +0.12% | +1% | -0% | -0% | +8% | -0% | +8% | -6% | +4% | -2% | 10 | 37% | -0.12% |
| Pair | Vote 3 of 5 trend rules | +0.23% | +0% | -1% | +7% | +5% | +3% | +14% | -7% | +3% | -3% | 5 | 37% | -0.01% |
| Pair | Sweep entry + trend exit | +0.73% | +10% | -11% | +56% | +8% | -6% | +54% | -24% | +17% | -7% | 5 | 17% | -0.23% |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | +0.13% | -1% | -3% | -0% | +11% | +2% | +8% | -6% | +3% | -5% | – | – | -0.03% |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | -0.18% | -6% | -6% | -3% | +6% | -2% | -10% | -15% | +3% | -5% | – | – | -0.10% |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | +0.16% | +1% | -2% | -0% | +11% | +0% | +10% | -6% | +3% | -4% | – | – | -0.03% |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | +0.04% | -2% | -2% | +1% | +8% | -1% | +2% | -7% | +3% | -5% | – | – | -0.06% |
| Side by side | Breakout 55/20 beside Order block (half risk each) | -0.02% | -2% | -7% | +2% | +5% | +1% | -1% | -10% | +3% | -3% | – | – | -0.11% |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | +0.04% | +0% | -5% | +6% | +2% | -0% | +3% | -7% | +2% | -4% | – | – | +0.07% |
|  | (just holding) | +1.19% | +1% | +13% | +27% | +64% | -16% | +103% | -34% | – | – | – | – | – |

### SILVER, 1D chart, from January 2022

| Group | Strategy | Average month | 2022 | 2023 | 2024 | 2025 | 2026 | Total | Worst drop | Best month | Worst month | Trades a year | Wins | Average month 2018 to 2021 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +0.17% | +1% | -10% | +1% | +21% | +0% | +10% | -25% | +8% | -12% | 7 | 17% | -0.08% |
| Quant | Breakout 55/20 | +0.31% | +2% | -7% | +2% | +19% | +5% | +21% | -21% | +8% | -11% | 4 | 24% | +0.00% |
| Quant | Momentum 180 | +0.23% | -5% | -4% | +3% | +21% | +1% | +15% | -23% | +7% | -8% | 6 | 30% | -0.17% |
| Quant | RSI2 dip buying | -0.10% | -3% | -3% | -0% | +0% | +1% | -6% | -8% | +1% | -1% | 10 | 48% | -0.09% |
| Quant | Bollinger fade | +0.11% | -0% | +6% | +1% | +0% | -0% | +7% | -3% | +2% | -1% | 8 | 60% | +0.03% |
| Popular | Supertrend | -0.09% | +2% | -10% | -3% | +5% | +2% | -5% | -19% | +5% | -4% | 9 | 33% | +0.27% |
| Popular | MACD cross | -0.06% | -4% | -7% | -1% | +13% | -2% | -4% | -17% | +5% | -4% | 16 | 32% | -0.15% |
| Popular | Golden cross 50/200 | +0.29% | -5% | -4% | +1% | +54% | -16% | +19% | -40% | +14% | -14% | 3 | 19% | -0.05% |
| Popular | Ichimoku cloud | +0.00% | +0% | -10% | +0% | +7% | +4% | +0% | -17% | +5% | -3% | 10 | 29% | +0.04% |
| Popular | Turtle 20/10 | -0.06% | +1% | -9% | -6% | +7% | +4% | -3% | -20% | +5% | -3% | 8 | 22% | +0.09% |
| Popular | Turn of the month | +0.02% | +0% | -4% | -2% | +7% | -0% | +1% | -6% | +2% | -2% | 12 | 49% | -0.14% |
| Smart money | FVG | -0.18% | +1% | -7% | +1% | -9% | +4% | -10% | -21% | +3% | -9% | 15 | 34% | -0.22% |
| Smart money | Order block | -0.73% | -10% | -13% | -7% | -7% | -4% | -36% | -36% | +3% | -6% | 13 | 26% | -0.28% |
| Smart money | Liquidity sweep | -0.00% | -7% | +4% | +2% | -1% | +1% | -0% | -12% | +4% | -4% | 16 | 38% | -0.14% |
| Smart money | ICT sweep+shift+FVG | +0.06% | -2% | +2% | +3% | +2% | -2% | +3% | -4% | +2% | -1% | 2 | 50% | -0.00% |
| Smart money | Break of structure | -0.12% | -5% | -5% | -8% | +5% | +6% | -7% | -20% | +4% | -4% | 11 | 28% | -0.23% |
| Pair | FVG + EMA trend | -0.08% | -4% | -5% | -3% | +6% | +2% | -5% | -17% | +4% | -4% | 14 | 37% | -0.08% |
| Pair | Order block + EMA trend | -0.14% | +1% | -7% | -2% | +1% | -1% | -8% | -21% | +6% | -3% | 7 | 24% | -0.42% |
| Pair | Sweep + EMA trend | -0.04% | -4% | +1% | +1% | +2% | -3% | -2% | -6% | +3% | -2% | 3 | 35% | -0.10% |
| Pair | ICT model + EMA trend | -0.03% | -3% | +0% | +0% | +2% | -1% | -2% | -4% | +2% | -1% | 1 | 29% | -0.05% |
| Pair | FVG + break of structure | -0.27% | -7% | -9% | +1% | -9% | +11% | -15% | -29% | +5% | -10% | 16 | 34% | -0.35% |
| Pair | Sweep + break of structure | +0.01% | -1% | -1% | +2% | -1% | +2% | +1% | -3% | +3% | -2% | 2 | 38% | -0.08% |
| Pair | EMA trend + RSI2 pullback | +0.18% | -2% | -9% | +2% | +25% | -3% | +11% | -25% | +9% | -14% | 8 | 29% | -0.30% |
| Pair | Breakout + Supertrend agree | -0.01% | +1% | -7% | -1% | +3% | +3% | -1% | -14% | +5% | -2% | 6 | 29% | +0.22% |
| Pair | EMA + MACD agree | -0.02% | -3% | -8% | -3% | +11% | +3% | -1% | -20% | +5% | -3% | 13 | 30% | -0.12% |
| Pair | Vote 3 of 5 trend rules | +0.19% | +0% | -11% | +1% | +20% | +4% | +12% | -22% | +8% | -11% | 9 | 27% | +0.06% |
| Pair | Sweep entry + trend exit | -0.22% | -4% | -4% | +2% | +1% | -7% | -12% | -16% | +10% | -11% | 3 | 21% | -0.06% |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | +0.05% | -1% | -7% | +0% | +11% | +0% | +3% | -15% | +4% | -7% | – | – | -0.08% |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | +0.10% | -3% | -3% | +1% | +11% | +1% | +6% | -13% | +6% | -8% | – | – | -0.10% |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | +0.12% | -0% | -4% | +2% | +12% | -1% | +8% | -16% | +5% | -8% | – | – | -0.04% |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | +0.15% | +1% | -3% | +1% | +11% | -0% | +9% | -15% | +4% | -7% | – | – | -0.02% |
| Side by side | Breakout 55/20 beside Order block (half risk each) | -0.19% | -4% | -10% | -3% | +6% | +1% | -11% | -24% | +5% | -7% | – | – | -0.13% |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | -0.06% | -1% | -5% | -1% | +3% | -0% | -4% | -10% | +3% | -2% | – | – | +0.09% |
|  | (just holding) | +1.05% | +5% | -0% | +21% | +142% | -40% | +86% | -65% | – | – | – | – | – |

### NIFTY, 1D chart, from January 2022

| Group | Strategy | Average month | 2022 | 2023 | 2024 | 2025 | 2026 | Total | Worst drop | Best month | Worst month | Trades a year | Wins | Average month 2018 to 2021 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Quant | EMA 20/50 | +0.09% | -0% | +6% | +4% | -2% | -1% | +5% | -10% | +5% | -4% | 4 | 33% | -0.08% |
| Quant | Breakout 55/20 | -0.09% | -4% | +4% | -4% | +0% | -2% | -5% | -8% | +4% | -3% | 4 | 29% | +0.16% |
| Quant | Momentum 180 | -0.25% | -4% | -1% | +0% | -2% | -8% | -14% | -15% | +2% | -3% | 5 | 17% | +0.11% |
| Quant | RSI2 dip buying | -0.06% | -3% | -1% | +1% | -0% | -1% | -4% | -4% | +1% | -1% | 12 | 53% | -0.03% |
| Quant | Bollinger fade | +0.11% | -1% | -3% | +5% | +7% | -2% | +7% | -5% | +2% | -1% | 8 | 71% | +0.01% |
| Popular | Supertrend | -0.04% | +1% | +8% | -5% | -3% | -3% | -2% | -13% | +5% | -4% | 9 | 37% | +0.23% |
| Popular | MACD cross | +0.10% | +4% | +6% | -7% | -3% | +8% | +6% | -13% | +6% | -4% | 13 | 34% | +0.07% |
| Popular | Golden cross 50/200 | +0.03% | -0% | +8% | +2% | -1% | -6% | +2% | -14% | +5% | -5% | 2 | 55% | -0.30% |
| Popular | Ichimoku cloud | -0.04% | -1% | +8% | -5% | -2% | -2% | -3% | -11% | +5% | -3% | 9 | 35% | +0.24% |
| Popular | Turtle 20/10 | -0.16% | -0% | +8% | -8% | -7% | -1% | -9% | -20% | +5% | -5% | 8 | 29% | +0.13% |
| Popular | Turn of the month | +0.09% | +1% | +6% | -0% | -1% | -0% | +6% | -5% | +2% | -1% | 12 | 54% | +0.04% |
| Smart money | FVG | -0.03% | +5% | +4% | -4% | -3% | -4% | -2% | -16% | +6% | -3% | 17 | 34% | -0.24% |
| Smart money | Order block | -0.07% | +4% | -1% | -4% | -11% | +8% | -4% | -18% | +16% | -4% | 12 | 30% | -0.24% |
| Smart money | Liquidity sweep | -0.05% | +12% | -9% | -3% | +9% | -10% | -3% | -19% | +5% | -6% | 30 | 39% | -0.48% |
| Smart money | ICT sweep+shift+FVG | -0.18% | -4% | -1% | -3% | -2% | -1% | -10% | -12% | +1% | -2% | 3 | 12% | +0.38% |
| Smart money | Break of structure | -0.18% | -2% | +2% | -7% | -6% | +2% | -10% | -15% | +5% | -3% | 10 | 27% | +0.07% |
| Pair | FVG + EMA trend | +0.00% | +3% | +4% | -3% | -2% | -3% | +0% | -9% | +5% | -2% | 10 | 37% | -0.01% |
| Pair | Order block + EMA trend | -0.19% | +1% | +1% | -3% | -6% | -4% | -11% | -18% | +3% | -2% | 7 | 28% | -0.15% |
| Pair | Sweep + EMA trend | +0.10% | +8% | -0% | +8% | +2% | -11% | +6% | -13% | +3% | -3% | 6 | 48% | +0.03% |
| Pair | ICT model + EMA trend | -0.07% | +1% | -1% | -1% | -1% | -1% | -4% | -6% | +2% | -2% | 1 | 17% | +0.11% |
| Pair | FVG + break of structure | -0.04% | +7% | +6% | -9% | -7% | +2% | -2% | -18% | +5% | -3% | 15 | 34% | -0.26% |
| Pair | Sweep + break of structure | -0.24% | -0% | -0% | -4% | -4% | -7% | -14% | -16% | +2% | -4% | 5 | 23% | -0.05% |
| Pair | EMA trend + RSI2 pullback | -0.20% | -3% | -0% | -3% | +1% | -6% | -11% | -12% | +3% | -3% | 5 | 28% | +0.19% |
| Pair | Breakout + Supertrend agree | -0.07% | -4% | +5% | -5% | +0% | +0% | -4% | -8% | +4% | -3% | 5 | 33% | +0.32% |
| Pair | EMA + MACD agree | +0.05% | +1% | +7% | -6% | -2% | +3% | +3% | -10% | +5% | -1% | 10 | 34% | +0.19% |
| Pair | Vote 3 of 5 trend rules | -0.02% | +0% | +8% | -5% | -2% | -2% | -1% | -12% | +5% | -3% | 7 | 37% | +0.05% |
| Pair | Sweep entry + trend exit | +0.16% | +0% | -11% | +39% | +0% | -11% | +10% | -30% | +26% | -16% | 4 | 23% | -0.03% |
| Side by side | EMA 20/50 beside RSI2 dip buying (half risk each) | +0.01% | -2% | +3% | +2% | -1% | -1% | +1% | -6% | +3% | -3% | – | – | -0.05% |
| Side by side | EMA 20/50 beside Liquidity sweep (half risk each) | +0.03% | +5% | -2% | +1% | +3% | -6% | +2% | -9% | +3% | -2% | – | – | -0.27% |
| Side by side | EMA 20/50 beside ICT sweep+shift+FVG (half risk each) | -0.04% | -2% | +3% | +1% | -2% | -1% | -3% | -6% | +2% | -2% | – | – | +0.16% |
| Side by side | EMA 20/50 beside Bollinger fade (half risk each) | +0.10% | -1% | +1% | +5% | +2% | -1% | +6% | -3% | +2% | -2% | – | – | -0.03% |
| Side by side | Breakout 55/20 beside Order block (half risk each) | -0.07% | +0% | +2% | -4% | -5% | +3% | -4% | -12% | +8% | -3% | – | – | -0.03% |
| Side by side | Supertrend beside Sweep + EMA trend (half risk each) | +0.03% | +5% | +4% | +1% | -1% | -7% | +2% | -10% | +2% | -2% | – | – | +0.13% |
|  | (just holding) | +0.61% | +3% | +20% | +9% | +11% | -3% | +43% | -16% | – | – | – | – | – |

## Did the smart money setups get a fair chance?

I reran them without fees, with other profit targets and on faster BTC charts.

**4H charts, 2022 to 2026, average result per trade in units of risk (R)**

| Setup | BTC with fees | BTC no fees | ETH with fees | ETH no fees | Gold with fees | Gold no fees |
|---|---:|---:|---:|---:|---:|---:|
| FVG | -0.02R | +0.05R | -0.03R | +0.02R | -0.09R | +0.02R |
| Order block | -0.18R | 0.00R | -0.19R | -0.06R | -0.21R | +0.01R |
| Liquidity sweep | -0.16R | +0.01R | -0.13R | 0.00R | -0.43R | -0.13R |
| ICT sweep+shift+FVG | +0.06R | +0.10R | +0.12R | +0.15R | +0.29R | +0.34R |
| FVG + EMA trend | +0.01R | +0.09R | +0.07R | +0.13R | +0.17R | +0.28R |
| Sweep + EMA trend | -0.06R | +0.12R | +0.03R | +0.17R | -0.39R | -0.12R |
| ICT model + EMA trend | +0.18R | +0.22R | +0.03R | +0.06R | +0.45R | +0.50R |

The ICT model is the only one with a positive result per trade, but it trades just 7 to 18 times a year (3 to 8 with the trend filter), so it made only about 0.1% to 0.2% a month. Changing the target to 1, 3 or 5 times the risk did not turn any losing setup into a steady winner.

**Faster BTC charts, January 2023 to December 2026, average month**

| Setup | 15m with fees | 15m no fees | 1H with fees | 1H no fees |
|---|---:|---:|---:|---:|
| FVG | lost the account | +0.03% | -2.22% | +0.79% |
| Order block | lost the account | -4.13% | lost the account | -0.56% |
| Liquidity sweep | lost the account | -2.75% | lost the account | +0.80% |
| ICT sweep+shift+FVG | -1.83% | +2.11% | -0.52% | -0.09% |
| FVG + EMA trend | lost the account | +1.96% | -1.86% | +0.23% |
| Sweep + EMA trend | lost the account | -1.33% | -5.55% | -0.36% |
| ICT model + EMA trend | -0.64% | +1.46% | -0.02% | +0.16% |
| EMA 20/50 (for comparison) | -6.56% | +6.44% | +0.74% | +2.11% |

On fast charts the stops are small, so the same fee is a large share of each trade's risk. That is why results fall apart there, for trend rules too.

## How much of this could be luck

- Of 238 results with more than 20 trades, **none** was clearly beyond luck by a standard test (t above 2), and 28 were clearly bad (t below -2). Five years is short for rules that depend on a few big winners.
- The 2018 to 2021 and 2022 to 2026 results were linked (0.7): what worked in one period tended to work in the other, and what failed kept failing.
- Trend rules on gold lost money on 4H charts in 2018 to 2021 (EMA 20/50: -0.76% a month), so gold's recent results depend on its strong run.
- The best-looking pairs and mixes were picked after seeing the results. Expect less in live trading.

## Tax

All figures are before tax. Crypto profit is taxed at 30% plus cess (31.2%), and whether losses on crypto futures can be set off is unsettled. MCX and Nifty futures profit is generally taxed as business income at your slab rate. Check with a CA.
