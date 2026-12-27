"""Config, options and spool flows."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import ATTR_STATE_CLASS, SensorStateClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    selector,
)
from homeassistant.util.unit_conversion import DistanceConverter
import voluptuous as vol

from .const import (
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
    DEFAULT_AMOUNT,
    DEFAULT_DIAMETER,
    DEFAULT_THRESHOLD,
    DENSITIES,
    DOMAIN,
    OPTION_NONE,
    SUBENTRY_SPOOL,
    UNIT_GRAMS,
    UNIT_METERS,
    UNIT_PERCENT,
    CounterType,
)

KNOWN_LENGTH_SUFFIX = "_used_material_length"
KNOWN_STATUS_SUFFIX = "_print_status"

LENGTH_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["sensor", "input_number"])
)
STATUS_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["sensor", "binary_sensor"])
)
COUNTER_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[kind.value for kind in CounterType], translation_key="counter_type"
    )
)


def _find_length_sensor(hass: HomeAssistant) -> str | None:
    """Look for a sensor of ha_creality_ws."""
    return next(
        (
            entity_id
            for entity_id in sorted(hass.states.async_entity_ids("sensor"))
            if entity_id.endswith(KNOWN_LENGTH_SUFFIX)
        ),
        None,
    )


def _find_status_sensor(hass: HomeAssistant, length_sensor: str) -> str | None:
    """Look for the status sensor next to a ha_creality_ws length sensor."""
    if not length_sensor.endswith(KNOWN_LENGTH_SUFFIX):
        return None
    status = length_sensor.removesuffix(KNOWN_LENGTH_SUFFIX) + KNOWN_STATUS_SUFFIX
    return status if hass.states.get(status) else None


def _guess_counter_type(hass: HomeAssistant, length_sensor: str) -> str:
    state = hass.states.get(length_sensor)
    if state and state.attributes.get(ATTR_STATE_CLASS) in (
        SensorStateClass.TOTAL,
        SensorStateClass.TOTAL_INCREASING,
    ):
        return CounterType.CUMULATIVE.value
    return CounterType.PER_PRINT.value


def _guess_name(hass: HomeAssistant, length_sensor: str) -> str:
    entity = er.async_get(hass).async_get(length_sensor)
    if entity and entity.device_id:
        device = dr.async_get(hass).async_get(entity.device_id)
        if device and (name := device.name_by_user or device.name):
            return name
    state = hass.states.get(length_sensor)
    return state.name if state else length_sensor


def _length_error(hass: HomeAssistant, length_sensor: str) -> dict[str, str]:
    """A sensor that is offline has no unit, and is refused as well."""
    state = hass.states.get(length_sensor)
    if (
        state is None
        or state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        not in DistanceConverter.VALID_UNITS
    ):
        return {CONF_LENGTH_SENSOR: "not_a_length"}
    return {}


class FilamentTrackerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a printer."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._length_sensor = ""

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return FilamentTrackerOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Spools are subentries."""
        return {SUBENTRY_SPOOL: SpoolFlow}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the length sensor."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._length_sensor = user_input[CONF_LENGTH_SENSOR]
            self._async_abort_entries_match({CONF_LENGTH_SENSOR: self._length_sensor})
            errors = _length_error(self.hass, self._length_sensor)
            if not errors:
                return await self.async_step_printer()
        suggested = self._length_sensor or _find_length_sensor(self.hass)
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_LENGTH_SENSOR, description={"suggested_value": suggested}
                    ): LENGTH_SELECTOR
                }
            ),
            errors=errors,
        )

    async def async_step_printer(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Name, status sensor and kind of counter."""
        if user_input is not None:
            name = user_input.pop(CONF_NAME)
            return self.async_create_entry(
                title=name,
                data={},
                options={CONF_LENGTH_SENSOR: self._length_sensor, **user_input},
            )
        sensor = self._length_sensor
        return self.async_show_form(
            step_id="printer",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_NAME, default=_guess_name(self.hass, sensor)
                    ): selector.TextSelector(),
                    vol.Required(
                        CONF_COUNTER_TYPE,
                        default=_guess_counter_type(self.hass, sensor),
                    ): COUNTER_SELECTOR,
                    vol.Optional(
                        CONF_STATUS_SENSOR,
                        description={
                            "suggested_value": _find_status_sensor(self.hass, sensor)
                        },
                    ): STATUS_SELECTOR,
                }
            ),
        )


class FilamentTrackerOptionsFlow(OptionsFlow):
    """Change the source sensors."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the options."""
        errors: dict[str, str] = {}
        options = self.config_entry.options
        if user_input is not None:
            sensor = user_input[CONF_LENGTH_SENSOR]
            # An unchanged sensor may just be offline.
            if sensor != options[CONF_LENGTH_SENSOR]:
                self._async_abort_entries_match({CONF_LENGTH_SENSOR: sensor})
                errors = _length_error(self.hass, sensor)
            if not errors:
                return self.async_create_entry(data=user_input)
            options = user_input
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_LENGTH_SENSOR, default=options[CONF_LENGTH_SENSOR]
                    ): LENGTH_SELECTOR,
                    vol.Required(
                        CONF_COUNTER_TYPE, default=options[CONF_COUNTER_TYPE]
                    ): COUNTER_SELECTOR,
                    vol.Optional(
                        CONF_STATUS_SENSOR,
                        description={
                            "suggested_value": options.get(CONF_STATUS_SENSOR)
                        },
                    ): STATUS_SELECTOR,
                }
            ),
            errors=errors,
        )


def _number(
    unit: str | None = None, *, minimum: float = 0, step: float | str = "any"
) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(
        min=minimum, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def _units(*units: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=list(units), mode=selector.SelectSelectorMode.DROPDOWN
        )
    )


def _spool_schema(values: dict[str, Any], *, new: bool) -> vol.Schema:
    fields: dict[Any, Any] = {
        vol.Required(
            CONF_NAME, default=values.get(CONF_NAME, vol.UNDEFINED)
        ): selector.TextSelector(),
        vol.Required(
            CONF_MATERIAL, default=values.get(CONF_MATERIAL, "pla")
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=list(DENSITIES),
                translation_key="material",
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Optional(
            CONF_COLOR, description={"suggested_value": values.get(CONF_COLOR)}
        ): selector.TextSelector(),
        vol.Required(
            CONF_AMOUNT, default=values.get(CONF_AMOUNT, DEFAULT_AMOUNT)
        ): _number(),
        vol.Required(
            CONF_AMOUNT_UNIT, default=values.get(CONF_AMOUNT_UNIT, UNIT_GRAMS)
        ): _units(UNIT_GRAMS, UNIT_METERS),
    }
    if new:
        fields[
            vol.Optional(
                CONF_REMAINING,
                description={"suggested_value": values.get(CONF_REMAINING)},
            )
        ] = _number()
    fields |= {
        vol.Required(
            CONF_THRESHOLD, default=values.get(CONF_THRESHOLD, DEFAULT_THRESHOLD)
        ): _number(),
        vol.Required(
            CONF_THRESHOLD_UNIT, default=values.get(CONF_THRESHOLD_UNIT, UNIT_PERCENT)
        ): _units(UNIT_PERCENT, UNIT_GRAMS, UNIT_METERS),
        vol.Required(
            CONF_DIAMETER, default=values.get(CONF_DIAMETER, DEFAULT_DIAMETER)
        ): _number("mm"),
        vol.Optional(
            CONF_DENSITY, description={"suggested_value": values.get(CONF_DENSITY)}
        ): _number("g/cm³"),
    }
    return vol.Schema(fields)


class SpoolFlow(ConfigSubentryFlow):
    """Add or edit a spool."""

    def _validate(self, data: dict[str, Any], own_id: str | None) -> dict[str, str]:
        errors: dict[str, str] = {}
        name = data[CONF_NAME] = data[CONF_NAME].strip()
        taken = {
            subentry.title.casefold()
            for subentry in self._get_entry().subentries.values()
            if subentry.subentry_id != own_id
        }
        if not name or name.casefold() in taken | {OPTION_NONE}:
            errors[CONF_NAME] = "name_not_available"
        for key in (CONF_AMOUNT, CONF_DIAMETER, CONF_DENSITY):
            if key in data and data[key] <= 0:
                errors[key] = "must_be_positive"
        if data.get(CONF_REMAINING, 0) > data[CONF_AMOUNT]:
            errors[CONF_REMAINING] = "more_than_full"
        return errors

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add a spool."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._validate(user_input, None)
            if not errors:
                data = dict(user_input)
                data.setdefault(CONF_DENSITY, DENSITIES[data[CONF_MATERIAL]])
                return self.async_create_entry(title=data.pop(CONF_NAME), data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=_spool_schema(user_input or {}, new=True),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Edit a spool. The usage so far is kept."""
        errors: dict[str, str] = {}
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            errors = self._validate(user_input, subentry.subentry_id)
            if not errors:
                data = dict(user_input)
                data.setdefault(CONF_DENSITY, DENSITIES[data[CONF_MATERIAL]])
                return self.async_update_and_abort(
                    self._get_entry(),
                    subentry,
                    title=data.pop(CONF_NAME),
                    data=data,
                )
        values = user_input or {CONF_NAME: subentry.title, **subentry.data}
        # A default density must follow the material when that is changed.
        if user_input is None and values[CONF_DENSITY] == DENSITIES.get(
            values[CONF_MATERIAL]
        ):
            values.pop(CONF_DENSITY)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_spool_schema(values, new=False),
            errors=errors,
        )
