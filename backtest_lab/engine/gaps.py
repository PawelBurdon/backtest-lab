"""The gap rule: no flatten, embargo through the first bar after a hole.

The frozen policy, for every hole regardless of length:

1. (removed 2026-09-18, see the changelog in the README) There is no forced
   close before a hole.
2. No fills until after the first fully observed bar following the hole. With
   `j` the first fully observed bar after a hole, the earliest possible fill is
   `j + 1`, from an intent generated at the close of `j`.
3. The calendar day containing the hole is dropped from the daily return series
   feeding SR and HAC. Its P&L stays in total return and in max drawdown.
   That rule lives in `backtest_lab/eval/daily.py`.

Why there is no flatten. Closing a position on the last bar before a hole
requires knowing that the hole is about to happen, and a live system does not
know that the exchange is about to halt. The bias ran in the flattering
direction too: it spared the strategy a move it would really have taken. So the
position now rides through the hole and realises the move on the far side. That
P&L is real, it lands in total return and in max drawdown, and it stays out of
the SR series only because rule 3 already drops the whole day.

Why the embargo covers `j` itself rather than stopping at it. A fill on `j`
would come from an intent generated at the close of `j - 1`, which is the last
bar before the halt. That intent was priced on pre-halt information and would
execute after the gap, systematically on the wrong side of it. Ending the
embargo one bar later also avoids carving an exception into the engine's
`i -> i+1` execution contract.

Known limitation, documented rather than fixed: an indicator whose window spans
a hole is computed over fewer bars than its nominal window. Adding a warm-up
restart parameter would mean freezing a fifth parameter to handle two bars out
of 35,064.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class GapPolicy:
    """Per-bar permissions derived from the usable mask.

    usable    : the bar has a price
    can_fill  : an order may execute on this bar
    embargoed : no order may execute on this bar, because it is inside a hole
                or it is the first fully observed bar after one

    There is deliberately no field describing a forced exit. See
    `tests/test_segments_and_gaps.py::test_flatten_must_not_come_back`.
    """

    usable: np.ndarray
    can_fill: np.ndarray
    embargoed: np.ndarray
    first_after_hole: np.ndarray

    def __post_init__(self) -> None:
        sizes = {
            len(self.usable), len(self.can_fill),
            len(self.embargoed), len(self.first_after_hole),
        }
        if len(sizes) != 1:
            raise ValueError("gap policy arrays have inconsistent lengths")


def build_gap_policy(usable: np.ndarray) -> GapPolicy:
    """Turn a usable-bar mask into the permissions the engine must respect."""
    usable = np.asarray(usable, dtype=bool)
    if usable.ndim != 1:
        raise ValueError("usable must be one dimensional")

    # The first fully observed bar after a hole. An intent generated at its
    # close is the earliest one that saw the far side of the gap, so its fill
    # on the next bar is the earliest legitimate fill.
    first_after_hole = np.zeros_like(usable)
    first_after_hole[1:] = usable[1:] & ~usable[:-1]
    if usable.size and usable[0]:
        # A series that starts mid-stream has no hole before its first bar.
        first_after_hole[0] = False

    embargoed = ~usable | first_after_hole
    can_fill = ~embargoed

    return GapPolicy(
        usable=usable,
        can_fill=can_fill,
        embargoed=embargoed,
        first_after_hole=first_after_hole,
    )


def apply_gap_policy(
    intended_position: np.ndarray, policy: GapPolicy
) -> np.ndarray:
    """Project an intended position series onto what the rule permits.

    On an embargoed bar nothing executes, so the position is whatever it
    already was: it carries across the hole rather than being closed into it.

    The engine enforces the same rule bar by bar inside its loop. This vector
    form is what the tests assert against and what a later audit can re-run
    over a finished run to prove the loop obeyed it.
    """
    intended = np.asarray(intended_position, dtype=np.float64)
    if intended.shape != policy.can_fill.shape:
        raise ValueError("position series and gap policy have different lengths")

    # Index of the most recent bar on which a fill was allowed, or -1 if none
    # has happened yet.
    positions = np.arange(intended.size)
    last_fillable = np.maximum.accumulate(np.where(policy.can_fill, positions, -1))
    return np.where(last_fillable >= 0, intended[last_fillable], 0.0)


def position_changes_inside_embargo(
    position: np.ndarray, policy: GapPolicy
) -> int:
    """Count bars where the position changed although no fill was allowed.

    The invariant the engine must satisfy: exactly zero. Note what this does
    NOT assert - it does not require the position to be flat inside a hole.
    Carrying a position through a hole is the policy; changing one there is the
    violation.
    """
    position = np.asarray(position, dtype=np.float64)
    if position.shape != policy.can_fill.shape:
        raise ValueError("position series and gap policy have different lengths")
    changed = np.zeros_like(policy.can_fill)
    changed[1:] = position[1:] != position[:-1]
    return int((changed & policy.embargoed).sum())
