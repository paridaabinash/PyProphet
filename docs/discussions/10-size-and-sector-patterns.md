# 10. Size and sector patterns

Which parts of the Indian market move together, which move against each other, and what follows a run?

**Short answer:** sizes and sectors mostly move together, and no single sector reliably takes over from another. What repeats is one big seesaw. Large caps and defensive sectors sit on one side. Small caps, cyclical sectors and government-owned companies sit on the other.

> Results use past index prices, before tax. "Today" readings are from 24 December 2026. They show what the data says, not what to buy. Claude is not a licensed adviser.

Data files: [sector-comovement.csv](../sector-comovement.csv) and [yearly-leaders-by-group-and-size.csv](../yearly-leaders-by-group-and-size.csv).

## Question covered

"Can you research all sectors, and also add sectors like large/mid/low cap, for the last 15 years, with key identification of how the market behaves? For example, if in a year or a few years large cap works and mid did not, does mid work in the years after, when large is down, or with it? And the same with different niche sectors: for example, if pharma and IT had good returns in a few years and FMCG did not, did it outperform them when these pharma and IT sectors gradually go down after a run? Specifically look for this pattern, and look for all similar patterns that work with or against each other historically. Run deep analysis."

## 1. Large, mid and small cap (2007 to 2026)

They rise and fall together. Mid and small move about 1.2 times as much as large.

| Nifty 50 over 12 months | Large | Mid | Small | Mid beat large |
|---|---|---|---|---|
| Fell more than 10% | -27% | -37% | -37% | 15% of cases |
| Fell 0 to 10% | -4% | -2% | -4% | 63% |
| Rose 0 to 10% | +5% | +3% | -1% | 47% |
| Rose 10 to 25% | +16% | +19% | +19% | 58% |
| Rose more than 25% | +42% | +69% | +81% | 100% |

- **Mid did not work when large was down.** In 2008 large fell 52% and mid 65%. In 2011 large fell 25% and mid 40%.
- **The reverse did happen.** From January 2018 to March 2020 small caps fell 61%, while the Nifty 50 kept making new highs until January 2020.

**Leadership comes in long phases**

| Phase | Length | Who led | Small cap | Large cap |
|---|---|---|---|---|
| Aug 2010 to Jul 2013 | 35 months | Large | -34% | +6% |
| Jul 2013 to Dec 2017 | 53 months | Small | +270% | +83% |
| Dec 2017 to Apr 2020 | 28 months | Large | -50% | -6% |
| Apr 2020 to Dec 2024 | 56 months | Small | +391% | +140% |
| Dec 2024 to Jan 2026 | 13 months | Large | -11% | +7% |
| Jan 2026 to now | 11 months | Small so far | +13% | 0% |

- **The turn is only visible late.** Each change of leader could be confirmed only 4 to 15 months after it happened.
- **After large led for 5 years, small beat it** by about 30% over the next 2 years, in every case. After small led for 5 years, it trailed by about 16%. This rests on only two or three turns.
- **After a market fall, mid recovered faster.** From the low of each Nifty fall of 15% or more, mid beat large over the next 12 months in 6 of 6 cases, and small in 5 of 6. The low is only known afterwards.

## 2. Sectors fall into three families (2011 to 2026)

| Family | Sectors | In market falls | Next 12 months after the low |
|---|---|---|---|
| Defensive | FMCG, Consumption, MNC, Pharma, IT | -8% to -16% | +22% to +33% |
| Financial | Banks, Financial services, PSU banks | -22% to -31% | +48% to +52% |
| Cyclical | Metal, Energy, Government companies, Infra, Realty, Auto | -19% to -36% | +31% to +46% |

Falls are the average of the 8 times the Nifty 500 fell 13% or more.

- **Within a family, sectors move together.** Banks with Financial services, FMCG with Consumption, IT with Pharma.
- **Across families, they move against each other.** PSU banks against FMCG, Consumption, Pharma and IT. Banks against Pharma. Metal against Consumption.
- **This held in both halves of the data** for 74 of 91 sector pairs. It is the most dependable finding here.
- **It is the same seesaw as sizes.** Defensive led from October 2017 to September 2020, almost exactly when large caps led. Cyclical led from September 2020 to May 2024, when small caps led.
- **In a falling market nothing rises.** Defensive sectors only fall less, and what falls hardest bounces hardest.

"With" and "against" here mean compared with the average of all sectors. See [sector-comovement.csv](../sector-comovement.csv) for every pair.

## 3. The user's example: Pharma and IT run, then fade. Does FMCG take over?

**No.** Nine runs of Pharma or IT have ended since 2011. In the 12 months after each peak:

- FMCG beat the faded sector in 7 of 9 cases.
- FMCG beat the average of all sectors in only 3 of 9.
- **The other families took over instead.** After IT peaked in December 2021, the next leaders were PSU banks, government companies, Auto and Realty.

FMCG sits in the same family as Pharma and IT, so it tends to fade with them.

## 4. What happens when the leaders fall

Leaders are the top 3 sectors of the past 3 years. Laggards are the bottom 3. Returns are for the following 12 months.

| Situation | Leaders | Laggards | All sectors | Laggards beat the average |
|---|---|---|---|---|
| Leaders fell, market rose | -6% | +16% | +6% | 91% of cases |
| Whole market fell | -9% | -10% | -9% | 50% |
| Leaders rose | +23% | +27% | +23% | 58% |

- **Laggards take over only if the market itself is rising.** You cannot know that in advance.
- **A run lasts about 19 months and gains 63% over the average,** then fades for about 17 months (31 finished runs).
- **When one leader fades, the other leaders usually fade too.** They trailed the average in about 4 of 5 cases, by 5% after one year and 15% after three.

### Does one sector lead another?

All 182 ordered pairs ("sector A now, sector B later") were measured over seven time spans. **The luck check could run on only four of them.**

| Past months to next months | Luck check | Result |
|---|---|---|
| 6 to 6, 12 to 12, 24 to 12, 36 to 12 | Run | No link beat luck. The strongest were no bigger than time-shifted data gives |
| 36 to 24, 36 to 36, 60 to 24 | Could not run, too little data | Unproven, not ruled out |

**Correction:** the original answer said no link beat luck across all seven spans. That was too broad. It was corrected in the chat afterwards.

## 5. As a rule

| Rule (hold 12 months, Oct 2016 to Dec 2026, before tax) | Return per year | Worst drop |
|---|---|---|
| All three families equally | 13.2% | -34% |
| Weakest family of the past 3 years | 16.7% | -27% |
| Strongest family of the past 1 year | 7.6% | -50% |

The weakest-family rule beat the equal hold in 8 of 11 years. That is still not beyond luck. Switching between sizes did not beat simply holding mid cap (15.6% a year against 11.0% for large).

## 6. Where things stood on 24 December 2026

- **Families over 3 years:** Defensive +20%, Cyclical +29%, Financial +42%.
- **Sizes over 5 years:** Large +46%, Next 50 +70%, Small +82%, Mid +111%.
- **Fading:** FMCG is 45% behind the average since May 2023.
- **Running:** Pharma since June 2024, PSU banks since September 2024, Auto since March 2022.
- **Just turned up:** IT since June 2026, Realty since March 2026.

## What was decided

- Nothing was chosen. This was the last research topic in the chat. The user then asked for these files.

## Limits of the evidence

- **Few swings.** Fifteen years holds only two or three full turns of the seesaw.
- **Indexes, not funds.** Dividends, fund fees and tax are left out.
- **Families were drawn from the same data,** though they held in both halves.
- **Two sources differ on how late a turn is seen.** The chat answer says 4 to 15 months. The saved note says 5 to 9 months. This file uses the answer.
- **They also differ on how many turns there were.** The answer says two or three. The note says about four separate periods. Both are too few to rely on.

---
[Index](README.md) · Previous: [BTC cycles and category rotation](09-btc-cycles-and-category-rotation.md)
