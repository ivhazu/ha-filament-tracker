"""Base entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .tracker import FilamentTracker, Spool


class TrackerEntity(Entity):
    """Entity refreshed by the tracker."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, tracker: FilamentTracker, key: str) -> None:
        """Initialize."""
        self.tracker = tracker
        self._attr_translation_key = key

    async def async_added_to_hass(self) -> None:
        """Follow the tracker."""
        self.async_on_remove(self.tracker.async_add_listener(self.async_write_ha_state))


class PrinterEntity(TrackerEntity):
    """Entity of the printer."""

    def __init__(self, tracker: FilamentTracker, key: str) -> None:
        """Initialize."""
        super().__init__(tracker, key)
        entry = tracker.entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Filament Tracker",
            entry_type=DeviceEntryType.SERVICE,
        )


class SpoolEntity(TrackerEntity):
    """Entity of a spool."""

    def __init__(self, tracker: FilamentTracker, spool: Spool, key: str) -> None:
        """Initialize."""
        super().__init__(tracker, key)
        self.spool = spool
        self._attr_unique_id = f"{spool.id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, spool.id)},
            name=spool.name,
            manufacturer="Filament Tracker",
            model=" ".join(filter(None, (spool.material, spool.color))),
            entry_type=DeviceEntryType.SERVICE,
        )
