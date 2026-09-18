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
    }
