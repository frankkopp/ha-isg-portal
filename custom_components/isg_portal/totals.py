"""Energy totals with Wh resolution from the ISG day and sum registers.

The ISG keeps today's energy in a day register (Wh resolution) and the history in a sum
register (whole kWh, shown in MWh). At midnight it moves the whole kWh of the day into the
sum and leaves the fractional rest in the day register. SUMME + TAG is therefore continuous
across midnight and gives a total with Wh resolution.

If the portal is read between the two register updates, SUMME + TAG can be off by the whole
kWh of the day for one poll (too high or too low). A total_increasing sensor must never see
such a glitch: a drop would be counted as a meter reset (the whole total counted again), a
spike would be counted as consumption. :class:`MonotonicTotal` therefore

* never goes down: a lower value is ignored, and
* accepts a jump larger than ``jump_limit`` only when the next reading confirms it.

This module has no Home Assistant imports.
"""

from __future__ import annotations

from decimal import Decimal

DEFAULT_JUMP_LIMIT = Decimal(2)  # kWh per poll; the THZ 403 makes ~0.2 kWh heat per minute


class MonotonicTotal:
    """Filter a cumulative energy reading so that it only grows plausibly."""

    def __init__(self, jump_limit: Decimal = DEFAULT_JUMP_LIMIT) -> None:
        """Initialize without a value; the first reading is accepted as is."""
        self._jump_limit = jump_limit
        self._value: Decimal | None = None
        self._pending: Decimal | None = None

    @property
    def value(self) -> Decimal | None:
        """The last accepted total, or None before the first reading."""
        return self._value

    def update(self, reading: Decimal) -> Decimal:
        """Feed a new reading and return the accepted total."""
        if self._value is None:
            self._value = reading
            return reading
        if reading < self._value:
            self._pending = None
            return self._value
        if reading - self._value <= self._jump_limit:
            self._value = reading
            self._pending = None
            return reading
        # Large jump: accept it only if the previous reading already showed it.
        if self._pending is not None and reading >= self._pending:
            self._value = reading
            self._pending = None
            return reading
        self._pending = reading
        return self._value
