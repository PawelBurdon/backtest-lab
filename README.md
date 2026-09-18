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

What to do about them is not decided here. It is a contract-level decision and
it is still open.

---

## Status

- Phase 0 (contract) - done, commit 47c92ae.
- Phase 1 (data) - done. Raw data frozen, hashed, cross-checked, completeness
  report published. The gap policy parameter X is still unset.
