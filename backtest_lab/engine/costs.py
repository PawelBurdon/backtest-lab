"""The cost model. Three components, booked separately, never netted.

13 bps per side: 10 taker fee, 1 half-spread, 2 slippage. 26 bps on a full
round turn. Always taker, never maker.

The three components are charged at the same proportional rate, so a single
number would give the same equity curve. They are still booked separately on
every trade, because "the costs were 26 bps" and "the fee was 20, the spread 2
and the slippage 4" answer different questions, and only the second one lets a
reader check whether the model matches the venue they care about.

Declared bias: a strategy that turns over often is penalised harder than it
would be in reality, because a real participant at volume pays less than 10 bps
and can sometimes post rather than take. The bias runs towards under-stating
performance, which is the acceptable direction.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..config import HALF_SPREAD_BPS, SLIPPAGE_BPS, TAKER_FEE_BPS

BPS = 1e-4


@dataclass(frozen=True)
class CostModel:
    """Proportional costs in basis points, per side."""

    taker_fee_bps: float = TAKER_FEE_BPS
    half_spread_bps: float = HALF_SPREAD_BPS
    slippage_bps: float = SLIPPAGE_BPS

    @property
    def total_bps(self) -> float:
        return self.taker_fee_bps + self.half_spread_bps + self.slippage_bps

    @property
    def rate(self) -> float:
        """Total cost as a fraction of the notional traded at the mid price."""
        return self.total_bps * BPS

    def components(self, notional_at_mid: float) -> tuple[float, float, float]:
        """Fee, spread and slippage in cash, for one fill.

        They sum to `notional_at_mid * rate` exactly, because each is a
        proportion of the same base.
        """
        return (
            notional_at_mid * self.taker_fee_bps * BPS,
            notional_at_mid * self.half_spread_bps * BPS,
            notional_at_mid * self.slippage_bps * BPS,
        )

    def with_total_bps(self, total_bps: float) -> "CostModel":
        """The same model rescaled to a different total, keeping the mix.

        Used only by the breakeven search, which needs to ask "at what cost
        level does the edge disappear" without inventing a different model.
        """
        if self.total_bps == 0.0:
            share = (1 / 3, 1 / 3, 1 / 3)
        else:
            share = (
                self.taker_fee_bps / self.total_bps,
                self.half_spread_bps / self.total_bps,
                self.slippage_bps / self.total_bps,
            )
        return CostModel(
            taker_fee_bps=total_bps * share[0],
            half_spread_bps=total_bps * share[1],
            slippage_bps=total_bps * share[2],
        )


ZERO_COST = CostModel(0.0, 0.0, 0.0)
