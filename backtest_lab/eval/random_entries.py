"""Baseline 2: random entries with the strategy's own trading profile.

The question this baseline answers is narrower and harder than "did it beat the
market": it asks whether the ENTRIES carried information. Everything else is
held equal by construction - the same number of trades, the same distribution
of holding times, the same costs, the same execution contract - so the only
difference between the strategy and a draw from this null is whether the
moments of entry were chosen or rolled.

Matching the trade COUNT alone is not enough, and that is the usual mistake. A
strategy holding for three days at a time and a null holding for three hours at
a time can trade equally often and have nothing else in common.

WHAT THIS IS NOT
----------------
This is not the dSR machinery. There is no Ledoit-Wolf variance and no HAC lag
here, because none is needed: the full null distribution is available, so the
p-value is read off it directly. `eval/verdict.py` and this module import
nothing from each other, and a test enforces it.

    against buy-and-hold  ->  dSR, Ledoit-Wolf HAC, one-sided parametric test
    against random entry  ->  empirical p from the null distribution,
                              p = (k + 1) / (n + 1)

THE +1 IN THE P-VALUE
---------------------
`(k + 1) / (n + 1)` rather than `k / n`: the observed value is itself one draw
from the null under H0, so it belongs in the count. Without the correction a
strategy that beat every draw would get p = 0, which claims more than n draws
can support.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import (
    RANDOM_ENTRY_DRAWS, RANDOM_ENTRY_SHORTFALL_TOLERANCE, SR_ANNUALISATION_DAYS,
)
from ..engine.core import MarketData, RunResult, run_backtest
from ..engine.costs import CostModel
from ..engine.strategy import Intent, StrategyState
from .daily import aggregate_daily
from .metrics import sharpe_with_se


class ExposureMatchTripwire(RuntimeError):
    """The null could not be exposure matched. A human decides, not the code."""


@dataclass(frozen=True)
class TradeProfile:
    """What the null has to reproduce: how often, and for how long."""

    n_trades: int
    holding_times: np.ndarray       # in bars, one entry per completed position
    mean_exposure: float

    def as_dict(self) -> dict:
        return {
            "n_trades": self.n_trades,
            "mean_exposure": self.mean_exposure,
            "holding_times_bars": {
                "count": int(self.holding_times.size),
                "mean": float(self.holding_times.mean()) if self.holding_times.size else 0.0,
                "min": int(self.holding_times.min()) if self.holding_times.size else 0,
                "max": int(self.holding_times.max()) if self.holding_times.size else 0,
            },
        }


def holding_times_from_positions(position: np.ndarray) -> np.ndarray:
    """Lengths of the runs of non-zero position, in bars."""
    held = np.asarray(position, dtype=bool)
    padded = np.concatenate([[False], held, [False]])
    edges = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(edges == 1)
    ends = np.flatnonzero(edges == -1)
    return (ends - starts).astype(np.int64)


def profile_from_run(result: RunResult) -> TradeProfile:
    """The profile a run presents to the null."""
    holds = holding_times_from_positions(result.position)
    if holds.size == 0:
        raise ValueError(
            "the run never held a position, so it has no holding time "
            "distribution to resample"
        )
    return TradeProfile(
        n_trades=int(holds.size),
        holding_times=holds,
        mean_exposure=float(result.mean_exposure),
    )


class ScriptedPositions:
    """Replays a pre-drawn target position series through the real engine.

    Deliberately NOT a shortcut around the engine. The draw decides only what
    the position should be; the engine still applies the execution contract to
    it - fills at the next open, one-bar intents, the embargo, the costs - so
    a random draw and a strategy are subject to exactly the same machinery.
    """

    name = "baseline-random-entries"

    def __init__(self, target: np.ndarray) -> None:
        self._target = np.asarray(target, dtype=np.float64).reshape(-1, 1)

    def precompute(self, df: pd.DataFrame) -> np.ndarray:
        if len(df) != self._target.shape[0]:
            raise ValueError("scripted target does not match the market length")
        return self._target

    def on_bar(self, i: int, features_row: np.ndarray, state: StrategyState) -> Intent:
        return Intent.LONG if features_row[0] > 0.5 else Intent.FLAT


def draw_target_positions(
    rng: np.random.Generator,
    eligible: np.ndarray,
    holding_times: np.ndarray,
    n_trades: int,
) -> tuple:
    """Place `n_trades` non-overlapping positions at uniformly random moments.

    The collision rule, stated so that it is reproducible rather than merely
    described: entry bars are drawn uniformly from the bars still free. If the
    holding period starting at a candidate would overlap an existing position,
    run past the end of the series, or cover an unusable bar, that candidate is
    marked as tried FOR THIS TRADE and another is drawn. The tried set only
    grows, so each trade terminates after at most one draw per free bar, and
    the set is discarded afterwards so that a bar rejected for a long holding
    period is still available for a short one.

    When no placement exists for a trade, that trade is skipped and the number
    actually placed is returned. That is information about exposure, not an
    error: a profile asking for more time in the market than the series has is
    a profile the null cannot reproduce, and silently looping forever to hide
    it would be worse.
    """
    eligible = np.asarray(eligible, dtype=bool)
    n_bars = eligible.size
    target = np.zeros(n_bars, dtype=np.int8)
    free = eligible.copy()
    placed = 0

    for _ in range(int(n_trades)):
        hold = int(rng.choice(holding_times))
        if hold <= 0:
            continue
        tried: set = set()
        while True:
            pool = np.flatnonzero(free)
            candidates = [int(b) for b in pool if int(b) not in tried]
            if not candidates:
                break
            entry = int(rng.choice(candidates))
            end = entry + hold
            if end <= n_bars and free[entry:end].all():
                target[entry:end] = 1
                free[entry:end] = False
                placed += 1
                break
            tried.add(entry)

    return target, placed


@dataclass
class RandomEntryNull:
    """The null distribution and the p-value read off it."""

    sharpe_values: np.ndarray
    observed_sharpe: float
    p_value: float
    k_at_least_observed: int
    n_draws: int
    base_seed: int
    exposures: np.ndarray = field(default_factory=lambda: np.array([]))
    trades_placed: np.ndarray = field(default_factory=lambda: np.array([]))
    profile: "TradeProfile | None" = None

    def as_dict(self) -> dict:
        return {
            "test": "empirical p from the random-entry null distribution",
            "estimator": "empirical, p = (k + 1) / (n + 1)",
            # Precisely: no HAC variance and no dSR enter the p-value. The
            # Sharpe POINT estimate comes from the shared estimator, which
            # computes a standard error internally; that error is discarded
            # here, because the null distribution already carries the
            # uncertainty.
            "hac_used_for_p_value": False,
            "delta_sharpe_used": False,
            "sharpe_point_estimate_source": "eval.metrics.sharpe_with_se",
            "observed_sharpe": self.observed_sharpe,
            "p_value": self.p_value,
            "k_at_least_observed": self.k_at_least_observed,
            "n_draws": self.n_draws,
            "base_seed": self.base_seed,
            "null_mean_sharpe": float(np.mean(self.sharpe_values)),
            "null_std_sharpe": float(np.std(self.sharpe_values, ddof=1)),
            "null_quantiles": {
                str(q): float(np.quantile(self.sharpe_values, q))
                for q in (0.5, 0.9, 0.99, 0.999)
            },
            "mean_exposure_of_draws": (
                float(np.mean(self.exposures)) if self.exposures.size else None
            ),
            "profile": self.profile.as_dict() if self.profile else None,
        }


def empirical_p_value(null_values: np.ndarray, observed: float) -> tuple:
    """p = (k + 1) / (n + 1), with k counting draws that MATCH or beat.

    Ties count against the strategy. A draw that equals the observed value is
    not evidence that the observed value is unusual.
    """
    values = np.asarray(null_values, dtype=np.float64)
    k = int((values >= observed).sum())
    return (k + 1) / (values.size + 1), k


def run_one_draw(
    market: MarketData,
    cost_model: CostModel,
    holding_times: np.ndarray,
    n_trades: int,
    seed_entropy,
    initial_capital: float = 10_000.0,
    annualisation: int = SR_ANNUALISATION_DAYS,
) -> dict:
    """One draw from the null. Module level and picklable, for multiprocessing."""
    rng = np.random.default_rng(seed_entropy)
    target, placed = draw_target_positions(
        rng, market.usable, np.asarray(holding_times), n_trades
    )
    result = run_backtest(
        market, ScriptedPositions(target), cost_model,
        initial_capital=initial_capital, build_manifest=False,
    )
    daily = aggregate_daily(result.bar_return_series(), result.usable)
    sharpe = sharpe_with_se(daily.for_estimator, annualisation=annualisation)
    return {
        "sharpe": sharpe.sharpe_annualised,
        "total_return": result.total_return,
        "mean_exposure": result.mean_exposure,
        "trades": len(result.trades),
        "trades_placed": placed,
    }


def random_entry_distribution(
    market: MarketData,
    profile: TradeProfile,
    observed_sharpe: float,
    *,
    cost_model: "CostModel | None" = None,
    n_draws: int = RANDOM_ENTRY_DRAWS,
    base_seed: int = 20260918,
    initial_capital: float = 10_000.0,
    shortfall_tolerance: int = RANDOM_ENTRY_SHORTFALL_TOLERANCE,
    executor=None,
) -> RandomEntryNull:
    """Build the null distribution and read the p-value off it.

    Seeds are spawned from one `SeedSequence`, so the whole distribution is
    reproducible from `base_seed` alone and every draw is independent of the
    order in which the draws are executed. Pass an `executor` with a `map`
    method - a `ProcessPoolExecutor`, say - to spread the draws over cores;
    the result does not depend on whether one was used.
    """
    cost_model = CostModel() if cost_model is None else cost_model
    children = np.random.SeedSequence(base_seed).spawn(int(n_draws))

    def work(child):
        return run_one_draw(
            market, cost_model, profile.holding_times, profile.n_trades,
            child, initial_capital,
        )

    if executor is None:
        results = [work(child) for child in children]
    else:
        results = list(executor.map(
            _worker,
            [(market, cost_model, profile.holding_times, profile.n_trades,
              child, initial_capital) for child in children],
        ))

    placed = np.array([r["trades_placed"] for r in results])
    shortfall = int(profile.n_trades) - placed
    worst = int(shortfall.max()) if shortfall.size else 0
    if worst > shortfall_tolerance:
        short_draws = int((shortfall > shortfall_tolerance).sum())
        raise ExposureMatchTripwire(
            f"{short_draws} of {n_draws} draws placed fewer trades than the "
            f"profile asks for; the worst is short by {worst} of "
            f"{profile.n_trades}. A draw that is not exposure matched is not a "
            f"member of this null, and its lower exposure makes it easier to "
            f"beat, so the shortfall biases the test towards a false success. "
            f"Mean exposure asked for: {profile.mean_exposure:.3f}; random "
            f"placement of non-overlapping intervals saturates near 0.7476."
        )

    sharpes = np.array([r["sharpe"] for r in results], dtype=np.float64)
    p_value, k = empirical_p_value(sharpes, observed_sharpe)

    return RandomEntryNull(
        sharpe_values=sharpes,
        observed_sharpe=float(observed_sharpe),
        p_value=p_value,
        k_at_least_observed=k,
        n_draws=int(n_draws),
        base_seed=int(base_seed),
        exposures=np.array([r["mean_exposure"] for r in results]),
        trades_placed=np.array([r["trades_placed"] for r in results]),
        profile=profile,
    )


def _worker(args) -> dict:
    """Top-level entry point for a process pool."""
    return run_one_draw(*args)
