"""New spool button."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FilamentTrackerConfigEntry
from .entity import SpoolEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FilamentTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the buttons."""
    tracker = entry.runtime_data
    for spool in tracker.spools.values():
        async_add_entities(
            [NewSpoolButton(tracker, spool, "new_spool")], config_subentry_id=spool.id
        )


class NewSpoolButton(SpoolEntity, ButtonEntity):
    """Replace the spool with a full one of the same kind."""

    async def async_press(self) -> None:
        """Clear the usage."""
        self.spool.used = 0.0
        self.tracker.async_changed()
