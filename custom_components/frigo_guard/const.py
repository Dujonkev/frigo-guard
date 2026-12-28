"""Constantes de Frigo Guard."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "frigo_guard"
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.SWITCH]

CONF_KIND = "kind"
CONF_SENSOR = "temperature_sensor"
CONF_DOOR = "door_sensor"
CONF_WARN = "warn_temperature"
CONF_DANGER = "danger_temperature"
CONF_DELAY = "delay_minutes"
CONF_CRITICAL = "critical_hours"
CONF_SILENT = "silent_hours"
CONF_DOOR_DELAY = "door_minutes"
CONF_HUMIDITY = "humidity_sensor"
CONF_BATTERY = "battery_sensor"
CONF_PAUSE = "pause_minutes"
CONF_HUMIDITY_MAX = "humidity_max"
CONF_BATTERY_MIN = "battery_level"
CONF_POWER = "power_sensor"
CONF_DAILY_ENERGY = "daily_energy_sensor"
CONF_DAILY_ENERGY_MIN = "daily_energy_min"
CONF_DAILY_ENERGY_HOUR = "daily_energy_check_hour"

KIND_FRIDGE = "fridge"
KIND_FREEZER = "freezer"

# Seuils de départ en °C : (à surveiller au-dessus de, trop chaud à partir de).
DEFAULT_THRESHOLDS = {KIND_FRIDGE: (5.0, 8.0), KIND_FREEZER: (-15.0, -12.0)}
DEFAULT_DELAY = 20
DEFAULT_CRITICAL = 2
DEFAULT_SILENT = 3
DEFAULT_DOOR_DELAY = 3
DEFAULT_PAUSE = 60
DEFAULT_HUMIDITY_MAX = 85
DEFAULT_BATTERY_MIN = 20
DEFAULT_DAILY_ENERGY_MIN = 0.3
DEFAULT_DAILY_ENERGY_HOUR = 20

# En dessous de cette moyenne sur 24 h, l'appareil est réglé trop froid (°C).
TOO_COLD_AVERAGE = {KIND_FRIDGE: 1.0, KIND_FREEZER: -24.0}
