"""Relie le modèle de froid aux entités de Home Assistant."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import math
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter, PowerConverter, TemperatureConverter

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
    DEFAULT_DAILY_ENERGY_HOUR,
    DEFAULT_DAILY_ENERGY_MIN,
    DEFAULT_HUMIDITY_MAX,
    DEFAULT_PAUSE,
    DOMAIN,
    TOO_COLD_AVERAGE,
)
from .model import ColdModel, DailyEnergyTracker, Settings
from .sources import Battery, chosen_battery, find_battery, find_humidity

TICK = timedelta(minutes=1)
SAVE_INTERVAL = timedelta(minutes=15)
HUMIDITY_DELAY = timedelta(hours=1)


def store_for(hass: HomeAssistant, entry_id: str) -> Store[dict]:
    """Fichier où l'épisode en cours est gardé."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


def _number(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


class FrigoMonitor:
    """Surveille un appareil et prévient ses entités à chaque changement."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        options = entry.options
        self.kind: str = options[CONF_KIND]
        self.sensor: str = options[CONF_SENSOR]
        self.door: str | None = options.get(CONF_DOOR)
        self.door_delay = timedelta(minutes=options[CONF_DOOR_DELAY])
        self.pause_time = timedelta(minutes=options.get(CONF_PAUSE, DEFAULT_PAUSE))
        self.humidity_max: float = options.get(CONF_HUMIDITY_MAX, DEFAULT_HUMIDITY_MAX)
        self.battery_min: float = options.get(CONF_BATTERY_MIN, DEFAULT_BATTERY_MIN)
        self.power_sensor: str | None = options.get(CONF_POWER)
        self.daily_energy_sensor: str | None = options.get(CONF_DAILY_ENERGY)
        self.daily_energy_min: float = options.get(CONF_DAILY_ENERGY_MIN, DEFAULT_DAILY_ENERGY_MIN)
        self.daily_energy_check_hour: int = int(
            options.get(CONF_DAILY_ENERGY_HOUR, DEFAULT_DAILY_ENERGY_HOUR)
        )
        self.energy_tracker = DailyEnergyTracker(
            minimum=self.daily_energy_min,
            check_hour=self.daily_energy_check_hour,
        )
        self.humidity_sensor = options.get(CONF_HUMIDITY) or find_humidity(hass, self.sensor)
        self.battery: Battery | None = (
            chosen_battery(hass, options[CONF_BATTERY])
            if options.get(CONF_BATTERY)
            else find_battery(hass, self.sensor)
        )
        self.door_battery = find_battery(hass, self.door) if self.door else None
        self.model = ColdModel(
            Settings(
                warn=options[CONF_WARN],
                danger=options[CONF_DANGER],
                delay=timedelta(minutes=options[CONF_DELAY]),
                critical=timedelta(hours=options[CONF_CRITICAL]),
                silent=timedelta(hours=options[CONF_SILENT]),
                too_cold=TOO_COLD_AVERAGE[self.kind],
            )
        )
        self.last_report: datetime | None = None
        self.humid_since: datetime | None = None
        self.door_count = 0
        self._door_day = dt_util.now().date().isoformat()
        self._store = store_for(hass, entry.entry_id)
        self._saved: dict | None = None
        self._saved_at = dt_util.utcnow()
        self._listeners: list[Callable[[], None]] = []
        self.unique_ids: set[str] = set()

    async def async_start(self) -> None:
        """Reprend l'épisode enregistré et démarre la surveillance."""
        if data := await self._store.async_load():
            self.model.load(data)
            self.model.history.hours = data.get("history", {})
            if data.get("door_day") == self._door_day:
                self.door_count = data.get("door_count", 0)
            self.energy_tracker.load(data.get("daily_energy"))
        self.refresh()
        others = [battery.entity_id for battery in self.batteries.values()]
        watched = {
            self.sensor,
            self.door,
            self.humidity_sensor,
            self.power_sensor,
            self.daily_energy_sensor,
            *others,
        } - {None}
        self.entry.async_on_unload(
            async_track_state_change_event(self.hass, watched, self._on_change)
        )
        self.entry.async_on_unload(async_track_time_interval(self.hass, self._on_tick, TICK))

    async def async_stop(self) -> None:
        """Enregistre tout avant un arrêt ou un rechargement."""
        await self._store.async_save(self._dump())

    @callback
    def async_listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Abonne une entité ; renvoie la fonction de désabonnement."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if (
            event.data["entity_id"] == self.door
            and old is not None
            and new is not None
            and (old.state, new.state) == (STATE_OFF, STATE_ON)
        ):
            self._roll_day()
            self.door_count += 1
        self.refresh()

    @callback
    def _on_tick(self, now: datetime) -> None:
        self.refresh()

    @callback
    def refresh(self) -> None:
        """Relit les capteurs, recalcule et prévient les entités."""
        now = dt_util.utcnow()
        self._roll_day()
        temperature, reported = self._read()
        self.last_report = reported or self.last_report
        self.model.update(temperature, reported, now)
        humidity = self.humidity
        if humidity is not None and humidity >= self.humidity_max:
            self.humid_since = self.humid_since or now
        else:
            self.humid_since = None
        if self.daily_energy_sensor:
            self.energy_tracker.update(self.daily_energy, dt_util.now())
        episode = self.model.dump() | {
            "door_count": self.door_count,
            "daily_energy": self.energy_tracker.dump() if self.daily_energy_sensor else None,
        }
        if episode != self._saved or now - self._saved_at >= SAVE_INTERVAL:
            self._saved, self._saved_at = episode, now
            self._store.async_delay_save(self._dump, 5)
        for listener in list(self._listeners):
            listener()

    def _dump(self) -> dict[str, Any]:
        return self.model.dump() | {
            "history": self.model.history.hours,
            "door_day": self._door_day,
            "door_count": self.door_count,
            "daily_energy": self.energy_tracker.dump() if self.daily_energy_sensor else None,
        }

    def _roll_day(self) -> None:
        today = dt_util.now().date().isoformat()
        if today != self._door_day:
            self._door_day, self.door_count = today, 0

    def _read(self) -> tuple[float | None, datetime | None]:
        state = self.hass.states.get(self.sensor)
        value = _number(state)
        if state is None or value is None:
            return None, None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, UnitOfTemperature.CELSIUS)
        if unit != UnitOfTemperature.CELSIUS and unit in TemperatureConverter.VALID_UNITS:
            value = TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS)
        return value, state.last_reported

    @callback
    def set_pause(self, active: bool) -> None:
        """Fait taire les alertes un moment, ou les remet."""
        self.model.paused_until = dt_util.utcnow() + self.pause_time if active else None
        self.refresh()

    @property
    def minutes_over(self) -> int:
        """Minutes passées au-dessus du seuil."""
        return self.model.minutes_over(dt_util.utcnow())

    @property
    def freeze_risk(self) -> bool | None:
        """Frigo à 0 °C ou moins depuis un moment."""
        return self.model.freeze_risk(dt_util.utcnow())

    @property
    def humidity(self) -> float | None:
        """Humidité dans l'appareil."""
        return _number(self.hass.states.get(self.humidity_sensor)) if self.humidity_sensor else None

    @property
    def humidity_high(self) -> bool | None:
        """Humidité trop haute depuis une heure."""
        if self.humidity is None:
            return None
        return (
            self.humid_since is not None and dt_util.utcnow() - self.humid_since >= HUMIDITY_DELAY
        )

    @property
    def batteries(self) -> dict[str, Battery]:
        """Piles connues : température, puis porte."""
        found = {"temperature": self.battery, "door": self.door_battery}
        return {name: battery for name, battery in found.items() if battery}

    @property
    def battery_low(self) -> bool | None:
        """Vrai dès qu'une pile est à changer ; None si aucune n'est connue."""
        states = [b.is_low(self.hass, self.battery_min) for b in self.batteries.values()]
        known = [state for state in states if state is not None]
        return any(known) if known else None

    @property
    def door_left_open(self) -> bool | None:
        """Vrai si la porte est ouverte depuis trop longtemps ; None si on ne sait pas."""
        state = self.hass.states.get(self.door) if self.door else None
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        return state.state == STATE_ON and dt_util.utcnow() - state.last_changed >= self.door_delay

    @property
    def power(self) -> float | None:
        """Puissance instantanée en watts."""
        if not self.power_sensor:
            return None
        state = self.hass.states.get(self.power_sensor)
        value = _number(state)
        if state is None or value is None:
            return None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, UnitOfPower.WATT)
        if unit != UnitOfPower.WATT and unit in PowerConverter.VALID_UNITS:
            value = PowerConverter.convert(value, unit, UnitOfPower.WATT)
        return value

    @property
    def daily_energy(self) -> float | None:
        """Énergie consommée aujourd'hui en kWh."""
        if not self.daily_energy_sensor:
            return None
        state = self.hass.states.get(self.daily_energy_sensor)
        value = _number(state)
        if state is None or value is None:
            return None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, UnitOfEnergy.KILO_WATT_HOUR)
        if unit != UnitOfEnergy.KILO_WATT_HOUR and unit in EnergyConverter.VALID_UNITS:
            value = EnergyConverter.convert(value, unit, UnitOfEnergy.KILO_WATT_HOUR)
        return value

    @property
    def energy_low(self) -> bool | None:
        """Vrai si la consommation du jour est trop basse."""
        if not self.daily_energy_sensor:
            return None
        return self.energy_tracker.is_low(self.daily_energy, dt_util.now())
