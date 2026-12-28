"""Configuration de Frigo Guard depuis l'interface."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector
import voluptuous as vol

from .const import (
    CONF_BATTERY,
    CONF_BATTERY_MIN,
    CONF_CRITICAL,
    CONF_DAILY_ENERGY,
    CONF_DAILY_ENERGY_HOUR,
    CONF_DAILY_ENERGY_MIN,
    CONF_DANGER,
    CONF_DELAY,
    CONF_DOOR,
    CONF_DOOR_DELAY,
    CONF_HUMIDITY,
    CONF_HUMIDITY_MAX,
    CONF_KIND,
    CONF_PAUSE,
    CONF_POWER,
    CONF_SENSOR,
    CONF_SILENT,
    CONF_WARN,
    DEFAULT_BATTERY_MIN,
    DEFAULT_CRITICAL,
    DEFAULT_DAILY_ENERGY_HOUR,
    DEFAULT_DAILY_ENERGY_MIN,
    DEFAULT_DELAY,
    DEFAULT_DOOR_DELAY,
    DEFAULT_HUMIDITY_MAX,
    DEFAULT_PAUSE,
    DEFAULT_SILENT,
    DEFAULT_THRESHOLDS,
    DOMAIN,
    KIND_FREEZER,
    KIND_FRIDGE,
)


def _number(low: float, high: float, step: float, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=low,
            max=high,
            step=step,
            unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _source_fields() -> dict[vol.Marker, Any]:
    return {
        vol.Required(CONF_SENSOR): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", device_class="temperature")
        ),
        vol.Optional(CONF_DOOR): selector.EntitySelector(
            selector.EntitySelectorConfig(
                domain="binary_sensor", device_class=["door", "opening", "window", "garage_door"]
            )
        ),
        vol.Optional(CONF_HUMIDITY): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", device_class="humidity")
        ),
        vol.Optional(CONF_BATTERY): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["sensor", "binary_sensor"])
        ),
        vol.Optional(CONF_POWER): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", device_class="power")
        ),
        vol.Optional(CONF_DAILY_ENERGY): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", device_class="energy")
        ),
    }


def _threshold_fields() -> dict[vol.Marker, Any]:
    return {
        vol.Required(CONF_WARN): _number(-40, 20, 0.5, "°C"),
        vol.Required(CONF_DANGER): _number(-40, 25, 0.5, "°C"),
        vol.Required(CONF_DELAY): _number(0, 240, 1, "min"),
        vol.Required(CONF_CRITICAL): _number(0.5, 24, 0.5, "h"),
        vol.Required(CONF_SILENT): _number(1, 48, 1, "h"),
        vol.Required(CONF_DOOR_DELAY): _number(1, 60, 1, "min"),
        vol.Required(CONF_PAUSE): _number(10, 480, 5, "min"),
        vol.Required(CONF_HUMIDITY_MAX): _number(40, 100, 1, "%"),
        vol.Required(CONF_BATTERY_MIN): _number(1, 90, 1, "%"),
        vol.Required(CONF_DAILY_ENERGY_MIN): _number(0, 10, 0.05, "kWh"),
        vol.Required(CONF_DAILY_ENERGY_HOUR): _number(1, 23, 1, "h"),
    }


NEW_DEFAULTS = {
    CONF_PAUSE: DEFAULT_PAUSE,
    CONF_HUMIDITY_MAX: DEFAULT_HUMIDITY_MAX,
    CONF_BATTERY_MIN: DEFAULT_BATTERY_MIN,
    CONF_DAILY_ENERGY_MIN: DEFAULT_DAILY_ENERGY_MIN,
    CONF_DAILY_ENERGY_HOUR: DEFAULT_DAILY_ENERGY_HOUR,
}


def _errors(user_input: dict[str, Any]) -> dict[str, str]:
    if user_input[CONF_DANGER] <= user_input[CONF_WARN]:
        return {CONF_DANGER: "danger_below_warn"}
    if user_input[CONF_CRITICAL] * 60 < user_input[CONF_DELAY]:
        return {CONF_CRITICAL: "critical_below_delay"}
    return {}


class FrigoGuardConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ajout d'un appareil : la source, puis les seuils."""

    VERSION = 1

    def __init__(self) -> None:
        self._source: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Nom, type d'appareil et capteurs."""
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_SENSOR])
            self._abort_if_unique_id_configured()
            self._source = user_input
            return await self.async_step_thresholds()
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default="Frigo"): selector.TextSelector(),
                vol.Required(CONF_KIND, default=KIND_FRIDGE): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[KIND_FRIDGE, KIND_FREEZER], translation_key="kind"
                    )
                ),
                **_source_fields(),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_thresholds(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Seuils et délais, préremplis selon le type d'appareil."""
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := _errors(user_input)):
            options = {**self._source, **user_input}
            return self.async_create_entry(title=options.pop(CONF_NAME), data={}, options=options)
        warn, danger = DEFAULT_THRESHOLDS[self._source[CONF_KIND]]
        defaults = {
            CONF_WARN: warn,
            CONF_DANGER: danger,
            CONF_DELAY: DEFAULT_DELAY,
            CONF_CRITICAL: DEFAULT_CRITICAL,
            CONF_SILENT: DEFAULT_SILENT,
            CONF_DOOR_DELAY: DEFAULT_DOOR_DELAY,
            **NEW_DEFAULTS,
        }
        return self.async_show_form(
            step_id="thresholds",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(_threshold_fields()), user_input or defaults
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> FrigoGuardOptionsFlow:
        """Réglages modifiables après l'ajout."""
        return FrigoGuardOptionsFlow()


class FrigoGuardOptionsFlow(OptionsFlow):
    """Modification des capteurs et des seuils."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Un seul écran avec tous les réglages."""
        errors: dict[str, str] = {}
        current = self.config_entry.options
        if user_input is not None and not (errors := _errors(user_input)):
            return self.async_create_entry(data={CONF_KIND: current[CONF_KIND], **user_input})
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({**_source_fields(), **_threshold_fields()}),
                user_input or {**NEW_DEFAULTS, **current},
            ),
            errors=errors,
        )
