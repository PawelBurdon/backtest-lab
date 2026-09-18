"""Download the raw candles once, verify them, and freeze them to parquet.

Run once. The output is treated as read-only for the rest of the project: the
backtest never touches the network, and re-downloading mid-research would make
every earlier result unreproducible. The script refuses to overwrite an
existing file unless --force is passed, and --force is a decision, not a
convenience.

Example:
    python scripts/download_raw.py --symbol BTCUSDT --interval 1h \
        --start 2022-09 --end 2026-08
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtest_lab.data.hashing import content_sha256, file_sha256  # noqa: E402
from backtest_lab.data.klines import drop_unclosed, parse_kline_csv  # noqa: E402
from backtest_lab.data.vision import BASE_URL, fetch_monthly, iter_months  # noqa: E402


def git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True,
        )
        return out.stdout.strip()
    except Exception:
        return "unknown"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--symbol", default="BTCUSDT")
    p.add_argument("--interval", default="1h")
    p.add_argument("--start", required=True, help="first month, YYYY-MM")
    p.add_argument("--end", required=True, help="last month, YYYY-MM")
    p.add_argument("--out-dir", default="data/raw")
    p.add_argument("--force", action="store_true",
                   help="overwrite an existing frozen dataset")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{args.symbol}-{args.interval}-{args.start}-to-{args.end}"
    parquet_path = out_dir / f"{stem}.parquet"
    manifest_path = out_dir / f"{stem}.manifest.json"

    if parquet_path.exists() and not args.force:
        print(f"refusing to overwrite {parquet_path} (pass --force to replace)")
        return 1

    months = iter_months(args.start, args.end)
    frames = []
    sources = []
    for year, month in months:
        dump = fetch_monthly(args.symbol, args.interval, year, month)
        frame = parse_kline_csv(dump.csv_text, args.interval)

        # Every bar in a monthly archive must belong to that month. This
        # catches a wrong timestamp unit, an off-by-one month in the URL and a
        # silently re-labelled archive, all of which would otherwise look like
        # ordinary data.
        period = pd.Period(f"{year:04d}-{month:02d}", freq="M")
        open_periods = pd.DatetimeIndex(frame["open_time"]).to_period("M")
        if not (open_periods == period).all():
            raise RuntimeError(
                f"{dump.url} contains bars outside {period}: "
                f"{sorted(set(str(p) for p in open_periods))}"
            )

        frames.append(frame)
        sources.append({
            "month": dump.label,
            "url": dump.url,
            "zip_sha256": dump.zip_sha256,
            "zip_bytes": dump.zip_bytes,
            "rows": int(len(frame)),
        })
        print(f"{dump.label}  rows={len(frame):5d}  sha256={dump.zip_sha256[:16]}...")

    df = pd.concat(frames).sort_index(kind="stable")

    # Rule 2 of the data contract, applied even where it cannot possibly fire.
    now = pd.Timestamp.now(tz="UTC")
    df, dropped = drop_unclosed(df, now)
    print(f"unclosed bars dropped: {dropped}")

    df.to_parquet(parquet_path, engine="pyarrow", index=True)

    manifest = {
        "symbol": args.symbol,
        "interval": args.interval,
        "window_months": [args.start, args.end],
        "downloaded_at_utc": now.isoformat().replace("+00:00", "Z"),
        "source_base_url": BASE_URL,
        "source_kind": "binance public monthly dumps, checksum-verified",
        "months": len(months),
        "rows": int(len(df)),
        "first_close_time_utc": df.index[0].isoformat().replace("+00:00", "Z"),
        "last_close_time_utc": df.index[-1].isoformat().replace("+00:00", "Z"),
        "unclosed_bars_dropped": dropped,
        "parquet_file": parquet_path.name,
        "parquet_sha256": file_sha256(parquet_path),
        "content_sha256": content_sha256(df),
        "code_commit": git_commit(),
        "versions": {
            "python": sys.version.split()[0],
            "pandas": pd.__version__,
        },
        "files": sources,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print("")
    print(f"rows            : {manifest['rows']}")
    print(f"first close time: {manifest['first_close_time_utc']}")
    print(f"last close time : {manifest['last_close_time_utc']}")
    print(f"parquet sha256  : {manifest['parquet_sha256']}")
    print(f"content sha256  : {manifest['content_sha256']}")
    print(f"manifest        : {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
