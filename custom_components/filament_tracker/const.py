"""Constants for Filament Tracker."""

from __future__ import annotations

from enum import StrEnum

DOMAIN = "filament_tracker"
SUBENTRY_SPOOL = "spool"

CONF_LENGTH_SENSOR = "length_sensor"
CONF_STATUS_SENSOR = "status_sensor"
CONF_COUNTER_TYPE = "counter_type"

CONF_MATERIAL = "material"
CONF_DIAMETER = "diameter"
CONF_DENSITY = "density"
CONF_AMOUNT = "amount"
CONF_AMOUNT_UNIT = "amount_unit"
CONF_REMAINING = "remaining"
CONF_THRESHOLD = "threshold"
CONF_THRESHOLD_UNIT = "threshold_unit"
CONF_COLOR = "color"

ATTR_LENGTH = "length"
ATTR_WEIGHT = "weight"

SERVICE_ADD_USAGE = "add_usage"
SERVICE_SET_REMAINING = "set_remaining"

EVENT_LOW_FILAMENT = "filament_tracker_low_filament"

UNIT_GRAMS = "g"
UNIT_METERS = "m"
UNIT_PERCENT = "%"

DEFAULT_DIAMETER = 1.75
DEFAULT_AMOUNT = 1000
DEFAULT_THRESHOLD = 10

# g/cm3. "other" falls back to PLA until the user types a density.
DENSITIES = {
    "pla": 1.24,
    "petg": 1.27,
    "abs": 1.04,
    "asa": 1.07,
    "tpu": 1.21,
    "other": 1.24,
}

# Option of the "loaded spool" select when nothing is loaded.
OPTION_NONE = "none"


class CounterType(StrEnum):
    """How the source sensor behaves."""

    PER_PRINT = "per_print"
    CUMULATIVE = "cumulative"


# States of the optional status sensor that mean "this print is not over".
ACTIVE_STATES = frozenset(
    {
        "on",
        "printing",
        "processing",
        "paused",
        "pausing",
        "pause",
        "resuming",
        "self-testing",
        "prepare",
        "preparing",
        "heating",
        "running",
        "busy",
    }
)
