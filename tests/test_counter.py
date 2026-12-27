"""Tests of the counter and of the maths."""

from __future__ import annotations

import pytest

from custom_components.filament_tracker.const import CounterType
from custom_components.filament_tracker.counter import UsageCounter, grams_per_meter


def total(kind: CounterType, values: list[float], step: float = 1) -> float:
    counter = UsageCounter(kind)
    return sum(counter.update(v, i * step).used for i, v in enumerate(values))


def test_grams() -> None:
    assert 2.253 * grams_per_meter(1.75, 1.24) == pytest.approx(6.72, abs=0.01)
    assert 1000 / grams_per_meter(1.75, 1.24) == pytest.approx(335, abs=1)


@pytest.mark.parametrize(
    ("kind", "values", "expected"),
    [
        # The first value is only a starting point.
        (CounterType.PER_PRINT, [5, 6], 1),
        (CounterType.PER_PRINT, [0, 1, 2.25, 0, 0, 0.5, 1], 3.25),
        # Zero never seen between two prints.
        (CounterType.PER_PRINT, [0, 9, 3, 4], 13),
        # Retraction, not a new print.
        (CounterType.PER_PRINT, [0, 2, 1.98, 2.1], 2.1),
        (CounterType.PER_PRINT, [0, 0.05, 0, 0.05], 0.05),
        # Glitch: back where it was.
        (CounterType.PER_PRINT, [0, 5, 0, 0, 5.5], 5.5),
        (CounterType.CUMULATIVE, [1000, 1002, 1005], 5),
        (CounterType.CUMULATIVE, [1000, 1002, 0, 1002.5], 2.5),
        (CounterType.CUMULATIVE, [1000, 1002, 0, 3], 5),
        # Edited by hand.
        (CounterType.CUMULATIVE, [1000, 900, 901], 1),
    ],
)
def test_counter(kind: CounterType, values: list[float], expected: float) -> None:
    assert total(kind, values) == pytest.approx(expected)


def test_longer_print_after_a_while_is_not_a_glitch() -> None:
    assert total(CounterType.PER_PRINT, [0, 5, 0, 8], step=600) == 13
