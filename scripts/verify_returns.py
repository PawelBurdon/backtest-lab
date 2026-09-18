"""Two sanity checks on the return series. A report, not production code.

(a) The completeness report quotes 6.24% as the largest hourly move. That
    number is an ABSOLUTE maximum, so it says nothing about which direction it
    went. This script prints the signed maximum and the signed minimum
    separately. If the minimum does not come out clearly below -6%, that is a
    suspicion of a wrong column or a silently stitched series, and it is
    reported as such rather than as a curiosity: crypto's largest hourly moves
    are overwhelmingly downward, and a series whose worst hour is milder than
    its best hour is more likely to be broken than remarkable.

(b) Where the extremes land in time. Two independent ways of being wrong get
    checked mechanically:

    * a move at a month boundary is what a bad concatenation of 48 monthly
      archives would look like, so month-boundary hits are counted;
    * a real market event moves volume too, so the volume percentile of each
      extreme bar is reported. A large price move on ordinary volume is a
      data artefact until proven otherwise.

    Matching the dates against named events is left to the reader, with the
    dates printed in full. This script does not assert what happened in the
    world; it asserts what the data would have to look like if nothing did.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TOP_N = 10


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clean", required=True, help="cleaned parquet")
    p.add_argument("--out", default="reports/return-extremes.md")
    return p.parse_args()


def describe(df: pd.DataFrame, positions: np.ndarray, rets: np.ndarray,
             volume_pct: np.ndarray) -> list[dict]:
    rows = []
    for pos in positions:
        ts = df.index[pos]
        previous = df.index[pos - 1]
        rows.append({
            "close_time": ts.isoformat().replace("+00:00", "Z"),
            "return_pct": round(float(rets[pos - 1] * 100), 4),
            "close_before": float(df["close"].to_numpy()[pos - 1]),
            "close_after": float(df["close"].to_numpy()[pos]),
            "volume_percentile": round(float(volume_pct[pos] * 100), 2),
            "crosses_month_boundary": bool(ts.month != previous.month),
        })
    return rows


def main() -> int:
    args = parse_args()
    df = pd.read_parquet(Path(args.clean), engine="pyarrow")

    close = df["close"].to_numpy(dtype=np.float64)
    usable = df["usable"].to_numpy()

    # Returns between consecutive bars where BOTH ends are usable. A return
    # spanning a hole is not an hourly return and is left out rather than
    # quietly counted as one.
    with np.errstate(invalid="ignore", divide="ignore"):
        rets = close[1:] / close[:-1] - 1.0
    valid = usable[1:] & usable[:-1]
    rets = np.where(valid, rets, np.nan)

    finite = np.isfinite(rets)
    signed_max = float(np.nanmax(rets))
    signed_min = float(np.nanmin(rets))
    max_pos = int(np.nanargmax(rets)) + 1
    min_pos = int(np.nanargmin(rets)) + 1

    volume = df["volume"].to_numpy(dtype=np.float64)
    ranked = pd.Series(volume).rank(pct=True, na_option="keep").to_numpy()

    order_abs = np.argsort(np.where(finite, np.abs(rets), -np.inf))[::-1][:TOP_N] + 1
    order_pos = np.argsort(np.where(finite, rets, -np.inf))[::-1][:TOP_N] + 1
    order_neg = np.argsort(np.where(finite, rets, np.inf))[:TOP_N] + 1

    # (a) the asymmetry check
    min_below_six = signed_min < -0.06
    verdict_a = (
        "PASS" if min_below_six else
        "SUSPECT: the worst hour is milder than -6%. Check the close column "
        "and check for a silently stitched series before trusting anything "
        "downstream."
    )

    # (b) the month-boundary check
    extremes = describe(df, order_abs, rets, ranked)
    boundary_hits = sum(1 for e in extremes if e["crosses_month_boundary"])
    months_in_window = len(pd.PeriodIndex(df.index.tz_convert("UTC").tz_localize(None),
                                          freq="M").unique())
    # Share of bars that are first-of-month, as the null for how often an
    # extreme would land on a boundary by chance.
    expected_boundary_share = months_in_window / len(df)
    verdict_b = (
        "PASS" if boundary_hits == 0 else
        f"REVIEW: {boundary_hits} of the top {TOP_N} moves sit on a month "
        f"boundary, where only {expected_boundary_share * TOP_N:.2f} would be "
        f"expected by chance. That is the shape a bad concatenation makes."
    )

    low_volume = [e for e in extremes if e["volume_percentile"] < 90.0]
    verdict_c = (
        "PASS" if not low_volume else
        f"REVIEW: {len(low_volume)} of the top {TOP_N} moves happened on "
        f"below-90th-percentile volume."
    )

    result = {
        "checked_at_utc": pd.Timestamp.now(tz="UTC").isoformat().replace("+00:00", "Z"),
        "bars": int(len(df)),
        "returns_computed": int(finite.sum()),
        "signed_max_pct": round(signed_max * 100, 4),
        "signed_max_at": df.index[max_pos].isoformat().replace("+00:00", "Z"),
        "signed_min_pct": round(signed_min * 100, 4),
        "signed_min_at": df.index[min_pos].isoformat().replace("+00:00", "Z"),
        "absolute_max_pct": round(max(abs(signed_max), abs(signed_min)) * 100, 4),
        "absolute_max_direction": "down" if abs(signed_min) > abs(signed_max) else "up",
        "check_a_min_below_minus_six_pct": verdict_a,
        "check_b_month_boundary": verdict_b,
        "check_c_volume": verdict_c,
        "top_absolute": extremes,
        "top_positive": describe(df, order_pos, rets, ranked),
        "top_negative": describe(df, order_neg, rets, ranked),
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(result) + "\n", encoding="utf-8")
    out.with_suffix(".json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )

    print(f"signed max : {result['signed_max_pct']}% at {result['signed_max_at']}")
    print(f"signed min : {result['signed_min_pct']}% at {result['signed_min_at']}")
    print(f"abs max    : {result['absolute_max_pct']}% "
          f"({result['absolute_max_direction']})")
    print(f"check (a)  : {verdict_a}")
    print(f"check (b)  : {verdict_b}")
    print(f"check (c)  : {verdict_c}")
    print(f"written    : {out}")
    return 0


def render(r: dict) -> str:
    lines: list[str] = []
    add = lines.append
    add("# Return extremes and what they would look like if the data were wrong")
    add("")
    add(f"- Generated (UTC): {r['checked_at_utc']}")
    add(f"- Bars: {r['bars']}, hourly returns computed: {r['returns_computed']}")
    add("")
    add("## Signed extremes")
    add("")
    add("| metric | value | when (UTC) |")
    add("|---|---|---|")
    add(f"| largest positive hour | {r['signed_max_pct']}% | {r['signed_max_at']} |")
    add(f"| largest negative hour | {r['signed_min_pct']}% | {r['signed_min_at']} |")
    add(f"| largest absolute hour | {r['absolute_max_pct']}% "
        f"({r['absolute_max_direction']}) | |")
    add("")
    add("## Checks")
    add("")
    add(f"- (a) worst hour below -6%: {r['check_a_min_below_minus_six_pct']}")
    add(f"- (b) extremes on month boundaries: {r['check_b_month_boundary']}")
    add(f"- (c) extremes on high volume: {r['check_c_volume']}")
    add("")
    for title, key in (
        ("Top 10 by absolute size", "top_absolute"),
        ("Top 10 up", "top_positive"),
        ("Top 10 down", "top_negative"),
    ):
        add(f"## {title}")
        add("")
        add("| close time (UTC) | return | close before | close after | "
            "volume pct | month boundary |")
        add("|---|---|---|---|---|---|")
        for e in r[key]:
            add(f"| {e['close_time']} | {e['return_pct']}% | {e['close_before']} | "
                f"{e['close_after']} | {e['volume_percentile']} | "
                f"{e['crosses_month_boundary']} |")
        add("")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
