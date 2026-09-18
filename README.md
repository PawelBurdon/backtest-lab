# backtest-lab

A backtesting engine built so that its author can know it is not lying to him.
This is **not** a project about making money. The value of this repository is the
rigour of the measurement.

Instrument: BTC/USDT spot, Binance, 1h candles, target 3–4 years of history.

Contract frozen on: 2026-09-18, before any engine code existed.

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
| - | -           | -           | -          | -      |

**Used: 0 of 30.**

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

The raw parquet is **not** committed to git history. The Binance Terms of Use
could not be read programmatically to confirm whether redistributing historical
market data in a public repository is permitted; the terms pages served only a
shell without the clauses. Unclear means the conservative branch, because git
does not forget: a file committed and later found to be undistributable is
still in every clone.

What is committed instead is
[`data/raw/BTCUSDT-1h-2022-09-to-2026-08.manifest.json`](data/raw/BTCUSDT-1h-2022-09-to-2026-08.manifest.json),
which carries the SHA-256 of all 48 source archives, plus
[`scripts/download_raw.py`](scripts/download_raw.py). Together they rebuild the
identical file and verify it against Binance's own published checksums, so the
hash in this README is falsifiable by a third party rather than decorative for
as long as the archives stay up. When the repository gets a remote, the parquet
goes there as a release asset, not into the history.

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

## How I know the engine is not lying to me

The engine does not exist yet. These are the parts of the answer that do.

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

- Phase 0 (contract) - done, commit 47c92ae.
- Phase 1 (data) — done. Raw data frozen, hashed, cross-checked, completeness
  report published.
- Data defect policy — frozen, implemented, and applied. X = 24. Amended twice
  on 2026-09-18, both amendments more conservative, both recorded in the
  changelog.
- Phase 2 (engine) — not started.
