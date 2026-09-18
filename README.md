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

## Raw data hash

Raw data is downloaded once, written to parquet, hashed, and the hash recorded
here. It is never re-downloaded during the research.

**SHA-256 = (no data downloaded yet — phase 1)**

---

## Status

Phase 0 (contract) — done. Nothing else exists yet, by design.
