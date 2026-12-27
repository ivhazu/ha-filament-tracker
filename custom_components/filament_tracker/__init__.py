"""Filament Tracker: filament usage of 3D printers, spool by spool."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID, Platform
from homeassistant.core import Event, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.entity_registry import EventEntityRegistryUpdatedData
from homeassistant.helpers.event import async_track_entity_registry_updated_event
from homeassistant.helpers.typing import ConfigType
import voluptuous as vol

from .const import (
    ATTR_LENGTH,
    ATTR_WEIGHT,
    CONF_LENGTH_SENSOR,
    CONF_STATUS_SENSOR,
    DOMAIN,
    SERVICE_ADD_USAGE,
    SERVICE_SET_REMAINING,
)
from .tracker import FilamentTracker, Spool, async_get_store

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_AMOUNT = vol.All(vol.Coerce(float), vol.Range(min=0))
SERVICE_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Required(ATTR_DEVICE_ID): cv.string,
            vol.Exclusive(ATTR_LENGTH, "amount"): _AMOUNT,
            vol.Exclusive(ATTR_WEIGHT, "amount"): _AMOUNT,
        }
    ),
    cv.has_at_least_one_key(ATTR_LENGTH, ATTR_WEIGHT),
)

type FilamentTrackerConfigEntry = ConfigEntry[FilamentTracker]


def _find_spool(hass: HomeAssistant, device_id: str) -> tuple[FilamentTracker, Spool]:
    device = dr.async_get(hass).async_get(device_id)
    if device is not None:
        ids = {item[1] for item in device.identifiers if item[0] == DOMAIN}
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is not ConfigEntryState.LOADED:
                continue
            for spool in entry.runtime_data.spools.values():
                if spool.id in ids:
                    return entry.runtime_data, spool
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="not_a_spool"
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""

    @callback
    def _handle(call: ServiceCall) -> None:
        tracker, spool = _find_spool(hass, call.data[ATTR_DEVICE_ID])
        if (meters := call.data.get(ATTR_LENGTH)) is None:
            meters = call.data[ATTR_WEIGHT] / spool.grams_per_meter
        if call.service == SERVICE_ADD_USAGE:
            spool.use(meters)
        else:
            spool.set_remaining(meters)
        tracker.async_changed()

    for service in (SERVICE_ADD_USAGE, SERVICE_SET_REMAINING):
        hass.services.async_register(DOMAIN, service, _handle, SERVICE_SCHEMA)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: FilamentTrackerConfigEntry
) -> bool:
    """Set up a printer."""
    tracker = FilamentTracker(hass, entry)
    entry.runtime_data = tracker
    await tracker.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def _source_renamed(event: Event[EventEntityRegistryUpdatedData]) -> None:
        """Follow the source sensors when their entity ID changes."""
        data = event.data
        if data["action"] != "update" or "old_entity_id" not in data:
            return
        options = {
            key: data["entity_id"]
            if key in (CONF_LENGTH_SENSOR, CONF_STATUS_SENSOR)
            and value == data["old_entity_id"]
            else value
            for key, value in entry.options.items()
        }
        hass.config_entries.async_update_entry(entry, options=options)

    entry.async_on_unload(
        async_track_entity_registry_updated_event(
            hass,
            [s for s in (tracker.length_sensor, tracker.status_sensor) if s],
            _source_renamed,
        )
    )
    # Also called when a spool is added, edited or removed.
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: FilamentTrackerConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: FilamentTrackerConfigEntry
) -> bool:
    """Unload a printer."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(
    hass: HomeAssistant, entry: FilamentTrackerConfigEntry
) -> None:
    """Delete the stored usage."""
    await async_get_store(hass, entry.entry_id).async_remove()
