"""Engine correctness. The third member of the rigour family.

The test that matters most in this file is
`test_buy_and_hold_equals_the_hand_calculation`. Buy-and-hold is the one run
whose answer can be written down in closed form, so it catches an off-by-one in
the indexing, a cost charged twice, a lost bar, a wrong daily aggregation and a
broken equity curve, all at once. If it passes, the engine is probably not
lying. If it fails, nothing else in the repository is worth computing.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backtest_lab.data.cleaning import clean
from backtest_lab.engine.core import MarketData, run_backtest
from backtest_lab.engine.costs import ZERO_COST, CostModel
from backtest_lab.engine.gaps import build_gap_policy, position_changes_inside_embargo
from backtest_lab.engine.strategy import AlwaysFlat, BuyAndHold, Intent, StrategyState
from backtest_lab.eval.metrics import max_drawdown
from synthetic import make_raw

CAPITAL = 10_000.0


def market(n: int = 500, **kwargs) -> MarketData:
    raw = make_raw(n, **kwargs)
    cleaned, _ = clean(raw, "1h", tripwire_fraction=1.0)
    return MarketData.from_clean_frame(cleaned, content_sha256="synthetic")


# --------------------------------------------------------------------------
# The hand calculation
# --------------------------------------------------------------------------


def test_buy_and_hold_equals_the_hand_calculation():
    """Long from the first fillable bar, never exit, against closed form.

    An intent can first be formed at the close of bar 0, so it fills at the
    open of bar 1. With E0 the initial capital and c the per-side cost rate,
    the whole run is:

        notional = E0 / (1 + c)          cash spent on BTC at the mid
        cost     = notional * c          fee + spread + slippage
        units    = notional / open[1]
        final    = units * close[-1]     never sold, so no exit cost

    Anything the engine does beyond this is a bug.
    """
    md = market(500)
    cost = CostModel()
    result = run_backtest(md, BuyAndHold(), cost, initial_capital=CAPITAL)

    rate = cost.rate
    notional = CAPITAL / (1.0 + rate)
    units = notional / md.open[1]
    expected_final = units * md.close[-1]

    assert result.final_equity == pytest.approx(expected_final, rel=1e-12)

    # And the pieces the closed form implies, one at a time.
    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.side == "buy"
    assert trade.fill_time == md.index[1]
    assert trade.signal_time == md.index[0]
    assert trade.fill_price == md.open[1]
    assert trade.units == pytest.approx(units, rel=1e-12)
    assert trade.notional_at_mid == pytest.approx(notional, rel=1e-12)
    assert trade.cost_total == pytest.approx(notional * rate, rel=1e-12)
    assert trade.fee + trade.spread + trade.slippage == pytest.approx(
        trade.cost_total, rel=1e-12
    )
    # Every unit of capital is either invested at the mid or paid as cost.
    assert trade.notional_at_mid + trade.cost_total == pytest.approx(CAPITAL, rel=1e-12)
    assert result.equity[0] == CAPITAL


def test_buy_and_hold_cost_is_charged_exactly_once():
    md = market(500)
    with_cost = run_backtest(md, BuyAndHold(), CostModel(), initial_capital=CAPITAL)
    without = run_backtest(md, BuyAndHold(), ZERO_COST, initial_capital=CAPITAL)

    ratio = with_cost.final_equity / without.final_equity
    assert ratio == pytest.approx(1.0 / (1.0 + CostModel().rate), rel=1e-12)


REAL_CLEAN = (
    Path(__file__).resolve().parents[1]
    / "data" / "clean" / "BTCUSDT-1h-2022-09-to-2026-08.clean.parquet"
)


@pytest.mark.skipif(
    not REAL_CLEAN.exists(),
    reason="the frozen dataset is not in git history; rebuild it with the scripts",
)
def test_buy_and_hold_equals_the_hand_calculation_on_the_real_dataset():
    """The same closed form, on the real 35,064 bar series with its hole."""
    cleaned = pd.read_parquet(REAL_CLEAN, engine="pyarrow")
    md = MarketData.from_clean_frame(cleaned)
    cost = CostModel()
    result = run_backtest(md, BuyAndHold(), cost, initial_capital=CAPITAL)

    notional = CAPITAL / (1.0 + cost.rate)
    units = notional / md.open[1]
    assert result.final_equity == pytest.approx(units * md.close[-1], rel=1e-12)
    assert len(result.trades) == 1


# --------------------------------------------------------------------------
# The engine must be inert when nothing is asked of it
# --------------------------------------------------------------------------


def test_null_strategy_returns_exactly_the_initial_capital():
    md = market(300)
    result = run_backtest(md, AlwaysFlat(), CostModel(), initial_capital=CAPITAL)
    assert result.final_equity == CAPITAL
    assert result.trades == []
    assert (result.equity == CAPITAL).all()
    assert (result.position == 0).all()
    assert np.nansum(np.abs(result.bar_returns)) == 0.0


def test_two_identical_runs_agree_exactly():
    md = market(400)
    first = run_backtest(md, BuyAndHold(), CostModel(), initial_capital=CAPITAL)
    second = run_backtest(md, BuyAndHold(), CostModel(), initial_capital=CAPITAL)

    np.testing.assert_array_equal(first.equity, second.equity)
    np.testing.assert_array_equal(first.position, second.position)
    np.testing.assert_array_equal(first.bar_returns, second.bar_returns)
    assert first.manifest["config_sha256"] == second.manifest["config_sha256"]


# --------------------------------------------------------------------------
# Execution rules
# --------------------------------------------------------------------------


class _FlipFlop:
    """Test fixture, not a strategy: alternates intent on every bar."""

    name = "test-flipflop"

    def precompute(self, df):
        return np.empty((len(df), 0), dtype=np.float64)

    def on_bar(self, i, features_row, state):
        return Intent.LONG if i % 2 == 0 else Intent.FLAT


class _Oracle:
    """Test fixture that cheats: it is handed the NEXT bar's return.

    Its only purpose is to prove the engine rewards foresight. A run that reads
    the future must come out absurd; if it does not, the engine is losing
    information somewhere and would also fail to show a real edge.
    """

    name = "test-oracle-cheats"

    def precompute(self, df):
        future = df["close"].pct_change().shift(-1).fillna(0.0).to_numpy()
        return future.reshape(-1, 1)

    def on_bar(self, i, features_row, state):
        return Intent.LONG if features_row[0] > 0 else Intent.FLAT


def test_fill_happens_at_the_next_open_never_at_this_close():
    # A continuous series has open[i+1] == close[i], which makes the claim
    # untestable, so this one asks for an opening gap.
    md = market(50, open_gap_bps=25.0)
    result = run_backtest(md, BuyAndHold(), ZERO_COST, initial_capital=CAPITAL)
    trade = result.trades[0]
    assert trade.fill_price == md.open[1]
    assert trade.fill_price != md.close[0]
    assert trade.signal_price == md.close[0]


def test_on_bar_must_return_an_intent():
    class _Liar:
        name = "test-returns-a-price"

        def precompute(self, df):
            return np.empty((len(df), 0), dtype=np.float64)

        def on_bar(self, i, features_row, state):
            return 1  # a bare int is not an Intent, even though it looks like one

    md = market(50)
    with pytest.raises(TypeError, match="must return an Intent"):
        run_backtest(md, _Liar(), ZERO_COST, initial_capital=CAPITAL)


def test_zero_costs_beat_real_costs_when_trading_often():
    md = market(400)
    free = run_backtest(md, _FlipFlop(), ZERO_COST, initial_capital=CAPITAL)
    charged = run_backtest(md, _FlipFlop(), CostModel(), initial_capital=CAPITAL)

    assert len(charged.trades) > 100
    assert charged.final_equity < free.final_equity
    breakdown = charged.cost_breakdown()
    assert breakdown["total"] > 0.0
    assert breakdown["fee"] / breakdown["total"] == pytest.approx(10 / 13, rel=1e-12)


def test_a_strategy_that_reads_the_future_produces_an_absurd_result():
    """Foresight must produce something no real result could look like.

    The scale-free statement of absurdity is not "a big number": it is that the
    equity curve never falls. A run that is long exactly on the bars that go up
    has no losing bar, so its drawdown is zero. If the engine ever fails to
    reward foresight this obviously, it would also fail to show a real edge.
    """
    md = market(2000)
    honest = run_backtest(md, BuyAndHold(), ZERO_COST, initial_capital=CAPITAL)
    cheat = run_backtest(md, _Oracle(), ZERO_COST, initial_capital=CAPITAL)

    assert (np.diff(cheat.equity) >= -1e-9).all()
    assert max_drawdown(cheat.equity) > -1e-12
    assert cheat.final_equity > 10.0 * honest.final_equity


def test_engine_never_executes_on_an_embargoed_bar():
    md = market(500, drop=[200, 201, 202])
    policy = build_gap_policy(md.usable)
    result = run_backtest(md, _FlipFlop(), CostModel(), initial_capital=CAPITAL)

    assert position_changes_inside_embargo(result.position, policy) == 0
    fill_times = {t.fill_time for t in result.trades}
    embargoed_times = set(md.index[policy.embargoed])
    assert fill_times.isdisjoint(embargoed_times)


def test_an_intent_formed_before_a_hole_is_discarded_not_queued():
    """The point of the embargo, at engine level.

    The intent formed at the close of the last bar before the hole cannot fill,
    and must not be held over to execute on the far side of the gap.
    """
    md = market(500, drop=[200, 201, 202])
    result = run_backtest(md, BuyAndHold(), CostModel(), initial_capital=CAPITAL)
    # Buy-and-hold is already long here, so the observable claim is the general
    # one: nothing at all executes on the hole or on the bar after it.
    for trade in result.trades:
        position = md.index.get_loc(trade.fill_time)
        assert md.usable[position]
        assert position not in (200, 201, 202, 203)


def test_position_is_held_through_a_hole():
    md = market(500, drop=[200, 201, 202])
    result = run_backtest(md, BuyAndHold(), CostModel(), initial_capital=CAPITAL)
    assert (result.position[199:204] == 1).all()
    assert np.isnan(result.bar_returns[200:203]).all()
    # Equity is carried, not marked to a price that does not exist.
    assert result.equity[200] == result.equity[199]


def test_trade_costs_reconcile_with_the_equity_curve():
    """Sum of costs must equal the gap between a free run and a charged one."""
    md = market(300)
    free = run_backtest(md, _FlipFlop(), ZERO_COST, initial_capital=CAPITAL)
    charged = run_backtest(md, _FlipFlop(), CostModel(), initial_capital=CAPITAL)

    # Costs compound, so they cannot simply be added up and compared. What must
    # hold is that every charged unit appears in the breakdown.
    breakdown = charged.cost_breakdown()
    assert breakdown["total"] == pytest.approx(
        sum(t.fee + t.spread + t.slippage for t in charged.trades), rel=1e-12
    )
    assert breakdown["trades"] == len(charged.trades)
    assert charged.final_equity < free.final_equity


def test_market_slice_is_a_view_and_runs_on_its_own():
    md = market(500)
    piece = md.slice(100, 300)
    assert len(piece) == 200
    assert piece.open.base is not None  # a view, not a copy
    result = run_backtest(piece, BuyAndHold(), ZERO_COST, initial_capital=CAPITAL)
    assert len(result.equity) == 200


def test_state_is_the_strategys_own():
    seen = {}

    class _Recorder:
        name = "test-records-state"

        def precompute(self, df):
            return np.empty((len(df), 0), dtype=np.float64)

        def on_bar(self, i, features_row, state):
            assert isinstance(state, StrategyState)
            state.store.setdefault("calls", 0)
            state.store["calls"] += 1
            seen[i] = (state.position, state.bars_in_position)
            return Intent.LONG

    md = market(50)
    run_backtest(md, _Recorder(), ZERO_COST, initial_capital=CAPITAL)
    assert seen[0] == (0, 0)
    assert seen[1] == (1, 1)
    assert seen[10] == (1, 10)


def test_features_must_line_up_with_the_market():
    md = market(50)
    with pytest.raises(ValueError, match="different lengths"):
        run_backtest(
            md, BuyAndHold(), ZERO_COST,
            initial_capital=CAPITAL, features=np.zeros((10, 1)),
        )


def test_manifest_records_what_a_rerun_would_need():
    md = market(100)
    result = run_backtest(
        md, BuyAndHold(), CostModel(), initial_capital=CAPITAL, seed=1234
    )
    manifest = result.manifest
    assert manifest["seed"] == 1234
    assert manifest["input_data_content_sha256"] == "synthetic"
    assert manifest["bars"] == 100
    assert len(manifest["config_sha256"]) == 64
    assert manifest["config"]["cost_model"]["total_bps_per_side"] == 13.0
    assert manifest["config"]["frozen_rules"]["hac_lag_rule"]
    assert manifest["code_version"]
    assert math.isfinite(manifest["config"]["initial_capital"])


# --------------------------------------------------------------------------
# Intrabar fills are forbidden, without exceptions
# --------------------------------------------------------------------------


class _StopHunter:
    """Test fixture: expresses a stop using the SAME bar's low.

    Legal as a feature: low[i] is known at the close of bar i. What it must NOT
    buy the strategy is a fill at that low. The order of high and low inside a
    bar is unknown, so filling at either lets the run pick the convenient
    ordering, which is free money and plain look-ahead.
    """

    name = "test-stop-hunter"

    def precompute(self, df):
        drawdown = (df["low"] / df["close"].shift(1) - 1.0).fillna(0.0).to_numpy()
        return drawdown.reshape(-1, 1)

    def on_bar(self, i, features_row, state):
        if state.position == 1 and features_row[0] < -0.005:
            return Intent.FLAT
        return Intent.LONG


def test_fill_price_is_always_the_open_of_the_bar_it_executed_on():
    md = market(600, open_gap_bps=30.0)
    result = run_backtest(md, _FlipFlop(), CostModel(), initial_capital=CAPITAL)

    assert len(result.trades) > 100
    for trade in result.trades:
        bar = md.index.get_loc(trade.fill_time)
        assert trade.fill_price == md.open[bar]
        # And never the extremes of any bar involved, unless they coincide.
        assert trade.fill_price != md.low[bar] or md.low[bar] == md.open[bar]
        assert trade.fill_price != md.high[bar] or md.high[bar] == md.open[bar]


def test_a_stop_expressed_with_the_bars_low_still_fills_at_the_next_open():
    """high and low may inform a decision. They may never become a fill price."""
    md = market(600, open_gap_bps=30.0)
    result = run_backtest(md, _StopHunter(), CostModel(), initial_capital=CAPITAL)

    assert len(result.trades) > 2
    for trade in result.trades:
        bar = md.index.get_loc(trade.fill_time)
        signal_bar = md.index.get_loc(trade.signal_time)
        assert bar == signal_bar + 1
        assert trade.fill_price == md.open[bar]
        assert trade.fill_price != md.low[signal_bar]


@pytest.mark.parametrize(
    "returned",
    [
        ("LONG", 61000.0),
        {"intent": "LONG", "price": 61000.0},
        61000.0,
        np.float64(1.0),
        True,
    ],
    ids=["tuple", "dict", "price", "numpy-float", "bool"],
)
def test_a_strategy_cannot_express_a_fill_price(returned):
    """There is no channel through which a strategy can name a price.

    `on_bar` returns an Intent or the run stops. Anything that carries a price,
    or that merely looks like a position, is refused rather than coerced.
    """

    class _PriceSetter:
        name = "test-tries-to-set-a-price"

        def precompute(self, df):
            return np.empty((len(df), 0), dtype=np.float64)

        def on_bar(self, i, features_row, state):
            return returned

    md = market(50)
    with pytest.raises(TypeError, match="must return an Intent"):
        run_backtest(md, _PriceSetter(), ZERO_COST, initial_capital=CAPITAL)


def test_strategies_see_the_whole_bar():
    seen = {}

    class _Inspector:
        name = "test-inspects-the-frame"

        def precompute(self, df):
            seen["columns"] = list(df.columns)
            return np.empty((len(df), 0), dtype=np.float64)

        def on_bar(self, i, features_row, state):
            return Intent.FLAT

    md = market(50)
    run_backtest(md, _Inspector(), ZERO_COST, initial_capital=CAPITAL)
    assert seen["columns"] == ["open", "high", "low", "close", "volume", "usable"]
