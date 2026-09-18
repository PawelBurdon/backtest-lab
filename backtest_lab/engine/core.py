"""The engine loop.

Execution model, in one place so it can be checked against the contract:

* a strategy forms an INTENT at the close of bar i;
* that intent fills at the OPEN of bar i+1, never at its close;
* an intent lives exactly one bar. If bar i+1 cannot execute - it is inside a
  hole, or it is the first fully observed bar after one - the intent is
  DISCARDED, not queued. Queueing it would let an intent priced before a halt
  execute on the far side of the gap, which is the exact harm the embargo
  exists to prevent;
* the strategy is asked for an intent only on bars that have a price.

The loop runs over plain NumPy arrays with scalar position state. No
DataFrame.iterrows, no per-bar allocation beyond the feature row view, and
nothing in the loop that depends on the whole series, so folds and seeds can be
handed to separate processes without restructuring anything: `MarketData` is
picklable, `run_backtest` is a module-level function, and `MarketData.slice`
produces a fold without copying the price arrays.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import frozen_rules
from .costs import CostModel
from .gaps import GapPolicy, build_gap_policy
from .strategy import Intent, Strategy, StrategyState


@dataclass(frozen=True)
class MarketData:
    """Everything the engine may look at. Plain arrays, picklable, sliceable."""

    index: pd.DatetimeIndex
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    usable: np.ndarray
    can_fill: np.ndarray
    content_sha256: str = ""

    def __len__(self) -> int:
        return len(self.index)

    @classmethod
    def from_clean_frame(
        cls, clean: pd.DataFrame, content_sha256: str = ""
    ) -> "MarketData":
        usable = clean["usable"].to_numpy(dtype=bool)
        policy: GapPolicy = build_gap_policy(usable)
        column = lambda name: np.ascontiguousarray(
            clean[name].to_numpy(dtype=np.float64)
        )
        return cls(
            index=pd.DatetimeIndex(clean.index),
            open=column("open"),
            high=column("high"),
            low=column("low"),
            close=column("close"),
            volume=column("volume"),
            usable=usable,
            can_fill=policy.can_fill,
            content_sha256=content_sha256,
        )

    def slice(self, start: int, end: int) -> "MarketData":
        """A half-open [start, end) view. No price data is copied."""
        return MarketData(
            index=self.index[start:end],
            open=self.open[start:end],
            high=self.high[start:end],
            low=self.low[start:end],
            close=self.close[start:end],
            volume=self.volume[start:end],
            usable=self.usable[start:end],
            can_fill=self.can_fill[start:end],
            content_sha256=self.content_sha256,
        )


@dataclass
class Trade:
    signal_time: pd.Timestamp
    fill_time: pd.Timestamp
    side: str                  # "buy" or "sell"
    signal_price: float        # close of the bar the intent was formed on
    fill_price: float          # open of the bar it executed on
    units: float
    notional_at_mid: float
    fee: float
    spread: float
    slippage: float
    cost_total: float
    cash_after: float
    units_after: float
    equity_after: float

    def as_dict(self) -> dict:
        out = {
            "signal_time": self.signal_time.isoformat().replace("+00:00", "Z"),
            "fill_time": self.fill_time.isoformat().replace("+00:00", "Z"),
            "side": self.side,
        }
        for key in ("signal_price", "fill_price", "units", "notional_at_mid",
                    "fee", "spread", "slippage", "cost_total",
                    "cash_after", "units_after", "equity_after"):
            out[key] = float(getattr(self, key))
        return out


@dataclass
class RunResult:
    """Everything a run produced. Nothing is recomputed from summaries."""

    index: pd.DatetimeIndex
    equity: np.ndarray
    position: np.ndarray
    bar_returns: np.ndarray
    usable: np.ndarray
    trades: list = field(default_factory=list)
    initial_capital: float = 1.0
    cost_model: CostModel = field(default_factory=CostModel)
    strategy_name: str = ""
    seed: "int | None" = None
    manifest: dict = field(default_factory=dict)

    @property
    def final_equity(self) -> float:
        return float(self.equity[-1])

    @property
    def total_return(self) -> float:
        return self.final_equity / self.initial_capital - 1.0

    @property
    def mean_exposure(self) -> float:
        """Average position over bars that have a price."""
        return float(self.position[self.usable].mean())

    def cost_breakdown(self) -> dict:
        return {
            "fee": float(sum(t.fee for t in self.trades)),
            "spread": float(sum(t.spread for t in self.trades)),
            "slippage": float(sum(t.slippage for t in self.trades)),
            "total": float(sum(t.cost_total for t in self.trades)),
            "trades": len(self.trades),
        }

    def bar_return_series(self) -> pd.Series:
        return pd.Series(self.bar_returns, index=self.index, name="bar_return")

    def equity_series(self) -> pd.Series:
        return pd.Series(self.equity, index=self.index, name="equity")


def run_backtest(
    market: MarketData,
    strategy: Strategy,
    cost_model: CostModel | None = None,
    *,
    initial_capital: float = 1.0,
    features: np.ndarray | None = None,
    seed: "int | None" = None,
    build_manifest: bool = True,
) -> RunResult:
    """Run one strategy over one stretch of market data.

    `features` may be passed in when they were precomputed once and reused
    across folds; otherwise the strategy computes them here.
    """
    cost_model = CostModel() if cost_model is None else cost_model
    n = len(market)
    if n < 2:
        raise ValueError("a backtest needs at least two bars")

    if features is None:
        features = strategy.precompute(_frame_for_precompute(market))
    features = np.asarray(features, dtype=np.float64)
    if features.shape[0] != n:
        raise ValueError("features and market data have different lengths")

    open_ = market.open
    close = market.close
    usable = market.usable
    can_fill = market.can_fill
    rate = cost_model.rate

    equity = np.empty(n, dtype=np.float64)
    position = np.zeros(n, dtype=np.int8)
    bar_returns = np.empty(n, dtype=np.float64)

    trades: list = []
    state = StrategyState()

    cash = float(initial_capital)
    units = 0.0
    pos = 0
    pending = -1
    pending_bar = -1
    previous_equity = float(initial_capital)

    for i in range(n):
        # --- execution phase: last bar's intent, at THIS bar's open ---------
        if pending >= 0:
            if can_fill[i] and pending != pos:
                price = open_[i]
                if pending == 1:
                    notional = cash / (1.0 + rate)
                    fee, spr, slip = cost_model.components(notional)
                    total = fee + spr + slip
                    bought = notional / price
                    cash = cash - notional - total
                    units = bought
                    pos = 1
                    side = "buy"
                    traded_units = bought
                else:
                    notional = units * price
                    fee, spr, slip = cost_model.components(notional)
                    total = fee + spr + slip
                    cash = cash + notional - total
                    traded_units = units
                    units = 0.0
                    pos = 0
                    side = "sell"
                trades.append(
                    Trade(
                        signal_time=market.index[pending_bar],
                        fill_time=market.index[i],
                        side=side,
                        signal_price=float(close[pending_bar]),
                        fill_price=float(price),
                        units=float(traded_units),
                        notional_at_mid=float(notional),
                        fee=float(fee),
                        spread=float(spr),
                        slippage=float(slip),
                        cost_total=float(total),
                        cash_after=float(cash),
                        units_after=float(units),
                        equity_after=float(cash + units * price),
                    )
                )
            # An intent lives exactly one bar, filled or not.
            pending = -1

        # --- mark to market -------------------------------------------------
        if usable[i]:
            current = cash + units * close[i]
            equity[i] = current
            bar_returns[i] = current / previous_equity - 1.0
            previous_equity = current
        else:
            # No price, so no mark and no return. The position is still held:
            # the value is unknown, not zero.
            equity[i] = previous_equity
            bar_returns[i] = np.nan
        position[i] = pos

        # --- decision phase: only on bars that have a price -----------------
        if usable[i]:
            state.position = pos
            state.bars_in_position = state.bars_in_position + 1 if pos else 0
            intent = strategy.on_bar(i, features[i], state)
            if intent.__class__ is not Intent:
                raise TypeError(
                    f"{strategy.name}.on_bar returned {type(intent).__name__}; "
                    f"on_bar must return an Intent. Only the engine executes."
                )
            pending = int(intent)
            pending_bar = i

    manifest = (
        build_run_manifest(market, strategy, cost_model, initial_capital, seed)
        if build_manifest
        else {}
    )
    return RunResult(
        index=market.index,
        equity=equity,
        position=position,
        bar_returns=bar_returns,
        usable=usable,
        trades=trades,
        initial_capital=float(initial_capital),
        cost_model=cost_model,
        strategy_name=getattr(strategy, "name", type(strategy).__name__),
        seed=seed,
        manifest=manifest,
    )


def _frame_for_precompute(market: MarketData) -> pd.DataFrame:
    """The view a strategy's precompute sees: the full bar, nothing derived.

    `high` and `low` are here because they are known at the close of their own
    bar, so withholding them was an arbitrary restriction rather than a
    conservative one. They are features and only features: the execution clause
    forbids any fill inside a bar, so a stop or a target expressed with them is
    still evaluated at the close and still filled at the next open. See
    `tests/test_engine.py` for the negative tests that hold that line.
    """
    return pd.DataFrame(
        {
            "open": market.open,
            "high": market.high,
            "low": market.low,
            "close": market.close,
            "volume": market.volume,
            "usable": market.usable,
        },
        index=market.index,
    )


def code_version() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True)
        commit = out.stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"],
                               capture_output=True, text=True, check=True)
        return commit + ("-dirty" if dirty.stdout.strip() else "")
    except Exception:
        return "unknown"


def config_sha256(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_run_manifest(
    market: MarketData,
    strategy: Strategy,
    cost_model: CostModel,
    initial_capital: float,
    seed: "int | None",
) -> dict:
    config_payload = {
        "frozen_rules": frozen_rules(),
        "cost_model": {
            "taker_fee_bps": cost_model.taker_fee_bps,
            "half_spread_bps": cost_model.half_spread_bps,
            "slippage_bps": cost_model.slippage_bps,
            "total_bps_per_side": cost_model.total_bps,
        },
        "initial_capital": float(initial_capital),
        "strategy": getattr(strategy, "name", type(strategy).__name__),
    }
    return {
        "run_at_utc": pd.Timestamp.now(tz="UTC").isoformat().replace("+00:00", "Z"),
        "config": config_payload,
        "config_sha256": config_sha256(config_payload),
        "input_data_content_sha256": market.content_sha256,
        "bars": len(market),
        "first_bar_utc": market.index[0].isoformat().replace("+00:00", "Z"),
        "last_bar_utc": market.index[-1].isoformat().replace("+00:00", "Z"),
        "seed": seed,
        "code_version": code_version(),
        "versions": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "platform": platform.platform(),
        },
    }
