"""Tests of the integration inside Home Assistant."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.filament_tracker.const import DOMAIN, EVENT_LOW_FILAMENT

LENGTH = "sensor.ke_used_material_length"
STATUS = "sensor.ke_print_status"
SELECT = "select.ke_loaded_spool"
G_PER_M = 2.98256


def spool(name: str, **data: Any) -> ConfigSubentryData:
    return ConfigSubentryData(
        subentry_type="spool",
        title=name,
        unique_id=None,
        data={
            "material": "pla",
            "diameter": 1.75,
            "density": 1.24,
            "amount": 100,
            "amount_unit": "m",
            "threshold": 10,
            "threshold_unit": "%",
            **data,
        },
    )


def set_length(hass: HomeAssistant, value: float | str, unit: str = "cm") -> None:
    attributes = {} if value == "unavailable" else {"unit_of_measurement": unit}
    hass.states.async_set(LENGTH, str(value), attributes)


async def setup(
    hass: HomeAssistant,
    *spools: ConfigSubentryData,
    kind: str = "per_print",
    status: bool = True,
    load: str | None = "Black",
) -> MockConfigEntry:
    options = {"length_sensor": LENGTH, "counter_type": kind}
    if status:
        options["status_sensor"] = STATUS
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="KE",
        options=options,
        subentries_data=spools or (spool("Black"), spool("White")),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    if load:
        await select(hass, load)
    return entry


async def select(hass: HomeAssistant, option: str) -> None:
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": SELECT, "option": option},
        blocking=True,
    )


async def refresh(hass: HomeAssistant) -> None:
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()


def value(hass: HomeAssistant, entity_id: str) -> float:
    return float(hass.states.get(entity_id).state)


async def test_print(hass: HomeAssistant) -> None:
    """The real print of 27 December 2026: 225.3 cm, zeroed after the end."""
    set_length(hass, 0.0)
    hass.states.async_set(STATUS, "printing")
    await setup(hass)
    for length in (1.5, 4.5, 100, 225.3):
        set_length(hass, length)
        await hass.async_block_till_done()
    assert value(hass, "sensor.black_used_length") == 0  # not refreshed yet
    hass.states.async_set(STATUS, "completed")
    await hass.async_block_till_done()
    assert value(hass, "sensor.black_used_length") == 2.253
    assert value(hass, "sensor.black_remaining_length") == 97.747
    assert value(hass, "sensor.black_remaining") == 97.7
    assert value(hass, "sensor.white_used_length") == 0
    assert value(hass, "sensor.ke_last_print_length") == 2.253
    assert value(hass, "sensor.ke_last_print_weight") == 6.72
    state = hass.states.get("sensor.ke_last_print_length")
    assert state.attributes["spool"] == "Black"
    finished_at = state.attributes["finished_at"]

    set_length(hass, 0.0)
    await refresh(hass)
    assert value(hass, "sensor.black_used_length") == 2.253
    state = hass.states.get("sensor.ke_last_print_length")
    assert state.state == "2.253"
    assert state.attributes["finished_at"] == finished_at


async def test_switched_off_before_zero(hass: HomeAssistant) -> None:
    """26 December 2026: 78.1 cm, unavailable, 0.0 the day after."""
    set_length(hass, 0.0)
    await setup(hass, status=False)
    for length in (50, 78.1, "unavailable", 0.0, 1.5, 4.5):
        set_length(hass, length)
        await hass.async_block_till_done()
    assert value(hass, "sensor.ke_last_print_length") == 0.781
    await refresh(hass)
    assert value(hass, "sensor.black_used_length") == 0.826


async def test_restart_during_print(hass: HomeAssistant) -> None:
    """Usage while Home Assistant is down is counted, and only once."""
    set_length(hass, 0.0)
    entry = await setup(hass)
    set_length(hass, 100)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    set_length(hass, "unavailable")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(SELECT).state == "Black"
    assert value(hass, "sensor.black_used_length") == 1
    set_length(hass, 150)
    await hass.async_block_till_done()
    hass.states.async_set(STATUS, "stopped")
    await hass.async_block_till_done()
    assert value(hass, "sensor.black_used_length") == 1.5
    assert value(hass, "sensor.ke_last_print_length") == 1.5


async def test_saved_during_a_print(hass: HomeAssistant, hass_storage) -> None:
    """Continuous updates must not keep postponing the save."""
    set_length(hass, 0.0)
    entry = await setup(hass)
    set_length(hass, 100)
    await refresh(hass)
    stored = hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]
    assert stored["counter"]["last"] == 1
    assert [s["used"] for s in stored["spools"].values()] == [1, 0]


async def test_swap_during_print(hass: HomeAssistant) -> None:
    set_length(hass, 0.0)
    await setup(hass)
    set_length(hass, 100)
    await hass.async_block_till_done()
    await select(hass, "White")
    set_length(hass, 130)
    await refresh(hass)
    assert value(hass, "sensor.black_used_length") == 1
    assert value(hass, "sensor.white_used_length") == 0.3


async def test_no_spool_loaded(hass: HomeAssistant) -> None:
    set_length(hass, 0.0)
    await setup(hass, load=None)
    assert hass.states.get(SELECT).state == "none"
    set_length(hass, 100)
    await hass.async_block_till_done()
    hass.states.async_set(STATUS, "completed")
    await hass.async_block_till_done()
    assert value(hass, "sensor.ke_last_print_length") == 1
    assert hass.states.get("sensor.ke_last_print_weight").state == "unknown"
    assert value(hass, "sensor.black_used_length") == 0


@pytest.mark.parametrize(("unit", "expected"), [("mm", 1), ("cm", 10), ("m", 1000)])
async def test_units(hass: HomeAssistant, unit: str, expected: float) -> None:
    set_length(hass, 0, unit)
    await setup(hass, spool("Black", amount=5000))
    set_length(hass, 1000, unit)
    await refresh(hass)
    assert value(hass, "sensor.black_used_length") == expected


async def test_cumulative_prints(hass: HomeAssistant) -> None:
    set_length(hass, 5000, "m")
    hass.states.async_set(STATUS, "idle")
    await setup(hass, kind="cumulative")
    for start, end in ((5000, 5003), (5003, 5004)):
        hass.states.async_set(STATUS, "printing")
        await hass.async_block_till_done()
        set_length(hass, end, "m")
        await hass.async_block_till_done()
        hass.states.async_set(STATUS, "completed")
        await hass.async_block_till_done()
        assert value(hass, "sensor.ke_last_print_length") == end - start
    assert value(hass, "sensor.black_used_length") == 4


async def test_cumulative_without_status(hass: HomeAssistant) -> None:
    set_length(hass, 5000, "m")
    await setup(hass, kind="cumulative", status=False)
    set_length(hass, 5003, "m")
    await refresh(hass)
    assert hass.states.get("sensor.ke_last_print_length").state == "unknown"
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=31))
    await hass.async_block_till_done()
    assert value(hass, "sensor.ke_last_print_length") == 3


async def test_low_event_once(hass: HomeAssistant) -> None:
    events = async_capture_events(hass, EVENT_LOW_FILAMENT)
    set_length(hass, 0, "m")
    entry = await setup(hass)
    set_length(hass, 89, "m")
    await refresh(hass)
    assert not events
    assert hass.states.get("binary_sensor.black_low_filament").state == "off"
    set_length(hass, 91, "m")
    await refresh(hass)
    set_length(hass, 92, "m")
    await refresh(hass)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(events) == 1
    assert events[0].data["spool"] == "Black"
    assert events[0].data["remaining_m"] == 9
    assert events[0].data["device_id"]
    assert hass.states.get("binary_sensor.black_low_filament").state == "on"

    await hass.services.async_call(
        "button", "press", {"entity_id": "button.black_new_spool"}, blocking=True
    )
    assert value(hass, "sensor.black_used_length") == 0
    assert hass.states.get("binary_sensor.black_low_filament").state == "off"


async def test_corrections(hass: HomeAssistant) -> None:
    set_length(hass, 0)
    entry = await setup(hass)
    spool_id = next(iter(entry.subentries))
    devices = {
        identifier[1]: device
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        for identifier in device.identifiers
    }
    device = devices[spool_id]

    async def call(service: str, **data: Any) -> None:
        await hass.services.async_call(DOMAIN, service, data, blocking=True)

    await call("add_usage", device_id=device.id, length=5)
    await call("add_usage", device_id=device.id, weight=5 * G_PER_M)
    assert value(hass, "sensor.black_used_length") == pytest.approx(10, abs=0.01)
    await call("set_remaining", device_id=device.id, length=40)
    assert value(hass, "sensor.black_remaining_length") == 40
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.black_correct_remaining_weight", "value": 149},
        blocking=True,
    )
    assert value(hass, "sensor.black_remaining_weight") == 149
    printer = devices[entry.entry_id]
    with pytest.raises(ServiceValidationError):
        await call("add_usage", device_id=printer.id, length=5)


async def test_config_flow(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.temperature", "20", {"unit_of_measurement": "°C"})
    set_length(hass, 0)
    hass.states.async_set(STATUS, "idle")
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    key = next(iter(result["data_schema"].schema))
    assert key.description["suggested_value"] == LENGTH
    result = await flow.async_configure(
        result["flow_id"], {"length_sensor": "sensor.temperature"}
    )
    assert result["errors"] == {"length_sensor": "not_a_length"}
    result = await flow.async_configure(result["flow_id"], {"length_sensor": LENGTH})
    assert result["step_id"] == "printer"
    status = next(k for k in result["data_schema"].schema if k == "status_sensor")
    assert status.description["suggested_value"] == STATUS
    result = await flow.async_configure(
        result["flow_id"], {"name": "KE", "status_sensor": STATUS}
    )
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert result["options"] == {
        "length_sensor": LENGTH,
        "status_sensor": STATUS,
        "counter_type": "per_print",
    }
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(result["flow_id"], {"length_sensor": LENGTH})
    assert result["reason"] == "already_configured"


async def test_options_flow(hass: HomeAssistant) -> None:
    set_length(hass, 100)
    entry = await setup(hass)
    hass.states.async_set("sensor.other", "50", {"unit_of_measurement": "m"})
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(
        result["flow_id"],
        {"length_sensor": "sensor.other", "counter_type": "cumulative"},
    )
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert "status_sensor" not in entry.options
    # The value of another sensor is a starting point, not usage.
    assert value(hass, "sensor.black_used_length") == 0


async def test_spool_flow(hass: HomeAssistant) -> None:
    set_length(hass, 0)
    entry = await setup(hass)
    flow = hass.config_entries.subentries
    result = await flow.async_init(
        (entry.entry_id, "spool"), context={"source": "user"}
    )
    form = {
        "name": "black",
        "material": "petg",
        "amount": 1000,
        "amount_unit": "g",
        "remaining": 1200,
        "threshold": 50,
        "threshold_unit": "g",
        "diameter": 1.75,
    }
    result = await flow.async_configure(result["flow_id"], form)
    assert result["errors"] == {
        "name": "name_not_available",
        "remaining": "more_than_full",
    }
    result = await flow.async_configure(
        result["flow_id"], form | {"name": "Red", "remaining": 400}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert value(hass, "sensor.red_remaining_weight") == 400
    assert "Red" in hass.states.get(SELECT).attributes["options"]
    assert hass.states.get(SELECT).state == "Black"

    red = next(s for s in entry.subentries.values() if s.title == "Red")
    assert red.data["density"] == 1.27
    result = await entry.start_subentry_reconfigure_flow(hass, red.subentry_id)
    del form["remaining"]
    result = await flow.async_configure(
        result["flow_id"], form | {"name": "Dark red", "material": "pla"}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    red = entry.subentries[red.subentry_id]
    assert (red.title, red.data["density"]) == ("Dark red", 1.24)

    await select(hass, "Dark red")
    hass.config_entries.async_remove_subentry(entry, red.subentry_id)
    await hass.async_block_till_done()
    assert hass.states.get(SELECT).state == "none"
    assert hass.states.get("sensor.red_remaining_weight") is None


async def test_source_renamed(hass: HomeAssistant) -> None:
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor", "test", "1", suggested_object_id="ke_used_material_length"
    )
    set_length(hass, 0)
    entry = await setup(hass)
    registry.async_update_entity(LENGTH, new_entity_id="sensor.renamed")
    await hass.async_block_till_done()
    assert entry.options["length_sensor"] == "sensor.renamed"


async def test_remove(hass: HomeAssistant, hass_storage) -> None:
    set_length(hass, 0)
    entry = await setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert f"{DOMAIN}.{entry.entry_id}" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    assert f"{DOMAIN}.{entry.entry_id}" not in hass_storage
