"""Baseline 2, checked on a synthetic signal that is not a strategy.

The fixture below decides purely from the bar NUMBER and never looks at a
price. That is deliberate: it produces a few dozen trades with a spread of
holding times, which is what the machinery needs as input, while being
structurally incapable of being a trading idea. It does not count against the
30 declared tests and it does not go in the attempt log.

Buy-and-hold cannot serve here: one trade and a degenerate holding time give
the null nothing to resample.
"""

from __future__ import annotations

import numpy as np
import pytest

from backtest_lab.data.cleaning import clean
from backtest_lab.engine.core import MarketData, run_backtest
from backtest_lab.engine.costs import ZERO_COST, CostModel
from backtest_lab.engine.gaps import build_gap_policy, position_changes_inside_embargo
from backtest_lab.engine.strategy import Intent
from backtest_lab.eval.daily import aggregate_daily
from backtest_lab.eval.metrics import sharpe_with_se
from backtest_lab.eval.random_entries import (
    ScriptedPositions, TradeProfile, draw_target_positions, empirical_p_value,
    holding_times_from_positions, profile_from_run, random_entry_distribution,
)
from synthetic import make_raw

CAPITAL = 10_000.0


class _ClockFixture:
    """TEST FIXTURE, NOT A STRATEGY. Decides from the bar index alone.

    Long for 50 bars out of every 137. It never reads a price, so it cannot
    have an edge and cannot be mistaken for one; what it provides is a trade
    count and a holding-time distribution for the null to reproduce.
    """

    name = "test-fixture-clock"

    def precompute(self, df):
        pattern = (np.arange(len(df)) % 137 < 50).astype(np.float64)
        return pattern.reshape(-1, 1)

    def on_bar(self, i, features_row, state):
        return Intent.LONG if features_row[0] > 0.5 else Intent.FLAT


def market(n: int = 2400, **kwargs) -> MarketData:
    raw = make_raw(n, **kwargs)
    cleaned, _ = clean(raw, "1h", tripwire_fraction=1.0)
    return MarketData.from_clean_frame(cleaned, content_sha256="synthetic")


def fixture_run(md: MarketData, cost=None):
    return run_backtest(
        md, _ClockFixture(), cost or CostModel(),
        initial_capital=CAPITAL, build_manifest=False,
    )


def observed_sharpe(result) -> float:
    daily = aggregate_daily(result.bar_return_series(), result.usable)
    return sharpe_with_se(daily.for_estimator).sharpe_annualised


# --------------------------------------------------------------------------
# Holding times and the profile
# --------------------------------------------------------------------------


def test_holding_times_from_a_position_series_computed_by_hand():
    position = np.array([0, 1, 1, 1, 0, 0, 1, 1, 0, 1])
    np.testing.assert_array_equal(
        holding_times_from_positions(position), np.array([3, 2, 1])
    )


def test_a_position_open_at_the_end_still_counts():
    position = np.array([0, 0, 1, 1, 1])
    np.testing.assert_array_equal(
        holding_times_from_positions(position), np.array([3])
    )


def test_the_fixture_gives_the_null_something_to_resample():
    result = fixture_run(market())
    profile = profile_from_run(result)
    assert profile.n_trades >= 15
    assert profile.holding_times.min() > 0
    assert 0.2 < profile.mean_exposure < 0.6


def test_buy_and_hold_is_refused_as_a_profile():
    """One trade and a degenerate holding time are not a distribution."""
    from backtest_lab.engine.strategy import AlwaysFlat

    result = run_backtest(
        market(), AlwaysFlat(), CostModel(),
        initial_capital=CAPITAL, build_manifest=False,
    )
    with pytest.raises(ValueError, match="never held a position"):
        profile_from_run(result)


# --------------------------------------------------------------------------
# The draw reproduces the profile, not just the trade count
# --------------------------------------------------------------------------


def test_draws_match_the_trade_count_and_the_exposure():
    """Matching the number of trades alone is the usual mistake."""
    md = market()
    profile = profile_from_run(fixture_run(md))
    null = random_entry_distribution(
        md, profile, observed_sharpe=0.0, n_draws=40, base_seed=5
    )

    assert (null.trades_placed == profile.n_trades).all()
    assert null.exposures.mean() == pytest.approx(profile.mean_exposure, abs=0.03)
    assert null.exposures.std() < 0.05


def test_the_holding_time_distribution_is_reproduced_not_just_its_mean():
    md = market()
    profile = TradeProfile(
        n_trades=12,
        holding_times=np.array([5, 5, 5, 200, 200, 200]),
        mean_exposure=0.4,
    )
    rng = np.random.default_rng(1)
    target, placed = draw_target_positions(
        rng, md.usable, profile.holding_times, profile.n_trades
    )
    drawn = holding_times_from_positions(target)

    assert placed == 12
    # Every drawn holding time came from the declared distribution, and both
    # modes appear. A null that matched only the mean would sit at 102.
    assert set(drawn.tolist()) <= {5, 200}
    assert set(drawn.tolist()) == {5, 200}


def test_entries_only_land_on_usable_bars():
    md = market(2400, drop=[900, 901, 902])
    profile = profile_from_run(fixture_run(md))
    rng = np.random.default_rng(11)
    target, _ = draw_target_positions(
        rng, md.usable, profile.holding_times, profile.n_trades
    )
    assert not target[~md.usable].any()


def test_draws_obey_the_same_execution_contract():
    """A draw goes through the engine, not around it."""
    md = market(2400, drop=[900, 901, 902])
    profile = profile_from_run(fixture_run(md))
    rng = np.random.default_rng(3)
    target, _ = draw_target_positions(
        rng, md.usable, profile.holding_times, profile.n_trades
    )
    result = run_backtest(
        md, ScriptedPositions(target), CostModel(),
        initial_capital=CAPITAL, build_manifest=False,
    )
    policy = build_gap_policy(md.usable)
    assert position_changes_inside_embargo(result.position, policy) == 0
    for trade in result.trades:
        bar = md.index.get_loc(trade.fill_time)
        assert trade.fill_price == md.open[bar]


# --------------------------------------------------------------------------
# Collisions and termination
# --------------------------------------------------------------------------


def test_a_profile_that_cannot_fit_places_fewer_trades_instead_of_hanging():
    """High exposure must not send the collision rule into a loop."""
    md = market(600)
    profile = TradeProfile(
        n_trades=50,
        holding_times=np.array([100]),   # 50 x 100 bars into a 600 bar series
        mean_exposure=0.99,
    )
    rng = np.random.default_rng(2)
    target, placed = draw_target_positions(
        rng, md.usable, profile.holding_times, profile.n_trades
    )
    assert placed < 50
    assert placed >= 1
    assert holding_times_from_positions(target).sum() <= md.usable.sum()


def test_positions_never_overlap():
    md = market(2400)
    profile = profile_from_run(fixture_run(md))
    for seed in range(5):
        rng = np.random.default_rng(seed)
        target, placed = draw_target_positions(
            rng, md.usable, profile.holding_times, profile.n_trades
        )
        assert holding_times_from_positions(target).size == placed


def test_a_bar_rejected_for_a_long_hold_is_still_available_for_a_short_one():
    """The tried set is per trade, not permanent, or the pool would erode."""
    md = market(400)
    rng = np.random.default_rng(7)
    target, placed = draw_target_positions(
        rng, md.usable, np.array([390, 3]), 6
    )
    assert placed >= 4


# --------------------------------------------------------------------------
# The empirical p-value
# --------------------------------------------------------------------------


def test_empirical_p_computed_by_hand():
    null = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    p, k = empirical_p_value(null, 4.0)
    # Two draws are at least 4.0, so p = (2 + 1) / (5 + 1).
    assert k == 2
    assert p == pytest.approx(3 / 6)


def test_beating_every_draw_gives_the_smallest_p_the_sample_supports():
    null = np.arange(1000, dtype=np.float64)
    p, k = empirical_p_value(null, 10_000.0)
    assert k == 0
    assert p == pytest.approx(1 / 1001)


def test_losing_to_every_draw_gives_p_of_one():
    null = np.arange(1000, dtype=np.float64)
    p, k = empirical_p_value(null, -1.0)
    assert k == 1000
    assert p == 1.0


def test_ties_count_against_the_strategy():
    null = np.array([1.0, 2.0, 2.0, 3.0])
    p, k = empirical_p_value(null, 2.0)
    assert k == 3          # the two ties and the 3.0
    assert p == pytest.approx(4 / 5)


def test_a_fixture_equal_to_one_of_the_draws_gets_that_draws_rank():
    md = market()
    profile = profile_from_run(fixture_run(md))
    null = random_entry_distribution(
        md, profile, observed_sharpe=0.0, n_draws=40, base_seed=13
    )
    chosen = float(np.sort(null.sharpe_values)[-5])   # fifth best draw
    p, k = empirical_p_value(null.sharpe_values, chosen)
    assert k == 5                                     # itself and the four above
    assert p == pytest.approx(6 / 41)


def test_a_fixture_worse_than_every_draw_never_rejects():
    md = market()
    profile = profile_from_run(fixture_run(md))
    null = random_entry_distribution(
        md, profile, observed_sharpe=float(null_min(md, profile)) - 1.0,
        n_draws=30, base_seed=17,
    )
    assert null.p_value == 1.0


def null_min(md, profile) -> float:
    return random_entry_distribution(
        md, profile, observed_sharpe=0.0, n_draws=30, base_seed=17
    ).sharpe_values.min()


# --------------------------------------------------------------------------
# Costs, reproducibility, parallelism
# --------------------------------------------------------------------------


def test_dropping_costs_in_the_null_branch_changes_the_p_value():
    """The negative test that matters.

    If the null were run without costs while the strategy pays them, the null
    would be systematically better and the comparison would be measuring the
    cost model rather than the entries. Nobody would see it in the output.
    """
    md = market()
    profile = profile_from_run(fixture_run(md))
    observed = observed_sharpe(fixture_run(md))

    charged = random_entry_distribution(
        md, profile, observed, cost_model=CostModel(), n_draws=40, base_seed=23
    )
    free = random_entry_distribution(
        md, profile, observed, cost_model=ZERO_COST, n_draws=40, base_seed=23
    )

    assert free.sharpe_values.mean() > charged.sharpe_values.mean()
    assert free.p_value != charged.p_value


def test_the_whole_distribution_is_reproducible_from_the_base_seed():
    md = market()
    profile = profile_from_run(fixture_run(md))
    first = random_entry_distribution(md, profile, 0.0, n_draws=25, base_seed=99)
    second = random_entry_distribution(md, profile, 0.0, n_draws=25, base_seed=99)
    other = random_entry_distribution(md, profile, 0.0, n_draws=25, base_seed=100)

    np.testing.assert_array_equal(first.sharpe_values, second.sharpe_values)
    assert not np.array_equal(first.sharpe_values, other.sharpe_values)


def test_draw_order_does_not_change_the_result():
    """Seeds are spawned, not derived from a position in a loop.

    A serial run and a parallel run must agree exactly, or the distribution
    would depend on how many cores happened to be free.
    """
    md = market(1200)
    profile = profile_from_run(fixture_run(md))
    serial = random_entry_distribution(md, profile, 0.0, n_draws=12, base_seed=41)

    class _ReversingExecutor:
        """Runs the same work in a different order, in this process."""

        @staticmethod
        def map(fn, items):
            items = list(items)
            out = [None] * len(items)
            for i in reversed(range(len(items))):
                out[i] = fn(items[i])
            return out

    shuffled = random_entry_distribution(
        md, profile, 0.0, n_draws=12, base_seed=41, executor=_ReversingExecutor()
    )
    np.testing.assert_array_equal(serial.sharpe_values, shuffled.sharpe_values)


def test_the_report_labels_which_machinery_produced_it():
    md = market()
    profile = profile_from_run(fixture_run(md))
    reported = random_entry_distribution(
        md, profile, 0.5, n_draws=20, base_seed=7
    ).as_dict()

    assert reported["hac_used_for_p_value"] is False
    assert reported["delta_sharpe_used"] is False
    assert reported["estimator"] == "empirical, p = (k + 1) / (n + 1)"
    assert reported["n_draws"] == 20
    assert reported["base_seed"] == 7
    assert reported["profile"]["n_trades"] == profile.n_trades


# --------------------------------------------------------------------------
# The exposure-match tripwire
# --------------------------------------------------------------------------


def test_a_null_that_cannot_be_exposure_matched_stops_the_run():
    """Zero tolerance, anchored on the p-value grid rather than on taste.

    The verdict needs k = 0, so the strategy must beat every draw, so every
    draw has to be a valid member of the null. A short draw has lower exposure
    and is easier to beat, which biases towards a false success.
    """
    from backtest_lab.eval.random_entries import ExposureMatchTripwire

    md = market(600)
    greedy = TradeProfile(
        n_trades=50, holding_times=np.array([100]), mean_exposure=0.99
    )
    with pytest.raises(ExposureMatchTripwire, match="easier to beat"):
        random_entry_distribution(md, greedy, 0.0, n_draws=5, base_seed=1)


def test_the_tripwire_message_names_the_packing_limit():
    """So that a reader learns why it fired rather than only that it did."""
    from backtest_lab.eval.random_entries import ExposureMatchTripwire

    md = market(600)
    greedy = TradeProfile(
        n_trades=50, holding_times=np.array([100]), mean_exposure=0.99
    )
    with pytest.raises(ExposureMatchTripwire, match="0.7476"):
        random_entry_distribution(md, greedy, 0.0, n_draws=3, base_seed=1)


def test_a_fittable_profile_passes_the_tripwire():
    md = market()
    profile = profile_from_run(fixture_run(md))
    null = random_entry_distribution(md, profile, 0.0, n_draws=20, base_seed=2)
    assert (null.trades_placed == profile.n_trades).all()
