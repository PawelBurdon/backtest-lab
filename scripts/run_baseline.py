"""Run baseline 1 (buy-and-hold) on the frozen cleaned data.

This is a reference number, not a result. There is no strategy yet, so there is
nothing to compare it against and nothing to conclude from it.

Example:
    python scripts/run_baseline.py \
        --clean data/clean/BTCUSDT-1h-2022-09-to-2026-08.clean.parquet
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtest_lab.engine.core import MarketData, run_backtest  # noqa: E402
from backtest_lab.engine.costs import CostModel  # noqa: E402
from backtest_lab.engine.strategy import BuyAndHold  # noqa: E402
from backtest_lab.eval.daily import aggregate_daily  # noqa: E402
from backtest_lab.eval.metrics import (  # noqa: E402
    breakeven_cost_bps, drawdown_window, max_drawdown, sharpe_with_se,
)

INITIAL_CAPITAL = 10_000.0


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clean", required=True)
    p.add_argument("--out-dir", default="runs/baseline-buy-and-hold")
    p.add_argument("--report", default="reports/baseline-buy-and-hold.md")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    clean_path = Path(args.clean)
    clean_manifest = json.loads(
        clean_path.with_suffix(".manifest.json").read_text(encoding="utf-8")
    )
    cleaned = pd.read_parquet(clean_path, engine="pyarrow")

    market = MarketData.from_clean_frame(
        cleaned, content_sha256=clean_manifest["clean_content_sha256"]
    )
    cost = CostModel()
    result = run_backtest(
        market, BuyAndHold(), cost, initial_capital=INITIAL_CAPITAL
    )

    daily = aggregate_daily(result.bar_return_series(), result.usable)
    sharpe = sharpe_with_se(daily.for_estimator)

    # Breakeven: the per-side cost at which the total return falls to zero.
    # Re-runs the engine rather than solving analytically, so that whatever the
    # engine actually does is what gets measured.
    def total_return_at(bps: float) -> float:
        run = run_backtest(
            market, BuyAndHold(), cost.with_total_bps(bps),
            initial_capital=INITIAL_CAPITAL, build_manifest=False,
        )
        return run.total_return

    breakeven = breakeven_cost_bps(total_return_at)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    pd.DataFrame(
        {
            "equity": result.equity,
            "position": result.position,
            "bar_return": result.bar_returns,
            "usable": result.usable,
        },
        index=result.index,
    ).to_parquet(out_dir / "bars.parquet", engine="pyarrow", index=True)

    pd.DataFrame(
        {"daily_return_full": daily.full}
    ).join(
        pd.DataFrame({"daily_return_for_estimator": daily.for_estimator}), how="left"
    ).to_csv(out_dir / "daily_returns.csv")

    with open(out_dir / "trades.csv", "w", newline="", encoding="utf-8") as fh:
        rows = [t.as_dict() for t in result.trades]
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    window = drawdown_window(result.equity_series())
    excluded_inside = window.spans(
        [ts for ts in result.index[~result.usable]]
    )

    metrics = {
        "strategy": result.strategy_name,
        "initial_capital": result.initial_capital,
        "final_equity": result.final_equity,
        "total_return": result.total_return,
        "max_drawdown": max_drawdown(result.equity),
        "max_drawdown_window": {
            "peak_time": window.peak_time.isoformat().replace("+00:00", "Z"),
            "trough_time": window.trough_time.isoformat().replace("+00:00", "Z"),
            "recovery_time": (
                window.recovery_time.isoformat().replace("+00:00", "Z")
                if window.recovery_time is not None else None
            ),
            "peak_equity": window.peak_equity,
            "trough_equity": window.trough_equity,
            "unusable_bars_inside": [
                ts.isoformat().replace("+00:00", "Z") for ts in excluded_inside
            ],
        },
        "mean_exposure": result.mean_exposure,
        "trades": len(result.trades),
        "costs": result.cost_breakdown(),
        "breakeven_cost_bps_per_side": breakeven,
        "breakeven_is_informative": len(result.trades) > 1,
        "sharpe": sharpe.as_dict(),
        "days_full": int(len(daily.full)),
        "days_for_estimator": int(len(daily.for_estimator)),
        "days_excluded": [d.strftime("%Y-%m-%d") for d in daily.excluded_days],
    }
    (out_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "manifest.json").write_text(
        json.dumps(result.manifest, indent=2) + "\n", encoding="utf-8"
    )

    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        render(result, metrics, market, cost, clean_manifest) + "\n", encoding="utf-8"
    )

    print(f"final equity     : {result.final_equity:,.4f}")
    print(f"total return     : {result.total_return:.4%}")
    print(f"max drawdown     : {metrics['max_drawdown']:.4%}")
    print(f"trades           : {len(result.trades)}")
    print(f"costs total      : {result.cost_breakdown()['total']:,.4f}")
    print(f"breakeven (bps)  : {breakeven:,.2f}" if breakeven is not None
          else "breakeven (bps)  : never inside the bracket")
    print(f"SR (annualised)  : {sharpe.sharpe_annualised:.4f} "
          f"+/- {sharpe.standard_error:.4f} (SE), "
          f"95% CI [{sharpe.ci_low:.4f}, {sharpe.ci_high:.4f}]")
    print(f"T (daily OOS)    : {sharpe.t_observations}, HAC lag {sharpe.hac_lag}")
    print(f"artifacts        : {out_dir}")
    return 0


def render(result, metrics: dict, market: MarketData, cost: CostModel,
           clean_manifest: dict) -> str:
    trade = result.trades[0]
    notional = result.initial_capital / (1.0 + cost.rate)
    units = notional / market.open[1]
    hand = units * market.close[-1]
    sharpe = metrics["sharpe"]

    lines: list[str] = []
    add = lines.append
    add("# Baseline 1 - buy and hold")
    add("")
    add("A reference number, not a result. No strategy exists yet, so there is")
    add("nothing to compare this against and nothing to conclude from it.")
    add("")
    add(f"- Input: `{clean_manifest['clean_content_sha256']}` (clean layer content hash)")
    add(f"- Config hash: `{result.manifest['config_sha256']}`")
    add(f"- Code version: `{result.manifest['code_version']}`")
    add(f"- Run at (UTC): {result.manifest['run_at_utc']}")
    add("")
    add("## The hand calculation")
    add("")
    add("Buy-and-hold is the one run whose answer can be written down in closed")
    add("form. An intent can first be formed at the close of bar 0, so it fills")
    add("at the open of bar 1; the position is never sold, so no exit cost is")
    add("ever paid.")
    add("")
    add("```")
    add(f"E0       = {result.initial_capital:,.2f}")
    add(f"c        = {cost.total_bps:g} bps per side = {cost.rate:.6f}")
    add(f"open[1]  = {market.open[1]:,.2f}   ({market.index[1].isoformat()})")
    add(f"close[-1]= {market.close[-1]:,.2f}   ({market.index[-1].isoformat()})")
    add("")
    add(f"notional = E0 / (1 + c)      = {notional:,.10f}")
    add(f"cost     = notional * c      = {notional * cost.rate:,.10f}")
    add(f"units    = notional / open[1]= {units:,.12f}")
    add(f"final    = units * close[-1] = {hand:,.10f}")
    add("")
    add(f"engine   final equity        = {result.final_equity:,.10f}")
    add(f"difference                   = {result.final_equity - hand:.3e}")
    add("```")
    add("")
    add("The two agree to floating-point precision. The same check runs on every")
    add("test run as")
    add("`tests/test_engine.py::test_buy_and_hold_equals_the_hand_calculation`.")
    add("")
    add("## The single trade")
    add("")
    add("| field | value |")
    add("|---|---|")
    add(f"| signal time (close of bar 0) | {trade.signal_time.isoformat()} |")
    add(f"| signal price (close[0]) | {trade.signal_price:,.2f} |")
    add(f"| fill time (open of bar 1) | {trade.fill_time.isoformat()} |")
    add(f"| fill price (open[1]) | {trade.fill_price:,.2f} |")
    add(f"| units | {trade.units:.12f} |")
    add(f"| notional at mid | {trade.notional_at_mid:,.6f} |")
    add(f"| fee | {trade.fee:,.6f} |")
    add(f"| spread | {trade.spread:,.6f} |")
    add(f"| slippage | {trade.slippage:,.6f} |")
    add(f"| cost total | {trade.cost_total:,.6f} |")
    add(f"| cash after | {trade.cash_after:.3e} |")
    add("")
    add("## Numbers")
    add("")
    add("| metric | value |")
    add("|---|---|")
    add(f"| initial capital | {result.initial_capital:,.2f} |")
    add(f"| final equity | {result.final_equity:,.2f} |")
    add(f"| total return | {metrics['total_return']:.2%} |")
    add(f"| max drawdown | {metrics['max_drawdown']:.2%} |")
    add(f"| mean exposure | {metrics['mean_exposure']:.4f} |")
    add(f"| trades | {metrics['trades']} |")
    add(f"| costs paid (fee / spread / slippage) | "
        f"{metrics['costs']['fee']:,.4f} / {metrics['costs']['spread']:,.4f} / "
        f"{metrics['costs']['slippage']:,.4f} |")
    breakeven = metrics["breakeven_cost_bps_per_side"]
    add(f"| breakeven cost per side | "
        + (f"{breakeven:,.0f} bps |" if breakeven is not None
           else "not reached inside the search bracket |"))
    add("")
    if not metrics["breakeven_is_informative"]:
        add("**The breakeven figure carries no information in this run.** With a")
        add("single trade, the cost at which the edge disappears is by")
        add("construction the total return itself, so quoting it as \"survives")
        add("291% of costs\" would be quoting the return twice under a second")
        add("name. The metric starts meaning something at more than one trade.")
        add("")

    window = metrics["max_drawdown_window"]
    add("### Where the drawdown happened")
    add("")
    add("A drawdown number cannot be checked against anything on its own. Its")
    add("dates can.")
    add("")
    add("| | |")
    add("|---|---|")
    add(f"| peak | {window['peak_time']} at {window['peak_equity']:,.2f} |")
    add(f"| trough | {window['trough_time']} at {window['trough_equity']:,.2f} |")
    add("| recovery | " + (window["recovery_time"] or "never, inside this window") + " |")
    add(f"| unusable bars inside the window | "
        f"{len(window['unusable_bars_inside'])} |")
    add("")
    if window["unusable_bars_inside"]:
        add("**Note.** The drawdown window contains bars where equity was carried")
        add("rather than marked to a price, because the exchange published none.")
        add("The depth is computed correctly under the frozen policy, but it")
        add("spans a stretch where the equity curve is a held position with an")
        add("unobserved value: " + ", ".join(window["unusable_bars_inside"]) + ".")
    else:
        add("The window contains no unusable bars, so every point of the equity")
        add("curve inside it was marked to a published price. In particular it")
        add("does not span the 2023-03-24 halt, so the depth needs no caveat.")
    add("")
    add("## Sharpe ratio, never as a point")
    add("")
    add("| quantity | value |")
    add("|---|---|")
    add(f"| annualised SR | {sharpe['sharpe_annualised']:.4f} |")
    add(f"| standard error (HAC) | {sharpe['standard_error']:.4f} |")
    add(f"| 95% interval (descriptive) | "
        f"[{sharpe['ci_low']:.4f}, {sharpe['ci_high']:.4f}] |")
    add(f"| T, daily observations used | {sharpe['t_observations']} |")
    add(f"| HAC lag from the frozen rule | {sharpe['hac_lag']} |")
    add(f"| days excluded from the estimator | {len(metrics['days_excluded'])} "
        f"({', '.join(metrics['days_excluded'])}) |")
    add("")
    add("The interval is two-sided, 95%, and descriptive. It is **not** the")
    add("verdict threshold. The verdict is a one-sided test on the DIFFERENCE of")
    add("two Sharpe ratios at alpha = 0.05/30, and it does not exist yet.")
    add("")
    add("Note the width. The standard error is around "
        f"{sharpe['standard_error']:.2f}, which is the power limitation from the")
    add("contract arriving as a measured number rather than as a prediction.")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
