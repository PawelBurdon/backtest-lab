"""The README is the contract. The config must not hold a second opinion.

Every number frozen in the README and used in code is parsed out of the README
here and compared against `backtest_lab.config`. If someone edits one without
the other, this fails and names the value that drifted.

The same pattern is applied to the two values that are RULES rather than
numbers: the HAC lag and the Bonferroni critical z. Both are derived from
their inputs, and the test checks that the derivation reproduces the number the
README quotes, rather than that a stored copy equals a stored copy.
"""

from __future__ import annotations

import inspect
import math
import re
from pathlib import Path

import pytest

from backtest_lab import config
from backtest_lab.data import cleaning, defects, segments
from backtest_lab.engine.costs import CostModel

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(
    encoding="utf-8"
)


def extract(pattern: str) -> str:
    matches = re.findall(pattern, README)
    assert matches, f"pattern not found in README: {pattern}"
    # Every occurrence in the README must state the same value. A contract that
    # contradicts itself in two places is worse than one that is simply wrong.
    assert len(set(matches)) == 1, f"README states conflicting values: {set(matches)}"
    return matches[0]


# --------------------------------------------------------------------------
# Numbers
# --------------------------------------------------------------------------


def test_declared_number_of_tests():
    assert int(extract(r"N = (\d+)")) == config.N_DECLARED_TESTS


def test_alpha():
    assert float(extract(r"α = ([\d.]+) / N")) == config.ALPHA


def test_annualisation():
    assert int(extract(r"annualised by √(\d+)")) == config.SR_ANNUALISATION_DAYS


def test_segment_split_threshold():
    assert int(extract(r"\*\*X = (\d+) bars\.\*\*")) == config.SEGMENT_SPLIT_BARS


def test_d2_tolerance():
    seconds = int(extract(r"− interval\| > (\d+)s"))
    assert seconds * 1000 == config.D2_TOLERANCE_MS


def test_tripwire_fraction():
    percent = float(extract(r"defective bars exceed ([\d.]+)% of the grid"))
    assert percent / 100.0 == config.DEFECT_TRIPWIRE_FRACTION


# --------------------------------------------------------------------------
# Values the README quotes but the code derives
# --------------------------------------------------------------------------


def test_bonferroni_alpha_is_derived_not_stored():
    quoted = float(extract(r"one-sided α ([\d.]+)"))
    assert round(config.ALPHA_PER_TEST, 5) == quoted
    assert config.ALPHA_PER_TEST == config.ALPHA / config.N_DECLARED_TESTS


def test_critical_z_is_derived_not_stored():
    quoted = float(extract(r"z ≈ (\d+\.\d+)"))
    assert round(config.critical_z_one_sided(), 2) == quoted


def test_critical_z_inverts_the_normal_tail():
    z = config.critical_z_one_sided()
    tail = 0.5 * math.erfc(z / math.sqrt(2.0))
    assert tail == pytest.approx(config.ALPHA_PER_TEST, rel=1e-9)


def test_hac_lag_rule_text_matches_the_function():
    for t in (100, 250, 500, 1000, 1200, 1460, 5000):
        expected = eval(  # noqa: S307 - evaluating the frozen rule is the test
            config.HAC_LAG_RULE, {"floor": math.floor, "T": t}
        )
        assert config.newey_west_lag(t) == expected


# --------------------------------------------------------------------------
# The code must read the config rather than keep its own copy
# --------------------------------------------------------------------------


def test_segment_functions_default_to_the_frozen_threshold():
    for fn in (segments.find_holes, segments.build_segments):
        default = inspect.signature(fn).parameters["split_bars"].default
        assert default == config.SEGMENT_SPLIT_BARS


def test_cleaning_defaults_to_the_frozen_tripwire():
    default = inspect.signature(cleaning.clean).parameters["tripwire_fraction"].default
    assert default == config.DEFECT_TRIPWIRE_FRACTION


def test_defect_detection_reads_the_frozen_tolerance():
    assert defects.D2_TOLERANCE_MS is config.D2_TOLERANCE_MS


@pytest.mark.parametrize(
    "module, name",
    [
        (segments, "SEGMENT_SPLIT_BARS"),
        (cleaning, "DEFECT_TRIPWIRE_FRACTION"),
        (defects, "D2_TOLERANCE_MS"),
    ],
)
def test_modules_import_the_constant_rather_than_inline_it(module, name):
    source = Path(inspect.getfile(module)).read_text(encoding="utf-8")
    assert f"from ..config import" in source
    assert name in source


def test_frozen_rules_dict_reports_the_rules_not_their_results():
    rules = config.frozen_rules()
    assert rules["hac_lag_rule"] == config.HAC_LAG_RULE
    assert "T" in rules["hac_lag_rule"]
    assert rules["segment_split_bars"] == config.SEGMENT_SPLIT_BARS
    assert rules["n_declared_tests"] == config.N_DECLARED_TESTS
    assert rules["defect_tripwire_fraction"] == config.DEFECT_TRIPWIRE_FRACTION


# --------------------------------------------------------------------------
# Execution and costs, frozen before phase 2
# --------------------------------------------------------------------------


def test_cost_components():
    assert float(extract(r"\| taker fee \| ([\d.]+) \|")) == config.TAKER_FEE_BPS
    assert float(extract(r"\| half-spread \| ([\d.]+) \|")) == config.HALF_SPREAD_BPS
    assert float(extract(r"\| slippage \| ([\d.]+) \|")) == config.SLIPPAGE_BPS


def test_total_cost_per_side_is_derived_from_the_components():
    quoted = float(extract(r"\| \*\*total\*\* \| \*\*([\d.]+)\*\* \|"))
    assert config.total_cost_bps_per_side() == quoted
    assert config.total_cost_bps_per_side() == (
        config.TAKER_FEE_BPS + config.HALF_SPREAD_BPS + config.SLIPPAGE_BPS
    )


def test_round_turn_is_twice_the_per_side_cost():
    per_side, round_turn = re.search(
        r"### Costs: (\d+) bps per side, (\d+) bps per round turn", README
    ).groups()
    assert float(per_side) == config.total_cost_bps_per_side()
    assert float(round_turn) == 2 * config.total_cost_bps_per_side()


def test_cost_model_defaults_are_the_frozen_numbers():
    model = CostModel()
    assert model.taker_fee_bps == config.TAKER_FEE_BPS
    assert model.half_spread_bps == config.HALF_SPREAD_BPS
    assert model.slippage_bps == config.SLIPPAGE_BPS
    assert model.total_bps == config.total_cost_bps_per_side()


def test_fill_price_rule():
    assert "Fills at `open[i + 1]`" in README
    assert config.FILL_PRICE_FIELD == "open"
    assert config.FILL_BAR_OFFSET == 1
    assert config.frozen_rules()["fill_price"] == "open[i + 1]"


def test_position_states():
    low, high = re.search(r"Position state is (\d) or (\d)\.", README).groups()
    assert (int(low), int(high)) == config.POSITION_STATES


# --------------------------------------------------------------------------
# Walk-forward, frozen 2026-09-18 (previously guarded as un-frozen)
# --------------------------------------------------------------------------


def test_walk_forward_mode():
    assert "| mode | **anchored**, not rolling |" in README
    assert config.WALK_FORWARD_MODE == "anchored"


def test_initial_in_sample_window():
    quoted = int(extract(r"\| initial in-sample \| \*\*(\d+) days\*\*"))
    assert quoted == config.INITIAL_IN_SAMPLE_DAYS


def test_out_of_sample_block():
    quoted = int(extract(r"\| out-of-sample block \| \*\*(\d+) days\*\*"))
    assert quoted == config.OOS_BLOCK_DAYS


def test_fold_count_and_t_are_consequences_not_choices():
    """12 folds and T = 1092 follow from 1461 days, 365 in sample, 91 per block.

    They are quoted in the README, so they are recomputed here rather than
    trusted. If the window or the block ever changes, this fails rather than
    the README quietly becoming wrong.
    """
    from backtest_lab.eval.walkforward import generate_folds, out_of_sample_days

    import pandas as pd

    index = pd.date_range(
        "2022-09-01 00:59:59.999", periods=1461 * 24, freq="1h", tz="UTC"
    )
    folds = generate_folds(index)

    quoted_folds = int(extract(r"\| folds \| (\d+), which follows"))
    quoted_t = int(extract(r"\| T \| \*\*(\d+) days\*\*"))
    quoted_lag = int(extract(r"\| T \| \*\*\d+ days\*\*, HAC lag (\d+)"))

    assert len(folds) == quoted_folds
    assert out_of_sample_days(folds) == quoted_t
    assert config.newey_west_lag(quoted_t) == quoted_lag


def test_the_walk_forward_threshold_is_derived():
    from backtest_lab.eval.metrics import detectable_delta_sharpe

    quoted = re.search(
        r"\| threshold dSR at rho = 0\.8 \| (\d\.\d{2}), implied strategy SR "
        r"(\d\.\d{2}) \|",
        README,
    )
    assert quoted, "the walk-forward threshold is no longer stated"
    baseline = float(extract(
        r"annualised Sharpe ratio of (\d+\.\d+) with a standard error of"
    ))
    delta, implied, _ = detectable_delta_sharpe(
        baseline, 0.8, 1092, config.critical_z_one_sided()
    )
    assert round(delta, 2) == float(quoted.group(1))
    assert round(implied, 2) == float(quoted.group(2))


def test_selection_objective_and_gap_side():
    assert config.SELECTION_OBJECTIVE == "in-sample Sharpe ratio after costs"
    assert "| selection objective | **in-sample Sharpe ratio after costs** |" in README
    assert config.GAP_SIDE == "training"
    assert "| gap side | **training**, never out-of-sample |" in README


def test_purge_and_embargo_stay_rules_not_numbers():
    """Each strategy declares them. A number here would be a decision for all."""
    assert config.PURGE_RULE == "the strategy's maximum feature lookback"
    assert "0 for signal strategies without labels" in config.EMBARGO_RULE
    for rule in (config.PURGE_RULE, config.EMBARGO_RULE):
        assert not any(ch.isdigit() and ch != "0" for ch in rule)


def test_the_test_budget_accounting_is_stated():
    assert "A grid of 20 settings burns 20 of 30." in README
    assert "refitting between folds | not a separate test" in README


# --------------------------------------------------------------------------
# The ex-ante power sketch and the verdict must stay separate
# --------------------------------------------------------------------------

POWER_SKETCH_NAMES = ("detectable_delta_sharpe", "delta_sharpe_standard_error")


def test_the_verdict_does_not_read_the_power_table():
    """Two different things that both produce a standard error for dSR.

    The power table is an iid ex-ante sketch that answers what this sample
    could ever detect. The verdict is Ledoit-Wolf HAC on the realised
    difference series. They will not agree on real data, and that is not an
    inconsistency - but it becomes one the moment the verdict starts reading
    the sketch. This test makes that impossible to do by accident.
    """
    from backtest_lab.eval import verdict as verdict_module

    source = Path(inspect.getfile(verdict_module)).read_text(encoding="utf-8")
    namespace = vars(verdict_module)
    for name in POWER_SKETCH_NAMES:
        assert name not in namespace, f"the verdict module imported {name}"
        # The docstring names them to explain the separation, so only actual
        # call sites count.
        assert f"{name}(" not in source, f"the verdict module calls {name}"


def test_the_power_sketch_is_labelled_as_such_in_the_readme():
    assert "ex-ante power sketch" in README
    assert "NOT the test statistic" in README
    assert "Ledoit-Wolf HAC on the realised difference series" in README


def test_the_verdict_result_labels_itself():
    from backtest_lab.eval.verdict import delta_sharpe_verdict

    import numpy as np

    rng = np.random.default_rng(2)
    r = rng.normal(0.0005, 0.02, 400)
    reported = delta_sharpe_verdict(r + 1e-5, r).as_dict()
    assert reported["is_ex_ante_sketch"] is False
    assert reported["estimator"] == "Ledoit-Wolf HAC on the realised difference series"


# --------------------------------------------------------------------------
# Baseline 2 and the conjunction verdict
# --------------------------------------------------------------------------


def test_the_two_machineries_do_not_import_each_other():
    """Two tests, two estimators, no shared plumbing beyond the Sharpe ratio.

    Against buy-and-hold the verdict is parametric: dSR with a Ledoit-Wolf HAC
    variance. Against random entries it is empirical: the full null
    distribution is available, so the p-value is read off it and no variance
    estimator is needed at all. Mixing them would be a silent change of test.
    """
    from backtest_lab.eval import random_entries, verdict as verdict_module

    verdict_source = Path(inspect.getfile(verdict_module)).read_text(encoding="utf-8")
    random_source = Path(inspect.getfile(random_entries)).read_text(encoding="utf-8")

    assert "random_entries" not in vars(verdict_module)
    assert "random_entry" not in verdict_source.replace("random-entry", "")
    assert "verdict" not in vars(random_entries)
    assert "delta_sharpe_verdict" not in random_source
    assert "newey_west" not in random_source


def test_random_entry_specification_is_frozen():
    assert config.RANDOM_ENTRY_DRAWS == 1000
    assert int(extract(r"\*\*(\d+) draws\*\*, as declared in phase 0")) == \
        config.RANDOM_ENTRY_DRAWS
    assert "uniform over usable bars" in config.RANDOM_ENTRY_TIMING
    assert "no matching of hour of day" in config.RANDOM_ENTRY_TIMING
    assert "resampled with replacement" in config.RANDOM_ENTRY_HOLDING
    assert config.RANDOM_ENTRY_TRADE_COUNT == "identical to the strategy"
    assert "terminates" in config.RANDOM_ENTRY_COLLISION_RULE


def test_the_empirical_p_rule_is_stated_as_a_rule():
    assert config.EMPIRICAL_P_RULE.startswith("(k + 1) / (n + 1)")
    assert "(k + 1) / (n + 1)" in README


def test_the_verdict_is_a_conjunction_of_two_tests():
    assert config.VERDICT_IS_CONJUNCTION is True
    assert len(config.VERDICT_COMPONENTS) == 2
    assert "N = 30 counts strategies" in README
    assert "is NOT a success" in README


# --------------------------------------------------------------------------
# Phase 5: what gets measured
# --------------------------------------------------------------------------


def test_the_provenance_criterion_is_stated_identically_in_both_places():
    assert config.PROVENANCE_CRITERION == (
        "the convention was published before the start of the sample, by "
        "someone who never saw it"
    )
    assert "published before the start of the sample, by someone who" in README


def test_every_declared_strategy_predates_the_sample():
    assert len(config.DECLARED_STRATEGIES) == 3
    for entry in config.DECLARED_STRATEGIES:
        assert entry["published_year"] < config.SAMPLE_START_YEAR
        assert entry["source"]
        assert entry["lookback_days"] > 0
    orders = [e["order"] for e in config.DECLARED_STRATEGIES]
    assert orders == sorted(orders) == [1, 2, 3]


def test_the_declared_list_matches_the_readme_table():
    rows = re.findall(r"^\| (\d) \| ([^|]+) \|[^|]+\| (\d{4}) \| (\d+) days \|$",
                      README, flags=re.MULTILINE)
    assert len(rows) == 3
    for (order, _name, year, lookback), entry in zip(rows, config.DECLARED_STRATEGIES):
        assert int(order) == entry["order"]
        assert int(year) == entry["published_year"]
        assert int(lookback) == entry["lookback_days"]


def test_the_budget_counts_variants_separately():
    assert "variants count" in config.BUDGET_RULE
    assert "Budget: 3 of 30 once all three have run." in README
    assert "Parameter variants count" in README


def test_the_day_to_hour_rule():
    assert config.LOOKBACK_TRANSLATION == "lookback_bars = lookback_days * 24"
    assert config.BARS_PER_DAY == 24
    assert "`lookback_bars = lookback_days * 24`" in README


def test_the_evaluation_window_in_the_readme_is_recomputed_from_the_list():
    """Every figure in the warm-up table, derived rather than trusted."""
    from pathlib import Path as _Path

    import numpy as np
    import pandas as pd

    from backtest_lab.eval.metrics import detectable_delta_sharpe
    from backtest_lab.eval.window import evaluation_window, max_lookback_days

    clean_path = (
        _Path(__file__).resolve().parents[1]
        / "data" / "clean" / "BTCUSDT-1h-2022-09-to-2026-08.clean.parquet"
    )
    if not clean_path.exists():
        pytest.skip("the frozen dataset is not in git history")

    clean = pd.read_parquet(clean_path, engine="pyarrow")
    window = evaluation_window(
        pd.DatetimeIndex(clean.index), clean["usable"].to_numpy()
    )

    assert int(extract(r"\| warm-up \| (\d+) days")) == max_lookback_days()
    assert int(extract(r"\*\*(\d+)\*\* calendar days")) == window.calendar_days
    assert int(extract(r"\| \*\*T\*\* \| \*\*(\d+)\*\* \|")) == window.t_observations
    assert int(extract(r"\| HAC lag from the frozen rule \| (\d) \|")) == \
        config.newey_west_lag(window.t_observations)

    quoted = re.search(
        r"\| threshold dSR at rho = 0\.8 \| (\d\.\d{2}), implied strategy SR "
        r"(\d\.\d{2}) \|\n\nNothing in that table",
        README,
    )
    assert quoted, "the phase 5 threshold row is missing"
    baseline = float(extract(
        r"annualised Sharpe ratio of (\d+\.\d+) with a standard error of"
    ))
    delta, implied, _ = detectable_delta_sharpe(
        baseline, 0.8, window.t_observations, config.critical_z_one_sided()
    )
    assert round(delta, 2) == float(quoted.group(1))
    assert round(implied, 2) == float(quoted.group(2))


def test_the_attempt_counter_matches_the_log():
    """The public counter and the rows under it must agree.

    An attempt log that says 3 while listing 4 runs, or the reverse, is the one
    place in this repository where a clerical slip would be indistinguishable
    from hiding an attempt.
    """
    used = int(extract(r"\*\*Used: (\d+) of 30\."))
    rows = re.findall(r"^\| (\d+) \| `([a-z0-9-]+)` \| `[0-9a-f]{16}` \| "
                      r"\d{4}-\d{2}-\d{2} \| ", README, flags=re.MULTILINE)
    assert len(rows) == used
    assert [int(n) for n, _ in rows] == list(range(1, used + 1))
    assert used <= config.N_DECLARED_TESTS


def test_every_logged_attempt_is_on_the_declared_list():
    rows = re.findall(r"^\| \d+ \| `([a-z0-9-]+)` \| `[0-9a-f]{16}` \|",
                      README, flags=re.MULTILINE)
    declared = {e["id"] for e in config.DECLARED_STRATEGIES}
    assert set(rows) <= declared, "an attempt was logged that was never declared"


def test_an_attempt_counts_regardless_of_outcome():
    """The rule that stops the budget becoming a function of the result."""
    assert "REGARDLESS OF THE OUTCOME" in config.ATTEMPT_COUNTING_RULE
    assert "never traded" in config.ATTEMPT_COUNTING_RULE
    assert "**regardless of the outcome**" in README
    assert "free search channel" in README
    # The degenerate attempt is in the log like any other.
    assert "`rsi-14-30-70`" in README
    assert int(extract(r"\*\*Used: (\d+) of 30\.")) == 3


def test_the_prediction_is_not_claimed_to_have_survived_three_tests():
    """Two of the three failed procedurally, so the count is not the evidence."""
    assert "tested once, not three times" in README
    assert "FAIL-degenerate" in README
    assert "FAIL-measured" in README


def test_the_understated_standard_error_is_recorded_not_fixed():
    assert "understated, and by an\nunknown amount" in README
    assert "A minimum trade count would be a" in README
    for forbidden in ("MIN_TRADES", "MINIMUM_TRADES", "BLOCK_BOOTSTRAP"):
        assert not hasattr(config, forbidden), f"{forbidden} was added after the fact"


def test_a_second_list_on_this_sample_is_closed_not_open():
    """The question was answered: no. A closed question must not read as open."""
    assert "The question of a second strategy list on THIS sample is closed" in README
    assert not hasattr(config, "SECOND_LIST")
    assert len(config.DECLARED_STRATEGIES) == 3


def test_extension_is_not_described_as_a_next_step():
    """Calling it a next step would say the repository is unfinished."""
    assert "**Not a next step and not a phase 7.**" in README
    assert "its own attempt counter starting at zero" in README


# --------------------------------------------------------------------------
# The repository is closed. These hold the closing statement honest.
# --------------------------------------------------------------------------


def test_unused_budget_is_not_a_smaller_budget():
    """Lowering N would move alpha permissively. Leaving it unused cannot."""
    assert config.N_DECLARED_TESTS == 30
    assert config.ALPHA_PER_TEST == config.ALPHA / 30
    assert "unused, not withdrawn" in README
    flat = " ".join(README.split())
    assert "Spending less of a declared budget can only make a test stricter." in flat


def test_nothing_was_quietly_dropped_from_the_plan():
    """Every declared-and-unbuilt item carries its reason in the README."""
    for item, reason in (
        ("Baseline 3, permutations of trade order", "is not a distribution"),
        ("Deflated Sharpe Ratio", "Interpretive precedent I"),
        ("Paper trading", "None did"),
    ):
        assert item in README, f"{item} is no longer declared as unimplemented"
        assert reason in README, f"{item} lost its reason"


def test_the_unimplemented_things_are_actually_unimplemented():
    """A reason in the README and code in the package would be worse than either."""
    package = Path(inspect.getfile(config)).parent
    sources = "\n".join(
        f.read_text(encoding="utf-8") for f in package.rglob("*.py")
    )
    for absent in ("deflated", "permutation_baseline", "paper_trading"):
        assert absent not in sources.lower(), f"{absent} exists despite being declared absent"


def test_the_reproduction_recipe_names_every_script_that_exists():
    scripts = sorted(
        f.name for f in (Path(inspect.getfile(config)).parents[1] / "scripts").glob("*.py")
    )
    for name in scripts:
        assert name in README, f"scripts/{name} is not in the reproduction recipe"


def test_the_family_wise_error_rate_is_quoted_with_its_arithmetic():
    used = int(extract(r"\*\*Used: (\d+) of 30\."))
    quoted = re.search(
        r"\*\*(\d) x ([\d.]+) = ([\d.]+), ten times stricter", README
    )
    assert quoted, "the family-wise error rate is no longer stated"
    assert int(quoted.group(1)) == used
    assert float(quoted.group(2)) == round(config.ALPHA_PER_TEST, 5)
    # The quoted factor is the rounded alpha; the product quoted is the exact
    # one, which is what the claim actually rests on.
    assert float(quoted.group(3)) == pytest.approx(
        used * config.ALPHA_PER_TEST, abs=1e-5
    )
    assert float(quoted.group(3)) < config.ALPHA


def test_the_direction_rule_is_named_once_and_generally():
    """Three separate occurrences of one structure, named as one rule."""
    flat = " ".join(README.replace("> ", "").split())
    assert (
        "An artefact of discretisation, or of a resource left unused, always "
        "works towards NOT declaring a success, never the other way." in flat
    )


def test_the_absence_pattern_is_stated_as_a_pattern():
    assert "a test asserting its own absence" in README
    flat = " ".join(README.split())
    assert "the least likely thing to be updated when somebody builds it" in flat


def test_the_procedural_finding_is_recorded():
    """A findings section with only other people's mistakes would prove nothing."""
    assert "### Execution before confirmation, self-reported" in README
    flat = " ".join(README.split())
    assert (
        "A control that only binds when the actor already agrees with it is "
        "not a control." in flat
    )
