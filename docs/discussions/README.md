# Trading discussions

A record of one long chat with Claude, held from 24 to 27 December 2026 (India time). One file per topic. Each file has the questions, the final answer in simple words, the key tables, what was decided and the limits.

**The goal:** learn how trading really works, and build a low-cost system that makes small, gradual profits. No project code was changed during these discussions.

> Everything here is research and backtests on past prices. It is not a promise and not personal advice. Claude is not a licensed adviser. Results are before tax unless stated.

## The files

| # | File | In one line |
|---|---|---|
| 1 | [AI and models in trading](01-ai-and-models-in-trading.md) | Let AI design and review; let fixed, testable rules place the trades |
| 2 | [Old bot review: PyProphet](02-old-bot-review-pyprophet.md) | It lost money after fees on every market with enough data to test; do not reuse it |
| 3 | [Strategy basics](03-strategy-basics.md) | Trend following on 4-hour candles has the best evidence; skip FVG and order flow |
| 4 | [Combining strategies](04-combining-strategies.md) | Voting helps only among similar rules, and has no clear edge on BTC |
| 5 | [Markets, tax and fees](05-markets-tax-and-fees.md) | Tax hurts BTC, not fees; NSE did well only with slow holding; gold is a useful addition |
| 6 | [Monthly return targets](06-monthly-return-targets.md) | Nothing made 5% a month reliably; about 1 to 3% before tax is what the tests showed |
| 7 | [EMA 20/50 and Breakout 55/20](07-ema-20-50-and-breakout-55-20.md) | How the two rules work, 2x and 5x results, tweaks, and the tentative choice |
| 8 | [Trading vs holding vs mutual funds](08-trading-vs-holding-vs-funds.md) | After tax, trading BTC tied with good funds over 5 years and led over 9 |
| 9 | [BTC cycles and category rotation](09-btc-cycles-and-category-rotation.md) | The BTC cycle pattern held 3 of 3 times but is shrinking; laggard sectors beat winners |
| 10 | [Size and sector patterns](10-size-and-sector-patterns.md) | Large and defensive on one side, small and cyclical on the other |

## The order of the discussions

The topics overlapped in the chat. This is the order in which the questions came up.

| Step | What was asked | File |
|---|---|---|
| 1 | Which AI can beat humans, and in which markets | [1](01-ai-and-models-in-trading.md) |
| 2 | Gemini or Claude against a trained model; books against fixed rules; which books | [1](01-ai-and-models-in-trading.md) |
| 3 | Review of the old PyProphet bot, and BTC against NSE/BSE | [2](02-old-bot-review-pyprophet.md), [5](05-markets-tax-and-fees.md) |
| 4 | Number based or chart based; why the 55/20 breakout; FVG and order flow | [3](03-strategy-basics.md) |
| 5 | Real trend trades; v3 against trend following; why buys only | [3](03-strategy-basics.md), [2](02-old-bot-review-pyprophet.md) |
| 6 | Price action; long-term BTC buying | [3](03-strategy-basics.md), [9](09-btc-cycles-and-category-rotation.md) |
| 7 | Average profit on $1,000 | [3](03-strategy-basics.md) |
| 8 | Backup strategies; voting 2 or 3 of 5 | [4](04-combining-strategies.md) |
| 9 | Why fixed rules against an AI that knows the books | [1](01-ai-and-models-in-trading.md) |
| 10 | Five rules, each on its own | [4](04-combining-strategies.md) |
| 11 | BTC against NSE after tax and fees | [5](05-markets-tax-and-fees.md) |
| 12 | Backtest accuracy; 5% a month; 5 to 10% a month | [6](06-monthly-return-targets.md) |
| 13 | The same rules on gold and silver | [5](05-markets-tax-and-fees.md) |
| 14 | Smart money and quant; five-market rerun; daily charts, blends and 5x | [6](06-monthly-return-targets.md) |
| 15 | The verdict and what to start with | [7](07-ema-20-50-and-breakout-55-20.md) |
| 16 | PyProphet on five markets | [2](02-old-bot-review-pyprophet.md) |
| 17 | How the two rules work; 2x and 5x; two rounds of entry and exit tweaks; recommendation | [7](07-ema-20-50-and-breakout-55-20.md) |
| 18 | Trading against holding and mutual funds | [8](08-trading-vs-holding-vs-funds.md) |
| 19 | BTC bear-to-bull cycles and fund category rotation | [9](09-btc-cycles-and-category-rotation.md) |
| 20 | Large, mid and small cap, and sector patterns | [10](10-size-and-sector-patterns.md) |

## Decisions so far

1. **If trend following is used, trade both buys and sells.**
2. **Run several strategies beside the Gemini bot in demo, with a separate score for each.** Not built yet.
3. **Do not merge everything.** Start with one or a few strategies.
4. **Tentative choice** ("maybe we will go with it"):
   - Main rule: EMA 20/50 on 4-hour charts, 1% risk per trade, BTC first and gold second.
   - Scored on paper beside it: Breakout 55/20 with early entry and an exit on a confirmed reversal.
5. **No tight trailing stops, early half-selling or faster exits.** The user wants earlier entries and longer runs.

## Open points

- **Tax on USDT futures in India is unsettled.** It could change the result a lot. Ask a chartered accountant before using real money.
- **The parallel scoring is not built.** The bot holds one BTC position at a time, so each strategy needs its own paper score or sub-account.
- **No live or demo trades have been compared with the backtests yet.** The Gemini bot has not been scored against these rules either.
- **The sell filter is not confirmed by the user.** All the main results sell only when price is below the 200-day average. That was Claude's suggestion.
- **Gold is uncertain.** The rule lost on gold in every year from 2018 to 2021. MCX rupee prices were not tested.
- **BTC cycle and sector rotation ideas are not chosen.** They were research only.
- **Longer sector links are unproven.** Three of the seven time spans had too little data for a luck check. See [file 10](10-size-and-sector-patterns.md).

## Result files in `docs/`

| File | What it holds |
|---|---|
| [strategy-test-results.md](../strategy-test-results.md) | 33 strategies and pairs on five markets, with yearly and monthly tables |
| [daily-chart-results.md](../daily-chart-results.md) | Daily charts, blends, weights and 5x leverage |
| [daily-chart-monthly-returns.csv](../daily-chart-monthly-returns.csv) | Every month for every market and strategy on daily charts |
| [missed-run-per-trade.csv](../missed-run-per-trade.csv) | How much of each move was missed, for all 894 trades |
| [category-yearly-returns.csv](../category-yearly-returns.csv) | Yearly return of each Indian sector, size and asset group |
| [sector-comovement.csv](../sector-comovement.csv) | How each pair of sectors moves together or apart |
| [yearly-leaders-by-group-and-size.csv](../yearly-leaders-by-group-and-size.csv) | Which sector family and company size led each year |

## Words used

- **R:** the amount of money risked on one trade.
- **ATR:** the average size of a candle. Used to set stops.
- **EMA:** an average price that gives more weight to recent candles.
- **4H, 1D:** 4-hour and daily candles.
- **Worst drop:** the largest fall of the account from its highest point.
- **FVG:** fair value gap, a "smart money" chart pattern.
- **Beyond luck:** strong enough that chance alone is an unlikely explanation.
