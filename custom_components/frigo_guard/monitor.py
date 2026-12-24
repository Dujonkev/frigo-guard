"""Relie le modèle de froid aux entités de Home Assistant."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import math

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import (
    CONF_CRITICAL,
    CONF_DANGER,
    CONF_DELAY,
    CONF_DOOR,
    CONF_DOOR_DELAY,
    CONF_SENSOR,
    CONF_SILENT,
    CONF_WARN,
    DOMAIN,
)
from .model import ColdModel, Settings

TICK = timedelta(minutes=1)


def store_for(hass: HomeAssistant, entry_id: str) -> Store[dict]:
    """Fichier où l'épisode en cours est gardé."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


class FrigoMonitor:
    """Surveille un appareil et prévient ses entités à chaque changement."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        options = entry.options
        self.sensor: str = options[CONF_SENSOR]
        self.door: str | None = options.get(CONF_DOOR)
        self.door_delay = timedelta(minutes=options[CONF_DOOR_DELAY])
        self.model = ColdModel(
            Settings(
                warn=options[CONF_WARN],
                danger=options[CONF_DANGER],
                delay=timedelta(minutes=options[CONF_DELAY]),
                critical=timedelta(hours=options[CONF_CRITICAL]),
                silent=timedelta(hours=options[CONF_SILENT]),
            )
        )
        self.last_report: datetime | None = None
        self._store = store_for(hass, entry.entry_id)
        self._saved: dict | None = None
        self._listeners: list[Callable[[], None]] = []

    async def async_start(self) -> None:
        """Reprend l'épisode enregistré et démarre la surveillance."""
        if data := await self._store.async_load():
            self.model.load(data)
            self._saved = data
        self.refresh()
        watched = [entity for entity in (self.sensor, self.door) if entity]
        self.entry.async_on_unload(
            async_track_state_change_event(self.hass, watched, self._on_change)
        )
        self.entry.async_on_unload(async_track_time_interval(self.hass, self._on_tick, TICK))

    @callback
    def async_listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Abonne une entité ; renvoie la fonction de désabonnement."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        self.refresh()

    @callback
    def _on_tick(self, now: datetime) -> None:
        self.refresh()

    @callback
    def refresh(self) -> None:
        """Relit le capteur, recalcule et prévient les entités."""
        temperature, reported = self._read()
        self.last_report = reported or self.last_report
        self.model.update(temperature, reported, dt_util.utcnow())
        if (data := self.model.dump()) != self._saved:
            self._saved = data
            self._store.async_delay_save(self.model.dump, 5)
        for listener in list(self._listeners):
            listener()

    def _read(self) -> tuple[float | None, datetime | None]:
        state = self.hass.states.get(self.sensor)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None, None
        try:
            value = float(state.state)
        except ValueError:
            return None, None
        if not math.isfinite(value):
            return None, None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, UnitOfTemperature.CELSIUS)
        if unit != UnitOfTemperature.CELSIUS and unit in TemperatureConverter.VALID_UNITS:
            value = TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS)
        return value, state.last_reported

    @property
    def minutes_over(self) -> int:
        """Minutes passées au-dessus du seuil."""
        return self.model.minutes_over(dt_util.utcnow())

    @property
    def door_left_open(self) -> bool | None:
        """Vrai si la porte est ouverte depuis trop longtemps ; None si on ne sait pas."""
        state = self.hass.states.get(self.door) if self.door else None
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        return state.state == STATE_ON and dt_util.utcnow() - state.last_changed >= self.door_delay
