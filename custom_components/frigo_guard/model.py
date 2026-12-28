"""Calcul de l'état du froid, sans dépendance à Home Assistant."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Any

HYSTERESIS = 0.3
TREND_WINDOW = timedelta(minutes=90)
TREND_MIN_SPAN = timedelta(minutes=15)


class Advice(StrEnum):
    """Réglage du thermostat, d'après la moyenne sur 24 h."""

    LEARNING = "learning"
    TOO_COLD = "too_cold"
    GOOD = "good"
    TOO_WARM = "too_warm"


class Status(StrEnum):
    """État de l'appareil, du meilleur au pire."""

    OK = "ok"
    WATCH = "watch"
    WARM = "warm"
    CRITICAL = "critical"
    PAUSED = "paused"
    NO_DATA = "no_data"


@dataclass(frozen=True, slots=True)
class Settings:
    """Réglages d'un appareil (températures en °C)."""

    warn: float
    danger: float
    delay: timedelta
    critical: timedelta
    silent: timedelta
    too_cold: float = 1.0


@dataclass(slots=True)
class DayHistory:
    """Moyennes par heure sur les dernières 24 heures, pondérées par le temps."""

    # heure (ISO, UTC) -> [somme température x minutes, minutes, minimum, maximum]
    hours: dict[str, list[float]] = field(default_factory=dict)
    _last: datetime | None = None

    def add(self, temperature: float, now: datetime) -> None:
        """Ajoute le temps passé à cette température depuis le dernier appel."""
        elapsed = (now - self._last).total_seconds() / 60 if self._last else 0
        self._last = now
        oldest = (now - timedelta(hours=24)).isoformat()
        self.hours = {hour: data for hour, data in self.hours.items() if hour > oldest}
        # Un trou (redémarrage, veille) n'est pas compté.
        if not 0 < elapsed <= 5:
            return
        hour = now.replace(minute=0, second=0, microsecond=0).isoformat()
        data = self.hours.setdefault(hour, [0.0, 0.0, temperature, temperature])
        data[0] += temperature * elapsed
        data[1] += elapsed
        data[2] = min(data[2], temperature)
        data[3] = max(data[3], temperature)

    def pause(self) -> None:
        """Le capteur ne donne plus rien : le temps qui passe ne compte pas."""
        self._last = None

    @property
    def minutes(self) -> float:
        """Temps réellement mesuré."""
        return sum(data[1] for data in self.hours.values())

    @property
    def average(self) -> float | None:
        """Moyenne, à partir d'une heure de mesures."""
        minutes = self.minutes
        if minutes < 60:
            return None
        return round(sum(data[0] for data in self.hours.values()) / minutes, 1)

    @property
    def low(self) -> float | None:
        """Minimum sur 24 h."""
        return min((data[2] for data in self.hours.values()), default=None)

    @property
    def high(self) -> float | None:
        """Maximum sur 24 h."""
        return max((data[3] for data in self.hours.values()), default=None)

    @property
    def curve(self) -> list[list[Any]]:
        """Une moyenne par heure, pour la carte."""
        return [[hour, round(data[0] / data[1], 1)] for hour, data in sorted(self.hours.items())]


@dataclass(slots=True)
class DailyEnergyTracker:
    """Suit la consommation journalière (compteur remis à zéro à minuit)."""

    minimum: float
    check_hour: int
    day: str | None = None
    today_energy: float | None = None
    yesterday: float | None = None
    yesterday_checked: bool = False

    def update(self, energy: float | None, local_now: datetime) -> None:
        """Met à jour le suivi avec le relevé du jour (en kWh)."""
        today = local_now.date().isoformat()
        if self.day is None:
            self.day = today
        elif today != self.day:
            previous = date.fromisoformat(self.day)
            if (local_now.date() - previous).days == 1 and self.yesterday_checked:
                self.yesterday = self.today_energy
            else:
                self.yesterday = None
            self.day = today
            self.today_energy = None
            self.yesterday_checked = False

        if energy is None:
            return
        self.today_energy = energy
        if local_now.hour >= self.check_hour:
            self.yesterday_checked = True

    def is_low(self, energy: float | None, local_now: datetime) -> bool | None:
        """Vrai si la consommation du jour est trop basse ; None sans mesure."""
        if energy is None:
            return None
        if self.minimum <= 0:
            return False
        if energy >= self.minimum:
            return False
        if local_now.hour >= self.check_hour:
            return True
        # Avant l'heure de vérification : on garde l'alerte si la veille était déjà trop basse.
        return self.yesterday is not None and self.yesterday < self.minimum

    def dump(self) -> dict[str, Any]:
        """État du suivi à garder pendant un redémarrage."""
        return {
            "day": self.day,
            "today_energy": self.today_energy,
            "yesterday": self.yesterday,
            "yesterday_checked": self.yesterday_checked,
        }

    def load(self, data: dict[str, Any] | None) -> None:
        """Reprend le suivi enregistré."""
        if not data:
            return
        self.day = data.get("day")
        self.today_energy = data.get("today_energy")
        self.yesterday = data.get("yesterday")
        self.yesterday_checked = bool(data.get("yesterday_checked", False))


@dataclass(slots=True)
class ColdModel:
    """Suit un frigo ou un congélateur à partir des relevés de son capteur."""

    settings: Settings
    status: Status = Status.NO_DATA
    temperature: float | None = None
    over_since: datetime | None = None
    danger_since: datetime | None = None
    peak: float | None = None
    samples: deque[tuple[datetime, float]] = field(default_factory=deque)
    cold_since: datetime | None = None
    alerted: bool = False
    last_incident: dict[str, Any] | None = None
    paused_until: datetime | None = None
    history: DayHistory = field(default_factory=lambda: DayHistory())

    def update(self, temperature: float | None, reported: datetime | None, now: datetime) -> Status:
        """Prend en compte le dernier relevé connu et renvoie le nouvel état."""
        if temperature is None or reported is None or now - reported >= self.settings.silent:
            # Les débuts d'épisode sont gardés : un capteur muet ne prouve pas que le froid est revenu.
            self.temperature = None
            self.history.pause()
            self.status = Status.NO_DATA
            return self.status

        self.temperature = temperature
        self._add_sample(temperature, reported)
        self.history.add(temperature, now)
        self.cold_since = (self.cold_since or reported) if temperature <= 0 else None
        was_over = self.over_since
        self.over_since = self._since(
            self.over_since, temperature > self.settings.warn, self.settings.warn, reported
        )
        self.danger_since = self._since(
            self.danger_since, temperature >= self.settings.danger, self.settings.danger, reported
        )
        if self.over_since is None:
            if was_over and self.alerted:
                self.last_incident = {
                    "start": was_over.isoformat(),
                    "end": reported.isoformat(),
                    "peak": self.peak,
                }
            self.alerted = False
            self.peak = None
        else:
            self.peak = temperature if self.peak is None else max(self.peak, temperature)
        self.status = self._compute(now)
        if self.status in (Status.WARM, Status.CRITICAL):
            self.alerted = True
        # La pause fait taire les alertes simples, jamais l'état critique.
        if self.paused_until is not None:
            if now >= self.paused_until:
                self.paused_until = None
            elif self.status in (Status.WATCH, Status.WARM):
                self.status = Status.PAUSED
        return self.status

    def _since(
        self, since: datetime | None, above: bool, threshold: float, reported: datetime
    ) -> datetime | None:
        """Début du dépassement ; il ne s'arrête que nettement sous le seuil."""
        if above:
            return since or reported
        if since is not None and self.temperature is not None:
            if self.temperature > threshold - HYSTERESIS:
                return since
        return None

    def _compute(self, now: datetime) -> Status:
        if self.danger_since is not None:
            elapsed = now - self.danger_since
            if elapsed >= self.settings.critical:
                return Status.CRITICAL
            if elapsed >= self.settings.delay:
                return Status.WARM
        if self.over_since is not None and now - self.over_since >= self.settings.delay:
            return Status.WATCH
        return Status.OK

    def _add_sample(self, temperature: float, reported: datetime) -> None:
        if self.samples and reported <= self.samples[-1][0]:
            return
        self.samples.append((reported, temperature))
        while reported - self.samples[0][0] > TREND_WINDOW:
            self.samples.popleft()

    @property
    def trend(self) -> float | None:
        """Pente en °C par heure (moindres carrés), ou None s'il y a trop peu de relevés."""
        if self.temperature is None or len(self.samples) < 3:
            return None
        start = self.samples[0][0]
        if self.samples[-1][0] - start < TREND_MIN_SPAN:
            return None
        xs = [(when - start).total_seconds() / 3600 for when, _ in self.samples]
        ys = [value for _, value in self.samples]
        mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
        slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)) / sum(
            (x - mean_x) ** 2 for x in xs
        )
        return round(slope, 1) + 0.0

    @property
    def minutes_to_danger(self) -> int | None:
        """Minutes avant « trop chaud » si le réchauffement continue pareil."""
        trend = self.trend
        if trend is None or self.temperature is None or trend < 0.3:
            return None
        left = (self.settings.danger - self.temperature) / trend * 60
        return round(left) if 0 < left <= 24 * 60 else None

    def freeze_risk(self, now: datetime) -> bool | None:
        """Vrai si un frigo reste à 0 °C ou moins ; None sans mesure."""
        if self.temperature is None:
            return None
        return self.cold_since is not None and now - self.cold_since >= self.settings.delay

    @property
    def advice(self) -> Advice:
        """Conseil de réglage, après une demi-journée de mesures."""
        average = self.history.average
        if average is None or self.history.minutes < 12 * 60:
            return Advice.LEARNING
        if average > self.settings.warn:
            return Advice.TOO_WARM
        return Advice.TOO_COLD if average < self.settings.too_cold else Advice.GOOD

    def minutes_over(self, now: datetime) -> int:
        """Minutes passées au-dessus du seuil « à surveiller »."""
        if self.over_since is None:
            return 0
        return max(0, int((now - self.over_since).total_seconds() // 60))

    def dump(self) -> dict[str, Any]:
        """Épisode en cours, à garder pendant un redémarrage."""
        return {
            "over_since": self.over_since.isoformat() if self.over_since else None,
            "danger_since": self.danger_since.isoformat() if self.danger_since else None,
            "peak": self.peak,
            "alerted": self.alerted,
            "last_incident": self.last_incident,
            "paused_until": self.paused_until.isoformat() if self.paused_until else None,
        }

    def load(self, data: dict[str, Any]) -> None:
        """Reprend l'épisode enregistré."""
        for key in ("over_since", "danger_since", "paused_until"):
            value = data.get(key)
            setattr(self, key, datetime.fromisoformat(value) if value else None)
        self.peak = data.get("peak")
        self.alerted = data.get("alerted", False)
        self.last_incident = data.get("last_incident")
