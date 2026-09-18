# Completeness report - BTCUSDT 1h

Descriptive only. Nothing in this report has been repaired, filled or
removed. Per the contract, what to do about gaps is decided after these
numbers exist, not while producing them.

- Source: binance public monthly dumps, checksum-verified, 48 monthly archives from https://data.binance.vision/data/spot/monthly/klines
- Raw parquet SHA-256: `1225bc3bec7434139aee77d52a60e8d7c52d0f758e97b21cd526cd47ada5027f`
- Generated (UTC): 2026-09-18T11:41:32.595955Z

## Coverage

| metric | value |
|---|---|
| first bar (close time, UTC) | 2022-09-01T00:59:59.999000Z |
| last bar (close time, UTC) | 2026-08-31T23:59:59.999000Z |
| bars present | 35063 |
| bars expected on a perfect grid | 35064 |
| bars missing | 1 |
| coverage | 99.997148% |
| number of gaps | 1 |

## Gaps

Gap length histogram (missing bars -> number of occurrences):

| missing bars | occurrences |
|---|---|
| 1 | 1 |

| last bar before | first bar after | missing bars | duration (h) |
|---|---|---|---|
| 2023-03-24T12:59:59.999000Z | 2023-03-24T14:59:59.999000Z | 1 | 2.0 |

## Duplicates

| metric | value |
|---|---|
| duplicated close timestamps | 0 |
| duplicated open timestamps | 0 |

## Suspicious bars

| metric | value |
|---|---|
| zero (or negative) volume bars | 1 |
| zero trade count bars | 1 |
| flat bars (high == low) | 1 |
| non-positive prices | 0 |
| OHLC ordering violations | 0 |
| NaN cells | 0 |
| bars closed early by the exchange | 1 |

Zero-volume examples: 2023-03-24T12:59:59.999000Z

## Bars closed early by the exchange

Bars the exchange published with a close time earlier than
open + interval. They are kept, labelled by open + interval (which is
later than their real close, so they can never be read before they
existed), and listed here.

| close time (UTC) | reported close (UTC) | minutes covered | volume | trades |
|---|---|---|---|---|
| 2023-03-24T12:59:59.999000Z | 2023-03-24T12:39:41.646000Z | 39.6941 | 0.0 | 0 |

## Price moves

Bar-to-bar close-to-close percentage changes. Buckets are descriptive;
no bar is classified as an error on the basis of them.

| metric | value |
|---|---|
| max absolute return | 6.2448% |
| bars with absolute return >1% | 1717 |
| bars with absolute return >2% | 301 |
| bars with absolute return >5% | 9 |
| bars with absolute return >10% | 0 |
| bars with absolute return >20% | 0 |

| close time (UTC) | return | close before | close after |
|---|---|---|---|
| 2023-04-26T19:59:59.999000Z | -6.2448% | 29741.53 | 27884.24 |
| 2022-11-10T13:59:59.999000Z | 5.8715% | 16672.03 | 17650.93 |
| 2023-08-29T14:59:59.999000Z | 5.5275% | 26052.0 | 27492.03 |
| 2023-03-03T01:59:59.999000Z | -5.4153% | 23418.5 | 22150.31 |
| 2023-10-23T22:59:59.999000Z | 5.3301% | 31630.0 | 33315.92 |
| 2023-08-17T21:59:59.999000Z | -5.1505% | 27679.57 | 26253.92 |
| 2022-11-08T17:59:59.999000Z | -5.0483% | 20371.06 | 19342.67 |
| 2025-04-09T17:59:59.999000Z | 5.027% | 78267.68 | 82202.16 |
| 2025-01-20T06:59:59.999000Z | 5.0245% | 102344.2 | 107486.5 |
| 2022-09-13T12:59:59.999000Z | -4.9924% | 22522.74 | 21398.32 |

## Bars per month

| month | bars | expected | missing |
|---|---|---|---|
| 2022-09 | 720 | 720 | 0 |
| 2022-10 | 744 | 744 | 0 |
| 2022-11 | 720 | 720 | 0 |
| 2022-12 | 744 | 744 | 0 |
| 2023-01 | 744 | 744 | 0 |
| 2023-02 | 672 | 672 | 0 |
| 2023-03 | 743 | 744 | 1 |
| 2023-04 | 720 | 720 | 0 |
| 2023-05 | 744 | 744 | 0 |
| 2023-06 | 720 | 720 | 0 |
| 2023-07 | 744 | 744 | 0 |
| 2023-08 | 744 | 744 | 0 |
| 2023-09 | 720 | 720 | 0 |
| 2023-10 | 744 | 744 | 0 |
| 2023-11 | 720 | 720 | 0 |
| 2023-12 | 744 | 744 | 0 |
| 2024-01 | 744 | 744 | 0 |
| 2024-02 | 696 | 696 | 0 |
| 2024-03 | 744 | 744 | 0 |
| 2024-04 | 720 | 720 | 0 |
| 2024-05 | 744 | 744 | 0 |
| 2024-06 | 720 | 720 | 0 |
| 2024-07 | 744 | 744 | 0 |
| 2024-08 | 744 | 744 | 0 |
| 2024-09 | 720 | 720 | 0 |
| 2024-10 | 744 | 744 | 0 |
| 2024-11 | 720 | 720 | 0 |
| 2024-12 | 744 | 744 | 0 |
| 2025-01 | 744 | 744 | 0 |
| 2025-02 | 672 | 672 | 0 |
| 2025-03 | 744 | 744 | 0 |
| 2025-04 | 720 | 720 | 0 |
| 2025-05 | 744 | 744 | 0 |
| 2025-06 | 720 | 720 | 0 |
| 2025-07 | 744 | 744 | 0 |
| 2025-08 | 744 | 744 | 0 |
| 2025-09 | 720 | 720 | 0 |
| 2025-10 | 744 | 744 | 0 |
| 2025-11 | 720 | 720 | 0 |
| 2025-12 | 744 | 744 | 0 |
| 2026-01 | 744 | 744 | 0 |
| 2026-02 | 672 | 672 | 0 |
| 2026-03 | 744 | 744 | 0 |
| 2026-04 | 720 | 720 | 0 |
| 2026-05 | 744 | 744 | 0 |
| 2026-06 | 720 | 720 | 0 |
| 2026-07 | 744 | 744 | 0 |
| 2026-08 | 744 | 744 | 0 |

