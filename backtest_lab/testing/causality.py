"""The causality check. Run it on every strategy, without exception.

The idea is one sentence: if a feature at bar i is allowed to depend only on
bars up to i, then computing the features on `df[0:k]` must reproduce the first
k rows of computing them on the whole frame, exactly.

This is a stronger guarantee than the engine loop provides. The loop protects
against a mistake nobody makes on purpose - reading `close[i+1]` - while this
protects against the ones that arrive by accident and look innocent in review:

* `rolling(window, center=True)`, which averages the future into the present;
* `bfill()`, which copies a later value backwards;
* normalising by a full-sample mean, standard deviation, min or max;
* `resample(...)` with the wrong `label` or `closed`, which stamps an interval
  with its own start and makes the whole interval readable at its first bar.

Every one of those passes code review, passes an eyeball of the equity curve,
and produces a Sharpe ratio that is not real.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

Precompute = Callable[[pd.DataFrame], "pd.DataFrame | pd.Series | np.ndarray"]


class CausalityViolation(AssertionError):
    """Features computed on a prefix disagree with features computed on all."""


@dataclass
class Disagreement:
    k: int
    column: str
    position: int
    prefix_value: float
    full_value: float


def _as_frame(result, index: pd.Index) -> pd.DataFrame:
    if isinstance(result, pd.DataFrame):
        return result
    if isinstance(result, pd.Series):
        return result.to_frame(name=result.name or "feature")
    array = np.asarray(result)
    if array.ndim == 1:
        return pd.DataFrame({"feature": array}, index=index[: len(array)])
    columns = [f"feature_{i}" for i in range(array.shape[1])]
    return pd.DataFrame(array, columns=columns, index=index[: len(array)])


def _values_equal(a: np.ndarray, b: np.ndarray, rtol: float, atol: float) -> np.ndarray:
    """Element-wise equality where NaN equals NaN."""
    if a.dtype.kind in "fc" and b.dtype.kind in "fc":
        both_nan = np.isnan(a) & np.isnan(b)
        close = np.isclose(a, b, rtol=rtol, atol=atol, equal_nan=False)
        return both_nan | close
    return a == b


def find_causality_violations(
    precompute: Precompute,
    df: pd.DataFrame,
    *,
    ks: "list[int] | None" = None,
    n_ks: int = 12,
    min_k: int = 2,
    seed: int = 20260918,
    rtol: float = 0.0,
    atol: float = 0.0,
) -> list[Disagreement]:
    """Return every disagreement found. An empty list means the check passed.

    Tolerances default to exact. A feature that needs a tolerance to pass is
    telling you something, and the something should be written down rather than
    absorbed by a default.
    """
    if len(df) < min_k + 1:
        raise ValueError("frame is too short for a causality check")

    if ks is None:
        rng = np.random.default_rng(seed)
        candidates = np.arange(min_k, len(df))
        size = min(n_ks, candidates.size)
        ks = sorted(int(k) for k in rng.choice(candidates, size=size, replace=False))

    full = _as_frame(precompute(df), df.index)
    violations: list[Disagreement] = []

    for k in ks:
        prefix = _as_frame(precompute(df.iloc[:k]), df.index[:k])

        if list(prefix.columns) != list(full.columns):
            violations.append(
                Disagreement(k, "<columns>", -1, float("nan"), float("nan"))
            )
            continue
        if len(prefix) != k:
            violations.append(
                Disagreement(k, "<row count>", len(prefix), float("nan"), float("nan"))
            )
            continue

        for column in full.columns:
            a = prefix[column].to_numpy()
            b = full[column].to_numpy()[:k]
            equal = _values_equal(a, b, rtol, atol)
            if not equal.all():
                pos = int(np.flatnonzero(~equal)[0])
                violations.append(
                    Disagreement(
                        k=k,
                        column=str(column),
                        position=pos,
                        prefix_value=float(a[pos]) if np.isscalar(a[pos]) or
                        isinstance(a[pos], (int, float, np.floating)) else float("nan"),
                        full_value=float(b[pos]) if np.isscalar(b[pos]) or
                        isinstance(b[pos], (int, float, np.floating)) else float("nan"),
                    )
                )
    return violations


def assert_causal(precompute: Precompute, df: pd.DataFrame, **kwargs) -> None:
    """Raise CausalityViolation with the first disagreement, or return quietly."""
    violations = find_causality_violations(precompute, df, **kwargs)
    if not violations:
        return
    first = violations[0]
    raise CausalityViolation(
        f"{len(violations)} disagreement(s) between prefix and full computation. "
        f"First: column {first.column!r} at row {first.position} when computed on "
        f"the first {first.k} bars: prefix={first.prefix_value!r}, "
        f"full={first.full_value!r}. The feature depends on bars after the one "
        f"it labels."
    )
