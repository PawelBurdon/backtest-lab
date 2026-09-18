"""Metrics, checked against cases whose answer is known without the code."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from backtest_lab.config import newey_west_lag
from backtest_lab.engine.costs import CostModel
from backtest_lab.eval.metrics import (
    breakeven_cost_bps, detectable_delta_sharpe, max_drawdown,
    newey_west_covariance, sharpe_with_se,
)


def iid_returns(n: int = 1500, mu: float = 0.0004, sigma: float = 0.02,
                seed: int = 11) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.normal(mu, sigma, n)


# --------------------------------------------------------------------------
# Sharpe ratio, standard error, interval
# --------------------------------------------------------------------------


def test_point_estimate_is_the_textbook_ratio():
    r = iid_returns()
    est = sharpe_with_se(r, lag=0)
    expected = r.mean() / r.std(ddof=0) * math.sqrt(365)
    assert est.sharpe_annualised == pytest.approx(expected, rel=1e-12)


def test_standard_error_is_close_to_the_iid_formula_on_iid_data():
    """With no autocorrelation and lag 0, the HAC SE must match the closed form.

    Lo (2002) reduces to SE(SR) = sqrt((1 + SR^2 / 2) / T) for iid normal
    returns. Matching it is the check that the delta method and the gradient
    are right, not just self-consistent.
    """
    r = iid_returns(n=4000, seed=3)
    est = sharpe_with_se(r, lag=0, annualisation=1)
    closed_form = math.sqrt((1.0 + est.sharpe_annualised ** 2 / 2.0) / len(r))
    assert est.standard_error == pytest.approx(closed_form, rel=0.05)


def test_the_sharpe_ratio_is_never_a_point():
    est = sharpe_with_se(iid_returns())
    assert est.standard_error > 0.0
    assert est.ci_low < est.sharpe_annualised < est.ci_high
    assert est.as_dict()["ci_is_descriptive_not_the_verdict"] is True


def test_interval_width_is_the_quantile_times_the_error():
    est = sharpe_with_se(iid_returns(), ci_level=0.95)
    half_width = (est.ci_high - est.ci_low) / 2.0
    assert half_width / est.standard_error == pytest.approx(1.959963985, rel=1e-6)


def test_hac_lag_comes_from_the_frozen_rule_when_not_given():
    r = iid_returns(n=1460)
    est = sharpe_with_se(r)
    assert est.hac_lag == newey_west_lag(1460) == 7


def test_autocorrelation_widens_the_standard_error():
    """The reason the HAC correction is in the contract at all.

    Positively autocorrelated returns carry less information than their count
    suggests, so the honest standard error is larger. A naive SE would be
    smaller, in exactly the direction that flatters a result.
    """
    rng = np.random.default_rng(5)
    noise = rng.normal(0.0004, 0.02, 3000)
    correlated = noise.copy()
    for i in range(1, correlated.size):
        correlated[i] = 0.6 * correlated[i - 1] + 0.4 * noise[i]

    naive = sharpe_with_se(correlated, lag=0)
    hac = sharpe_with_se(correlated)
    assert hac.standard_error > naive.standard_error


def test_newey_west_covariance_at_lag_zero_is_the_plain_covariance():
    rng = np.random.default_rng(1)
    moments = rng.normal(0, 1, (500, 2))
    omega = newey_west_covariance(moments, 0)
    plain = moments.T @ moments / len(moments)
    np.testing.assert_allclose(omega, plain)


def test_zero_variance_returns_are_refused():
    with pytest.raises(ValueError, match="zero variance"):
        sharpe_with_se(np.zeros(100))


def test_too_few_observations_are_refused():
    with pytest.raises(ValueError):
        sharpe_with_se(np.array([0.01, 0.02]))


# --------------------------------------------------------------------------
# Drawdown
# --------------------------------------------------------------------------


def test_max_drawdown_on_a_curve_computed_by_hand():
    equity = np.array([100.0, 120.0, 90.0, 150.0, 75.0, 200.0])
    # Worst fall is 150 -> 75.
    assert max_drawdown(equity) == pytest.approx(-0.5)


def test_a_monotone_curve_has_no_drawdown():
    assert max_drawdown(np.array([1.0, 2.0, 3.0])) == pytest.approx(0.0)


# --------------------------------------------------------------------------
# Breakeven cost
# --------------------------------------------------------------------------


def test_breakeven_cost_is_found_where_the_return_crosses_zero():
    # A run whose return falls linearly with cost and crosses zero at 40 bps.
    def total_return_at(bps: float) -> float:
        return (40.0 - bps) / 100.0

    assert breakeven_cost_bps(total_return_at) == pytest.approx(40.0, rel=1e-6)


def test_breakeven_is_none_when_the_edge_never_disappears():
    assert breakeven_cost_bps(lambda bps: 1.0) is None


def test_breakeven_is_zero_when_there_was_no_edge_to_begin_with():
    assert breakeven_cost_bps(lambda bps: -0.5) == 0.0


def test_breakeven_can_be_measured_against_a_reference_not_just_zero():
    def total_return_at(bps: float) -> float:
        return (40.0 - bps) / 100.0

    assert breakeven_cost_bps(total_return_at, reference_return=0.2) == pytest.approx(
        20.0, rel=1e-6
    )


def test_cost_model_rescaling_keeps_the_mix():
    rescaled = CostModel().with_total_bps(26.0)
    assert rescaled.total_bps == pytest.approx(26.0)
    assert rescaled.taker_fee_bps == pytest.approx(20.0)
    assert rescaled.half_spread_bps == pytest.approx(2.0)
    assert rescaled.slippage_bps == pytest.approx(4.0)


# --------------------------------------------------------------------------
# Power: how big an edge this sample could ever detect
# --------------------------------------------------------------------------


def test_delta_sharpe_se_matches_a_simulation():
    """The analytic SE is checked against resampling, not against itself.

    Two correlated return series are simulated many times; the spread of the
    realised difference of Sharpe ratios must match the formula.
    """
    from backtest_lab.eval.metrics import delta_sharpe_standard_error

    rng = np.random.default_rng(17)
    t_obs, rho, trials = 1460, 0.8, 4000
    mu_a, mu_b, sigma = 0.0012, 0.0005, 0.02

    z1 = rng.normal(size=(trials, t_obs))
    z2 = rho * z1 + math.sqrt(1 - rho ** 2) * rng.normal(size=(trials, t_obs))
    a = mu_a + sigma * z1
    b = mu_b + sigma * z2

    sr_a = a.mean(axis=1) / a.std(axis=1, ddof=0)
    sr_b = b.mean(axis=1) / b.std(axis=1, ddof=0)
    simulated = (sr_a - sr_b).std(ddof=1) * math.sqrt(365)

    analytic = delta_sharpe_standard_error(
        mu_a / sigma * math.sqrt(365), mu_b / sigma * math.sqrt(365),
        rho, t_obs,
    )
    assert analytic == pytest.approx(simulated, rel=0.05)


def test_detectable_delta_is_a_fixed_point():
    """The required edge must equal z times the SE evaluated AT that edge."""
    from backtest_lab.config import critical_z_one_sided
    from backtest_lab.eval.metrics import delta_sharpe_standard_error

    z = critical_z_one_sided()
    delta, implied, se = detectable_delta_sharpe(0.9729, 0.8, 1460, z)
    assert implied == pytest.approx(0.9729 + delta)
    recomputed = delta_sharpe_standard_error(implied, 0.9729, 0.8, 1460)
    assert se == pytest.approx(recomputed, rel=1e-9)
    assert delta == pytest.approx(z * se, rel=1e-9)


def test_the_bar_rises_as_correlation_falls():
    """The statement in the pre-registration, as an assertion.

    Low correlation gives a large standard error; high correlation gives a
    small attainable difference. There is no setting where it is easy.
    """
    from backtest_lab.config import critical_z_one_sided

    z = critical_z_one_sided()
    deltas = [detectable_delta_sharpe(0.9729, rho, 1460, z)[0]
              for rho in (0.9, 0.8, 0.6, 0.4, 0.0)]
    assert deltas == sorted(deltas)
    assert min(deltas) > 0.5


def test_drawdown_window_locates_peak_and_trough():
    from backtest_lab.eval.metrics import drawdown_window

    index = pd.date_range("2024-01-01", periods=6, freq="D", tz="UTC")
    equity = pd.Series([100.0, 120.0, 90.0, 150.0, 75.0, 200.0], index=index)
    window = drawdown_window(equity)
    assert window.depth == pytest.approx(-0.5)
    assert window.peak_time == index[3]
    assert window.trough_time == index[4]
    assert window.recovery_time == index[5]
    assert window.spans([index[4]]) == [index[4]]
    assert window.spans([index[0]]) == []
