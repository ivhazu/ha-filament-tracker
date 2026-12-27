"""Follows one printer and keeps the books of its spools."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
import logging
import math
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfLength,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import DistanceConverter

from .const import (
    ACTIVE_STATES,
    CONF_AMOUNT,
    CONF_AMOUNT_UNIT,
    CONF_COLOR,
    CONF_COUNTER_TYPE,
    CONF_DENSITY,
    CONF_DIAMETER,
    CONF_LENGTH_SENSOR,
    CONF_MATERIAL,
    CONF_REMAINING,
    CONF_STATUS_SENSOR,
    CONF_THRESHOLD,
    CONF_THRESHOLD_UNIT,
    DOMAIN,
    EVENT_LOW_FILAMENT,
    SUBENTRY_SPOOL,
    UNIT_GRAMS,
    UNIT_PERCENT,
    CounterType,
)
from .counter import UsageCounter, grams_per_meter

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
SAVE_DELAY = 30
# The source can change every second: refresh our entities far less often.
PUBLISH_INTERVAL = 60
# Without a status sensor, a lifetime counter that stands still ends the print.
IDLE_END = timedelta(minutes=30)


def length_in_meters(state: State | None) -> float | None:
    """Read a length sensor, whatever its unit."""
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
    if unit not in DistanceConverter.VALID_UNITS:
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return DistanceConverter.convert(value, unit, UnitOfLength.METERS)


class Spool:
    """A spool: its configuration plus the meters used so far."""

    def __init__(self, subentry: ConfigSubentry, saved: dict[str, Any] | None) -> None:
        """Load the spool; `saved` is None the first time it is seen."""
        data = subentry.data
        self.id = subentry.subentry_id
        self.name = subentry.title
        material: str = data[CONF_MATERIAL]
        self.material = material.upper() if material != "other" else None
        self.color: str | None = data.get(CONF_COLOR)
        self.grams_per_meter = grams_per_meter(data[CONF_DIAMETER], data[CONF_DENSITY])
        self.initial = self._to_meters(data[CONF_AMOUNT], data[CONF_AMOUNT_UNIT])
        if data[CONF_THRESHOLD_UNIT] == UNIT_PERCENT:
            self.threshold = self.initial * data[CONF_THRESHOLD] / 100
        else:
            self.threshold = self._to_meters(
                data[CONF_THRESHOLD], data[CONF_THRESHOLD_UNIT]
            )
        self.used = 0.0
        self.low_notified = False
        if saved is not None:
            self.used = saved["used"]
            self.low_notified = saved["low_notified"]
        elif (remaining := data.get(CONF_REMAINING)) is not None:
            self.set_remaining(self._to_meters(remaining, data[CONF_AMOUNT_UNIT]))

    def _to_meters(self, amount: float, unit: str) -> float:
        return amount / self.grams_per_meter if unit == UNIT_GRAMS else amount

    @property
    def remaining(self) -> float:
        """Meters left."""
        return max(0.0, self.initial - self.used)

    @property
    def remaining_grams(self) -> float:
        """Grams left."""
        return self.remaining * self.grams_per_meter

    @property
    def remaining_percent(self) -> float:
        """Percentage left."""
        return 100 * self.remaining / self.initial

    @property
    def is_low(self) -> bool:
        """Whether the spool is at or below its threshold."""
        return self.remaining <= self.threshold

    def use(self, meters: float) -> None:
        """Consume filament (negative gives it back)."""
        self.used = max(0.0, self.used + meters)

    def set_remaining(self, meters: float) -> None:
        """Correct the filament left."""
        self.used = max(0.0, self.initial - meters)


@dataclass
class PrintUsage:
    """Filament used by one print."""

    meters: float = 0.0
    grams: float | None = None
    spool: str | None = None
    finished_at: str | None = None

    def add(self, meters: float, spool: Spool | None) -> None:
        """Add usage, weighed with the spool loaded at that moment."""
        self.meters = max(0.0, self.meters + meters)
        if spool is not None:
            grams = (self.grams or 0.0) + meters * spool.grams_per_meter
            self.grams = max(0.0, grams)
            self.spool = spool.name


class FilamentTracker:
    """Runtime of a config entry (one printer)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Prepare the tracker."""
        self.hass = hass
        self.entry = entry
        self.length_sensor: str = entry.options[CONF_LENGTH_SENSOR]
        self.status_sensor: str | None = entry.options.get(CONF_STATUS_SENSOR)
        self.spools: dict[str, Spool] = {}
        self.active_id: str | None = None
        self.last_print: PrintUsage | None = None
        self._counter = UsageCounter(CounterType(entry.options[CONF_COUNTER_TYPE]))
        self._current = PrintUsage()
        self._before_reset: PrintUsage | None = None
        self._store = async_get_store(hass, entry.entry_id)
        self._listeners: list[CALLBACK_TYPE] = []
        self._unsubscribe: list[CALLBACK_TYPE] = []
        self._cancel_publish: CALLBACK_TYPE | None = None
        self._cancel_idle: CALLBACK_TYPE | None = None
        self._save_pending = False

    @property
    def active(self) -> Spool | None:
        """The loaded spool."""
        return self.spools.get(self.active_id) if self.active_id else None

    # --- lifecycle ---------------------------------------------------------

    async def async_start(self) -> None:
        """Load the books and start following the printer."""
        data = await self._store.async_load() or {}
        saved_spools = data.get("spools", {})
        for subentry in self.entry.subentries.values():
            if subentry.subentry_type == SUBENTRY_SPOOL:
                self.spools[subentry.subentry_id] = Spool(
                    subentry, saved_spools.get(subentry.subentry_id)
                )
        if data.get("active") in self.spools:
            self.active_id = data["active"]
        if last_print := data.get("last_print"):
            self.last_print = PrintUsage(**last_print)
        # Values of another sensor or kind of counter cannot be compared.
        if (
            data.get("source") == self.length_sensor
            and data.get("kind") == self._counter.kind
        ):
            for key, value in data["counter"].items():
                setattr(self._counter, key, value)
            self._current = PrintUsage(**data["current"])

        self._unsubscribe.append(
            async_track_state_change_event(
                self.hass, self.length_sensor, self._length_changed
            )
        )
        if self.status_sensor:
            self._unsubscribe.append(
                async_track_state_change_event(
                    self.hass, self.status_sensor, self._status_changed
                )
            )
        self._process(self.hass.states.get(self.length_sensor))
        self.async_changed()

    async def async_stop(self) -> None:
        """Stop and save."""
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        self._unsubscribe.clear()
        for cancel in (self._cancel_publish, self._cancel_idle):
            if cancel:
                cancel()
        self._cancel_publish = self._cancel_idle = None
        await self._store.async_save(self._data())

    @callback
    def _schedule_save(self) -> None:
        # Asking again would postpone the save, forever while a print is running.
        if not self._save_pending:
            self._save_pending = True
            self._store.async_delay_save(self._data, SAVE_DELAY)

    @callback
    def _data(self) -> dict[str, Any]:
        self._save_pending = False
        return {
            "source": self.length_sensor,
            "kind": self._counter.kind.value,
            "counter": {
                "last": self._counter.last,
                "before_drop": self._counter.before_drop,
                "dropped_at": self._counter.dropped_at,
                "counted_on_drop": self._counter.counted_on_drop,
            },
            "active": self.active_id,
            "current": asdict(self._current),
            "last_print": asdict(self.last_print) if self.last_print else None,
            "spools": {
                spool.id: {"used": spool.used, "low_notified": spool.low_notified}
                for spool in self.spools.values()
            },
        }

    # --- source sensors ----------------------------------------------------

    @callback
    def _length_changed(self, event: Event[EventStateChangedData]) -> None:
        self._process(event.data["new_state"])

    @callback
    def _process(self, state: State | None) -> None:
        if (value := length_in_meters(state)) is None:
            return
        reading = self._counter.update(value, dt_util.utcnow().timestamp())

        if reading.restored and self._before_reset is not None:
            self._current = self._before_reset
        if reading.reset:
            before = self._current
            if self._counter.kind is CounterType.PER_PRINT:
                self._finish_print()
                self._current = PrintUsage()
            self._before_reset = before
        elif reading.used:
            self._before_reset = None

        if reading.used:
            if self.active:
                self.active.use(reading.used)
            self._current.add(reading.used, self.active)
            self._restart_idle_timer()
            if self._cancel_publish is None:
                self._cancel_publish = async_call_later(
                    self.hass, PUBLISH_INTERVAL, self._publish_later
                )
        # Also without usage: the last value seen must survive a restart.
        self._schedule_save()

    @callback
    def _status_changed(self, event: Event[EventStateChangedData]) -> None:
        state = event.data["new_state"]
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return
        if state.state.lower() not in ACTIVE_STATES:
            self._finish_print()
        elif self._counter.kind is CounterType.CUMULATIVE and (
            self._current.finished_at
        ):
            self._current = PrintUsage()

    @callback
    def _finish_print(self) -> None:
        """Publish the print. Harmless if repeated: the same print is updated."""
        if self._current.meters <= 0:
            return
        if self._current.finished_at is None:
            self._current.finished_at = dt_util.utcnow().isoformat()
        self.last_print = PrintUsage(**asdict(self._current))
        self.async_changed()

    @callback
    def _restart_idle_timer(self) -> None:
        if self.status_sensor or self._counter.kind is not CounterType.CUMULATIVE:
            return
        if self._cancel_idle:
            self._cancel_idle()

        @callback
        def _idle(_now: datetime) -> None:
            self._cancel_idle = None
            self._finish_print()
            self._current = PrintUsage()

        self._cancel_idle = async_call_later(self.hass, IDLE_END, _idle)

    # --- changes -----------------------------------------------------------

    @callback
    def _publish_later(self, _now: datetime) -> None:
        self._cancel_publish = None
        self.async_changed()

    @callback
    def async_changed(self) -> None:
        """Check thresholds, save and refresh the entities."""
        if self._cancel_publish:
            self._cancel_publish()
            self._cancel_publish = None
        for spool in self.spools.values():
            if spool.is_low and not spool.low_notified:
                self._fire_low(spool)
            spool.low_notified = spool.is_low
        self._schedule_save()
        for listener in list(self._listeners):
            listener()

    @callback
    def _fire_low(self, spool: Spool) -> None:
        devices = dr.async_entries_for_config_entry(
            dr.async_get(self.hass), self.entry.entry_id
        )
        device = next((d for d in devices if (DOMAIN, spool.id) in d.identifiers), None)
        self.hass.bus.async_fire(
            EVENT_LOW_FILAMENT,
            {
                "device_id": device.id if device else None,
                "printer": self.entry.title,
                "spool": spool.name,
                "material": spool.material,
                "remaining_m": round(spool.remaining, 2),
                "remaining_g": round(spool.remaining_grams, 1),
                "remaining_percent": round(spool.remaining_percent, 1),
            },
        )

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call `listener` whenever the entities must refresh."""
        self._listeners.append(listener)

        @callback
        def _remove() -> None:
            self._listeners.remove(listener)

        return _remove

    @callback
    def async_load_spool(self, spool_id: str | None) -> None:
        """Change the loaded spool. What was used so far stays on the old one."""
        self.active_id = spool_id
        self.async_changed()


@callback
def async_get_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Storage of a config entry."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}")
