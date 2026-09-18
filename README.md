# backtest-lab

A backtesting engine built so that its author can know it is not lying to him.
This is **not** a project about making money. The value of this repository is the
rigour of the measurement.

Instrument: BTC/USDT spot, Binance, 1h candles, target 3–4 years of history.

Contract frozen on: 2026-09-18, before any engine code existed.

---

**No part of the estimator, the thresholds or the procedure has seen a strategy
result, because no strategy exists.** The success criterion, the cost model, the
execution rules, the walk-forward split, the difference-of-Sharpe-ratios test
and both baselines were specified, built and tested before there was anything
to judge. Every number that could be tuned to a result was frozen while no
result existed to tune it to.

This is the least visible property of the repository and the one that carries
the most weight. It cannot be read off the code, only off the order of the
commits, so it is stated here.

**The project is closed.** Three strategies were declared, run and failed; the
power of the sample was then measured, and the measurement says the remaining 27
attempts have nothing to measure. What was spent to get there is best summarised
by one of the three failures: the RSI strategy never took a position, because a
rule adopted to prevent a subtler error caused a blunter one.

> A strategy lost to a rule that exists to prevent a subtler error than the one
> it caused.

That is the shape of the whole result. The instrument worked; what it measured
was mostly itself.

---

## THE CONTRACT

### SUCCESS CRITERION

Success is the rejection of H₀: ΔSR ≤ 0, where ΔSR = SR_strategy − SR_baseline,
by a one-sided test at level α = 0.05 / N, with N = 30 declared in advance
and never raised.

Estimator frozen before the first run of the engine:

— baseline: buy-and-hold BTC/USDT spot, the same entry costs;
— evaluated series: out-of-sample returns from all walk-forward folds
  concatenated into ONE series, not the average SR across folds;
— returns aggregated to daily, SR annualised by √365;
— variance of ΔSR per Ledoit–Wolf (HAC), the number of lags from the
  Newey–West rule: floor(4·(T/100)^(2/9)), where T = the number of daily OOS
  observations. The RULE goes into the config, not the number.
— all costs (fee, spread, slippage) accounted for before returns are computed.

Changing any of the above after seeing a result invalidates that result.
The original verdict stays in the repository.

### FAILURE CRITERION

Everything else. Described, not deleted.

### POWER LIMITATION

At T ≈ 3.5 years and N = 30 the threshold lands somewhere around ΔSR 1.2–1.7,
depending on the measured correlation with the baseline. This sample is not
capable of telling ΔSR = 0.6 apart from zero. The expected outcome of the
project is that this criterion is NOT met; the project measures whether it can
be measured honestly, not whether it will be met.

### MULTIPLE TESTING CORRECTION

Bonferroni, N = 30, one-sided α 0.00167, z ≈ 2.94. Chosen for
explainability and for making no assumptions about the distribution of returns.
The Deflated Sharpe Ratio may be added later SOLELY as supplementary reporting,
never as an override of a negative Bonferroni verdict.

### ATTEMPT COUNTER

A public log of attempts starting from zero: strategy identifier,
configuration, date, result. N used out of 30.

| # | strategy id | config hash | date (UTC) | result |
|---|-------------|-------------|------------|--------|
| 1 | `ma-50-200` | `b8962bce5b5748d7` | 2026-09-18 | FAIL. dSR -0.2716 vs buy-and-hold, z = -0.70. Random-entry null could not be built. |
| 2 | `donchian-20-55` | `c89504279906a332` | 2026-09-18 | FAIL. dSR -0.3390, z = -0.73. Random-entry p = 0.3686. |
| 3 | `rsi-14-30-70` | `d084331378e427f4` | 2026-09-18 | FAIL. Never took a position; Sharpe ratio undefined. |

**Used: 3 of 30. The remaining 27 are unused, not withdrawn.**

N stays at 30 and alpha stays at 0.05/30. Lowering N after the fact would move
alpha in the permissive direction, which is not available. **"Unused budget" and
"smaller budget" are different things**, and the difference runs the safe way:
the family-wise error rate actually incurred is at most
**3 x 0.00167 = 0.005, ten times stricter than the 0.05 declared.** Spending
less of a declared budget can only make a test stricter.

This is the third time the same structure has appeared - the discreteness of a
1000-draw p-value, the warm-up exclusion, and now the unused budget - so it is
worth naming:

> An artefact of discretisation, or of a resource left unused, always works
> towards NOT declaring a success, never the other way.

Which is why none of the three needed an adjustment, and why each of them could
be left alone once the direction had been checked.

How a test is counted is set out under Walk-forward: one per parameter set on
path A, one for a whole walk-forward procedure on path B. When an attempt counts
at all is under Results: whenever its config was executed on the evaluation
data, regardless of outcome.

### MISSING DATA POLICY (written before the first download)

Gaps are NEVER interpolated or forward-filled. Interpolation introduces a price
that never existed; ffill additionally zeroes the return and understates the
measured variance. A gap longer than X candles splits the series into segments,
and the walk-forward does not create folds that cross a segment boundary.
X will be established after the completeness report and written here before
phase 2.

**X = (not set yet — awaiting the phase 1 completeness report)**

### WHAT THE PROJECT DOES NOT PROMISE

Prediction of the market. Readiness to trade with real money.
Transferability of historical results into the future.

---

## Pre-registration

**Written 2026-09-18, before the first strategy exists.** The baseline numbers
it rests on come from the run at commit `96be305`
([`reports/baseline-buy-and-hold.md`](reports/baseline-buy-and-hold.md)):
buy-and-hold has an annualised Sharpe ratio of 0.9729 with a standard error of
0.4989 over 1460 daily observations, and a 95% interval of
[-0.0049, 1.9506] that includes zero.

### What the criterion actually demands

The verdict requires rejecting H0: dSR <= 0 at z = 2.94. The standard error of
a difference of Sharpe ratios depends on how correlated the two return series
are, so the bar moves with that correlation:

| correlation with the baseline | SE(dSR) | required dSR | implied strategy SR |
|---|---|---|---|
| 0.9 | 0.2244 | 0.66 | 1.63 |
| 0.8 | 0.3174 | 0.93 | 1.90 |
| 0.6 | 0.4490 | 1.32 | 2.29 |
| 0.4 | 0.5499 | 1.61 | 2.59 |
| 0.0 | 0.7096 | 2.08 | 3.06 |

Derived, not quoted: `eval/metrics.py::detectable_delta_sharpe` solves the
fixed point, because the required edge depends on the standard error, which
depends on the strategy's own Sharpe ratio, which depends on the edge. The
standard error uses the Jobson-Korkie statistic with Memmel's correction.

### This table is an iid approximation, an ex-ante power sketch, NOT the test statistic

The verdict never reads this table. Two different things both produce a
standard error for dSR and they are not interchangeable:

| | the table above | the verdict |
|---|---|---|
| what it is | ex-ante power sketch | the test statistic |
| estimator | Jobson-Korkie with Memmel's correction | Ledoit-Wolf HAC on the realised difference series |
| assumes | iid normal returns | nothing about the distribution; measures the actual autocovariance |
| exists | before any strategy | only once a strategy has produced a return series |
| code | `eval/metrics.py::detectable_delta_sharpe` | `eval/verdict.py::delta_sharpe_verdict` |

**When the first strategy arrives, the standard error the verdict reports will
not equal the one in this table. That is not an inconsistency.** It is two
estimators answering two questions. `test_frozen_values.py` fails if the
verdict module ever imports the sketch.

No conservative multiplier is applied to the table, because a named factor
without a derivation is the same problem wearing a label. What is available
instead is a measurement: on the baseline's own daily series the HAC standard
error is 0.4989 against an iid closed form of 0.5003, a ratio of **0.997**. On
this series, empirically, HAC and iid agree. That is a measured fact about this
sample, not an assumption about the next one.

### The estimator punishes in both directions

Low correlation with the baseline gives a large SE(dSR). High correlation gives
a small dSR, because a strategy that tracks the baseline closely cannot differ
from it by much. There is no setting of the correlation in which this is easy.
That is a property of the estimator, not bad luck.

For scale: the implied strategy Sharpe ratios in that table are the ones this
sample could tell apart from the baseline at all. Against a baseline that
returned 291% over four years.

### The prediction

> We predict that the success criterion will not be met by any of the 30
> declared strategies on this sample. This record was written before the first
> of them existed. The unattainability of the criterion is a measurement of
> power, not a reason to change the criterion.

This is a falsifiable prediction about the project itself, and it is a stronger
artefact than any strategy result would be. If it turns out wrong, something
real was found. If it turns out right, the measurement was honest. The one
outcome it rules out is the interesting-looking result that nobody can check.


---

## Data defect policy

(frozen before phase 2; changing it after seeing a result invalidates the result)

### Detection

A bar is defective if it satisfies D1 or D2:

- **D1 (no price discovery):** `trades == 0` OR `volume == 0`
- **D2 (window != interval):** `|(close_time − open_time + 1ms) − interval| > 1s`

A defective bar is treated as missing data.

`O == H == L == C` and `open == previous_close` are **signatures** logged in the
report, never exclusion criteria.

### Storage and labelling

Raw data stays unmodified and hashed. Cleaning is a derived layer with its own
hash. Bars with an ambiguous timestamp are indexed by the nominal `close_time`
of the grid — the latest admissible one. Gaps are never interpolated or
forward-filled.

### Hole handling

At every hole, regardless of length:

1. ~~The position is force-closed on the last fully observed bar before it.~~
   **Removed on 2026-09-18 as a look-ahead defect. See amendment 1 in the
   changelog.** There is no forced close before a hole. The position rides
   through and realises the move on the far side.
2. No fills until after the first fully observed bar following the hole. With
   `j` the first fully observed bar after a hole, the earliest possible fill is
   `j + 1`, from an intent generated at the close of `j`.
3. The calendar day containing the hole is excluded from the daily return
   series feeding SR and HAC. The P&L of that day **stays** in total return and
   in max drawdown.

**X = 24 bars.** A hole longer than 24 bars splits the series into segments; a
walk-forward fold does not cross a segment boundary. Anchor: the daily
aggregation unit of the frozen SR estimator.

### Tripwire

A run ends with an error if defective bars exceed 0.1% of the grid. The
threshold is an arbitrary tripwire for a human decision, not part of the
estimator.

### Scope

The rule is declared for BTC/USDT 1h on Binance. Carrying it to another
instrument is a new declaration, not a tweak.

### Known biases

- Excluding days with holes is not random: trading halts correlate with
  volatility, so what gets cut is systematically days of higher than typical
  volatility.
- The sample is poor in regimes: one uptrend with one crash at the start of the
  window.

### Evaluation calendar and execution contract

(frozen 2026-09-18)

The evaluation calendar is **shared**. 2023-03-24 is excluded from the daily
series of BOTH the strategy and the baselines. It is a property of the
evaluation window, not a property of any one series: without it, SR would be
computed on different T for the two sides and the comparison would lose its
meaning.

The execution rules bind **every series that generates entries**, baselines
included:

- Baseline 1, buy-and-hold, generates one entry at the start, so the embargo
  never binds it in practice. It is still formally subject to it, and it holds
  its position through a hole exactly as the strategy now does. With the
  forced close removed, there is no asymmetry left between them.
- Baseline 2, random entries, is subject to the **identical** execution
  contract and the **identical** embargo. Otherwise the baseline is handed
  opportunities the strategy does not have, and the comparison measures a
  difference of rules rather than a difference of signal.

### Known limitation, documented rather than fixed

An indicator whose window spans a hole is computed over fewer bars than its
nominal window. No warm-up restart parameter is added: that would mean freezing
a fifth parameter to handle two bars out of 35,064. The effect is recorded here
and left alone.

### Applied to the 2022-09 … 2026-08 dataset

Grid of 35,064 bars, 35,063 present. Defective/missing: 2 contiguous bars
(2023-03-24 12:00 and 13:00 UTC, Binance spot halt). One segment. One day
excluded out of 1,461.

---

## Changelog of frozen rules

A frozen rule may be amended only when **all three** conditions hold:

1. no result of any strategy has been seen yet;
2. the reason is a correctness defect, not an inconvenient number;
3. the change is **more conservative** - it removes an edge, it does not add
   one.

Condition 3 is the test that matters in the future: an amendment that improves
results is rejected regardless of its justification. Every entry records the
date, the reason, the direction of the change, and who found it.

### Amendment 1 - 2026-09-18 - forced close before a hole removed

| | |
|---|---|
| found by | Claude Code, while implementing the policy |
| rule | hole handling, clause 1 |
| reason | correctness defect: look-ahead |
| direction | **more conservative** - removes an edge |
| results seen at the time | none; no strategy exists yet |

Closing a position on the last fully observed bar before a hole requires
knowing that the hole is about to happen. A live system does not know that the
exchange is about to halt. The bias also ran in the flattering direction: it
spared the strategy a move that would really have hit it. The position now
rides through the hole; that P&L is real and lands in total return and in max
drawdown, and it stays out of the SR series only because clause 3 already drops
the whole day.

A negative test,
`tests/test_segments_and_gaps.py::test_flatten_must_not_come_back`, fails if
anybody reintroduces the forced close as an improvement.

### Amendment 2 - 2026-09-18 - embargo extended through the first bar after a hole

| | |
|---|---|
| found by | Claude Code, ambiguity; resolved by the project owner |
| rule | hole handling, clause 2 |
| reason | correctness defect: a fill priced on pre-halt information |
| direction | **more conservative** - one fewer opportunity per hole |
| results seen at the time | none; no strategy exists yet |

The original wording left open whether the first fully observed bar after a
hole may execute. It may not. A fill on `j` would come from an intent generated
at the close of `j - 1`, the last bar before the halt: priced on pre-halt
information and executing after the gap, systematically on the wrong side of
it. The stricter reading also avoids carving an exception into the engine's
`i -> i+1` execution contract. The cost is one bar of opportunity per hole,
which over this sample is one bar in four years.

### Amendment 3 - 2026-09-18 - raw data stays out of git history

| | |
|---|---|
| found by | Claude Code |
| rule | where the frozen dataset lives |
| reason | correctness defect: the original reasoning about verifiability was wrong, and the licensing position is unresolved |
| direction | **more conservative** - nothing is redistributed |
| results seen at the time | none; no strategy exists yet |

The earlier position was that a hash without the artefact beside it is
decorative. That was mistaken. Binance publishes a `.CHECKSUM` next to every
archive, so a third party checks the data against the source rather than
against this repository, which does not require trusting the author at all.
Shipping a copy would have replaced a check with a second thing to trust.

Independently, the Terms of Use contain a broad clause against copying,
storing, retransmitting and publishing Binance IP, and it was not established
whether klines fall under it. Both lines of reasoning end in the same place:
the data is rebuilt from the source and verified against the exchange's own
digests, and `data/**/*.parquet` is in `.gitignore` so that the rule is
enforced rather than remembered.

### Amendment 4 - 2026-09-18 - arithmetic correction to the power table

**This is the only amendment so far whose direction is permissive, and it does
NOT satisfy condition 3.** The corrected thresholds are lower than the ones
first written down, which makes the criterion easier, not harder. It was
admitted anyway, and the reasons are recorded here rather than assumed.

| | |
|---|---|
| found by | Claude Code, checking the arithmetic |
| cause | project owner's derivation |
| rule | none - the power table is a derived quantity |
| direction | **permissive** - thresholds fall from 1.18/1.73 to 0.93/1.32 |
| results seen at the time | none; no strategy exists yet |

The error was one of units. The variance was computed as
`(1/T)[2(1-rho) + SR^2(1-rho^2)]` with T in YEARS and SR ANNUALISED. Writing
`n` for observations per year and `m` for years, the correct relation is
`Var(SR_ann) = (1/m)(1 + SR_ann^2/(2n))`, not `(1/m)(1 + SR_ann^2/2)`. The
"years as observations" form overstates the SR term by a factor of `n`, which
is 365 here. At rho = 0.6 the original 0.59 was `(1/4)[0.8 + 0.6058]` where the
second term should have been of order 0.0017.

(Lower case deliberately: `N` in this repository is the declared number of
tests, which is 30 and is not involved.)

Why it was admitted despite the permissive direction:

1. **It is not a change of rule.** The verdict estimator - one-sided,
   alpha = 0.05/30, Ledoit-Wolf HAC - is untouched. What changed is the
   arithmetic of a DERIVED quantity that does not enter the test at all.
2. **The direction was not chosen.** It falls out of fixing the units, and it
   is independently falsifiable: recompute it. The corrected figures are also
   checked against a 4000-trial simulation rather than against themselves.
3. **No strategy result exists,** so nothing could have been tuned towards.

**Condition 3 remains in force for changes of RULES. This is the only
permissive amendment admitted; the precedent is limited to arithmetic
corrections in derived quantities that are independently verifiable.**

### Interpretive precedent I - 2026-09-18 - alternative numbers beside a negative verdict

Not an amendment: nothing changed. A rule was read, and the reading is recorded
because it generalises.

The contract says the Deflated Sharpe Ratio may enter later "SOLELY as
supplementary reporting, never as an override of a negative Bonferroni
verdict". When the random-entry draw count was discussed, the same shape
appeared in different clothing: a finer p-value computed at 10,000 draws,
reported beside a verdict computed at 1,000. It would have been correctly
calculated, honestly labelled, and it would have been an override.

**The general reading: any alternative number printed beside a negative verdict
is an erosion of that verdict, regardless of intent and regardless of whether
it is correctly computed.** A reader who sees "failed at n = 1000, would have
passed at n = 10000" has been handed the second number to believe. The
mechanism does not care that nobody meant it that way.

What follows from it: supplementary analysis is admissible when it cannot be
read as a competing verdict on the same question - a different question, a
diagnostic, a sensitivity - and inadmissible when it is the same question
answered with a more favourable setting.


### New decision - 2026-09-18 - warm-up excluded from the evaluation window

**Not an amendment.** Warm-up was never frozen, so nothing was loosened; this
is a decision taken for the first time, and it is recorded here because it
changes T and therefore the threshold.

| | |
|---|---|
| raised by | Claude Code, while answering the phase 5 gate |
| decided by | the project owner |
| rule | new; no existing rule altered |
| results seen at the time | none; no strategy exists yet |

Warm-up days are excluded. The reason is that a bar inside a warm-up is not the
strategy choosing to be flat - the strategy does not exist yet - so counting it
as a zero return understates variance and mean together, which is the same
error as writing zero instead of NaN on a bar with no published price.

**A suspicious coincidence, stated rather than relied on.** Including 200 flat
days would scale the measured Sharpe ratio by sqrt(1260/1461) = 0.929, so the
raw Sharpe ratio a strategy would need rises from 1.98 to about 2.13. Excluding
warm-up is therefore simultaneously more honest AND easier. The argument does
not rest on that, and the coincidence is written down so that a reader can
check the argument without it.


### Interpretive precedent II - 2026-09-18 - "Donchian 20/55" resolved to Turtle System 2

Not an amendment: the declared list named two numbers and the reading had to be
fixed before the strategy could be written.

"Donchian channel breakout, 20/55" names two lengths, and the Turtle rules use
them as the entry lengths of two SEPARATE systems - 20-day entry with a 10-day
exit, and 55-day entry with a 20-day exit - rather than as the entry and exit of
one. The reading implemented is System 2: enter on a 55-day breakout, exit on a
20-day low. It is the one published rule that uses both numbers as a single
long/flat strategy, and it matches the 55-day lookback already declared.

Resolved before any result existed, which is the only reason it could be
resolved at all. An ambiguity in a declared name discovered AFTER a result would
have had no innocent resolution.


---

## Raw data

One instrument, one interval, downloaded once and frozen.

| | |
|---|---|
| symbol | BTCUSDT (Binance spot) |
| interval | 1h |
| window | 2022-09-01 00:00 UTC .. 2026-08-31 23:59:59.999 UTC |
| bars | 35063 |
| source | 48 monthly archives from `https://data.binance.vision/data/spot/monthly/klines`, each verified against its published `.CHECKSUM` |
| file | `data/raw/BTCUSDT-1h-2022-09-to-2026-08.parquet` |

**Raw parquet SHA-256 = `1225bc3bec7434139aee77d52a60e8d7c52d0f758e97b21cd526cd47ada5027f`**

**Content SHA-256 = `0242e8ecc1f5d2409c212227676de8804b3f762d5801394118be15482e2bd9b3`**

The content hash covers the values themselves in a fixed byte layout, so it
survives a change of parquet writer or library version. The file hash answers
"is this the same file"; the content hash answers "is this the same data".
Per-archive checksums, versions and the code commit are in
`data/raw/BTCUSDT-1h-2022-09-to-2026-08.manifest.json`.

### Where the data lives

The raw parquet is **not** committed to git history, and the manifest is a
better artefact than the file would have been.

Because Binance publishes a `.CHECKSUM` beside every archive, a third party
verifies the data against **the source**, not against this repository's copy.
That is stronger verifiability than shipping the file: it does not require
trusting the author. Committing a copy would have added a second thing to
trust, not a second thing to check.
[`data/raw/BTCUSDT-1h-2022-09-to-2026-08.manifest.json`](data/raw/BTCUSDT-1h-2022-09-to-2026-08.manifest.json)
carries the SHA-256 of all 48 source archives, and
[`scripts/download_raw.py`](scripts/download_raw.py) rebuilds the identical
file and refuses to proceed on any mismatch.

The licensing question points the same way. The Binance Terms of Use contain a
broad clause against copying, storing, retransmitting and publishing Binance
IP, and separately prohibit commercial use of market data without written
consent. Whether klines count as Binance IP was not established, and this is
not legal advice. Unclear means the conservative branch, because git does not
forget: a file committed and later found to be undistributable stays in every
clone. The decision is not revisited without a written source.

The cleaned layer is not committed either, and for a different reason: it is a
deterministic function of the raw file and the code, so committing it invites
the copy and the recipe to drift apart. Its hash is in its manifest.

**Pre-emptive rule:** beyond a single instrument, data goes to release assets or
git-lfs, never into git history.

The window is the widest the contract allows (4 years of the declared 3-4),
ending at the last complete calendar month before the download. The rule is
"widest allowed window, whole months only", so there is no start date left to
choose and nothing to tune.

### Why the public dumps rather than the paginated REST API

- Every archive ships a SHA-256 next to it, so the bytes can be checked against
  the exchange's own digest. The REST API offers nothing comparable.
- 48 requests instead of roughly 145 paginated calls, with no rate-limit
  backoff logic to get subtly wrong.
- A monthly archive is a fixed object. A paginated response depends on request
  timing, on the 1000-row limit interacting with the requested window, and on
  the undocumented inclusivity of `startTime`/`endTime`.

The REST API is still used once, as an independent second opinion:
`scripts/verify_against_api.py` re-fetched 12 random 1000-bar windows and
compared them field by field with the frozen file.

**11596 bars, 57980 field comparisons, 0 mismatches** (`reports/api-cross-check.json`).

### Three rules enforced in code, not in comments

1. The frame is indexed by **close time**, never open time. A bar is labelled
   `open + interval - 1ms`, the instant it is actually known. Indexing by open
   time would make every bar appear one full hour early.
2. An **unclosed bar is always dropped**, on every path, including the paths
   where it cannot possibly occur.
3. Raw data is **downloaded once** and hashed. `download_raw.py` refuses to
   overwrite an existing dataset.

`tests/test_klines.py` holds the tests for all three.

### Completeness report

`reports/completeness-BTCUSDT-1h.md`, generated without repairing anything.

| finding | value |
|---|---|
| bars present / expected | 35063 / 35064 |
| missing bars | 1, in 1 gap (2023-03-24 13:00 UTC) |
| duplicate timestamps | 0 |
| zero-volume bars | 1 (2023-03-24 12:00 UTC) |
| bars closed early by the exchange | 1 (2023-03-24 12:00 UTC, 39.7 minutes, 0 trades) |
| OHLC ordering violations | 0 |
| NaN cells | 0 |
| max absolute 1h return | 6.24% |

Both anomalies are the same event: the Binance spot halt of 2023-03-24. The
12:00 bar was published covering 39.7 minutes with zero volume and zero trades,
and the 13:00 bar was never published at all.

What to do about them was not decided in this report. It was decided in the
data defect policy above, which was frozen afterwards and before phase 2: the
12:00 bar is defective under both D1 and D2, the 13:00 bar is missing, and the
two form one hole of 2 bars.

---

## How the defect policy is implemented

The policy above is a contract. This section says where each clause lives in
code, so that a reader can check the code against the contract rather than
against a summary of it.

| clause | implementation | tests |
|---|---|---|
| D1, D2, signatures | [`backtest_lab/data/defects.py`](backtest_lab/data/defects.py) | [`tests/test_defects.py`](tests/test_defects.py) |
| derived layer, own hash, no fill | [`backtest_lab/data/cleaning.py`](backtest_lab/data/cleaning.py) | [`tests/test_defects.py`](tests/test_defects.py) |
| X = 24, segments, fold boundary | [`backtest_lab/data/segments.py`](backtest_lab/data/segments.py) | [`tests/test_segments_and_gaps.py`](tests/test_segments_and_gaps.py) |
| embargo, and the absence of flatten | [`backtest_lab/engine/gaps.py`](backtest_lab/engine/gaps.py) | [`tests/test_segments_and_gaps.py`](tests/test_segments_and_gaps.py) |
| excluded days, HAC lag rule | [`backtest_lab/eval/daily.py`](backtest_lab/eval/daily.py) | [`tests/test_daily_and_hac.py`](tests/test_daily_and_hac.py) |
| frozen constants and rules | [`backtest_lab/config.py`](backtest_lab/config.py) | [`tests/test_frozen_values.py`](tests/test_frozen_values.py) |

### The cleaned layer

`data/clean/BTCUSDT-1h-2022-09-to-2026-08.clean.parquet`, derived from the raw
file and hashed separately, so that "the data changed" and "the cleaning
changed" are two distinguishable events.

**Clean content SHA-256 = `9243ad3f210738fd8a7fc3dd6e8b8d5b9668cc4fe77fbd1b4813bba0eb184817`**

Defect report: [`reports/defects-BTCUSDT-1h.md`](reports/defects-BTCUSDT-1h.md).

| | |
|---|---|
| nominal grid | 35064 bars |
| published | 35063 |
| defective (D1) | 1 |
| defective (D2) | 1 (the same bar) |
| unusable | 2, contiguous |
| unusable fraction | 0.0057% against a 0.1% tripwire |
| holes | 1, of 2 bars, which does not split at X = 24 |
| segments | 1 |
| days excluded from the SR and HAC series | 1 of 1461 |
| HAC lag at the full sample | 7 bars, from `floor(4 * (T / 100) ** (2 / 9))` |

### Two return series, deliberately

The excluded-day rule produces two daily series that do not agree, and the
disagreement is the policy working rather than a bug:

- `full` feeds total return and max drawdown. Every day is in it.
- `for_estimator` feeds SR, the HAC variance and the hypothesis test. Days
  containing a hole are out.

They are named for what they feed, because a reader who finds `daily` and
`daily_clean` will eventually pass the wrong one to the wrong function.

### The HAC lag is stored as a rule

`config.HAC_LAG_RULE` holds the text `floor(4 * (T / 100) ** (2 / 9))`, and
`config.newey_west_lag(T)` computes it. A test evaluates the text and compares
it with the function, so the stored rule cannot quietly become decoration while
a hardcoded integer does the work. Shortening or lengthening the OOS window
recomputes the lag by itself.

---

## Execution and cost model

(frozen before phase 2; changing it after seeing a result invalidates the result)

### Costs: 13 bps per side, 26 bps per round turn

| component | bps per side |
|---|---|
| taker fee | 10 |
| half-spread | 1 |
| slippage | 2 |
| **total** | **13** |

Always taker, never maker. A maker fill needs a queue model and a fill
probability, which are parameters there is nothing here to calibrate them with.
Taker is an upper bound on cost and cannot be tuned in anyone's favour. The
taker fee is the undiscounted one: no BNB discount, no VIP tier.

The three components are booked **separately on every trade**, never as one
number. They are charged at the same proportional rate, so a single number
would produce the same equity curve; they are still split, because "costs were
26 bps" and "the fee was 20, the spread 2, the slippage 4" answer different
questions, and only the second lets a reader check the model against the venue
they care about.

**Declared bias:** a strategy that turns over often is penalised harder than it
would be in reality. The bias under-states performance, which is the acceptable
direction.

Alongside it, always computed: the **breakeven cost level**, the per-side cost
in bps at which the edge disappears. One number, found by re-running the engine
at varying cost rather than by solving on paper, so that what gets measured is
what the engine actually does.

### Fills at `open[i + 1]`

An intent formed at the close of bar i fills at the **open** of bar i+1.
Filling at its close would hand the strategy an hour of knowledge about a move
it cannot have.

**Declared bias:** `open[i+1]` is usually close to `close[i]`, so the model is
optimistic relative to a market order actually sent seconds after the close.
That is what the slippage component is for.

### No intrabar fills, without exceptions

The fill price is always `open[i + 1]`. `high` and `low` are permitted
**solely** as features in `precompute`. No stop, target or trailing exit is
ever filled inside a bar. Exit conditions are evaluated only at a bar's close,
and the exit executes at the next bar's open. Intrabar fills are forbidden
without exceptions.

The reason is that the order in which the high and the low occurred inside a
bar is unknown. Filling at either lets the run pick whichever ordering suits
it, which is free money and plain look-ahead.

`MarketData` carries the full bar - open, high, low, close, volume - and
`precompute` sees all of it. Withholding `high` and `low` would not have been
conservative: they are known at the close of their own bar, so excluding them
was an arbitrary restriction that would have been lifted at exactly the moment
it became inconvenient. The decision is made here, before any strategy exists,
rather than under the influence of one.

**Cost of the extension:** a larger causality surface. Small, because the
causality check is generic in the number of columns; the new columns are
covered by adding fixtures to it rather than by writing a second test. Two
negative tests hold the execution line:
`test_a_stop_expressed_with_the_bars_low_still_fills_at_the_next_open` and
`test_a_strategy_cannot_express_a_fill_price`.

### Sizing: long or flat, full notional

Position state is 0 or 1. No leverage, no partial positions, no shorts.

**Declared cost:** volatility targeting and position scaling cannot be
measured, and those are the strongest levers on a Sharpe ratio there are. They
are cut deliberately: each adds a parameter that would have to be frozen, and
this project measures an engine rather than optimising a result. Extending this
is a new declaration in this file, not a tweak.

### Walk-forward

(frozen 2026-09-18, before any strategy exists)

Walk-forward is the cure for in-sample parameter selection, not a ritual. A
strategy whose parameters were fixed before it saw the data has nothing to
cure, and splitting the sample would hand over T for nothing. So there are two
paths, and which one a strategy takes is **declared before it is written**.

#### Path A - parameters pre-registered, no fitting

Parameters come from outside the sample (literature conventions: MA 50/200,
RSI 14) and are written into this file before the run. The whole sample is out
of sample: T = 1460, no folds, purge moot. Threshold dSR at rho = 0.8: 0.93,
implied strategy SR 1.90.

#### Path B - parameters fitted

Walk-forward below is mandatory.

| | |
|---|---|
| mode | **anchored**, not rolling |
| initial in-sample | **365 days** - anchor: a calendar year, the same unit as the sqrt(365) annualisation |
| out-of-sample block | **91 days** - anchor: a calendar quarter |
| remainder | **complete blocks only**; a partial block is not evaluated |
| folds | 12, which follows from the above rather than being chosen |
| T | **1092 days**, HAC lag 6 from the frozen rule |
| threshold dSR at rho = 0.8 | 1.08, implied strategy SR 2.05 |
| selection objective | **in-sample Sharpe ratio after costs** |
| purge | the strategy's maximum feature lookback |
| embargo | the strategy's label horizon; 0 for signal strategies without labels |
| gap side | **training**, never out-of-sample |

**Anchored, and what it costs.** 1,461 days do not leave enough for a rolling
window: a one-year window would fit on 365 days and throw the rest away. The
cost is that non-stationarity enters the training window and never leaves it,
so late folds are fitted on a mixture of regimes, the quality of the fit is
uneven across folds, and the concatenated out-of-sample series is a mixture
too. Accepted, and named.

**Why purge and embargo come out of training.** The leak is that parameters
were fitted on bars which the first out-of-sample features summarise. Removing
those bars from training removes the overlap at its source; taking them out of
the evaluated block would hide the symptom and cost T as well. **T therefore
does not fall because of purging.** The two shave the same edge, so the binding
constraint is the larger of them rather than their sum: a training window
ending `max(purge, embargo)` days before a block satisfies both.

**The selection objective is frozen because "fitted" is otherwise undefined.**
Maximising return would choose different parameters (more risk); maximising
Calmar would choose different ones again (less drawdown). One objective,
declared, identical in every fold.

**Diagnostic, reported always, never part of the verdict:** the stability of the
selected parameters across the 12 folds. Parameters jumping around the grid
mean the fit is catching noise. It is cheap, and it says more about a strategy
than any single fold's out-of-sample Sharpe ratio.

#### How the 30 tests are spent

| | cost against the budget of 30 |
|---|---|
| Path A, one parameter set | **one test.** A grid of 20 settings burns 20 of 30. |
| Path B, the whole walk-forward procedure | **one test**, whatever the size of the grid searched inside the folds, because selection happens only on in-sample data through a rule declared in advance, so out-of-sample never takes part in the choice. |
| refitting between folds | not a separate test |

The asymmetry is deliberate: Path A spends T, Path B spends attempt budget that
never grows. Past roughly three parameter settings, Path B is the cheaper one.
Path A is only worth it for a strategy with a single canonical parameterisation.

Implementation: [`backtest_lab/eval/walkforward.py`](backtest_lab/eval/walkforward.py),
tests in [`tests/test_walkforward.py`](tests/test_walkforward.py).

---

## Phase 2 - the engine

### What a run produces

Nothing is recomputed from a summary; every series is kept.

| output | where |
|---|---|
| equity curve | `RunResult.equity`, and `runs/<name>/bars.parquet` |
| position, per bar | `RunResult.position` - needed for exposure, not just trades |
| returns, per bar, explicitly | `RunResult.bar_returns` |
| trade log | `runs/<name>/trades.csv` - signal time and price, fill time and price, units, costs, portfolio after |
| costs split into fee / spread / slippage, per trade | same file |
| breakeven cost level | `runs/<name>/metrics.json` |
| Sharpe with 0.4989 and interval, never a point | same file |
| run manifest | `runs/<name>/manifest.json` - config hash, seed, input data hash, code version, timestamp |

### The exit criterion: the hand calculation

Buy-and-hold is the one run whose answer can be written down in closed form. An
intent can first be formed at the close of bar 0, so it fills at the open of bar
1, and the position is never sold, so no exit cost is ever paid:

```
E0       = 10,000.00
c        = 13 bps per side = 0.001300
open[1]  = 20,064.43     2022-09-01 01:59:59.999 UTC
close[-1]= 78,581.29     2026-08-31 23:59:59.999 UTC

notional = E0 / (1 + c)       = 9,987.0168780585
cost     = notional * c       =    12.9831219415
units    = notional / open[1] =     0.497747350812
final    = units * close[-1]  = 39,113.6289209118

engine   final equity         = 39,113.6289209118
difference                    = 0.000e+00
```

Not "agrees to a tolerance": the difference is exactly zero. The check runs on
synthetic data and on the real series on every test run.

### Baseline 1, as a reference number

Full report:
[`reports/baseline-buy-and-hold.md`](reports/baseline-buy-and-hold.md).
This is not a result. There is no strategy to compare it against.

| | |
|---|---|
| total return | 291.14% |
| max drawdown | -53.74%, peak 2025-10-06, trough 2026-06-25, never recovered |
| trades | 1 |
| costs paid | 12.98 of 10,000 |
| breakeven cost per side | 29,164 bps, uninformative at one trade |
| annualised 0.9729 | **0.9729** |
| standard error (HAC, lag 7) | **0.4989** |
| 95% interval, descriptive | **[-0.0049, 1.9506]** |
| T, daily observations | 1460 |

Read the interval before the point estimate. Buy-and-hold over four years of a
tripling market has a Sharpe ratio whose 95% interval **includes zero**. That is
the power limitation from the contract arriving as a measured number rather than
as a prediction: this sample cannot distinguish a Sharpe ratio of 1 from a
Sharpe ratio of 0 even for the baseline, which is why the success criterion
needs a difference of 1.2 to 1.7 before it means anything.

### What is not reported

No strategy Sharpe ratio, because there is no strategy. The attempt counter
stays at 0 of 30.

---

## Baseline 2 - random entries

(frozen 2026-09-18, before any strategy exists)

The question is narrower and harder than "did it beat the market": did the
ENTRIES carry information. Everything else is held equal by construction - the
same number of trades, the same distribution of holding times, the same costs,
the same execution contract - so the only difference between the strategy and a
draw is whether the moments of entry were chosen or rolled.

Matching the trade COUNT alone is not enough, and that is the usual mistake. A
strategy holding for three days at a time and a null holding for three hours at
a time trade equally often and have nothing else in common.

### A strategy spends ONE of the 30, not two

**N = 30 counts strategies.** A strategy's verdict is the CONJUNCTION of two
tests, both at alpha = 0.05/30:

| | against | estimator |
|---|---|---|
| test 1 | buy-and-hold | dSR, Ledoit-Wolf HAC, one-sided parametric |
| test 2 | the random-entry null | empirical p from the null distribution, `p = (k + 1) / (n + 1)` |

A conjunction does not inflate the type I error. The probability of passing
both under H0 is no greater than the smaller of the two individual
probabilities, so no further correction is needed: the pair is strictly
harder than either test alone.

**A strategy that beats buy-and-hold but does not beat random entries of the
same exposure is NOT a success.** This is the most common real outcome and it
is worth stating before anybody has to live with it: beating the market by
being in it is not evidence that the entries were informative.

### Two machineries, labelled

The same separation as between the power sketch and the verdict, for the same
reason. There is no HAC and no dSR in the random-entry branch, because none is
needed: the full null distribution is available, so the p-value is read off it
directly. The Sharpe POINT estimate comes from the shared estimator; its
standard error is discarded there, because the distribution already carries
the uncertainty. `test_frozen_values.py` fails if either module imports the
other.

### The number of draws stays at 1000

**1000 draws**, as declared in phase 0. The discreteness of that grid is real
and was considered: with `p = (k + 1) / (n + 1)` and alpha = 0.00167, a
strategy passes only with **k = 0** - it must beat all 1000 draws - because
`2/1001 = 0.002` already exceeds alpha. At 10,000 draws the same alpha would
admit `k <= 15`, that is the top 0.15%.

It was not raised, and the reasoning is the point rather than the conclusion:

1. **The precedent costs more than the resolution.** Amendment 4 admitted one
   permissive change and fenced it: arithmetic corrections in derived
   quantities, independently verifiable. The number of draws is neither
   arithmetic nor derived - it is a declared parameter of the procedure, and
   raising it would relax the bar. Granting an exception one decision after
   building the fence would make the fence decorative, and the fence is worth
   more than the resolution.
2. **Discreteness makes the test stricter, never looser.** A conservative test
   cannot manufacture a false success. What it costs is power, and this project
   has already pre-registered that it expects to fail on power. Spending a
   little more of what is already the binding constraint changes nothing about
   what gets concluded.
3. **The counter-argument is accepted, not dismissed.** Brittleness is not
   conservatism: a single unlucky draw flipping the verdict is arbitrary. It is
   arbitrary in the direction of not declaring success, which is the safe
   direction here, and the base seed is in the manifest so the verdict is at
   least reproducible. That is a trade, and it is recorded as one.

No supplementary finer p-value is reported either. A number computed at 10,000
draws that would have passed, printed next to a verdict that failed, is exactly
the artefact that erodes a negative result - the same failure mode the contract
already blocked for the Deflated Sharpe Ratio.

### The randomisation, frozen

| | |
|---|---|
| entry moments | uniform over usable bars; **no** matching of hour of day or day of week, because matching would be another parameter |
| holding times | resampled with replacement from the strategy's empirical holding times |
| number of trades | identical to the strategy |
| collisions | a candidate whose holding period would overlap an open position, run past the end, or cover an unusable bar is marked tried **for that trade** and another is drawn; the tried set only grows, so each trade terminates, and it is discarded between trades so a bar rejected for a long hold is still available for a short one |
| unplaceable trades | skipped and counted inside a draw; at the run level the tolerance is **zero** and a shortfall stops the run |
| execution | identical contract: `open[i+1]`, embargo, one-bar intents, 13 bps per side, long/flat, full notional |
| seeds | spawned from one `SeedSequence`; the whole distribution is reproducible from the base seed and does not depend on execution order |


### The exposure-match tripwire

A draw that could not place every trade is not exposure matched, and its lower
exposure makes it easier to beat, so a shortfall biases the test towards a
false success. The tolerance is therefore **zero shortfall across every draw**,
and the anchor is the p-value grid rather than anyone's taste: at 1000 draws
and alpha = 0.00167 the verdict requires k = 0, so the strategy must beat every
single draw, so every single draw has to be a valid member of the null. There
is no level at which "a few bad draws" is harmless when all of them count.

It is a tripwire, not an estimator element: it stops the run for a human
decision and never adjusts a number.

**When it will fire, and why that is correct.** Placing non-overlapping
intervals uniformly at random on a line saturates at about 0.7476 coverage, the
Renyi parking constant - but that figure is for MANY SMALL intervals, and it is
not the whole rule. **Failure depends on coverage AND granularity.** A handful
of very long positions can fail to pack at half that coverage, which is what
happened to `ma-50-200` at an exposure of 0.495 with three trades. See the
finding below.

Either way the honest response is to stop and say so, rather than to compare
the strategy against a null that is quietly thinner than it claims to be. And
when the reason is a small number of long positions, the tripwire is not
obstructing a measurement: a strategy with three entries cannot be told apart
from luck by a null that randomises entry timing, because there are only three
entries to have chosen.


**Known limitation of scope, not a gap.** A strategy whose positions cannot be
placed at random without overlapping - high exposure, or few and very long
positions, or both - is **not measurable by this procedure on this series**, and
the tripwire will say so rather than produce a number. That rules out the
quasi-buy-and-hold class in advance. It is an honest narrowing: the question
this baseline asks - did the entries carry information - stops being answerable
when the strategy is in the market almost all the time, because there is
nothing left for the entries to have chosen.

### What phase 4 could not produce, by construction

This baseline is parameterised by a strategy's trading profile, and no strategy
exists. So phase 4 produced **no numbers at all** - only the mechanism and its
tests, checked against a fixture that decides from the bar index and never
reads a price. That fixture is not a strategy, does not count against the 30,
and is not in the attempt log.

The distribution plot with buy-and-hold marked on it is deferred for the same
reason: drawn against a fixture's profile it would be a picture of the fixture.

Implementation: [`backtest_lab/eval/random_entries.py`](backtest_lab/eval/random_entries.py),
tests in [`tests/test_random_entries.py`](tests/test_random_entries.py).


---

## Phase 5 - what gets measured

(frozen 2026-09-18, before a line of strategy code)

From here the decisions are about WHAT is measured rather than what it is
measured with. No test catches them, because there is nothing to test: there is
only a choice.

### What the author had already seen

The honest answer to "was any part of this choice made under the influence of
something already seen in this data" is **I do not know**, and "no" would be
false. What had been seen, and how each could steer a choice:

| seen | how it could steer |
|---|---|
| the window ends after a **-53.7% drawdown** (2025-10-06 to 2026-06-25, never recovered) | any trend-following or stop-loss design could be proposed because there is a large drawdown to avoid. That is precisely where their advantage lies |
| the largest hourly moves cluster in 2022-2023, calmer in 2025-2026 | steers towards or away from volatility-based designs |
| baseline SR 0.97 and a threshold near 1.9 | tells the author what SHAPE of strategy could pass at all, pushing towards low-exposure, highly selective constructions. The power table is itself knowledge derived from this data |
| price levels: ~20k in 2022, ~85-107k in 2025, ~58-78k in 2026 | steers any threshold expressed in price |

This table stays in the record. It is not a disqualification, and it is not
laundered by handing the choice to someone else who has seen the same reports -
that moves the contamination somewhere that leaves no trace in the commits.

### The procedure, frozen

**The whole list is frozen at once, in a declared order, before the first run.
All of them are run. All of them are reported. No stopping after a good one.
Nothing added after a result is seen.**

This does not remove the contamination in the choice of classes. What it does
is reduce it from a SEQUENCE of decisions, each of which sees the result of the
last, to ONE decision taken once and documented. The contamination of a
sequence is unbounded; the contamination of a single choice is bounded and a
reader can falsify it.

### The provenance criterion

> The convention was published before the start of the sample, by someone who
> never saw it.

The only selection rule that survives the table above, because it puts the
parameters outside the sample and outside the author.

### The declared list

| # | strategy | source | year | lookback |
|---|---|---|---|---|
| 1 | Dual moving average crossover, 50/200 | Brock, Lakonishok and LeBaron (1992), *Journal of Finance*, "Simple Technical Trading Rules and the Stochastic Properties of Stock Returns" | 1992 | 200 days |
| 2 | Donchian channel breakout, 20/55 | the Turtle trading rules, Dennis and Eckhardt; later published by Faith (2007) | 1983 | 55 days |
| 3 | RSI(14), 30/70 thresholds | Wilder (1978), *New Concepts in Technical Trading Systems* | 1978 | 14 days |

Every year is earlier than 2022-09, the start of the sample.

**Budget: 3 of 30 once all three have run.** Parameter variants count
separately - a second setting of the same strategy is a second test. Written
down here because the temptation will arrive later, phrased as "just checking".

### Path A, and what it costs

Parameters are pre-registered, nothing is fitted, the whole sample is out of
sample. Chosen because power is the binding constraint and path A keeps the
larger T, and because it makes the contamination question answerable: path B
would require choosing a grid after seeing the data, which is the thing the
table above warns about.

**The cost:** no adaptation at all. A strategy whose canonical parameters do not
suit BTC on an hourly bar will fail for that reason rather than because the idea
is wrong. That is a real loss of information, and it is the honest one.

### Day-to-hour translation

**`lookback_bars = lookback_days * 24`.** One rule for every strategy at once,
no per-strategy choice. All three conventions are daily-bar conventions, and 50
hourly bars would be a new parameter that merely looks canonical.

**The option that was rejected, so that its cost is visible.** The cleanest
reading of the conventions would be to compute the features on a daily
resampling, form one signal per day at the close of the last bar of the UTC day
and fill at the next open. That is the convention exactly as published. It was
rejected because resampling introduces the largest look-ahead surface in this
repository - `label` and `closed`, the UTC day boundary, the incomplete final
day - which is exactly the class the causality check only catches if somebody
thinks to write the right fixture. The `* 24` rule gives a practically
identical indicator (a 1200-bar average is a 50-day average) without that
surface.

**The cost of `* 24`:** the strategy gets up to 24 times more decision points
than the convention intends, trades more often and pays more costs; a crossover
is evaluated at hourly frequency, which is not what Wilder or Dennis had in
mind. That is a real change of behaviour, not only of resolution.

### Warm-up: excluded, globally

A bar inside a strategy's warm-up is not the strategy choosing to be out of the
market. The strategy does not exist yet. Counting those days as flat feeds zero
returns into the estimator, understating variance and mean at once, and mixes a
measurement of a signal with a measurement of its absence.

**This is the same error as writing zero instead of NaN on a bar with no
published price, which the defect policy rejected in phase 2.** That is the
precedent this follows.

The window is **global**, not per strategy: it begins after the maximum lookback
on the whole declared list, computed from the list. A per-strategy warm-up would
give each strategy its own T, its own HAC lag from the frozen rule and therefore
its own threshold - thirty criteria and no comparability - and would break the
shared evaluation calendar already frozen for the baselines.

**The cost, paid knowingly:** RSI(14) needs 14 days and loses 186 more through
no fault of its own. Excluding warm-up is not free, it is asymmetric. That is
the price of one criterion for everything.

| | |
|---|---|
| warm-up | 200 days, the longest lookback on the list |
| evaluation window | 2023-03-20 to 2026-08-31, **1261** calendar days |
| days excluded by the defect policy | 1 (2023-03-24) |
| **T** | **1260** |
| HAC lag from the frozen rule | 7 |
| threshold dSR at rho = 0.8 | 1.00, implied strategy SR 1.98 |

Nothing in that table is written into the code. The window is derived from the
declared list by `eval/window.py`, and
`tests/test_frozen_values.py` recomputes every figure above from it, so changing
the list or the translation rule moves the window and fails rather than leaving
a stale number behind.

Implementation: [`backtest_lab/eval/window.py`](backtest_lab/eval/window.py),
tests in [`tests/test_window.py`](tests/test_window.py).


---

## Results

Full report: [`reports/declared-strategies.md`](reports/declared-strategies.md).
All three were frozen as a list before any ran, all three ran, and all three are
here. None was reported alone.

**What this sample licenses.** About the market: nothing. About the procedure: a
great deal. That is a statement of scope, not modesty. Three strategies on one
instrument over one window cannot say whether trend following works; they can
say precisely what this measurement apparatus does when it meets a real
strategy, and two of the three answered that question rather than the market's.

Evaluation window 2023-03-20 to 2026-08-31, T = 1260, HAC lag 7. Buy-and-hold on
the same window: **SR 0.9045, SE 0.5280**.

| # | strategy | SR | SE | dSR vs B&H | z | p | rho | random-entry p | outcome |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `ma-50-200` | 0.6329 | 0.5092 | -0.2716 | -0.697 | 0.757 | 0.750 | null not constructible | **FAIL-measured** |
| 2 | `donchian-20-55` | 0.5654 | 0.5376 | -0.3390 | -0.728 | 0.767 | 0.618 | 0.3686 | **FAIL-measured** |
| 3 | `rsi-14-30-70` | undefined | - | - | - | - | - | - | **FAIL-degenerate** |

Rejection needed z > 2.935. The closest was **3.63 standard errors away, on the
wrong side**. Both strategies that traded earned a LOWER Sharpe ratio than
holding the asset, so the one-sided test was never in question: there was no
edge whose significance needed testing.

### The correlations the power table was parameterised by

The pre-registration priced the threshold as a function of rho, and this is the
first moment at which that parameter can be measured rather than assumed.

| strategy | measured rho | realised HAC SE(dSR) | ex-ante sketch SE at the same rho |
|---|---|---|---|
| `ma-50-200` | 0.7503 | 0.3895 | 0.3807 |
| `donchian-20-55` | 0.6183 | 0.4655 | 0.4706 |

Both land inside the 0.6 to 0.8 band the table assumed, so the pre-registered
thresholds were parameterised in the right region rather than a convenient one.
The iid sketch came within 2.3% and 1.1% of the realised HAC standard error.

**What that agreement does NOT establish.** Both numbers are computed from
T = 1260 daily observations. They agree because they make the same assumption
about how much independent information the sample contains, not because that
assumption was checked. For `ma-50-200` it is wrong - see the limitation below -
and the two would agree just as closely if it were wrong for both.

This comparison is a diagnostic on a different question - how well the ex-ante
planning approximation matched - and not a second answer to the verdict. Neither
number moves either verdict, which is the condition under which supplementary
analysis is admissible here at all.

### 1. `ma-50-200` - FAIL-measured, and borderline for a different reason

**What it did.** Long whenever the 1200-bar average was above the 4800-bar one.
In 1261 days that happened **three times**, held for 161, 178 and 286 days, for
an exposure of 0.495 and 8 fills in the window.

**Why it lost.** It was in the market for half the window and earned SR 0.6329
against the baseline's 0.9045. Being long half the time in a window that rose
produced less risk-adjusted return than being long all of it, after identical
costs. dSR = -0.2716, z = -0.697.

**Why it is borderline in a way the number does not show.** The standard error
of 0.5092 is computed from 1260 daily observations, but the strategy made three
decisions. The effective sample size is far closer to three than to 1260, and
the HAC lag of 7 from the frozen rule cannot see the autocorrelation of a
position held for 286 days. **That standard error is understated, and by an
unknown amount.**

**Not fixed, deliberately.** A block bootstrap over trades, or a standard error
that depends on the trade count, would be a new parameter introduced AFTER
seeing that the result was degenerate. A minimum trade count would be a
threshold chosen after the fact. Both are recorded as a known limitation
instead. The understated standard error worked in the strategy's favour - a
smaller SE makes z larger - and it did not help: z was negative.

**The null could not be built.** Two draws in a thousand failed to place three
blocks that large without overlap, and the tolerance is zero. See the finding
below.

### 2. `donchian-20-55` - FAIL-measured

**What it did.** Turtle System 2: long on a close above the previous 55-day
high, out on a close below the previous 20-day low, channels excluding the
current bar. 24 fills, exposure 0.372.

**Why it lost.** SR 0.5654 against the baseline's 0.9045, dSR = -0.3390,
z = -0.728. It traded eight times as often as the crossover and ended in the
same place: less exposure, less return, no compensating reduction in risk.

**The one strategy of the three that the whole apparatus could actually
measure.** Enough trades for the random-entry null to be constructible, enough
of them to make the daily standard error mean roughly what it says. Its
random-entry p of 0.3686 says that **368 of 1000 random entry timings, with its
own holding-time distribution and its own costs, did at least as well.** That is
the cleanest single number in this report: the entries carried no information,
measured directly rather than inferred.

### 3. `rsi-14-30-70` - FAIL-degenerate

**It never took a position.** Not once in 1461 days.

**Why.** The frozen translation `lookback_bars = lookback_days * 24` turns
Wilder's 14-period RSI into a 336-bar one. Wilder's smoothing over 336 bars is
so heavy that over the whole sample the indicator stayed inside
**[40.1, 64.7]** - it never came within ten points of the 30 and 70 thresholds
that are the strategy. A 14-day oscillator and a 336-bar oscillator are not the
same instrument with a finer clock; they are different instruments.

**This was predicted, in writing, before the run.** The declared cost of path A
was "a strategy whose canonical parameters do not suit BTC on an hourly bar will
fail for that reason rather than because the idea is wrong". The declared cost
of the `* 24` rule was that a convention transplanted to another timeframe is no
longer that convention. Both materialised at once, in the most literal form
available: not a distorted result, no result at all.

**It still spends one of the 30.** See the attempt counting rule.

**What it would have taken to avoid.** The rejected option (c) - resample to
daily bars, signal once a day - would have run the convention as published and
RSI would have traded. It was rejected because resampling is the largest
look-ahead surface in this repository. That trade was made in advance and this
is its bill: a strategy lost to a rule that exists to prevent a subtler error
than the one it caused.

### How an attempt is counted

(frozen 2026-09-18, after the first degenerate result and before anything else
was decided about it)

> An attempt spends one of the N declared tests when its config has been
> executed on the evaluation data, **regardless of the outcome** - including
> when it never traded, when the null could not be built, and when the engine
> refused to run it.

Two reasons, the second decisive:

1. If a degenerate attempt did not count, **the budget would become a function
   of the result**. Whether it counts would be settled after seeing that the
   null could not be built. That is the pattern the contract blocks everywhere
   else.
2. Exempting degenerate results creates a **free search channel**. Try fifty RSI
   parameterisations, most of which never trade, count only the ones that do,
   and multiple testing has been laundered at zero budgetary cost.

The taxonomy above - FAIL-measured against FAIL-degenerate - is reporting, kept
deliberately separate from the budget. The budget counts attempts; the taxonomy
says what kind of failure each was.

### What the pre-registration has and has not survived

The prediction was that no declared strategy would meet the success criterion.
Three have now failed to. **It would be wrong to call that three tests of the
prediction.**

- `rsi-14-30-70` never traded. It tested the translation rule, not the
  prediction.
- `ma-50-200` made three decisions. Its standard error does not mean what its
  T says, so its verdict is weak evidence about anything.
- `donchian-20-55` is the one attempt where the whole apparatus ran end to end
  on a strategy it could measure.

**The prediction has been tested once, not three times.** Recorded here because
"3 of 30, all rejected" will read, in six months, as a stronger verification
than it was.

---

## If anyone ever comes back

**Not a next step and not a phase 7.** This repository is closed, and calling
anything a next step would suggest otherwise.

Extending the sample - a longer history, a second instrument, a lower timeframe -
is a **possible new study that could reuse this engine**. It would need its own
gate, its own pre-registration, and its own attempt counter starting at zero,
because it would be a different measurement rather than more of this one.

The question of a second strategy list on THIS sample is closed, not open: it
would spend budget, buy no power, and each new list would see the results of the
one before.

Four decisions would be waiting at that gate. This is a note in case of return,
not a task list:

1. **Which variable to extend.** A longer BTC 1h history attacks T directly. A
   second instrument or a lower timeframe adds cross-sectional or
   microstructural problems on top of the power problem.
2. **A cost model per epoch.** 13 bps per side is understated for 2017-era
   crypto, and this matters more than it looks: **it would be the first bias in
   this project pointing the WRONG way**. Every declared bias here so far
   under-states performance. A cost model too cheap for an early epoch would
   flatter a strategy in exactly the period a longer history adds.
3. **The tripwire thresholds against worse data.** The defect tripwire was set
   against a series that turned out to be almost perfect. An older or thinner
   series would exercise it properly, and 0.1% may be the wrong number there.
4. **Whether the strategy list stays the same.** It could not simply be reused:
   these results are now known, so reusing the list is a choice made with
   knowledge of how it performed.

---

## Closing statement

The repository is finished as a measurement instrument. Not abandoned, not
paused: the thing it was built to find out has been found out.

### What was measured

- That an honest backtest of this shape can be built, and that its arithmetic
  can be checked against closed forms rather than against itself. The engine
  agrees with a hand calculation of buy-and-hold to **exactly zero** difference.
- That the rigour machinery catches real defects, not hypothetical ones. Three
  are in Findings, one of which would have produced a **false success** out of
  floating-point noise at exactly the correlations where a strategy is most
  likely to be tested.
- **The power of this sample.** At T = 1260 and alpha = 0.05/30, a strategy must
  reach a Sharpe ratio near 1.98 to be distinguishable from buy-and-hold. The
  measured correlations, 0.75 and 0.62, confirm the threshold was priced in the
  right region rather than a convenient one.
- That three canonical strategies, declared in advance and run without
  adaptation, do not come close: the nearest was 3.63 standard errors on the
  wrong side.

### What was not measured, and never will be here

About the market: **nothing**. Three strategies on one instrument over one
window cannot say whether trend following works, and this repository never
claimed a design that could.

### Why it stops at 3 of 30

Not fatigue. A measurement. Three facts, each established in phase 5 rather
than assumed:

1. The threshold needs a Sharpe ratio near 1.98, and the measured correlations
   confirm that number is not an artefact of a bad assumption.
2. A long lookback produces too few trades for the standard error to mean what
   it says, or for the random-entry null to be constructible at all.
3. A short lookback, under the frozen `* 24` rule, stops being the convention
   it was taken from.

That is not the bad luck of three choices. It is a description of the space: on
BTC at an hourly bar, under path A and at this T, the class of strategies that
are **simultaneously measurable and canonically parameterised** is narrow. The
remaining 27 attempts would fail in the same three ways, while each new list
would be more contaminated than the last, because it would see the results of
the one before.

**The budget of 30 was declared before the power of the sample was known. The
power is now measured, and it says the remaining attempts have nothing to
measure.** That is a result, not a resignation.

### What it cost to stop, stated honestly

Nothing that might have worked on this sample will ever be measured here. If
something existed inside the narrow class of measurable, canonically
parameterised strategies, it will not be found. That is a real loss and it is
not softened by the reasons for accepting it.

### The option that was not taken

Extending the sample - a longer history, a second instrument, a lower timeframe -
attacks the right variable. It attacks T, which is power, rather than attacking
the choice of strategy. It remains defensible and it is not what happened here,
because it is a **new declaration and a different project**: phase 1 from
scratch, a full defect policy for a new instrument, and the timestamp
synchronisation problem deliberately cut out at the start. It would also be the
first decision in this repository taken after seeing a result. If it is ever
done, it belongs behind a new phase 1 gate, not at the end of this one.

A second strategy list on **this** sample was the worst of the three options:
it spends budget, buys no power, and its contamination grows with every list.

### Declared and not implemented

Three things the contract or the phase plan mentions that were deliberately not
built. Each is listed with its reason, because a plan that quietly drops items
is a plan nobody can check.

**Baseline 3, permutations of trade order.** Not implemented. It is a
path-sensitivity test rather than a baseline - the README said so before any of
this ran - and at three trades the permutation of three elements has six
orderings, which is not a distribution. For the one strategy with enough trades
it would have tested path sensitivity, not edge, and nothing in the verdict
depends on it.

**Deflated Sharpe Ratio.** Not implemented. With 3 attempts out of 30 the
deflation changes nothing that matters, and reporting it beside three negative
verdicts is exactly the construction blocked by Interpretive precedent I: an
alternative number printed next to a negative verdict erodes it, however
correctly it is computed.

**Paper trading.** Not in this repository, under any circumstances. It would be
a separate declaration with separate criteria, and it would require a strategy
that had passed the verdict. None did.

**Each of the three has a test asserting its own absence**, and that is a
pattern rather than a precaution. A reason in the README plus the code in the
package is worse than either alone: a reader cannot tell which version is in
force, and the sentence explaining why something was not built is the least
likely thing to be updated when somebody builds it. Anything deliberately not
implemented gets a test that fails if it appears.

### The state was checked before it was declared

Seven hash checks ran before the word "closed" was written: the raw parquet
against its manifest and against this file, the raw content hash against both,
the clean content hash against both, and that the clean layer was built from
this particular raw file. All seven passed.

Closure without that would have been a declaration, not a state.

### Reproducing all of it from nothing

The data is not in git - see Raw data for why - so reproduction starts by
rebuilding it from the exchange's own archives and verifying it against the
exchange's own checksums. That is stronger than shipping a copy: it does not
require trusting this repository.

```
pip install -r requirements.txt

python scripts/download_raw.py --symbol BTCUSDT --interval 1h \
    --start 2022-09 --end 2026-08
python scripts/completeness_report.py \
    --parquet data/raw/BTCUSDT-1h-2022-09-to-2026-08.parquet
python scripts/verify_against_api.py \
    --parquet data/raw/BTCUSDT-1h-2022-09-to-2026-08.parquet
python scripts/clean_data.py \
    --raw data/raw/BTCUSDT-1h-2022-09-to-2026-08.parquet
python scripts/verify_returns.py \
    --clean data/clean/BTCUSDT-1h-2022-09-to-2026-08.clean.parquet
python scripts/run_baseline.py \
    --clean data/clean/BTCUSDT-1h-2022-09-to-2026-08.clean.parquet
python scripts/run_declared_strategies.py \
    --clean data/clean/BTCUSDT-1h-2022-09-to-2026-08.clean.parquet

python -m pytest tests
```

The content hashes quoted in this file are the check: if the rebuilt data hashes
match, every number below them follows from code that is here.


---

## Findings

Defects the rigour machinery caught, kept because a repository that only
records its successes is not evidence of anything. The last of them is the
author's own procedural failure, reported without being asked, for the same
reason.

### A verdict assembled entirely from rounding error

**Found:** 2026-09-18, by the scale-invariance test of the dSR estimator,
before that test had been written down - it was being drafted when the case
was tried by hand.

**What happens.** The Sharpe ratio is invariant to scaling, so for two exactly
proportional return series dSR is zero for every possible sample. The influence
series that carries the variance cancels term by term - analytically to zero,
in floating point to about 1e-16. The estimate cancels the same way. The z
statistic is their ratio, so it was computed as one rounding residue divided by
another. It came out **z = -5.45**, entirely from noise, and the sign was an
accident of the bits.

**Why it is dangerous rather than untidy.** The case is not hypothetical: the
exposure-matched baseline is by construction a scaled copy of buy-and-hold, and
any strategy that tracks the market closely approaches it. At correlations near
one the estimator would have produced **false rejections of H0** - that is, a
declared success - out of arithmetic noise, at exactly the point where a real
edge is hardest to distinguish and a spurious one is most tempting to believe.

**The fix.** Both the estimate and the variance are compared against the size
they would have had if the terms had not cancelled. Below a relative threshold
of 1e-12 they are treated as exactly zero, z is zero, and H0 stands. A separate
test checks that the rule eats cancellation and not signal: a scaled series
plus a genuine small difference still produces a finite, correct z.

**What it cost to find:** one test, written because a reviewer asked for an
invariance that looked too obvious to be worth checking.


### A frozen number that would have silently stopped being true

**Found:** 2026-09-18, while writing the walk-forward fold generator.

**What happens.** The one hole in the dataset, 2023-03-24, falls inside the
first training window, which runs 2022-09-01 to 2023-08-31. So it never reaches
an evaluated block, and T is 1092 rather than 1091. That is correct today and
it is correct only because the in-sample window happens to be 365 days long.

Change the in-sample window to anything shorter than about 205 days and the
halt moves into an evaluated block. T drops by one, the HAC lag may follow, and
the README keeps stating the old numbers. Nobody edits a wrong digit; a right
digit stops being right.

**The fix is a test, not a note.**
`test_walkforward.py::test_the_excluded_day_falls_inside_the_first_training_window`
asserts the halt is inside fold 1's training range and inside no test block.
A note would have been read once. The test is read on every run.

**The general shape.** A frozen constant can be invalidated by a change to a
different frozen constant, without either of them being edited wrongly. Where
one number is true only because of another, the relationship is what needs the
test, not the number.


### A null that cannot be built, at half the coverage the documentation predicted

**Found:** 2026-09-18, by the exposure-match tripwire firing on the first real
strategy.

**What happened.** The tripwire fired for `ma-50-200` at a mean exposure of
0.495, well under the 0.7476 the documentation named. Two draws in a thousand
failed to place all the trades, and the tolerance is zero.

**Why the documentation was incomplete.** The Renyi parking constant describes
saturation for MANY SMALL intervals. This strategy has THREE, of 161, 178 and
286 days, covering half a 1261 day line. Placing three blocks that large at
random fails sometimes at any coverage worth mentioning. **The limit is not
coverage alone, it is coverage AND granularity**, and the README said only the
first half of that.

**What it means, beyond the arithmetic.** A strategy with three entries cannot
be told apart from luck by a null that randomises entry timing, because there
are only three entries to have chosen. The tripwire is not obstructing a
measurement here; it is reporting that the measurement does not exist. That is
the more useful output.

**Not changed:** the zero tolerance stays. Loosening it would let a verdict
exist where the frozen rule says none does, which is permissive, and the rule
was frozen before any of this ran. The documentation was corrected; the rule was
not.


### Execution before confirmation, self-reported

**Found:** 2026-09-18, by the author of the mistake, unprompted.

**What happened.** The closing decision was requested as "write which option you
choose and why, before you start anything". The choice was stated in the first
line of the reply and then executed in the same turn, without waiting for
confirmation.

**Damage: none.** Closure adds nothing, removes nothing, and is reversible by a
commit. That is exactly why it is worth recording rather than why it is not.

**The pattern has a name: acting before confirmation because the actor judged
the risk to be low.** The judgement happened to be right. The same structure
applied to the option that was not chosen - extending the sample - would have
produced a phase 1 rebuild in the wrong direction, and the risk assessment that
licensed it would have looked identical from the inside beforehand. A control
that only binds when the actor already agrees with it is not a control.

**Why it is in Findings.** The repository is a record of what the process
produced, and a process that produces a self-reported procedural failure with
nobody asking is producing the thing it was built for. A findings section
containing only other people's mistakes would be evidence of something else.


---

## How I know the engine is not lying to me

Three tests. No metric in this repository means anything until all three are
green.

### The causality check

[`backtest_lab/testing/causality.py`](backtest_lab/testing/causality.py).
For random k, features are computed on `df[0:k]` and on the whole frame, and
the first k rows are compared exactly. A difference means the feature at bar i
depends on a bar after i.

This is a stronger guarantee than the engine loop. The loop protects against a
mistake nobody makes on purpose. This protects against the ones that arrive by
accident and survive code review. Five of them are in the test file as negative
controls, and each one must fail the check:

| mistake | why it passes review |
|---|---|
| `rolling(21, center=True)` | looks like an ordinary moving average |
| `bfill()` | looks like filling a gap |
| `(x - x.mean()) / x.std()` over the full sample | looks like normalisation |
| `resample('1D', label='left')` | looks like a daily aggregate |
| `shift(-1)` | the one nobody makes |

### The hand-calculation check

`tests/test_engine.py::test_buy_and_hold_equals_the_hand_calculation`, and the
same check on the real series. Buy-and-hold is the one run with a closed form,
so a single assertion catches an off-by-one in the indexing, a cost charged
twice, a lost bar, a wrong daily aggregation and a broken equity curve at once.
If it fails, nothing else in this repository is worth computing.

Around it, the checks that would be pointless on their own but nail down the
pieces: a null strategy must return exactly the initial capital; two identical
runs must agree bit for bit; zero costs must beat real costs when trading often;
and a fixture that is handed the next bar's return must produce an equity curve
that never falls, because an engine that fails to reward foresight would also
fail to show a real edge.

### The hole check

Note what the check asserts, because it is the opposite of what it asserted
before amendment 1. Carrying a position through a hole is the policy; changing
one there is the violation. So the invariant is not "flat inside the hole", it
is **zero position changes on embargoed bars**: no fill inside the hole, and
none on the first fully observed bar after it either.

A strategy that wants to be fully invested on every bar and a strategy that
wants out the moment the hole starts are both run through the gap policy. The
first must stay invested across the hole; the second must not get out until
`j + 1`. Both must show zero changes on embargoed bars.

### Frozen values have one home

Every number frozen in this README and used in code is stored once, in
[`backtest_lab/config.py`](backtest_lab/config.py), and
[`tests/test_frozen_values.py`](tests/test_frozen_values.py) parses this file
and compares it against the config. If the two ever disagree, the test fails
and says which value drifted.

Covered: N = 30, alpha, the Bonferroni per-test alpha and its critical z,
the sqrt(365) annualisation, X = 24, the D2 tolerance of 1s, and the 0.1%
tripwire. The HAC lag and the critical z are stored as rules and computed,
never as results.

### Return verification

[`reports/return-extremes-BTCUSDT-1h.md`](reports/return-extremes-BTCUSDT-1h.md).

The completeness report quotes 6.24% as the largest hourly move, which is an
absolute maximum and therefore says nothing about direction. Signed:

| | value | when (UTC) |
|---|---|---|
| largest up hour | +5.8715% | 2022-11-10 13:00 |
| largest down hour | -6.2448% | 2023-04-26 19:00 |

The worst hour is below -6% and is worse than the best hour is good, which is
the expected shape. Had the minimum come out milder than -6%, that would have
been reported as a suspected wrong column or a silently stitched series.

Two mechanical checks on where the extremes land, both passed:

- **month boundaries:** 0 of the top 10 moves sit at a month boundary. A bad
  concatenation of 48 monthly archives would put them there.
- **volume:** all top 10 moves happened at or above the 88th percentile of
  volume, 8 of them above the 97th. A large price move on ordinary volume is a
  data artefact until proven otherwise.

The dates are printed in full in the report rather than annotated with event
names here. The checks assert what the data would have to look like if nothing
had happened in the world; what did happen is the reader's to match.

---

## Status

**Closed 2026-09-18.**

- Phase 0 (contract) — frozen before any code.
- Phase 1 (data) — 35,063 bars, checksum-verified, cross-checked against the
  REST API, completeness reported.
- Data defect policy — frozen, implemented, applied. Amended twice, both times
  more conservatively.
- Phase 2 (engine + baseline 1) — engine agrees with the hand calculation to
  exactly zero.
- Pre-registration — written before any strategy existed.
- Verdict estimator and both baselines — built and tested before there was
  anything to judge.
- Phase 5 — three declared strategies run, all three failed. Two measured, one
  degenerate: the prediction has been tested once, not three times.
- **Attempts: 3 of 30. The remaining 27 are unused, not withdrawn.**
- Findings: four - three technical, one procedural and self-reported. One of
  them would have produced a false success.
- Not implemented, with reasons: baseline 3, the Deflated Sharpe Ratio, paper
  trading.

Nothing here is ready to trade with real money, and nothing here claims to be.
