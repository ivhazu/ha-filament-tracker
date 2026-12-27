"""Loaded spool."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FilamentTrackerConfigEntry
from .const import OPTION_NONE
from .entity import PrinterEntity
from .tracker import FilamentTracker


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FilamentTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the select."""
    async_add_entities([LoadedSpoolSelect(entry.runtime_data)])


class LoadedSpoolSelect(PrinterEntity, SelectEntity):
    """The spool on the printer: usage goes there."""

    def __init__(self, tracker: FilamentTracker) -> None:
        """Initialize."""
        super().__init__(tracker, "loaded_spool")
        self._attr_options = [
            OPTION_NONE,
            *(spool.name for spool in tracker.spools.values()),
        ]

    @property
    def current_option(self) -> str:
        """Return the loaded spool."""
        return self.tracker.active.name if self.tracker.active else OPTION_NONE

    async def async_select_option(self, option: str) -> None:
        """Load another spool."""
        self.tracker.async_load_spool(
            next((s.id for s in self.tracker.spools.values() if s.name == option), None)
        )
