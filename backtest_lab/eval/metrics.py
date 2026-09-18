"""Metrics. The Sharpe ratio is never reported as a point.

`sharpe_with_se` returns the estimate, its standard error and an interval. A
bare Sharpe ratio invites a comparison that the sample cannot support: at
T ~ 1460 daily observations the standard error of an annualised SR is around
0.5, so 0.9 and 1.4 are the same number wearing different clothes.

The standard error follows Lo (2002): the SR is a smooth function of the first
two moments, so its variance comes from the delta method applied to a HAC
covariance of those moments, with Newey-West weights and the lag from the
frozen rule. That matters here because daily crypto returns are not
independent, and the naive SE would be too small in exactly the direction that
flatters a result.

The interval reported alongside is descriptive, two-sided and 95%. It is NOT
the verdict threshold. The verdict is a one-sided test on the DIFFERENCE of two
Sharpe ratios at alpha = 0.05/30, and it lives in phase 4.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

from ..config import SR_ANNUALISATION_DAYS, newey_west_lag


@dataclass(frozen=True)
class SharpeEstimate:
    sharpe_annualised: float
    standard_error: float
    ci_low: float
    ci_high: float
    ci_level: float
    t_observations: int
    hac_lag: int
    mean_daily: float
    std_daily: float

    def as_dict(self) -> dict:
        return {
            "sharpe_annualised": self.sharpe_annualised,
            "standard_error": self.standard_error,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "ci_level": self.ci_level,
            "ci_is_descriptive_not_the_verdict": True,
            "t_observations": self.t_observations,
            "hac_lag": self.hac_lag,
            "mean_daily": self.mean_daily,
            "std_daily": self.std_daily,
        }


def newey_west_covariance(moments: np.ndarray, lag: int) -> np.ndarray:
    """HAC covariance of a (T, k) matrix of moment errors, Bartlett weights."""
    t_obs = moments.shape[0]
    omega = moments.T @ moments / t_obs
    for l in range(1, lag + 1):
        gamma = moments[l:].T @ moments[:-l] / t_obs
        weight = 1.0 - l / (lag + 1.0)
        omega = omega + weight * (gamma + gamma.T)
    return omega


def sharpe_with_se(
    daily_returns: "pd.Series | np.ndarray",
    *,
    annualisation: int = SR_ANNUALISATION_DAYS,
    lag: "int | None" = None,
    ci_level: float = 0.95,
) -> SharpeEstimate:
    """Annualised Sharpe ratio with a HAC standard error and an interval."""
    r = np.asarray(
        daily_returns.to_numpy() if hasattr(daily_returns, "to_numpy")
        else daily_returns,
        dtype=np.float64,
    )
    t_obs = r.size
    if t_obs < 3:
        raise ValueError("a Sharpe ratio needs at least three observations")

    mu = r.mean()
    second = (r * r).mean()
    variance = second - mu * mu
    if variance <= 0.0:
        raise ValueError("returns have zero variance; the Sharpe ratio is undefined")
    sigma = math.sqrt(variance)
    sr_daily = mu / sigma

    # SR as a function of the first two moments, differentiated.
    denominator = variance ** 1.5
    gradient = np.array([second / denominator, -mu / (2.0 * denominator)])

    moments = np.column_stack([r - mu, r * r - second])
    hac_lag = newey_west_lag(t_obs) if lag is None else int(lag)
    omega = newey_west_covariance(moments, hac_lag)
    variance_sr = float(gradient @ omega @ gradient) / t_obs
    se_daily = math.sqrt(max(variance_sr, 0.0))

    scale = math.sqrt(annualisation)
    sr_ann = sr_daily * scale
    se_ann = se_daily * scale

    z = _two_sided_z(ci_level)
    return SharpeEstimate(
        sharpe_annualised=sr_ann,
        standard_error=se_ann,
        ci_low=sr_ann - z * se_ann,
        ci_high=sr_ann + z * se_ann,
        ci_level=ci_level,
        t_observations=t_obs,
        hac_lag=hac_lag,
        mean_daily=float(mu),
        std_daily=float(sigma),
    )


def _two_sided_z(level: float) -> float:
    """Normal quantile for a two-sided interval, derived rather than tabulated."""
    if not 0.0 < level < 1.0:
        raise ValueError("level must be strictly between 0 and 1")
    target = (1.0 - level) / 2.0
    low, high = 0.0, 40.0
    for _ in range(200):
        mid = 0.5 * (low + high)
        if 0.5 * math.erfc(mid / math.sqrt(2.0)) > target:
            low = mid
        else:
            high = mid
    return 0.5 * (low + high)


def max_drawdown(equity: "pd.Series | np.ndarray") -> float:
    """Largest peak-to-trough fall of the equity curve, as a negative fraction."""
    values = np.asarray(
        equity.to_numpy() if hasattr(equity, "to_numpy") else equity,
        dtype=np.float64,
    )
    peaks = np.maximum.accumulate(values)
    return float((values / peaks - 1.0).min())


def breakeven_cost_bps(
    total_return_at: Callable[[float], float],
    *,
    reference_return: float = 0.0,
    low_bps: float = 0.0,
    high_bps: float = 100_000.0,
    iterations: int = 200,
) -> "float | None":
    """The per-side cost in bps at which the edge disappears.

    `total_return_at(bps)` re-runs the backtest at that cost level and returns
    its total return. The search is a bisection on cost, which works because
    total return is monotonically non-increasing in cost.

    Returns None when the edge never disappears inside the bracket, which is
    the honest answer for a run that trades once: no achievable cost removes an
    edge that was paid for exactly once.
    """
    if total_return_at(low_bps) <= reference_return:
        return low_bps
    if total_return_at(high_bps) > reference_return:
        return None
    for _ in range(iterations):
        mid = 0.5 * (low_bps + high_bps)
        if total_return_at(mid) > reference_return:
            low_bps = mid
        else:
            high_bps = mid
    return 0.5 * (low_bps + high_bps)
