# Baseline 1 - buy and hold

A reference number, not a result. No strategy exists yet, so there is
nothing to compare this against and nothing to conclude from it.

- Input: `9243ad3f210738fd8a7fc3dd6e8b8d5b9668cc4fe77fbd1b4813bba0eb184817` (clean layer content hash)
- Config hash: `b362364b86b5af4f1f4dd24ee3526d12f06f56f54d029c389552703687691e22`
- Code version: `96be3054c8a75996e19dcefb7a323f1635433109-dirty`
- Run at (UTC): 2026-09-18T12:33:36.908268Z

## The hand calculation

Buy-and-hold is the one run whose answer can be written down in closed
form. An intent can first be formed at the close of bar 0, so it fills
at the open of bar 1; the position is never sold, so no exit cost is
ever paid.

```
E0       = 10,000.00
c        = 13 bps per side = 0.001300
open[1]  = 20,064.43   (2022-09-01T01:59:59.999000+00:00)
close[-1]= 78,581.29   (2026-08-31T23:59:59.999000+00:00)

notional = E0 / (1 + c)      = 9,987.0168780585
cost     = notional * c      = 12.9831219415
units    = notional / open[1]= 0.497747350812
final    = units * close[-1] = 39,113.6289209118

engine   final equity        = 39,113.6289209118
difference                   = 0.000e+00
```

The two agree to floating-point precision. The same check runs on every
test run as
`tests/test_engine.py::test_buy_and_hold_equals_the_hand_calculation`.

## The single trade

| field | value |
|---|---|
| signal time (close of bar 0) | 2022-09-01T00:59:59.999000+00:00 |
| signal price (close[0]) | 20,064.43 |
| fill time (open of bar 1) | 2022-09-01T01:59:59.999000+00:00 |
| fill price (open[1]) | 20,064.43 |
| units | 0.497747350812 |
| notional at mid | 9,987.016878 |
| fee | 9.987017 |
| spread | 0.998702 |
| slippage | 1.997403 |
| cost total | 12.983122 |
| cash after | 1.215e-12 |

## Numbers

| metric | value |
|---|---|
| initial capital | 10,000.00 |
| final equity | 39,113.63 |
| total return | 291.14% |
| max drawdown | -53.74% |
| mean exposure | 1.0000 |
| trades | 1 |
| costs paid (fee / spread / slippage) | 9.9870 / 0.9987 / 1.9974 |
| breakeven cost per side | 29,164 bps |

**The breakeven figure carries no information in this run.** With a
single trade, the cost at which the edge disappears is by
construction the total return itself, so quoting it as "survives
291% of costs" would be quoting the return twice under a second
name. The metric starts meaning something at more than one trade.

### Where the drawdown happened

A drawdown number cannot be checked against anything on its own. Its
dates can.

| | |
|---|---|
| peak | 2025-10-06T18:59:59.999000Z at 62,721.73 |
| trough | 2026-06-25T13:59:59.999000Z at 29,013.78 |
| recovery | never, inside this window |
| unusable bars inside the window | 0 |

The window contains no unusable bars, so every point of the equity
curve inside it was marked to a published price. In particular it
does not span the 2023-03-24 halt, so the depth needs no caveat.

## Sharpe ratio, never as a point

| quantity | value |
|---|---|
| annualised SR | 0.9729 |
| standard error (HAC) | 0.4989 |
| 95% interval (descriptive) | [-0.0049, 1.9506] |
| T, daily observations used | 1460 |
| HAC lag from the frozen rule | 7 |
| days excluded from the estimator | 1 (2023-03-24) |

The interval is two-sided, 95%, and descriptive. It is **not** the
verdict threshold. The verdict is a one-sided test on the DIFFERENCE of
two Sharpe ratios at alpha = 0.05/30, and it does not exist yet.

Note the width. The standard error is around 0.50, which is the power limitation from the
contract arriving as a measured number rather than as a prediction.
