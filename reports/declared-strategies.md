# The three declared strategies

All three were frozen as a list before any of them ran, all three ran,
and all three are reported here together. None was reported alone.

- Input: `9243ad3f210738fd8a7fc3dd6e8b8d5b9668cc4fe77fbd1b4813bba0eb184817`
- Generated (UTC): 2026-09-18T13:37:47.293912Z
- Evaluation window: 2023-03-20 to 2026-08-31, T = 1260
- Budget used: 3 of 30

## The baseline on the same window

| | |
|---|---|
| annualised SR | 0.9045 |
| standard error (HAC, lag 7) | 0.5280 |
| 95% interval (descriptive) | [-0.1304, 1.9393] |
| total return | 182.05% |
| max drawdown | -53.74% |

## Results

| # | strategy | SR | SE | dSR vs B&H | z | p (B&H) | p (random) | outcome |
|---|---|---|---|---|---|---|---|---|
| 1 | `ma-50-200` | 0.6329 | 0.5092 | -0.2716 | -0.697 | 0.7572 | tripwire | **FAIL-measured** |
| 2 | `donchian-20-55` | 0.5654 | 0.5376 | -0.3390 | -0.728 | 0.7668 | 0.3686 | **FAIL-measured** |
| 3 | `rsi-14-30-70` | undefined | - | - | - | - | - | **FAIL-degenerate** |

### 1. Dual moving average crossover, 50/200

Source: Brock, Lakonishok and LeBaron (1992), Journal of Finance, 'Simple Technical Trading Rules and the Stochastic Properties of Stock Returns' - moving average rules on the 50 and 200 day averages (1992).

| | |
|---|---|
| causality violations | 0 |
| trades in window | 8 |
| mean exposure | 0.4986 |
| total return in window | 71.99% |
| max drawdown in window | -39.16% |
| annualised SR | 0.6329 +/- 0.5092 |
| dSR vs buy-and-hold | -0.2716 |
| SE of dSR | 0.3895 |
| z | -0.6973 (critical 2.9352) |
| p, one-sided | 0.757196 (alpha 0.00167) |
| correlation with baseline | 0.7503 |
| ex-ante sketch SE at that correlation | 0.3806 |
| random entries | tripwire: 2 of 1000 draws placed fewer trades than the profile asks for; the worst is short by 1 of 3. A draw that is not exposure matched is not a member of this null, and its lower exposure makes it easier to beat, so the shortfall biases the test towards a false success. Mean exposure asked for: 0.495; random placement of non-overlapping intervals saturates near 0.7476. |

The standard error above is computed from T daily observations whatever number of trades produced them. A strategy with few, long positions has an effective sample size closer to its trade count, and the HAC lag from the frozen rule cannot reach that far. Read the trade count next to the standard error, always.

| breakeven cost per side | not reached inside the search bracket |

### 2. Donchian channel breakout, 20/55

Source: the Turtle trading rules, Dennis and Eckhardt, later published by Faith (2007) (1983).

| | |
|---|---|
| causality violations | 0 |
| trades in window | 24 |
| mean exposure | 0.3721 |
| total return in window | 48.13% |
| max drawdown in window | -43.07% |
| annualised SR | 0.5654 +/- 0.5376 |
| dSR vs buy-and-hold | -0.3390 |
| SE of dSR | 0.4655 |
| z | -0.7283 (critical 2.9352) |
| p, one-sided | 0.766789 (alpha 0.00167) |
| correlation with baseline | 0.6183 |
| ex-ante sketch SE at that correlation | 0.4706 |
| p, random entries | 0.368631 (k = 368 of 1000) |
| null mean SR | 0.4248 |
| null 99.9th percentile | 1.7458 |

The standard error above is computed from T daily observations whatever number of trades produced them. A strategy with few, long positions has an effective sample size closer to its trade count, and the HAC lag from the frozen rule cannot reach that far. Read the trade count next to the standard error, always.

| breakeven cost per side | 176.7 bps |

### 3. RSI(14) with 30/70 thresholds

Source: Wilder (1978), 'New Concepts in Technical Trading Systems' (1978).

| | |
|---|---|
| causality violations | 0 |
| trades in window | 0 |
| mean exposure | 0.0000 |
| total return in window | 0.00% |
| max drawdown in window | 0.00% |
| annualised SR | undefined |

**It never took a position.** returns have zero variance; the Sharpe ratio is undefined The strategy failed, and it failed in a different way from losing: the translated parameters put its thresholds out of reach. It still spends one of the 30.

