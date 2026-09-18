"""Apply the frozen defect policy to the frozen raw data.

Reads the raw parquet, writes a derived cleaned layer with its own hash, and
writes a defect report. The raw file is opened read-only and never rewritten.

Example:
    python scripts/clean_data.py \
        --raw data/raw/BTCUSDT-1h-2022-09-to-2026-08.parquet
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtest_lab.config import (  # noqa: E402
    SEGMENT_SPLIT_BARS, frozen_rules, newey_west_lag,
)
from backtest_lab.data.cleaning import clean  # noqa: E402
from backtest_lab.data.hashing import content_sha256, file_sha256  # noqa: E402
from backtest_lab.data.segments import build_segments, find_holes  # noqa: E402
from backtest_lab.eval.daily import calendar_days, excluded_days  # noqa: E402


def git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:
        return "unknown"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", required=True)
    p.add_argument("--out-dir", default="data/clean")
    p.add_argument("--report-dir", default="reports")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    raw_path = Path(args.raw)
    raw_manifest = json.loads(
        raw_path.with_suffix(".manifest.json").read_text(encoding="utf-8")
    )

    raw_digest = file_sha256(raw_path)
    if raw_digest != raw_manifest["parquet_sha256"]:
        raise RuntimeError(
            f"{raw_path} does not match its manifest: {raw_digest} vs "
            f"{raw_manifest['parquet_sha256']}"
        )

    raw = pd.read_parquet(raw_path, engine="pyarrow")
    interval = raw_manifest["interval"]
    symbol = raw_manifest["symbol"]

    cleaned, summary = clean(raw, interval)

    usable = cleaned["usable"].to_numpy()
    holes = find_holes(usable, cleaned.index, SEGMENT_SPLIT_BARS)
    segments = build_segments(usable, cleaned.index, SEGMENT_SPLIT_BARS)
    dropped_days = excluded_days(usable, cleaned.index)
    all_days = pd.DatetimeIndex(calendar_days(cleaned.index)).unique()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = raw_path.stem
    clean_path = out_dir / f"{stem}.clean.parquet"
    cleaned.to_parquet(clean_path, engine="pyarrow", index=True)

    manifest = {
        "layer": "clean",
        "symbol": symbol,
        "interval": interval,
        "built_at_utc": pd.Timestamp.now(tz="UTC").isoformat().replace("+00:00", "Z"),
        "source_raw_file": raw_path.name,
        "source_raw_parquet_sha256": raw_digest,
        "source_raw_content_sha256": raw_manifest["content_sha256"],
        "clean_parquet_sha256": file_sha256(clean_path),
        "clean_content_sha256": content_sha256(cleaned),
        "code_commit": git_commit(),
        "frozen_rules": frozen_rules(),
        "defects": {k: v for k, v in asdict(summary).items() if k != "details"},
        "defect_details": summary.details,
        "holes": [
            {
                "start_time": h.start_time.isoformat().replace("+00:00", "Z"),
                "end_time": h.end_time.isoformat().replace("+00:00", "Z"),
                "length_bars": h.length,
                "splits_series": h.splits,
            }
            for h in holes
        ],
        "segments": [
            {
                "start_time": s.start_time.isoformat().replace("+00:00", "Z"),
                "end_time": s.end_time.isoformat().replace("+00:00", "Z"),
                "bars": s.length,
            }
            for s in segments
        ],
        "days_total": int(len(all_days)),
        "days_excluded_from_estimator": int(len(dropped_days)),
        "days_excluded_list": [
            d.strftime("%Y-%m-%d") for d in dropped_days
        ],
        "hac_lag_rule": frozen_rules()["hac_lag_rule"],
        "hac_lag_at_full_sample": newey_west_lag(len(all_days) - len(dropped_days)),
    }
    (out_dir / f"{stem}.clean.manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / f"defects-{symbol}-{interval}.md").write_text(
        render_report(manifest, summary, holes, segments) + "\n", encoding="utf-8"
    )

    print(f"grid bars            : {summary.grid_bars}")
    print(f"raw bars             : {summary.raw_bars}")
    print(f"missing bars         : {summary.missing_bars}")
    print(f"defective bars       : {summary.defective_bars} "
          f"(D1 {summary.d1_bars}, D2 {summary.d2_bars})")
    print(f"unusable bars        : {summary.unusable_bars} "
          f"({summary.unusable_fraction:.5%} of grid, tripwire "
          f"{summary.tripwire_fraction:.2%})")
    print(f"holes                : {len(holes)}")
    print(f"segments             : {len(segments)}")
    print(f"days excluded        : {len(dropped_days)} of {len(all_days)}")
    print(f"HAC lag at full OOS  : {manifest['hac_lag_at_full_sample']} "
          f"from rule {manifest['hac_lag_rule']}")
    print(f"clean content sha256 : {manifest['clean_content_sha256']}")
    return 0


def render_report(manifest: dict, summary, holes, segments) -> str:
    lines: list[str] = []
    add = lines.append
    add(f"# Defect report - {manifest['symbol']} {manifest['interval']}")
    add("")
    add("The frozen defect policy applied to the frozen raw data. Nothing here")
    add("is interpolated or forward filled; defective bars are treated as")
    add("missing and left empty.")
    add("")
    add(f"- Raw parquet SHA-256: `{manifest['source_raw_parquet_sha256']}`")
    add(f"- Clean content SHA-256: `{manifest['clean_content_sha256']}`")
    add(f"- Built (UTC): {manifest['built_at_utc']}")
    add("")
    add("## Rules as applied")
    add("")
    add("| rule | text |")
    add("|---|---|")
    add(f"| D1 | `{manifest['frozen_rules']['d1_rule']}` |")
    add(f"| D2 | `{manifest['frozen_rules']['d2_rule']}` |")
    add(f"| segment split | hole longer than "
        f"{manifest['frozen_rules']['segment_split_bars']} bars |")
    add(f"| tripwire | defective bars above "
        f"{manifest['frozen_rules']['defect_tripwire_fraction']:.1%} of the grid |")
    add(f"| HAC lag | `{manifest['hac_lag_rule']}` |")
    add("")
    add("## Counts")
    add("")
    add("| metric | value |")
    add("|---|---|")
    add(f"| nominal grid bars | {summary.grid_bars} |")
    add(f"| bars published | {summary.raw_bars} |")
    add(f"| bars never published | {summary.missing_bars} |")
    add(f"| bars defective (D1) | {summary.d1_bars} |")
    add(f"| bars defective (D2) | {summary.d2_bars} |")
    add(f"| bars unusable (missing or defective) | {summary.unusable_bars} |")
    add(f"| unusable fraction | {summary.unusable_fraction:.6%} |")
    add(f"| tripwire limit | {summary.tripwire_limit_bars:.1f} bars |")
    add("")
    add("## Signatures (logged, never exclusion criteria)")
    add("")
    add("| signature | bars |")
    add("|---|---|")
    add(f"| O == H == L == C | {summary.signature_ohlc_all_equal} |")
    add(f"| open == previous close | "
        f"{summary.signature_open_equals_previous_close} |")
    add("")
    add("## Defective bars")
    add("")
    if not summary.details:
        add("None.")
    else:
        add("| close time (UTC) | D1 | D2 | volume | trades | reported close |")
        add("|---|---|---|---|---|---|")
        for d in summary.details:
            add(
                f"| {d['close_time']} | {d['d1_no_price_discovery']} | "
                f"{d['d2_window_mismatch']} | {d['volume']} | {d['trades']} | "
                f"{d['reported_close_time']} |"
            )
    add("")
    add("## Holes")
    add("")
    add("| start (UTC) | end (UTC) | bars | splits the series |")
    add("|---|---|---|---|")
    for h in manifest["holes"]:
        add(f"| {h['start_time']} | {h['end_time']} | {h['length_bars']} | "
            f"{h['splits_series']} |")
    add("")
    add("## Segments")
    add("")
    add("| start (UTC) | end (UTC) | bars |")
    add("|---|---|---|")
    for s in manifest["segments"]:
        add(f"| {s['start_time']} | {s['end_time']} | {s['bars']} |")
    add("")
    add("## Days excluded from the SR and HAC series")
    add("")
    add("Their P&L stays in total return and max drawdown.")
    add("")
    add(f"- days total: {manifest['days_total']}")
    add(f"- days excluded: {manifest['days_excluded_from_estimator']}")
    add(f"- list: {', '.join(manifest['days_excluded_list']) or 'none'}")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
