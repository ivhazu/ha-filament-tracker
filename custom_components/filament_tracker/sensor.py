"""Sensors of printers and spools."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfLength, UnitOfMass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FilamentTrackerConfigEntry
from .entity import PrinterEntity, SpoolEntity
from .tracker import FilamentTracker, PrintUsage, Spool


@dataclass(frozen=True, kw_only=True)
class SpoolSensorDescription(SensorEntityDescription):
    """Sensor of a spool."""

    value: Callable[[Spool], float]


@dataclass(frozen=True, kw_only=True)
class PrintSensorDescription(SensorEntityDescription):
    """Sensor of the last print."""

    value: Callable[[PrintUsage], float | None]


SPOOL_SENSORS = (
    SpoolSensorDescription(
        key="used_length",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_display_precision=1,
        value=lambda spool: round(spool.used, 3),
    ),
    SpoolSensorDescription(
        key="remaining_length",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_display_precision=1,
        value=lambda spool: round(spool.remaining, 3),
    ),
    SpoolSensorDescription(
        key="remaining_weight",
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        suggested_display_precision=0,
        value=lambda spool: round(spool.remaining_grams, 2),
    ),
    SpoolSensorDescription(
        key="remaining_percent",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value=lambda spool: round(spool.remaining_percent, 1),
    ),
)

PRINT_SENSORS = (
    PrintSensorDescription(
        key="last_print_length",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_display_precision=2,
        value=lambda usage: round(usage.meters, 3),
    ),
    PrintSensorDescription(
        key="last_print_weight",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        suggested_display_precision=1,
        value=lambda usage: None if usage.grams is None else round(usage.grams, 2),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FilamentTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    tracker = entry.runtime_data
    async_add_entities(LastPrintSensor(tracker, desc) for desc in PRINT_SENSORS)
    for spool in tracker.spools.values():
        async_add_entities(
            [SpoolSensor(tracker, spool, desc) for desc in SPOOL_SENSORS],
            config_subentry_id=spool.id,
        )


class SpoolSensor(SpoolEntity, SensorEntity):
    """How much of a spool was used or is left."""

    entity_description: SpoolSensorDescription

    def __init__(
        self,
        tracker: FilamentTracker,
        spool: Spool,
        description: SpoolSensorDescription,
    ) -> None:
        """Initialize."""
        super().__init__(tracker, spool, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float:
        """Return the value."""
        return self.entity_description.value(self.spool)


class LastPrintSensor(PrinterEntity, SensorEntity):
    """Filament used by the last print."""

    entity_description: PrintSensorDescription

    def __init__(
        self, tracker: FilamentTracker, description: PrintSensorDescription
    ) -> None:
        """Initialize."""
        super().__init__(tracker, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        """Return the value."""
        usage = self.tracker.last_print
        return self.entity_description.value(usage) if usage else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """When the print ended and with which spool."""
        if (usage := self.tracker.last_print) is None:
            return None
        return {"finished_at": usage.finished_at, "spool": usage.spool}
