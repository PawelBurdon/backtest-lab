"""The verdict estimator, checked before anything exists to be judged.

Four tests, in increasing strength:

1. invariance - the statistic must be exactly zero against an identical series;
2. invariance - and against a scaled copy, because the Sharpe ratio does not
   care about scale;
3. known answers - constants produced by a different derivation, so that 1 and
   2 cannot pass on a function that returns zero for everything;
4. a negative control - the procedure that checks whether two separate
   confidence intervals overlap is NOT this test, and a case where the two
   disagree is kept here so that nobody swaps one for the other in a refactor.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from backtest_lab.config import critical_z_one_sided, newey_west_lag
from backtest_lab.eval.metrics import sharpe_with_se
from backtest_lab.eval.verdict import (
    CalendarMismatch, delta_sharpe_verdict, influence_series,
)

# A short, explicit series. Short on purpose: every number in the known-answer
# test below can be recomputed from these by hand.
A = np.array([0.0100, -0.0050, 0.0200, 0.0000, -0.0100,
              0.0150, 0.0050, -0.0020, 0.0080, -0.0030])
B = np.array([0.0050, 0.0000, 0.0100, -0.0050, 0.0000,
              0.0050, 0.0000, 0.0010, 0.0020, 0.0000])


def daily(seed: int = 3, n: int = 1460, mu: float = 0.0008,
          sigma: float = 0.02) -> np.ndarray:
    return np.random.default_rng(seed).normal(mu, sigma, n)


# --------------------------------------------------------------------------
# 1. A series against itself
# --------------------------------------------------------------------------


def test_a_series_against_itself_gives_exactly_zero():
    r = daily()
    verdict = delta_sharpe_verdict(r, r)

    assert verdict.delta_sharpe == 0.0
    assert verdict.sharpe_strategy == verdict.sharpe_baseline
    assert math.isfinite(verdict.standard_error)
    assert verdict.standard_error == 0.0
    assert verdict.z_statistic == 0.0
    assert verdict.p_value == 0.5
    assert verdict.reject_h0 is False


def test_the_influence_series_cancels_exactly_against_itself():
    """The reason the standard error is zero rather than merely small.

    dSR of a series against itself is identically zero for EVERY sample, not
    just this one, so there is no sampling variation to estimate. A non-zero
    standard error here would be rounding error dressed as uncertainty.
    """
    r = daily()
    psi, _, _ = influence_series(r, r)
    assert (psi == 0.0).all()


# --------------------------------------------------------------------------
# 2. A series against a scaled copy of itself
# --------------------------------------------------------------------------


@pytest.mark.parametrize("w", [0.25, 0.5, 1.0, 2.0, 3.7, 10.0])
def test_scaling_a_series_does_not_move_the_sharpe_ratio(w):
    """The exposure-matched baseline is exactly this case.

    Without the numerical-zero rule this test fails loudly: the estimate and
    the standard error both collapse to rounding error, and their ratio is a z
    statistic assembled entirely out of noise. That is not a tolerance issue,
    it is the reason the rule exists.
    """
    r = daily()
    verdict = delta_sharpe_verdict(r * w, r)

    assert verdict.delta_sharpe == 0.0
    assert verdict.standard_error == 0.0
    assert verdict.z_statistic == 0.0
    assert verdict.reject_h0 is False
    assert verdict.correlation == pytest.approx(1.0)


def test_a_genuinely_small_difference_is_not_swallowed_by_the_zero_rule():
    """The rule must not eat signal, only cancellation."""
    r = daily()
    verdict = delta_sharpe_verdict(r * 2.0 + 1e-6, r)
    assert verdict.delta_sharpe > 0.0
    assert verdict.standard_error > 0.0
    assert math.isfinite(verdict.z_statistic)


# --------------------------------------------------------------------------
# 3. Known answers
# --------------------------------------------------------------------------

# Produced by an independent derivation: the 4x4 HAC covariance of the moment
# vector sandwiched between analytic gradients, cross-checked against the same
# quantity with the gradient obtained by central finite differences. The
# implementation instead forms a scalar influence series and applies the
# Newey-West estimator to that. Two routes, one answer.
KNOWN = {
    0: {
        "delta": -0.8725653069348379,
        "se": 5.377621363549235,
        "z": -0.16225859872717854,
        "p": 0.5644488919965214,
    },
    2: {
        "delta": -0.8725653069348379,
        "se": 2.4810563749284658,
        "z": -0.35169104408600793,
        "p": 0.6374650110963487,
    },
}


@pytest.mark.parametrize("lag", [0, 2])
def test_known_answer(lag):
    verdict = delta_sharpe_verdict(A, B, lag=lag)
    expected = KNOWN[lag]

    assert verdict.delta_sharpe == pytest.approx(expected["delta"], rel=1e-12)
    assert verdict.standard_error == pytest.approx(expected["se"], rel=1e-12)
    assert verdict.z_statistic == pytest.approx(expected["z"], rel=1e-12)
    assert verdict.p_value == pytest.approx(expected["p"], rel=1e-12)
    assert verdict.reject_h0 is False


def test_known_answer_against_the_matrix_form_recomputed_here():
    """The same number by the other route, written out in the test itself."""
    lag = 2
    a, b = A, B
    t = a.size
    mu_a, mu_b = a.mean(), b.mean()
    g_a, g_b = (a * a).mean(), (b * b).mean()
    var_a, var_b = g_a - mu_a ** 2, g_b - mu_b ** 2
    gradient = np.array([
        g_a / var_a ** 1.5, -g_b / var_b ** 1.5,
        -mu_a / (2 * var_a ** 1.5), mu_b / (2 * var_b ** 1.5),
    ])
    v = np.column_stack([a - mu_a, b - mu_b, a * a - g_a, b * b - g_b])
    omega = v.T @ v / t
    for l in range(1, lag + 1):
        gamma = v[l:].T @ v[:-l] / t
        omega = omega + (1 - l / (lag + 1.0)) * (gamma + gamma.T)
    se = math.sqrt(float(gradient @ omega @ gradient) / t) * math.sqrt(365)

    assert delta_sharpe_verdict(a, b, lag=lag).standard_error == pytest.approx(
        se, rel=1e-12
    )


def test_z_is_scale_free_but_the_reported_figures_are_annualised():
    daily_view = delta_sharpe_verdict(A, B, lag=2, annualisation=1)
    annual = delta_sharpe_verdict(A, B, lag=2, annualisation=365)

    assert daily_view.z_statistic == pytest.approx(annual.z_statistic, rel=1e-12)
    assert daily_view.p_value == pytest.approx(annual.p_value, rel=1e-12)
    assert annual.delta_sharpe == pytest.approx(
        daily_view.delta_sharpe * math.sqrt(365), rel=1e-12
    )


def test_the_verdict_carries_everything_needed_to_recompute_it():
    verdict = delta_sharpe_verdict(A, B, lag=2)
    d = verdict.as_dict()

    # z must be reconstructible from the reported estimate and error.
    assert d["delta_sharpe"] / d["standard_error"] == pytest.approx(
        d["z_statistic"], rel=1e-12
    )
    # and the decision from z and the critical value.
    assert d["reject_h0"] == (d["z_statistic"] > d["critical_z"])
    assert d["p_value"] == pytest.approx(
        0.5 * math.erfc(d["z_statistic"] / math.sqrt(2.0)), rel=1e-12
    )
    assert d["alpha_per_test"] == d["alpha"] / d["n_declared_tests"]
    assert d["estimator"] == "Ledoit-Wolf HAC on the realised difference series"
    assert d["is_ex_ante_sketch"] is False
    for key in ("mean_strategy", "mean_baseline", "second_moment_strategy",
                "second_moment_baseline", "gradient", "hac_lag", "t_observations"):
        assert key in d


# --------------------------------------------------------------------------
# 4. Negative control: two separate intervals are a different procedure
# --------------------------------------------------------------------------


def overlapping_intervals_verdict(a: np.ndarray, b: np.ndarray,
                                  ci_level: float = 0.95) -> bool:
    """DELIBERATELY WRONG reference. Never import this into the package.

    Builds a confidence interval for each Sharpe ratio separately and declares
    a difference when they fail to overlap. It is kept in the test suite only,
    as the thing the verdict must not quietly become.
    """
    sa = sharpe_with_se(a, ci_level=ci_level)
    sb = sharpe_with_se(b, ci_level=ci_level)
    return bool(sa.ci_low > sb.ci_high or sb.ci_low > sa.ci_high)


def test_two_separate_intervals_are_not_the_difference_test():
    """A case where the two procedures disagree, kept as documentation.

    The series are strongly correlated, so each Sharpe ratio is estimated
    poorly while their DIFFERENCE is estimated well: the common component
    cancels. The separate intervals overlap comfortably; the difference is
    many standard errors from zero. Only one of those is the contract's test.
    """
    rng = np.random.default_rng(21)
    common = rng.normal(0.0006, 0.02, 1460)
    b = common
    a = common + 0.0004          # a small, consistent edge on top of the same path

    separate_say_different = overlapping_intervals_verdict(a, b)
    verdict = delta_sharpe_verdict(a, b)

    assert separate_say_different is False          # intervals overlap
    assert verdict.z_statistic > verdict.critical_z  # the difference does not
    assert verdict.reject_h0 is True

    # And the reason, stated numerically: the difference is measured an order
    # of magnitude more precisely than either level.
    assert verdict.standard_error < 0.2 * sharpe_with_se(a).standard_error


def test_the_two_procedures_are_not_the_same_function():
    """Belt and braces: they disagree, so they cannot be swapped."""
    rng = np.random.default_rng(22)
    common = rng.normal(0.0005, 0.02, 1460)
    a, b = common + 0.0004, common
    assert overlapping_intervals_verdict(a, b) != delta_sharpe_verdict(a, b).reject_h0


# --------------------------------------------------------------------------
# Wiring: the shared calendar, the frozen lag rule, the frozen alpha
# --------------------------------------------------------------------------


def test_the_lag_comes_from_the_one_frozen_rule():
    r = daily(n=1460)
    verdict = delta_sharpe_verdict(r + 1e-5, r)
    assert verdict.hac_lag == newey_west_lag(1460) == 7


def test_the_critical_value_is_derived_from_erfc():
    r = daily()
    verdict = delta_sharpe_verdict(r + 1e-5, r)
    assert verdict.critical_z == critical_z_one_sided(verdict.alpha_per_test)
    assert verdict.critical_z == pytest.approx(2.9351994688667062, rel=1e-12)
    assert verdict.alpha_per_test == pytest.approx(0.05 / 30)


def test_a_mismatched_calendar_is_refused():
    index_a = pd.date_range("2024-01-01", periods=100, freq="D", tz="UTC")
    index_b = pd.date_range("2024-01-02", periods=100, freq="D", tz="UTC")
    a = pd.Series(daily(n=100), index=index_a)
    b = pd.Series(daily(n=100, seed=9), index=index_b)
    with pytest.raises(CalendarMismatch, match="same evaluation"):
        delta_sharpe_verdict(a, b)


def test_different_lengths_are_refused():
    with pytest.raises(CalendarMismatch, match="different lengths"):
        delta_sharpe_verdict(daily(n=100), daily(n=99))


def test_nan_returns_are_refused():
    bad = daily(n=100)
    bad[7] = np.nan
    with pytest.raises(ValueError, match="NaN"):
        delta_sharpe_verdict(bad, daily(n=100, seed=4))


def test_a_worse_strategy_never_rejects():
    rng = np.random.default_rng(31)
    baseline = rng.normal(0.0010, 0.02, 1460)
    strategy = rng.normal(0.0002, 0.02, 1460)
    verdict = delta_sharpe_verdict(strategy, baseline)
    assert verdict.delta_sharpe < 0.0
    assert verdict.reject_h0 is False
    assert verdict.p_value > 0.5
