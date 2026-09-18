"""The verdict: a one-sided test on the DIFFERENCE of two Sharpe ratios.

This module computes the test statistic the contract froze in phase 0. Nothing
in here is a sketch, an approximation or a plan.

    H0: dSR <= 0,  where dSR = SR_strategy - SR_baseline
    one-sided, alpha = 0.05 / 30
    variance: Ledoit-Wolf, HAC, on the realised difference series
    lag: floor(4 * (T/100)**(2/9)), the same rule used everywhere
    z: derived from erfc, never a stored constant

WHAT THIS IS NOT
----------------
`eval/metrics.py::detectable_delta_sharpe` produces an EX-ANTE POWER SKETCH
under an iid assumption. It answers "how big would an edge have to be for this
sample to see it at all", before any strategy exists. It is not a test
statistic and the verdict never reads it. The two will not agree on a real
series, and that is not an inconsistency: one assumes iid normal returns, the
other measures the actual autocovariance of the actual difference. This module
imports nothing from that part of metrics.py, and a test enforces it.

WHY A DIFFERENCE, NOT TWO INTERVALS
-----------------------------------
Two separate confidence intervals answer a different question than the
difference does. Two strongly correlated series can have wide, overlapping
intervals while their difference is measured precisely, because the common
component cancels. Checking whether two intervals overlap is a weaker and
differently-behaved procedure, and substituting it here would silently change
the verdict. `tests/test_verdict.py` contains a case where the two disagree,
kept as documentation.

THE ESTIMATOR
-------------
dSR is a smooth function of four moments: the means and the second moments of
the two return series. Write theta = (mu_a, mu_b, g_a, g_b) and
v_t = (r_at, r_bt, r_at^2, r_bt^2). Then

    psi_t = grad(dSR) . (v_t - theta)

is the per-observation influence on the statistic, and the variance of dSR is
the HAC variance of that scalar series divided by T. Forming psi first and then
applying the HAC estimator to it is algebraically identical to sandwiching the
HAC covariance matrix of v_t between the gradients; it is done this way so that
there is exactly one Newey-West implementation in the repository and the phrase
"HAC on the difference series" describes the code literally.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import (
    ALPHA, ALPHA_PER_TEST, N_DECLARED_TESTS, SR_ANNUALISATION_DAYS,
    critical_z_one_sided, newey_west_lag,
)
from .metrics import newey_west_covariance


# Relative size below which a quantity is treated as exactly zero rather than
# as a very small number. This is not a convenience: two series that are exactly
# proportional - the exposure-matched baseline is exactly that case - produce an
# influence series that cancels to zero analytically and to 1e-16 in floating
# point. Dividing one such residue by another gives a z statistic assembled
# entirely out of rounding error, which is worse than no answer at all. The
# threshold is compared against the size the quantity would have had WITHOUT the
# cancellation, so it scales with the data rather than assuming units.
NUMERICAL_ZERO = 1e-12


class CalendarMismatch(ValueError):
    """The two series are not on the same evaluation calendar."""


@dataclass(frozen=True)
class Verdict:
    """The decision, plus every input needed to recompute it by hand."""

    delta_sharpe: float
    standard_error: float
    z_statistic: float
    p_value: float
    reject_h0: bool

    sharpe_strategy: float
    sharpe_baseline: float
    t_observations: int
    hac_lag: int
    alpha: float
    n_declared_tests: int
    alpha_per_test: float
    critical_z: float
    annualisation: int

    mean_strategy: float
    mean_baseline: float
    second_moment_strategy: float
    second_moment_baseline: float
    gradient: tuple
    correlation: float

    def as_dict(self) -> dict:
        return {
            "delta_sharpe": self.delta_sharpe,
            "standard_error": self.standard_error,
            "z_statistic": self.z_statistic,
            "p_value": self.p_value,
            "reject_h0": self.reject_h0,
            "verdict": "REJECT H0" if self.reject_h0 else "FAIL TO REJECT H0",
            "estimator": "Ledoit-Wolf HAC on the realised difference series",
            "is_ex_ante_sketch": False,
            "sharpe_strategy": self.sharpe_strategy,
            "sharpe_baseline": self.sharpe_baseline,
            "t_observations": self.t_observations,
            "hac_lag": self.hac_lag,
            "alpha": self.alpha,
            "n_declared_tests": self.n_declared_tests,
            "alpha_per_test": self.alpha_per_test,
            "critical_z": self.critical_z,
            "annualisation": self.annualisation,
            "mean_strategy": self.mean_strategy,
            "mean_baseline": self.mean_baseline,
            "second_moment_strategy": self.second_moment_strategy,
            "second_moment_baseline": self.second_moment_baseline,
            "gradient": list(self.gradient),
            "correlation": self.correlation,
        }


def _aligned(
    strategy: "pd.Series | np.ndarray", baseline: "pd.Series | np.ndarray"
) -> tuple:
    """Both series, checked to be on one calendar and returned as arrays.

    The shared evaluation calendar is a property of the window, not of either
    series: the same days are excluded from both, so T is the same on both
    sides and the difference is taken day by day. Enforced here rather than
    assumed, because a silent misalignment would produce a number that looks
    entirely reasonable.
    """
    if isinstance(strategy, pd.Series) and isinstance(baseline, pd.Series):
        if not strategy.index.equals(baseline.index):
            raise CalendarMismatch(
                "the strategy and the baseline are not on the same evaluation "
                "calendar; the excluded days must be identical on both sides"
            )
    a = np.asarray(
        strategy.to_numpy() if hasattr(strategy, "to_numpy") else strategy,
        dtype=np.float64,
    )
    b = np.asarray(
        baseline.to_numpy() if hasattr(baseline, "to_numpy") else baseline,
        dtype=np.float64,
    )
    if a.shape != b.shape:
        raise CalendarMismatch(
            f"series have different lengths: {a.shape[0]} and {b.shape[0]}"
        )
    if a.size < 3:
        raise ValueError("the test needs at least three daily observations")
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError("daily returns contain NaN or infinity")
    return a, b


def influence_series(a: np.ndarray, b: np.ndarray) -> tuple:
    """psi_t, the per-observation influence on dSR, plus the moments it uses."""
    mu_a, mu_b = a.mean(), b.mean()
    g_a, g_b = (a * a).mean(), (b * b).mean()
    var_a, var_b = g_a - mu_a * mu_a, g_b - mu_b * mu_b
    if var_a <= 0.0 or var_b <= 0.0:
        raise ValueError("a return series has zero variance; dSR is undefined")

    denom_a = var_a ** 1.5
    denom_b = var_b ** 1.5
    gradient = np.array([
        g_a / denom_a,          # d dSR / d mu_a
        -g_b / denom_b,         # d dSR / d mu_b
        -mu_a / (2.0 * denom_a),  # d dSR / d g_a
        mu_b / (2.0 * denom_b),   # d dSR / d g_b
    ])
    centred = np.column_stack([a - mu_a, b - mu_b, a * a - g_a, b * b - g_b])
    psi = centred @ gradient

    # How large psi would be if the four terms did not cancel. When the actual
    # psi is this much smaller, the cancellation was exact and what remains is
    # rounding error.
    uncancelled = float(np.sqrt(((centred ** 2) @ (gradient ** 2)).mean()))
    if uncancelled > 0.0:
        psi_rms = float(np.sqrt((psi * psi).mean()))
        if psi_rms <= NUMERICAL_ZERO * uncancelled:
            psi = np.zeros_like(psi)

    return psi, gradient, (mu_a, mu_b, g_a, g_b, math.sqrt(var_a), math.sqrt(var_b))


def delta_sharpe_verdict(
    strategy_daily: "pd.Series | np.ndarray",
    baseline_daily: "pd.Series | np.ndarray",
    *,
    annualisation: int = SR_ANNUALISATION_DAYS,
    lag: "int | None" = None,
    alpha_per_test: float = ALPHA_PER_TEST,
) -> Verdict:
    """The frozen one-sided test of H0: dSR <= 0."""
    a, b = _aligned(strategy_daily, baseline_daily)
    t_obs = a.size

    psi, gradient, moments = influence_series(a, b)
    mu_a, mu_b, g_a, g_b, sd_a, sd_b = moments

    hac_lag = newey_west_lag(t_obs) if lag is None else int(lag)
    variance = float(newey_west_covariance(psi.reshape(-1, 1), hac_lag)[0, 0]) / t_obs
    se_daily = math.sqrt(max(variance, 0.0))

    scale = math.sqrt(annualisation)
    sr_a = mu_a / sd_a
    sr_b = mu_b / sd_b
    delta_daily = sr_a - sr_b
    # Same treatment for the estimate itself: the Sharpe ratio is invariant to
    # scaling, so a scaled copy of a series differs from it by rounding error
    # only, and that residue must not be reported as an edge.
    if abs(delta_daily) <= NUMERICAL_ZERO * (abs(sr_a) + abs(sr_b)):
        delta_daily = 0.0

    # z is scale free: annualising multiplies the estimate and its standard
    # error by the same constant. It is computed in daily units and reported
    # alongside annualised figures so the two can be checked against each other.
    if se_daily == 0.0:
        # Identical, or exactly proportional, series. The difference is not
        # merely small: it is zero for every possible sample, so there is no
        # sampling variation to speak of and no evidence against H0.
        z = 0.0 if delta_daily <= 0.0 else math.inf
    else:
        z = delta_daily / se_daily

    p_value = 0.5 * math.erfc(z / math.sqrt(2.0)) if math.isfinite(z) else 0.0
    critical = critical_z_one_sided(alpha_per_test)

    with np.errstate(invalid="ignore"):
        correlation = float(np.corrcoef(a, b)[0, 1]) if t_obs > 1 else float("nan")

    return Verdict(
        delta_sharpe=delta_daily * scale,
        standard_error=se_daily * scale,
        z_statistic=z,
        p_value=p_value,
        reject_h0=bool(z > critical),
        sharpe_strategy=sr_a * scale,
        sharpe_baseline=sr_b * scale,
        t_observations=t_obs,
        hac_lag=hac_lag,
        alpha=ALPHA,
        n_declared_tests=N_DECLARED_TESTS,
        alpha_per_test=alpha_per_test,
        critical_z=critical,
        annualisation=annualisation,
        mean_strategy=float(mu_a),
        mean_baseline=float(mu_b),
        second_moment_strategy=float(g_a),
        second_moment_baseline=float(g_b),
        gradient=tuple(float(x) for x in gradient),
        correlation=correlation,
    )
