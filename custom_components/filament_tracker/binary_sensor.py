"""Low filament alert."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FilamentTrackerConfigEntry
from .entity import SpoolEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FilamentTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the alerts."""
    tracker = entry.runtime_data
    for spool in tracker.spools.values():
        async_add_entities(
            [LowFilament(tracker, spool, "low_filament")], config_subentry_id=spool.id
        )


class LowFilament(SpoolEntity, BinarySensorEntity):
    """On when the spool is at or below its threshold."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool:
        """Return whether the spool is running out."""
        return self.spool.is_low
