"""Produce the completeness report for a frozen raw dataset.

Reads the parquet written by download_raw.py and writes a markdown report plus
the same numbers as JSON. It changes nothing and decides nothing.

Example:
    python scripts/completeness_report.py \
        --parquet data/raw/BTCUSDT-1h-2022-09-to-2026-08.parquet
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtest_lab.data.hashing import file_sha256  # noqa: E402
from backtest_lab.data.quality import build_report, render_markdown  # noqa: E402


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--parquet", required=True)
    p.add_argument("--out-dir", default="reports")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    parquet_path = Path(args.parquet)
    manifest_path = parquet_path.with_suffix(".manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    df = pd.read_parquet(parquet_path, engine="pyarrow")

    # The report must describe the file on disk, not a file that used to be
    # there. Re-hash and compare against what the download recorded.
    digest = file_sha256(parquet_path)
    if digest != manifest["parquet_sha256"]:
        raise RuntimeError(
            f"{parquet_path} does not match its manifest: {digest} vs "
            f"{manifest['parquet_sha256']}"
        )

    rep = build_report(df, manifest["symbol"], manifest["interval"])
    source = (
        manifest["source_kind"]
        + ", "
        + str(manifest["months"])
        + " monthly archives from "
        + manifest["source_base_url"]
    )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"completeness-{manifest['symbol']}-{manifest['interval']}"
    (out_dir / f"{stem}.md").write_text(
        render_markdown(rep, digest, source) + "\n", encoding="utf-8"
    )
    (out_dir / f"{stem}.json").write_text(rep.to_json() + "\n", encoding="utf-8")

    print(f"bars present : {rep.bars_present}")
    print(f"bars expected: {rep.bars_expected}")
    print(f"bars missing : {rep.bars_missing}  in {rep.gap_count} gaps")
    print(f"duplicates   : {rep.duplicate_index_count}")
    print(f"zero volume  : {rep.zero_volume_bars}")
    print(f"report       : {out_dir / (stem + '.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
