"""Holes, segments, and the boundary a walk-forward fold may not cross.

A hole is a maximal run of consecutive unusable bars: missing, defective, or
both. `SEGMENT_SPLIT_BARS` (24, anchored to the daily aggregation unit of the
frozen estimator) is the length above which a hole stops being something a
strategy trades around and starts being a discontinuity in the series.

Holes at or below the threshold leave one segment. Longer holes split it, and
a walk-forward fold may not straddle a split, because the returns on either
side are not one continuous experiment.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import SEGMENT_SPLIT_BARS


@dataclass(frozen=True)
class Hole:
    start: int          # first unusable bar position
    end: int            # last unusable bar position, inclusive
    length: int
    start_time: pd.Timestamp
    end_time: pd.Timestamp
    splits: bool


@dataclass(frozen=True)
class Segment:
    start: int          # first bar position, inclusive
    end: int            # last bar position, inclusive
    start_time: pd.Timestamp
    end_time: pd.Timestamp

    @property
    def length(self) -> int:
        return self.end - self.start + 1


def find_holes(
    usable: np.ndarray,
    index: pd.DatetimeIndex,
    split_bars: int = SEGMENT_SPLIT_BARS,
) -> list[Hole]:
    """Maximal runs of unusable bars, each flagged for whether it splits."""
    usable = np.asarray(usable, dtype=bool)
    if usable.size != len(index):
        raise ValueError("usable mask and index have different lengths")

    holes: list[Hole] = []
    padded = np.concatenate([[True], usable, [True]])
    edges = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(edges == -1)
    ends = np.flatnonzero(edges == 1) - 1
    for start, end in zip(starts.tolist(), ends.tolist()):
        length = end - start + 1
        holes.append(
            Hole(
                start=start,
                end=end,
                length=length,
                start_time=index[start],
                end_time=index[end],
                splits=length > split_bars,
            )
        )
    return holes


def build_segments(
    usable: np.ndarray,
    index: pd.DatetimeIndex,
    split_bars: int = SEGMENT_SPLIT_BARS,
) -> list[Segment]:
    """Contiguous stretches of the series that a single fold may live inside."""
    n = len(index)
    boundaries = [
        hole for hole in find_holes(usable, index, split_bars) if hole.splits
    ]
    segments: list[Segment] = []
    cursor = 0
    for hole in boundaries:
        if hole.start > cursor:
            segments.append(
                Segment(cursor, hole.start - 1, index[cursor], index[hole.start - 1])
            )
        cursor = hole.end + 1
    if cursor < n:
        segments.append(Segment(cursor, n - 1, index[cursor], index[n - 1]))
    return segments


def segment_of(position: int, segments: list[Segment]) -> int | None:
    """Index of the segment containing `position`, or None if it is in a split."""
    for i, segment in enumerate(segments):
        if segment.start <= position <= segment.end:
            return i
    return None


def fold_is_within_one_segment(
    start: int, end: int, segments: list[Segment]
) -> bool:
    """A fold is legal only if both ends sit inside the same segment.

    Used by the walk-forward generator in phase 2. Kept here so that the rule
    has one implementation rather than one per caller.
    """
    first = segment_of(start, segments)
    last = segment_of(end, segments)
    return first is not None and first == last
