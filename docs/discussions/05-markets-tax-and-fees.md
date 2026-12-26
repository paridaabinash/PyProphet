# 5. Markets, tax and fees

BTC, Indian shares (NSE/BSE), gold or silver: which market leaves more after tax and fees?

**Short answer:** tax hurts BTC trading, not fees. Moving the same trading to NSE did worse. NSE did well only with slow holding. Gold is useful as an addition to BTC and ETH, not as a replacement. Silver adds little.

> Backtests on past prices, before tax unless stated. Not a promise, and not personal advice. Claude is not a licensed adviser. Ask a chartered accountant (CA) about tax before using real money.

## Questions covered

1. "...if we go with BTC here should I follow these strategies, or try new ones, or try NSE/BSE Indian stocks because of crypto fees/vulnerability and taxes?" (second half of the PyProphet question)
2. "Do you think, on this average profit, after tax and fees, trading BTC gives good enough profit in this economy? That's why I was talking about trading NSE or BSE, because of the profit to tax and fees ratio."
3. "What if I do the same thing on gold and silver? How much can I make?"

## 1. BTC or NSE/BSE: first look

| | BTC on Bybit | NSE/BSE shares | Nifty futures |
|---|---|---|---|
| Round-trip cost | 0.11% plus funding | [About 0.22% plus ₹15 per sale](https://zerodha.com/charges) | Low |
| Smallest trade | About $50 | One share | About ₹16.4 lakh |
| Profit from falls | Yes | Not overnight | Yes |
| Tax | **Unsettled** | [20% short-term; losses offset gains](https://groww.in/blog/how-traders-are-taxed-in-india) | Your slab rate |
| Main danger | Liquidation, exchange risk | Overnight gaps | [87.7% of individuals lost in FY26](https://www.businesstoday.in/personal-finance/story/87-7-of-fo-traders-lost-money-in-fy26-despite-sebi-curbs-why-retail-investors-keep-losing-567419-2026-11-14) |

- **Fees are not a reason to leave BTC.** Buying and selling shares costs more.
- **Tax could be.** On a daily BTC rule since 2022, +22R before tax becomes about +15R if losses count, but only +3R if every win is taxed and losses are ignored. R is the amount risked per trade.

## 2. Is BTC profit good enough after tax and fees?

**Not as income.** On $1,000 (about ₹93,000), the breakout rule since 2018 gave, per year on average:

| | Per year | Per month |
|---|---|---|
| Before tax, after fees | ₹19,400 | ₹1,600 |
| If tax applies to the **net** profit | ₹13,300 | ₹1,100 |
| If tax applies to **every win**, ignoring losses | ₹9,700 | ₹800 |

- Crypto is taxed at 30%, or 31.2% with cess, and losses cannot be set off. For futures like the ones the bot trades, [the treatment is not settled](https://www.caindelhiindia.com/blog/crypto-futures-taxation/).
- Fees were only about ₹1,000 a year, because the rule trades about 20 times a year.

**After tax and fees, side by side**

| Option | Growth per year since 2018 | Since 2022 | Worst drop |
|---|---|---|---|
| BTC breakout | 10.1% to 14.4% | 7.0% to 11.0% | about -22% |
| Same breakout on 45 large NSE stocks | -0.8% | -3.3% | -35% |
| 3 of 5 vote on those stocks | 11.2% | 8.9% | -32% |
| Buying the 5 strongest stocks monthly | about 7.7% | about 11.1% | -42% |
| **Holding a Nifty fund** | 11.3% | 8.7% | -36% |
| Holding Nifty, Next 50, gold and Nasdaq funds equally | 15.0% | 15.8% | -24% |
| Fixed deposit (30% tax slab) | about 4.4% at today's rates | | none |

- **NSE tax is much kinder.** 20% on shares sold within a year and 12.5% after that, with ₹1.25 lakh of long-term profit tax-free each year. Losses also reduce the tax.
- **Active NSE trading did not beat holding.** The vote only matched the Nifty fund.
- **NSE shares cannot be sold short overnight** without futures. One Nifty futures lot is about ₹16.4 lakh, too big for this account.
- **Account size matters more than the market.** Even 12% a year on ₹93,000 is only about ₹11,000.

For profit after tax, BTC trading roughly matched holding a Nifty fund, with more work. For learning, BTC is still useful: it is open all day, the bot already runs there, and demo costs nothing.

A fuller comparison with real mutual funds came later. See [Trading vs holding vs funds](08-trading-vs-holding-vs-funds.md).

## 3. The same rules on gold and silver

EMA 20/50 on 4-hour candles, 1% risk per trade, on ₹93,000:

| | Average month | On ₹93,000 | After 31.2% tax | Worst drop |
|---|---|---|---|---|
| **Gold** (since 2022) | 0.94% | ₹875 | ₹600 | -20% |
| **Silver** (since Oct 2024) | 0.27% | ₹250 | ₹170 | -23% |
| Gold + silver (since Oct 2024) | 1.02% | ₹950 | ₹650 | -39% |
| BTC + ETH (since 2022) | 1.99% | ₹1,850 | ₹1,270 | -20% |
| **BTC + ETH + gold** (since 2022) | **2.94%** | **₹2,730** | **₹1,880** | -23% |

**Why not gold alone**

- Its good results are recent. Since 2013 the same rules made only 0.15% a month. They lost money in most years from 2014 to 2021.
- It once went over 12 years without a new profit high.
- Simply holding gold did better: 1.19% a month since 2022, with a deeper drop of 34%.

**More risk does not fix it.** Gold at 3% risk made 2.4% a month since 2022, with a 48% drop. Since 2013 it made almost nothing and fell 82%.

**Where gold helps.** Gold and crypto results had almost no link from month to month. At 0.7% risk on all three, the BTC, ETH and gold mix made about 2.1% a month with a 17% worst drop.

**Contract sizes that fit ₹93,000**

| | One lot, before import duty | Lots at 1% risk |
|---|---|---|
| Gold Petal (1 g), MCX | about ₹10,900 | 5 |
| Silver 100 (100 g), MCX | about ₹12,700 | 2 |

- MCX profit is generally taxed as business income at the slab rate, and losses can reduce it.
- Bybit also lists gold and silver now, so the bot's exchange could trade them.

## What was decided

- No market was finally chosen in this part of the chat.
- The later tentative choice is BTC first, in demo, and gold second. See [EMA 20/50 and Breakout 55/20](07-ema-20-50-and-breakout-55-20.md).

## What changed later

- An earlier answer said silver was too big for this account, based on the 1 kg contract. That was wrong. MCX launched a 100-gram contract in June 2026.
- A fresh rebuild of the tests put BTC + ETH + gold at 3.18% a month instead of 2.94%, with the same 23% drop. See [Monthly return targets](06-monthly-return-targets.md).

## Limits of the evidence

- **Tax on USDT futures is unsettled.** The two BTC tax rows above show how much this matters.
- **Two sources disagree on gold + silver.** The answer in the chat says 1.02% a month with a 39% drop. The saved note says 1.10% with a 37% drop. The table uses the answer. Either way the two lose together.
- The four-fund mix was chosen knowing gold had soared. The NSE stock list may miss some failed companies.
- Gold and silver results use world prices, not MCX rupee prices.
- Real 4-hour silver prices cover only about two years.

---
[Index](README.md) · Previous: [Combining strategies](04-combining-strategies.md) · Next: [Monthly return targets](06-monthly-return-targets.md)
