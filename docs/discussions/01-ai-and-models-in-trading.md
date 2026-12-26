# 1. AI and models in trading

Can an AI trade better than a person, and should an AI or a fixed set of rules place the trades?

**Short answer:** Let AI help design, test and review. Let fixed rules place the trades. Fixed rules are not smarter. Their advantage is that you can test them before risking money.

> These are general findings, not personal advice. Claude is not a licensed adviser. Web sources were read on 24 and 25 December 2026.

## Questions covered

1. "What do you think, how and which kind of AI could beat humans in trading? And if AI could, is there a limitation to which kind of trading, like crypto/forex/stocks?"
2. "Is trading via Gemini or Claude-like models even worth it? Should I consider a model trained specifically for trading, with minimal cost? I'm not trying to build a firm. I'm just trying to gain knowledge, and with it create a system where small profitable trades happen and gradually make profit. I do not wish for a model that converts $1 to $10K. I want to follow how trading actually happens."
3. "What if I train the model with trading-related books, vs I make a bot on fixed strategies with the help of Claude? Which will work, which will not, and why?"
4. "Are there any trading books that have clear, instruction-based content as you showed in the above example?"
5. "Do the above listed trading books work on all kinds of trading? Crypto/forex/NSE/BSE stocks?"
6. "I still don't get why a fixed set of rules will work against an AI, let's say Claude/Gemini, who I give the context of all the technical trading books and strategies, where it will just follow specific instructions when required, calculating itself?"

## 1. Which AI beats humans?

AI already wins in some areas. It is mostly not the chatbot kind.

| Type | Beats humans? | Why |
|---|---|---|
| High-speed market making and arbitrage | Yes, clearly | Speed. Home setups cannot compete either |
| Statistical machine learning across many assets | Yes, at the best firms | Thousands of tiny edges, clean data, cheap execution |
| Chatbot models reading news and filings | Promising | They read far more than a person can |
| Chatbot models looking at a chart and calling long or short | Unproven | Public data, inconsistent answers, tend to overtrade |

- **Best case:** the Medallion fund made [about 66% a year before fees and 39% after](https://www.morningstar.com/columns/rekenthaler-report/medallion-fund-is-like-no-other) from 1988 to 2018, using statistical models.
- **Chatbots trading crypto:** in the 2025 Alpha Arena contest, [four of six models lost money](https://forklog.com/en/four-out-of-six-ai-models-suffer-losses-in-trading-tournament/). It lasted about two weeks, so luck played a big part.

**By market**

- **Crypto:** easiest to automate. The downsides are fees, funding, liquidations and sudden changes.
- **Forex:** hardest for small traders. Major pairs are very efficient.
- **Stocks:** the best fit for AI. There are thousands of companies to compare and a lot of text to read.

**For the current bot:** it is the unproven kind, a chatbot calling direction on BTC on 15-minute candles at 10x. With a 0.5% stop and an equal target, it would need to win about 61% of trades just to break even after fees.

## 2. Is trading through Gemini or Claude worth it?

**Letting them pick the trades: no. Using them to learn and build: yes.**

- A chatbot predicts the next piece of text. Its confidence is not a measured probability.
- You cannot backtest it fairly, because it may have seen that history in training.
- A small trading model learns from numbers and answers one narrow question. You can test it on data it has never seen.
- If you try one, start with a small tree model such as LightGBM. It is free and runs on a normal PC. Do not train a large neural network.

**Win rate is not the goal.** What matters is the average profit per trade after fees. "R" is the amount you risk on a trade.

| Win rate | Average win / loss | Stop distance | Before fees | After fees |
|---|---|---|---|---|
| 70% | 1R / 3R | 1% | -0.20R | **-0.31R** |
| 40% | 2R / 1R | 0.5% | +0.20R | **-0.02R** |
| 40% | 2R / 1R | 2% | +0.20R | **+0.15R** |

Winning 70% of the time can still lose money. The last two rows are the same strategy, but fees wipe out the one with small price moves. So keep the money at risk small, not the price move.

## 3. Train on books, or build a fixed-rule bot?

**The fixed-rule bot is the one that can work.** Neither makes money automatically.

Why training on books fails:

- It learns to talk about trading, not to trade.
- Gemini and Claude already know most of what is in the books.
- Books are vague and disagree with each other.
- The same chart can get different answers, so you cannot test it properly.

Why fixed rules can work:

- The same input always gives the same trade, so you can test years in minutes.
- When a rule loses, you can find out why.

Fixed rules still fail often. The usual reasons are no real edge, overfitting, market changes and code mistakes.

**Best mix:** use books for ideas, Claude to turn them into exact rules, past data to judge them, and the bot to trade the survivors.

## 4. Books with clear rules

| Book | What you get | Watch out for |
|---|---|---|
| **The Original Turtle Trading Rules**, Curtis Faith ([free](https://www.tradingblox.com/originalturtles/)) | A complete system: entries, exits, stops, size | Built in the 1980s for many futures markets |
| **[Leveraged Trading](https://harriman-house.com/leveragedtrading)**, Robert Carver | A beginner system, plus costs and safe leverage | Suggested minimum is about $1,500 |
| **Short Term Trading Strategies That Work**, Connors and Alvarez | Short, exact dip-buying rules | Made for stocks, argues against stop losses |
| **Trading Evolved**, Andreas Clenow | Strategies with Python code | Stocks and futures; some code may be outdated |
| **Building Winning Algorithmic Trading Systems**, Kevin Davey | A process from idea to live trading | About testing, not one strategy |
| **Evidence-Based Technical Analysis**, David Aronson | He tested 6,402 rules on the S&P 500 and none was statistically significant | Shows a clear rule is not the same as a profitable one |

**Where to start:** read the Turtle rules first. If you buy one book, make it *Leveraged Trading*. Read Aronson or Davey before trusting any backtest.

## 5. Do the books work in every market?

**No.** The testing and risk methods carry over. The exact rules and numbers usually do not.

| Book | Crypto | Forex | NSE/BSE stocks |
|---|---|---|---|
| Turtle Rules | Worth testing | Good fit | Partly; mostly the buy side, or futures |
| Leveraged Trading | Ideas fit, use lower leverage | Good fit | Good for futures, but contracts are large |
| Connors and Alvarez | Poor fit | Poor fit | Best fit of the three |
| Trading Evolved | Methods only | Partly, through futures | Good for its stock strategies |
| Davey, Aronson | Yes | Yes | Yes |

- Trend following travels best between markets. Dip buying travels worst.
- In India, online forex is allowed only on [RBI-authorised platforms or recognised exchanges](https://rbi.org.in/scripts/FAQView.aspx?Id=146).
- NSE/BSE bots are allowed, but SEBI's retail algo rules have applied since April 2026, including a static IP for broker API access.

## 6. Why would fixed rules beat an AI that knows every book?

They are not smarter. You can check them first. With an AI trader you mostly cannot.

| | Fixed rules | AI deciding each trade |
|---|---|---|
| Same chart, same answer? | Always | Not always |
| Can you test it on the past? | Yes, over years of data | Not fairly, it may remember what happened |
| When it loses | You can see if it is normal | Hard to tell bad luck from bad judgement |
| Changes without warning? | No | Yes, when the model is updated |
| Reading news or odd events | Cannot | Can. This is its real strength |

- **Memory is the biggest problem.** Researchers found [signs that AI models memorise past prices](https://arxiv.org/html/2504.14765v2).
- **Real trading so far:** [one study ran six AI models 91 times](https://arxiv.org/pdf/2611.19530) on US stocks. None showed proven skill beyond the market.
- **"But it can calculate when needed."** If it always calculates the same thing, it is a fixed rule that costs more and sometimes makes mistakes. If it can ignore the instructions, you are back to judgement you cannot test.

**Where AI really helps:** building and testing rules, reading news, reviewing trades, and acting as a checker that only records whether it agrees.

## What was decided

- The user will run several fixed strategies beside the existing Gemini bot and score each one separately. See [Combining strategies](04-combining-strategies.md).

## What changed later

- The advice to "compare after 100 or more trades each" was corrected. The trend rules make only 17 to 37 trades a year on BTC, so 100 trades would take about 3 to 6 years.
- The first suggestion was the Turtle rule on daily candles. Later answers moved to 4-hour candles. See [Strategy basics](03-strategy-basics.md).

## Limits of the evidence

- No clean test of fixed rules against AI on BTC was found. AI trading is unproven, not proven impossible.
- Nobody has scored the Gemini bot against these rules yet, so nobody can say it is worse.
- How USDT perpetual futures are taxed in India is unsettled.

---
[Index](README.md) · Next: [Old bot review](02-old-bot-review-pyprophet.md)
