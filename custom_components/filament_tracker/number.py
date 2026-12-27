"""Manual correction of the filament left."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
)
from homeassistant.const import EntityCategory, UnitOfMass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FilamentTrackerConfigEntry
from .entity import SpoolEntity
from .tracker import FilamentTracker, Spool


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FilamentTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the numbers."""
    tracker = entry.runtime_data
    for spool in tracker.spools.values():
        async_add_entities(
            [RemainingNumber(tracker, spool)], config_subentry_id=spool.id
        )


class RemainingNumber(SpoolEntity, NumberEntity):
    """Set the grams left, for example after weighing the spool."""

    _attr_device_class = NumberDeviceClass.WEIGHT
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfMass.GRAMS

    def __init__(self, tracker: FilamentTracker, spool: Spool) -> None:
        """Initialize."""
        super().__init__(tracker, spool, "set_remaining")
        self._attr_native_max_value = round(spool.initial * spool.grams_per_meter)

    @property
    def native_value(self) -> float:
        """Return the grams left."""
        return round(self.spool.remaining_grams)

    async def async_set_native_value(self, value: float) -> None:
        """Correct the grams left."""
        self.spool.set_remaining(value / self.spool.grams_per_meter)
        self.tracker.async_changed()
