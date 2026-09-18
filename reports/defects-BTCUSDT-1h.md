# Defect report - BTCUSDT 1h

The frozen defect policy applied to the frozen raw data. Nothing here
is interpolated or forward filled; defective bars are treated as
missing and left empty.

- Raw parquet SHA-256: `1225bc3bec7434139aee77d52a60e8d7c52d0f758e97b21cd526cd47ada5027f`
- Clean content SHA-256: `9243ad3f210738fd8a7fc3dd6e8b8d5b9668cc4fe77fbd1b4813bba0eb184817`
- Built (UTC): 2026-09-18T12:00:37.484538Z

## Rules as applied

| rule | text |
|---|---|
| D1 | `trades == 0 OR volume == 0` |
| D2 | `abs((close_time - open_time + 1ms) - interval) > 1000ms` |
| segment split | hole longer than 24 bars |
| tripwire | defective bars above 0.1% of the grid |
| HAC lag | `floor(4 * (T / 100) ** (2 / 9))` |

## Counts

| metric | value |
|---|---|
| nominal grid bars | 35064 |
| bars published | 35063 |
| bars never published | 1 |
| bars defective (D1) | 1 |
| bars defective (D2) | 1 |
| bars unusable (missing or defective) | 2 |
| unusable fraction | 0.005704% |
| tripwire limit | 35.1 bars |

## Signatures (logged, never exclusion criteria)

| signature | bars |
|---|---|
| O == H == L == C | 1 |
| open == previous close | 17573 |

## Defective bars

| close time (UTC) | D1 | D2 | volume | trades | reported close |
|---|---|---|---|---|---|
| 2023-03-24T12:59:59.999000Z | True | True | 0.0 | 0 | 2023-03-24T12:39:41.646000Z |

## Holes

| start (UTC) | end (UTC) | bars | splits the series |
|---|---|---|---|
| 2023-03-24T12:59:59.999000Z | 2023-03-24T13:59:59.999000Z | 2 | False |

## Segments

| start (UTC) | end (UTC) | bars |
|---|---|---|
| 2022-09-01T00:59:59.999000Z | 2026-08-31T23:59:59.999000Z | 35064 |

## Days excluded from the SR and HAC series

Their P&L stays in total return and max drawdown.

- days total: 1461
- days excluded: 1
- list: 2023-03-24
