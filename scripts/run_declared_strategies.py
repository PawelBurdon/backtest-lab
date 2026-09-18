"""Run all three declared strategies and produce all three verdicts together.

All of them run, all of them are reported, none is reported alone. Reporting one
at a time is stopping after a good one, spread over several messages.

Example:
    python scripts/run_declared_strategies.py \
        --clean data/clean/BTCUSDT-1h-2022-09-to-2026-08.clean.parquet
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtest_lab.config import (  # noqa: E402
    DECLARED_STRATEGIES, RANDOM_ENTRY_DRAWS, frozen_rules,
)
from backtest_lab.engine.core import MarketData, run_backtest  # noqa: E402
from backtest_lab.engine.costs import CostModel  # noqa: E402
from backtest_lab.engine.strategy import BuyAndHold  # noqa: E402
from backtest_lab.eval.daily import aggregate_daily  # noqa: E402
from backtest_lab.eval.metrics import (  # noqa: E402
    breakeven_cost_bps, delta_sharpe_standard_error, drawdown_window,
    max_drawdown, sharpe_with_se,
)
from backtest_lab.eval.random_entries import (  # noqa: E402
    ExposureMatchTripwire, profile_from_run, random_entry_distribution,
)
from backtest_lab.eval.verdict import delta_sharpe_verdict  # noqa: E402
from backtest_lab.eval.window import evaluation_window  # noqa: E402
from backtest_lab.strategies import DECLARED  # noqa: E402
from backtest_lab.testing.causality import find_causality_violations  # noqa: E402

CAPITAL = 10_000.0


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clean", required=True)
    p.add_argument("--draws", type=int, default=RANDOM_ENTRY_DRAWS)
    p.add_argument("--out-dir", default="runs/declared")
    p.add_argument("--report", default="reports/declared-strategies.md")
    return p.parse_args()


def daily_in_window(result, window) -> pd.Series:
    """Daily returns restricted to the shared evaluation window."""
    bar_returns = result.bar_return_series().iloc[window.start_bar:]
    usable = result.usable[window.start_bar:]
    return aggregate_daily(bar_returns, usable)


def main() -> int:
    args = parse_args()
    clean_path = Path(args.clean)
    manifest = json.loads(
        clean_path.with_suffix(".manifest.json").read_text(encoding="utf-8")
    )
    clean = pd.read_parquet(clean_path, engine="pyarrow")
    market = MarketData.from_clean_frame(
        clean, content_sha256=manifest["clean_content_sha256"]
    )
    cost = CostModel()
    window = evaluation_window(market.index, market.usable)

    # The baseline is entered at the start of the evaluation window, so that
    # its entry cost is paid inside the measured period like everyone else's.
    windowed_market = market.slice(window.start_bar, len(market))
    baseline_run = run_backtest(
        windowed_market, BuyAndHold(), cost,
        initial_capital=CAPITAL, build_manifest=False,
    )
    baseline_daily = aggregate_daily(
        baseline_run.bar_return_series(), baseline_run.usable
    )
    baseline_sharpe = sharpe_with_se(baseline_daily.for_estimator)

    print(f"evaluation window : {window.start_day.date()} .. {window.end_day.date()}")
    print(f"T                 : {window.t_observations}")
    print(f"baseline SR       : {baseline_sharpe.sharpe_annualised:.4f} "
          f"+/- {baseline_sharpe.standard_error:.4f}")
    print("")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []

    for declared, cls in zip(DECLARED_STRATEGIES, DECLARED):
        strategy = cls()
        assert strategy.name == declared["id"], "declared order and code disagree"
        print(f"--- {strategy.name} ---")

        # The causality check, on every strategy, without exception.
        frame = pd.DataFrame(
            {"open": market.open, "high": market.high, "low": market.low,
             "close": market.close, "volume": market.volume,
             "usable": market.usable},
            index=market.index,
        )
        violations = find_causality_violations(
            strategy.precompute, frame, n_ks=8, min_k=6000, seed=20260918
        )
        print(f"causality violations : {len(violations)}")
        if violations:
            raise RuntimeError(
                f"{strategy.name} failed the causality check: {violations[0]}"
            )

        run = run_backtest(
            market, strategy, cost, initial_capital=CAPITAL, build_manifest=True
        )
        daily = daily_in_window(run, window)

        # A strategy that never takes a position produces a flat equity curve,
        # so its Sharpe ratio is undefined rather than bad. That is a failure
        # and it is reported as one, but it is a different failure from a
        # measured one and the report says which.
        degenerate = None
        try:
            sharpe = sharpe_with_se(daily.for_estimator)
        except ValueError as exc:
            sharpe = None
            degenerate = str(exc)

        windowed_equity = run.equity[window.start_bar:]
        windowed_position = run.position[window.start_bar:]
        exposure = float(windowed_position[run.usable[window.start_bar:]].mean())
        trades_in_window = [
            t for t in run.trades if t.fill_time >= window.start_day
        ]

        verdict = None
        if sharpe is not None:
            verdict = delta_sharpe_verdict(
                daily.for_estimator, baseline_daily.for_estimator
            )

        # Baseline 2, on the windowed market so the profile and the null live
        # in the same place the strategy is measured.
        windowed_run = run_backtest(
            windowed_market, strategy, cost,
            initial_capital=CAPITAL, build_manifest=False,
        )
        null_report = None
        tripwire = None
        try:
            if sharpe is None:
                raise ValueError("no Sharpe ratio to compare against the null")
            profile = profile_from_run(windowed_run)
            null = random_entry_distribution(
                windowed_market, profile, sharpe.sharpe_annualised,
                cost_model=cost, n_draws=args.draws, base_seed=20260918,
                initial_capital=CAPITAL,
            )
            null_report = null.as_dict()
            print(f"random-entry p       : {null.p_value:.6f} "
                  f"(k={null.k_at_least_observed} of {null.n_draws})")
        except (ExposureMatchTripwire, ValueError) as exc:
            tripwire = str(exc)
            print(f"random-entry         : TRIPWIRE - {exc.__class__.__name__}")

        def total_return_at(bps: float) -> float:
            rerun = run_backtest(
                market, strategy, cost.with_total_bps(bps),
                initial_capital=CAPITAL, build_manifest=False,
            )
            return float(rerun.equity[-1] / rerun.equity[window.start_bar] - 1.0)

        windowed_total_return = float(windowed_equity[-1] / windowed_equity[0] - 1.0)
        breakeven = breakeven_cost_bps(total_return_at)

        passes_both = bool(
            verdict is not None
            and verdict.reject_h0
            and null_report is not None
            and null_report["p_value"] < verdict.alpha_per_test
        )

        # Taxonomy, kept separate from the budget: the budget counts every
        # attempt, and this says what KIND of failure it was.
        failure_kind = (
            "PASS" if passes_both
            else "FAIL-measured" if verdict is not None
            else "FAIL-degenerate"
        )
        sketch_se = None
        if verdict is not None:
            sketch_se = delta_sharpe_standard_error(
                sharpe.sharpe_annualised, baseline_sharpe.sharpe_annualised,
                verdict.correlation, verdict.t_observations,
            )

        record = {
            "failure_kind": failure_kind,
            "ex_ante_sketch_se": sketch_se,
            "order": declared["order"],
            "id": strategy.name,
            "declared": declared,
            "causality_violations": len(violations),
            "trades_in_window": len(trades_in_window),
            "mean_exposure": exposure,
            "total_return_in_window": windowed_total_return,
            "max_drawdown_in_window": max_drawdown(windowed_equity),
            "breakeven_cost_bps_per_side": breakeven,
            "sharpe": sharpe.as_dict() if sharpe else None,
            "degenerate": degenerate,
            "verdict_vs_buy_and_hold": verdict.as_dict() if verdict else None,
            "verdict_vs_random_entries": null_report,
            "random_entry_tripwire": tripwire,
            "passes_both_tests": passes_both,
            "run_manifest": run.manifest,
        }
        results.append(record)
        (out_dir / f"{strategy.name}.json").write_text(
            json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8"
        )
        if sharpe is None:
            print(f"SR                   : undefined ({degenerate})")
        else:
            print(f"SR                   : {sharpe.sharpe_annualised:.4f} "
                  f"+/- {sharpe.standard_error:.4f}")
            print(f"dSR vs B&H           : {verdict.delta_sharpe:.4f}, "
                  f"z = {verdict.z_statistic:.4f}, p = {verdict.p_value:.6f}")
        print(f"exposure             : {exposure:.4f}, "
              f"trades = {len(trades_in_window)}")
        print(f"verdict              : "
              f"{'PASS' if passes_both else 'FAIL'}")
        print("")

    summary = {
        "generated_at_utc": pd.Timestamp.now(tz="UTC").isoformat().replace("+00:00", "Z"),
        "input_clean_content_sha256": manifest["clean_content_sha256"],
        "frozen_rules": frozen_rules(),
        "evaluation_window": window.as_dict(),
        "baseline": {
            "sharpe": baseline_sharpe.as_dict(),
            "total_return": baseline_run.total_return,
            "max_drawdown": max_drawdown(baseline_run.equity),
            "drawdown_window": {
                "peak": drawdown_window(baseline_run.equity_series())
                .peak_time.isoformat(),
                "trough": drawdown_window(baseline_run.equity_series())
                .trough_time.isoformat(),
            },
        },
        "strategies": results,
        "budget_used": len(results),
        "budget_total": 30,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8"
    )
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(render(summary) + "\n", encoding="utf-8")
    print(f"written: {args.report}")
    return 0


def render(summary: dict) -> str:
    lines: list[str] = []
    add = lines.append
    window = summary["evaluation_window"]
    baseline = summary["baseline"]["sharpe"]

    add("# The three declared strategies")
    add("")
    add("All three were frozen as a list before any of them ran, all three ran,")
    add("and all three are reported here together. None was reported alone.")
    add("")
    add(f"- Input: `{summary['input_clean_content_sha256']}`")
    add(f"- Generated (UTC): {summary['generated_at_utc']}")
    add(f"- Evaluation window: {window['start_day']} to {window['end_day']}, "
        f"T = {window['t_observations']}")
    add(f"- Budget used: {summary['budget_used']} of {summary['budget_total']}")
    add("")
    add("## The baseline on the same window")
    add("")
    add("| | |")
    add("|---|---|")
    add(f"| annualised SR | {baseline['sharpe_annualised']:.4f} |")
    add(f"| standard error (HAC, lag {baseline['hac_lag']}) | "
        f"{baseline['standard_error']:.4f} |")
    add(f"| 95% interval (descriptive) | [{baseline['ci_low']:.4f}, "
        f"{baseline['ci_high']:.4f}] |")
    add(f"| total return | {summary['baseline']['total_return']:.2%} |")
    add(f"| max drawdown | {summary['baseline']['max_drawdown']:.2%} |")
    add("")
    add("## Results")
    add("")
    add("| # | strategy | SR | SE | dSR vs B&H | z | p (B&H) | p (random) | outcome |")
    add("|---|---|---|---|---|---|---|---|---|")
    for r in summary["strategies"]:
        v = r["verdict_vs_buy_and_hold"]
        null = r["verdict_vs_random_entries"]
        verdict_cell = f"**{r['failure_kind']}**"
        if r["sharpe"] is None:
            add(f"| {r['order']} | `{r['id']}` | undefined | - | - | - | - | - "
                f"| {verdict_cell} |")
            continue
        p_random = f"{null['p_value']:.4f}" if null else "tripwire"
        add(
            f"| {r['order']} | `{r['id']}` | {r['sharpe']['sharpe_annualised']:.4f} "
            f"| {r['sharpe']['standard_error']:.4f} | {v['delta_sharpe']:.4f} "
            f"| {v['z_statistic']:.3f} | {v['p_value']:.4f} | {p_random} "
            f"| {verdict_cell} |"
        )
    add("")
    for r in summary["strategies"]:
        v = r["verdict_vs_buy_and_hold"]
        null = r["verdict_vs_random_entries"]
        add(f"### {r['order']}. {r['declared']['name']}")
        add("")
        add(f"Source: {r['declared']['source']} ({r['declared']['published_year']}).")
        add("")
        add("| | |")
        add("|---|---|")
        add(f"| causality violations | {r['causality_violations']} |")
        add(f"| trades in window | {r['trades_in_window']} |")
        add(f"| mean exposure | {r['mean_exposure']:.4f} |")
        add(f"| total return in window | {r['total_return_in_window']:.2%} |")
        add(f"| max drawdown in window | {r['max_drawdown_in_window']:.2%} |")
        if r["sharpe"] is None:
            add(f"| annualised SR | undefined |")
            add("")
            add(f"**It never took a position.** {r['degenerate']} The strategy "
                "failed, and it failed in a different way from losing: the "
                "translated parameters put its thresholds out of reach. It "
                "still spends one of the 30.")
            add("")
            continue
        add(f"| annualised SR | {r['sharpe']['sharpe_annualised']:.4f} "
            f"+/- {r['sharpe']['standard_error']:.4f} |")
        add(f"| dSR vs buy-and-hold | {v['delta_sharpe']:.4f} |")
        add(f"| SE of dSR | {v['standard_error']:.4f} |")
        add(f"| z | {v['z_statistic']:.4f} (critical {v['critical_z']:.4f}) |")
        add(f"| p, one-sided | {v['p_value']:.6f} (alpha {v['alpha_per_test']:.5f}) |")
        add(f"| correlation with baseline | {v['correlation']:.4f} |")
        add(f"| ex-ante sketch SE at that correlation | "
            f"{r['ex_ante_sketch_se']:.4f} |")
        if null:
            add(f"| p, random entries | {null['p_value']:.6f} "
                f"(k = {null['k_at_least_observed']} of {null['n_draws']}) |")
            add(f"| null mean SR | {null['null_mean_sharpe']:.4f} |")
            add(f"| null 99.9th percentile | "
                f"{null["null_quantiles"]["0.999"]:.4f} |")
        else:
            add(f"| random entries | tripwire: {r['random_entry_tripwire']} |")
        add("")
        add("The standard error above is computed from T daily observations "
            "whatever number of trades produced them. A strategy with few, long "
            "positions has an effective sample size closer to its trade count, "
            "and the HAC lag from the frozen rule cannot reach that far. Read "
            "the trade count next to the standard error, always.")
        add("")
        breakeven = r["breakeven_cost_bps_per_side"]
        add("| breakeven cost per side | "
            + (f"{breakeven:,.1f} bps |" if breakeven is not None
               else "not reached inside the search bracket |"))
        add("")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
