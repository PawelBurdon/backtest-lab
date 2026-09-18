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
