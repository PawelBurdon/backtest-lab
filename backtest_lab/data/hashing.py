"""Hashes for raw data.

Two different hashes, for two different questions.

`file_sha256` answers "is this the same file?". It is what gets quoted in the
README and what a reader can reproduce with sha256sum.

`content_sha256` answers "is this the same data?". It hashes the values
themselves in a fixed column order and byte layout, so it survives a change of
parquet writer, compression codec or library version. Without it, upgrading
pyarrow would look exactly like the data having changed.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

_CHUNK = 1 << 20


def _as_int64_ns(index: pd.DatetimeIndex) -> np.ndarray:
    """Timezone-aware or naive datetimes as UTC nanoseconds since the epoch."""
    idx = pd.DatetimeIndex(index)
    if idx.tz is not None:
        idx = idx.tz_convert("UTC").tz_localize(None)
    return np.asarray(idx, dtype="datetime64[ns]").view("int64")


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def content_sha256(df: pd.DataFrame) -> str:
    """Hash of the frame's values, independent of any storage format."""
    h = hashlib.sha256()
    # Index first, then every column in its declared order, each preceded by
    # its name and dtype so that a renamed or retyped column changes the hash.
    h.update(b"index:close_time:int64ns\x00")
    h.update(np.ascontiguousarray(_as_int64_ns(df.index)).tobytes())
    for col in df.columns:
        series = df[col]
        if isinstance(series.dtype, pd.DatetimeTZDtype) or np.issubdtype(
            getattr(series.dtype, "type", np.object_), np.datetime64
        ):
            values = _as_int64_ns(pd.DatetimeIndex(series))
        else:
            values = series.to_numpy()
        h.update(f"col:{col}:{values.dtype.str}\x00".encode("ascii"))
        h.update(np.ascontiguousarray(values).tobytes())
    return h.hexdigest()
