"""The gap rule: flatten before a hole, no entries until the far side.

The frozen policy, for every hole regardless of length:

1. The position is force-closed on the last fully observed bar before the hole.
2. No entries until the first fully observed bar after it.
3. The calendar day containing the hole is dropped from the daily return series
   that feeds SR and HAC. Its P&L stays in total return and in max drawdown.

Point 3 lives in `backtest_lab/eval/daily.py`. Points 1 and 2 live here, as one
implementation, so that the engine, the tests and any later analysis cannot
drift apart on what the rule meant.

An honest note about point 1, which the README repeats: force-closing on the
last bar before a hole uses knowledge that the hole is coming. A live system
does not know that the exchange is about to halt. This is a deliberate,
declared choice in the contract rather than an accident, and it is one of the
reasons the contract also declares the sample's known biases. It is written
here so that nobody rediscovers it later and calls it a bug.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class GapPolicy:
    """Per-bar permissions derived from the usable mask.

    can_hold   : a non-zero position may exist on this bar
    can_fill   : an order may execute on this bar, entry or exit
    forced_exit: the engine must book a closing fill on this bar, because the
                 next bar is inside a hole
    """

    usable: np.ndarray
    can_hold: np.ndarray
    can_fill: np.ndarray
    forced_exit: np.ndarray

    def __post_init__(self) -> None:
        sizes = {
            len(self.usable), len(self.can_hold),
            len(self.can_fill), len(self.forced_exit),
        }
        if len(sizes) != 1:
            raise ValueError("gap policy arrays have inconsistent lengths")


def build_gap_policy(usable: np.ndarray) -> GapPolicy:
    """Turn a usable-bar mask into the permissions the engine must respect."""
    usable = np.asarray(usable, dtype=bool)
    if usable.ndim != 1:
        raise ValueError("usable must be one dimensional")

    # A bar with no price cannot hold a position and cannot execute anything.
    can_hold = usable.copy()
    can_fill = usable.copy()

    # The last usable bar before a hole. The closing fill happens here, on a
    # bar that has a real price, rather than at a price that does not exist.
    next_unusable = np.empty_like(usable)
    next_unusable[:-1] = ~usable[1:]
    next_unusable[-1] = False
    forced_exit = usable & next_unusable

    return GapPolicy(
        usable=usable,
        can_hold=can_hold,
        can_fill=can_fill,
        forced_exit=forced_exit,
    )


def apply_gap_policy(
    intended_position: np.ndarray, policy: GapPolicy
) -> np.ndarray:
    """Project an intended position series onto what the rule permits.

    The engine enforces the same rule bar by bar inside its loop. This vector
    form is what the tests assert against and what any later audit can re-run
    over a finished run to prove the loop obeyed it.
    """
    intended = np.asarray(intended_position, dtype=np.float64)
    if intended.shape != policy.can_hold.shape:
        raise ValueError("position series and gap policy have different lengths")
    effective = intended.copy()
    effective[~policy.can_hold] = 0.0
    return effective


def exposure_inside_holes(
    position: np.ndarray, policy: GapPolicy
) -> float:
    """Total absolute exposure held on unusable bars. Must be exactly zero."""
    position = np.asarray(position, dtype=np.float64)
    return float(np.abs(position[~policy.can_hold]).sum())
