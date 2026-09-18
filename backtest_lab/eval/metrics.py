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


@dataclass(frozen=True)
class DrawdownWindow:
    """Where the worst fall happened, so it can be checked structurally.

    Reported because a drawdown number on its own cannot be verified against
    anything. Its dates can: they can be compared with known events, and they
    can be checked against the days the defect policy excluded, where equity is
    carried rather than marked and the number means something slightly
    different.
    """

    depth: float
    peak_time: pd.Timestamp
    trough_time: pd.Timestamp
    recovery_time: "pd.Timestamp | None"
    peak_equity: float
    trough_equity: float

    def spans(self, moments: "pd.DatetimeIndex | list") -> list:
        """Which of the given timestamps fall inside peak..trough."""
        end = self.trough_time
        return [
            pd.Timestamp(m) for m in moments
            if self.peak_time <= pd.Timestamp(m) <= end
        ]


def drawdown_window(
    equity: "pd.Series | np.ndarray", index: "pd.DatetimeIndex | None" = None
) -> DrawdownWindow:
    """The peak, trough and recovery of the largest drawdown."""
    if hasattr(equity, "to_numpy"):
        index = pd.DatetimeIndex(equity.index) if index is None else index
        values = equity.to_numpy(dtype=np.float64)
    else:
        values = np.asarray(equity, dtype=np.float64)
    if index is None:
        raise ValueError("an index is required to locate the drawdown")

    peaks = np.maximum.accumulate(values)
    depths = values / peaks - 1.0
    trough = int(np.argmin(depths))
    peak = int(np.argmax(values[: trough + 1]))
    after = np.flatnonzero(values[trough:] >= values[peak])
    recovery = index[trough + int(after[0])] if after.size else None

    return DrawdownWindow(
        depth=float(depths[trough]),
        peak_time=index[peak],
        trough_time=index[trough],
        recovery_time=recovery,
        peak_equity=float(values[peak]),
        trough_equity=float(values[trough]),
    )


def delta_sharpe_standard_error(
    sharpe_a: float,
    sharpe_b: float,
    correlation: float,
    t_observations: int,
    annualisation: int = SR_ANNUALISATION_DAYS,
) -> float:
    """EX-ANTE POWER SKETCH, iid approximation, NOT the test statistic.

    Standard error of SR_a - SR_b, Jobson-Korkie with Memmel's correction. The
    verdict never reads this function: it lives in `eval/verdict.py` and uses
    the Ledoit-Wolf HAC variance of the realised difference series. The two
    will not agree on real data, which is two estimators answering two
    questions rather than an inconsistency.

    Var(SR_a - SR_b) = (1/T) * [2 - 2*rho
                                + 0.5*(SR_a^2 + SR_b^2 - 2*SR_a*SR_b*rho^2)]

    with the Sharpe ratios in per-period units. This is a PLANNING
    approximation: it assumes iid normal returns, which the verdict estimator
    does not. The verdict uses the HAC variance of the difference, and that
    number can come out larger on autocorrelated or fat-tailed returns. Used
    here only to say how big an edge this sample could ever detect, which is a
    question about the sample rather than about any strategy.
    """
    if not -1.0 <= correlation <= 1.0:
        raise ValueError("correlation must be in [-1, 1]")
    if t_observations < 2:
        raise ValueError("T must be at least 2")

    scale = math.sqrt(annualisation)
    a = sharpe_a / scale
    b = sharpe_b / scale
    bracket = (
        2.0 - 2.0 * correlation
        + 0.5 * (a * a + b * b - 2.0 * a * b * correlation * correlation)
    )
    return math.sqrt(max(bracket, 0.0) / t_observations) * scale


def detectable_delta_sharpe(
    sharpe_baseline: float,
    correlation: float,
    t_observations: int,
    critical_z: float,
    annualisation: int = SR_ANNUALISATION_DAYS,
    tolerance: float = 1e-10,
) -> tuple:
    """EX-ANTE POWER SKETCH, iid approximation, NOT the test statistic.

    The smallest edge this sample could declare, and the SR it implies.

    Solved rather than tabulated: the required delta depends on the standard
    error, which depends on the strategy's own Sharpe ratio, which depends on
    the delta. A few fixed-point iterations settle it.

    Returns (required_delta, implied_strategy_sharpe, standard_error).
    """
    delta = 1.0
    se = float("nan")
    for _ in range(200):
        se = delta_sharpe_standard_error(
            sharpe_baseline + delta, sharpe_baseline, correlation,
            t_observations, annualisation,
        )
        new_delta = critical_z * se
        if abs(new_delta - delta) < tolerance:
            delta = new_delta
            break
        delta = new_delta
    return delta, sharpe_baseline + delta, se
