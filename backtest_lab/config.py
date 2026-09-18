"""Frozen constants and frozen rules.

Two kinds of thing live here, and the difference matters.

A frozen CONSTANT is a number the contract fixed in advance: the segmentation
threshold, the tripwire fraction, the significance level. Changing one after
seeing a result invalidates that result.

A frozen RULE is a formula. The HAC lag is the example: the contract fixes
`floor(4 * (T/100)**(2/9))`, not the integer it happens to produce for the
current out-of-sample length. Writing the integer into a config would mean that
shortening or lengthening the OOS window silently keeps a lag computed for a
different sample. The formula is stored as text, the code computes it, and a
test evaluates the text to prove the two agree.
"""

from __future__ import annotations

import math

# --- instrument and grid -------------------------------------------------

SYMBOL = "BTCUSDT"
INTERVAL = "1h"
EXCHANGE = "binance-spot"

# --- data defect policy (frozen before phase 2) --------------------------

# D2 tolerance: a bar whose observed window differs from the interval by more
# than this is defective. Generous enough to absorb the millisecond versus
# microsecond tick convention, tight enough to catch a truncated bar.
D2_TOLERANCE_MS = 1_000

# A hole longer than this splits the series into segments.
# Anchor: the daily aggregation unit of the frozen SR estimator.
SEGMENT_SPLIT_BARS = 24

# Defect rate above which a run stops and asks for a human decision. This is a
# tripwire, not part of the estimator.
DEFECT_TRIPWIRE_FRACTION = 0.001

# --- execution and costs (frozen before phase 2) -------------------------

# One number per side, conservatively. Always taker, never maker: a maker fill
# needs a queue model and a fill probability, which are parameters there is
# nothing here to calibrate them with. Taker is an upper bound on cost and
# cannot be tuned in anyone's favour.
TAKER_FEE_BPS = 10.0      # no BNB discount, no VIP tier
HALF_SPREAD_BPS = 1.0
SLIPPAGE_BPS = 2.0

# Orders fill at the OPEN of the next bar. Filling at its close would hand the
# strategy an hour of knowledge about a move it cannot have.
FILL_PRICE_FIELD = "open"
FILL_BAR_OFFSET = 1

# Long or flat, full notional, no leverage, no partial positions, no shorts.
POSITION_STATES = (0, 1)

# --- walk-forward (frozen 2026-09-18, before any strategy) ---------------

# Walk-forward is the cure for in-sample parameter selection, not a ritual. A
# strategy whose parameters were fixed before it saw the data has nothing to
# cure, and splitting the sample would hand over T for nothing. Which path a
# strategy takes is declared before it is written.
#
#   Path A - parameters pre-registered, no fitting. Whole sample out of
#            sample, no folds, purge moot. Every parameter SET costs one of
#            the 30 declared tests.
#   Path B - parameters fitted. Walk-forward below is mandatory. The WHOLE
#            procedure costs one of the 30, whatever the size of the grid
#            searched inside the folds, because selection happens only on
#            in-sample data through a rule declared in advance. Refitting
#            between folds is not a separate test.
#
# The asymmetry is deliberate: A spends T, B spends attempt budget that never
# grows. Past roughly three parameter settings, B is the cheaper one.
WALK_FORWARD_MODE = "anchored"
INITIAL_IN_SAMPLE_DAYS = 365      # anchor: a calendar year, the same unit as sqrt(365)
OOS_BLOCK_DAYS = 91               # anchor: a calendar quarter
OOS_REMAINDER_RULE = "complete blocks only; the remainder is not evaluated"
SELECTION_OBJECTIVE = "in-sample Sharpe ratio after costs"

# Purge and embargo are RULES, not numbers. Each strategy declares them.
PURGE_RULE = "the strategy's maximum feature lookback"
EMBARGO_RULE = "the strategy's label horizon; 0 for signal strategies without labels"
GAP_SIDE = "training"             # both are taken from the training side, never from OOS

# --- baseline 2: random entries (frozen 2026-09-18) ----------------------

# Declared in phase 0 and kept. See the README for why the discreteness of a
# 1000 draw p-value was NOT used as grounds for raising it.
RANDOM_ENTRY_DRAWS = 1000
RANDOM_ENTRY_TIMING = (
    "entry moments uniform over usable bars; no matching of hour of day or "
    "day of week, because matching would be another parameter"
)
RANDOM_ENTRY_HOLDING = (
    "holding times resampled with replacement from the strategy's empirical "
    "holding time distribution"
)
RANDOM_ENTRY_TRADE_COUNT = "identical to the strategy"
RANDOM_ENTRY_COLLISION_RULE = (
    "a candidate entry whose holding period would overlap an open position, "
    "run past the end of the series, or cover an unusable bar is marked tried "
    "for that trade and another is drawn; the tried set only grows, so each "
    "trade terminates, and it is discarded between trades"
)
EMPIRICAL_P_RULE = "(k + 1) / (n + 1), k = draws whose Sharpe ratio is at least the strategy's"

# Tripwire, not an estimator element: how many trades a draw may fail to place
# before the run stops and asks a human. Zero, and the anchor is the p-value
# grid rather than a tolerance anyone chose. At 1000 draws and alpha = 0.00167
# the verdict requires k = 0, so the strategy must beat EVERY draw, so every
# draw has to be a valid member of the null. A draw short of the requested
# trades is not exposure matched, and its exposure is lower, which makes it
# easier to beat - the shortfall biases the test towards a false success.
#
# Where this will fire: random sequential placement of non-overlapping
# intervals on a line saturates near the Renyi parking constant, about 0.7476
# coverage. A strategy whose mean exposure approaches that cannot have an
# exposure-matched random-entry null on this series at all, and the honest
# response is to stop rather than to compare against a thinner null.
RANDOM_ENTRY_SHORTFALL_TOLERANCE = 0

# A strategy's verdict is the CONJUNCTION of two tests, each at alpha = 0.05/N.
# N counts strategies, not tests, so a strategy still spends one of the 30.
VERDICT_IS_CONJUNCTION = True
VERDICT_COMPONENTS = (
    "one-sided dSR against buy-and-hold, Ledoit-Wolf HAC",
    "empirical p against the random-entry null distribution",
)

# --- phase 5: what gets measured (frozen 2026-09-18) ---------------------

# Provenance criterion. The only defensible selection rule once the author has
# seen the reports: it moves the choice of parameters outside the sample and
# outside the author.
PROVENANCE_CRITERION = (
    "the convention was published before the start of the sample, by someone "
    "who never saw it"
)

# Day to hour translation, ONE rule for every strategy at once, no per-strategy
# choice. The conventions below are daily-bar conventions; 50 hourly bars would
# be a new parameter that merely looks canonical.
BARS_PER_DAY = 24
LOOKBACK_TRANSLATION = "lookback_bars = lookback_days * 24"

# Warm-up is excluded, and the window is GLOBAL: it starts after the maximum
# lookback on the whole declared list, computed once from the list. Per
# strategy warm-up would give each a different T, a different HAC lag and a
# different threshold - thirty different criteria and no comparability - and
# would break the frozen shared evaluation calendar.
WARMUP_POLICY = (
    "excluded; the evaluation window starts after the maximum lookback on the "
    "declared list, the same window for every strategy"
)

# The declared list. Frozen as a whole, before the first run, in this order.
# All are run, all are reported, no stopping after a good one, nothing added
# after a result is seen. Parameter variants count as separate tests.
DECLARED_STRATEGIES = (
    {
        "order": 1,
        "id": "ma-50-200",
        "name": "Dual moving average crossover, 50/200",
        "source": "Brock, Lakonishok and LeBaron (1992), Journal of Finance, "
                  "'Simple Technical Trading Rules and the Stochastic "
                  "Properties of Stock Returns' - moving average rules on the "
                  "50 and 200 day averages",
        "published_year": 1992,
        "lookback_days": 200,
    },
    {
        "order": 2,
        "id": "donchian-20-55",
        "name": "Donchian channel breakout, 20/55",
        "source": "the Turtle trading rules, Dennis and Eckhardt, later "
                  "published by Faith (2007)",
        "published_year": 1983,
        "lookback_days": 55,
    },
    {
        "order": 3,
        "id": "rsi-14-30-70",
        "name": "RSI(14) with 30/70 thresholds",
        "source": "Wilder (1978), 'New Concepts in Technical Trading Systems'",
        "published_year": 1978,
        "lookback_days": 14,
    },
)

SAMPLE_START_YEAR = 2022

# When an attempt spends one of the N declared tests. Frozen 2026-09-18, after
# the first degenerate result and BEFORE deciding anything else about it.
#
# (a) If a degenerate attempt did not count, the budget would become a FUNCTION
#     OF THE RESULT: whether it counts would be settled after seeing that the
#     null could not be built. That is the pattern the contract blocks
#     everywhere else.
# (b) Decisive: exempting degenerate results creates a FREE SEARCH CHANNEL. Try
#     fifty RSI parameterisations, most of which never trade, count only the
#     ones that do, and multiple testing has been laundered at zero budgetary
#     cost.
ATTEMPT_COUNTING_RULE = (
    "an attempt spends one of the N declared tests when its config has been "
    "executed on the evaluation data, REGARDLESS OF THE OUTCOME - including "
    "when it never traded, when the null could not be built, and when the "
    "engine refused to run it"
)
BUDGET_RULE = (
    "one declared test per strategy on path A; parameter variants count "
    "separately"
)

# --- estimator (frozen in phase 0) ---------------------------------------

SR_ANNUALISATION_DAYS = 365
ALPHA = 0.05
N_DECLARED_TESTS = 30
ALPHA_PER_TEST = ALPHA / N_DECLARED_TESTS

# The Newey-West lag selection rule, as a rule. T is the number of daily
# out-of-sample observations. Kept as text so that it can be written into a run
# manifest verbatim and evaluated in a test.
HAC_LAG_RULE = "floor(4 * (T / 100) ** (2 / 9))"


def newey_west_lag(t_observations: int) -> int:
    """Lag count from the frozen rule. Never a stored integer."""
    if t_observations < 1:
        raise ValueError("T must be at least 1")
    return int(math.floor(4 * (t_observations / 100) ** (2 / 9)))


def total_cost_bps_per_side() -> float:
    """Derived, never stored: the three components are the frozen numbers."""
    return TAKER_FEE_BPS + HALF_SPREAD_BPS + SLIPPAGE_BPS


def critical_z_one_sided(alpha: float = ALPHA_PER_TEST) -> float:
    """The one-sided normal critical value for `alpha`, computed not quoted.

    The README states z ~ 2.94 for the Bonferroni-corrected alpha. That number
    is a consequence of N = 30, not an independent choice, so it is derived
    here by inverting the normal CDF with `math.erf` rather than stored. If N
    ever changed, a stored 2.94 would quietly stop matching it.
    """
    if not 0.0 < alpha < 0.5:
        raise ValueError("alpha must be strictly between 0 and 0.5")

    def upper_tail(z: float) -> float:
        return 0.5 * math.erfc(z / math.sqrt(2.0))

    low, high = 0.0, 40.0
    for _ in range(200):
        mid = 0.5 * (low + high)
        if upper_tail(mid) > alpha:
            low = mid
        else:
            high = mid
    return 0.5 * (low + high)


def frozen_rules() -> dict:
    """Everything a run manifest must record about the frozen decisions."""
    return {
        "symbol": SYMBOL,
        "interval": INTERVAL,
        "exchange": EXCHANGE,
        "d1_rule": "trades == 0 OR volume == 0",
        "d2_rule": (
            "abs((close_time - open_time + 1ms) - interval) > "
            f"{D2_TOLERANCE_MS}ms"
        ),
        "segment_split_bars": SEGMENT_SPLIT_BARS,
        "defect_tripwire_fraction": DEFECT_TRIPWIRE_FRACTION,
        "sr_annualisation_days": SR_ANNUALISATION_DAYS,
        "alpha": ALPHA,
        "n_declared_tests": N_DECLARED_TESTS,
        "alpha_per_test": ALPHA_PER_TEST,
        "hac_lag_rule": HAC_LAG_RULE,
        "critical_z_one_sided": critical_z_one_sided(),
        "taker_fee_bps": TAKER_FEE_BPS,
        "half_spread_bps": HALF_SPREAD_BPS,
        "slippage_bps": SLIPPAGE_BPS,
        "total_cost_bps_per_side": total_cost_bps_per_side(),
        "fill_price": f"{FILL_PRICE_FIELD}[i + {FILL_BAR_OFFSET}]",
        "position_states": list(POSITION_STATES),
        "walk_forward_mode": WALK_FORWARD_MODE,
        "initial_in_sample_days": INITIAL_IN_SAMPLE_DAYS,
        "oos_block_days": OOS_BLOCK_DAYS,
        "oos_remainder_rule": OOS_REMAINDER_RULE,
        "selection_objective": SELECTION_OBJECTIVE,
        "purge_rule": PURGE_RULE,
        "embargo_rule": EMBARGO_RULE,
        "gap_side": GAP_SIDE,
        "random_entry_draws": RANDOM_ENTRY_DRAWS,
        "random_entry_timing": RANDOM_ENTRY_TIMING,
        "random_entry_holding": RANDOM_ENTRY_HOLDING,
        "random_entry_trade_count": RANDOM_ENTRY_TRADE_COUNT,
        "random_entry_collision_rule": RANDOM_ENTRY_COLLISION_RULE,
        "empirical_p_rule": EMPIRICAL_P_RULE,
        "random_entry_shortfall_tolerance": RANDOM_ENTRY_SHORTFALL_TOLERANCE,
        "provenance_criterion": PROVENANCE_CRITERION,
        "lookback_translation": LOOKBACK_TRANSLATION,
        "bars_per_day": BARS_PER_DAY,
        "warmup_policy": WARMUP_POLICY,
        "budget_rule": BUDGET_RULE,
        "attempt_counting_rule": ATTEMPT_COUNTING_RULE,
        "declared_strategies": [dict(x) for x in DECLARED_STRATEGIES],
        "verdict_is_conjunction": VERDICT_IS_CONJUNCTION,
        "verdict_components": list(VERDICT_COMPONENTS),
    }
