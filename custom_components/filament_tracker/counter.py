"""Filament maths and the usage counter. No Home Assistant state in here."""

from __future__ import annotations

from dataclasses import dataclass
import math

from .const import CounterType

# Extruder retractions can make some counters step back a little.
JITTER_M = 0.1
# A counter that falls and is back where it was within this time was a glitch
# (typically a printer reconnecting), not a new print.
GLITCH_SECONDS = 300


def grams_per_meter(diameter_mm: float, density: float) -> float:
    """Weight of one meter of filament (density in g/cm3)."""
    return 100 * math.pi * (diameter_mm / 20) ** 2 * density


@dataclass
class Reading:
    """What a new counter value means."""

    used: float = 0.0
    reset: bool = False
    restored: bool = False


@dataclass
class UsageCounter:
    """Turn raw counter values (meters) into consumed filament.

    Only the difference from the last value seen is counted. As that value is
    saved together with the spools, usage is neither lost nor counted twice when
    the printer is switched off before zeroing or Home Assistant restarts.
    """

    kind: CounterType
    last: float | None = None
    before_drop: float | None = None
    dropped_at: float = 0.0
    counted_on_drop: float = 0.0

    def update(self, value: float, now: float) -> Reading:
        """Process a value read at `now` (seconds)."""
        if self.last is None:
            self.last = value
            return Reading()

        before_drop, self.before_drop = self.before_drop, None
        if (
            before_drop is not None
            and value >= before_drop
            and now - self.dropped_at <= GLITCH_SECONDS
        ):
            self.last = value
            return Reading(
                used=value - before_drop - self.counted_on_drop, restored=True
            )

        if value >= self.last:
            used = value - self.last
            if used == 0 and before_drop is not None:
                self.before_drop = before_drop
            self.last = value
            return Reading(used=used)

        if value > 0 and self.last - value <= JITTER_M:
            return Reading()

        # A per-print counter restarts from zero, so whatever it shows now belongs
        # to the new print. A lifetime counter that goes back was replaced or
        # edited: its new value says nothing about usage.
        self.before_drop = self.last
        self.dropped_at = now
        self.counted_on_drop = value if self.kind is CounterType.PER_PRINT else 0.0
        self.last = value
        return Reading(used=self.counted_on_drop, reset=True)
