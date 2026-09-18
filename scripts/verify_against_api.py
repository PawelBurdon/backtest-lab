"""Cross-check the frozen dumps against Binance's live REST API.

The archives are checksum-verified, but the checksum only proves the file is
the one Binance published. It says nothing about whether that file agrees with
what the exchange serves today. This script samples random windows from the
frozen dataset, re-fetches them from /api/v3/klines, and compares OHLCV field
by field.

It is a one-off audit, not part of any backtest run: the backtest never touches
the network. Run it once, record the result, move on.

Example:
    python scripts/verify_against_api.py \
        --parquet data/raw/BTCUSDT-1h-2022-09-to-2026-08.parquet --windows 12
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtest_lab.data.klines import INTERVAL_MS  # noqa: E402
from backtest_lab.data.vision import fetch_api_klines  # noqa: E402

FIELDS = ("open", "high", "low", "close", "volume")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--parquet", required=True)
    p.add_argument("--windows", type=int, default=10,
                   help="number of random 1000-bar windows to re-fetch")
    p.add_argument("--seed", type=int, default=20260918)
    p.add_argument("--out", default="reports/api-cross-check.json")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    parquet_path = Path(args.parquet)
    manifest = json.loads(
        parquet_path.with_suffix(".manifest.json").read_text(encoding="utf-8")
    )
    symbol, interval = manifest["symbol"], manifest["interval"]
    interval_ms = INTERVAL_MS[interval]

    df = pd.read_parquet(parquet_path, engine="pyarrow")
    open_ms = (
        pd.DatetimeIndex(df["open_time"]).tz_convert("UTC").tz_localize(None)
        .astype("datetime64[ms]").astype("int64")
    )
    by_open = dict(zip(open_ms.tolist(), range(len(df))))

    rng = np.random.default_rng(args.seed)
    starts = rng.choice(len(df) - 1, size=args.windows, replace=False)

    compared = 0
    mismatches = []
    for start_idx in sorted(int(s) for s in starts):
        start_ms = int(open_ms[start_idx])
        rows = fetch_api_klines(symbol, interval, start_ms, limit=1000)
        for row in rows:
            ot = int(row[0])
            idx = by_open.get(ot)
            if idx is None:
                # Outside the frozen window; nothing to compare against.
                continue
            local = df.iloc[idx]
            api = {
                "open": float(row[1]), "high": float(row[2]), "low": float(row[3]),
                "close": float(row[4]), "volume": float(row[5]),
            }
            compared += 1
            for f in FIELDS:
                if float(local[f]) != api[f]:
                    mismatches.append({
                        "open_time_ms": ot,
                        "open_time_utc": pd.Timestamp(ot, unit="ms", tz="UTC")
                        .isoformat().replace("+00:00", "Z"),
                        "field": f,
                        "frozen": float(local[f]),
                        "api": api[f],
                    })

    result = {
        "symbol": symbol,
        "interval": interval,
        "checked_at_utc": pd.Timestamp.now(tz="UTC").isoformat().replace("+00:00", "Z"),
        "windows": args.windows,
        "seed": args.seed,
        "bars_compared": compared,
        "fields_compared": len(FIELDS) * compared,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches[:50],
        "parquet_sha256": manifest["parquet_sha256"],
        "interval_ms": interval_ms,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(f"bars compared : {compared}")
    print(f"mismatches    : {len(mismatches)}")
    print(f"written       : {out}")
    return 0 if not mismatches else 2


if __name__ == "__main__":
    raise SystemExit(main())
