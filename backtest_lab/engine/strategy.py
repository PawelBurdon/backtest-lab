"""The two-phase strategy contract, and the type that makes it enforceable.

    precompute(df) -> features     sees the whole frame, must be causal
    on_bar(i, features_row, state) -> Intent
                                   sees row i and its own state, nothing else

`on_bar` returns an INTENT, never a fill. Only the engine can execute, and only
at the open of the next bar. That is enforced by the return type rather than by
a comment: the engine rejects anything that is not an `Intent`, so a strategy
cannot return a price, a size, a fill, or a bare integer that happens to look
like a position.

`Intent` is an IntEnum rather than a string or a bare int so that the value is
cheap in the loop, printable in a trade log, and impossible to confuse with a
price or a quantity by accident.
"""

from __future__ import annotations

from enum import IntEnum
from typing import Protocol, runtime_checkable

import numpy as np
import pandas as pd


class Intent(IntEnum):
    """What the strategy wants to hold from the next fillable bar onwards."""

    FLAT = 0
    LONG = 1


class StrategyState:
    """The strategy's own state. The engine writes only what it must.

    `position` and `bars_in_position` are maintained by the engine so that a
    strategy knows what it is holding without being handed the portfolio.
    `store` is free space the strategy owns; the engine never reads it.

    Slots rather than a dict, because this object is touched on every bar.
    """

    __slots__ = ("position", "bars_in_position", "store")

    def __init__(self) -> None:
        self.position: int = 0
        self.bars_in_position: int = 0
        self.store: dict = {}


@runtime_checkable
class Strategy(Protocol):
    name: str

    def precompute(self, df: pd.DataFrame) -> np.ndarray:
        """Vectorised features for the whole frame. Must be causal.

        Returns a 2-D float array aligned to `df`, one row per bar. The
        causality check in `backtest_lab/testing/causality.py` is run against
        this method for every strategy, without exception.
        """

    def on_bar(self, i: int, features_row: np.ndarray, state: StrategyState) -> Intent:
        """The intent formed at the close of bar i. Never a fill."""


class BuyAndHold:
    """Baseline 1: long from the first fillable bar, never exit.

    This is a baseline, not a strategy. It has no features and no decision: it
    returns LONG on every bar it is asked about, and the engine's execution
    rules decide when that first becomes a position. Its purpose is to be the
    thing the engine is checked against, since its result can be computed by
    hand.
    """

    name = "baseline-buy-and-hold"

    def precompute(self, df: pd.DataFrame) -> np.ndarray:
        # No features. A zero-width row keeps the engine's indexing uniform
        # without allocating anything per bar.
        return np.empty((len(df), 0), dtype=np.float64)

    def on_bar(self, i: int, features_row: np.ndarray, state: StrategyState) -> Intent:
        return Intent.LONG


class AlwaysFlat:
    """The null run: never takes a position. Used to prove the engine is inert.

    A backtest of no trades must return exactly the initial capital. If it does
    not, something in the accounting is charging or crediting on its own.
    """

    name = "null-always-flat"

    def precompute(self, df: pd.DataFrame) -> np.ndarray:
        return np.empty((len(df), 0), dtype=np.float64)

    def on_bar(self, i: int, features_row: np.ndarray, state: StrategyState) -> Intent:
        return Intent.FLAT
