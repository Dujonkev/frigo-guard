"""Calcul de l'état du froid, sans dépendance à Home Assistant."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

HYSTERESIS = 0.3
TREND_WINDOW = timedelta(minutes=90)
TREND_MIN_SPAN = timedelta(minutes=15)


class Status(StrEnum):
    """État de l'appareil, du meilleur au pire."""

    OK = "ok"
    WATCH = "watch"
    WARM = "warm"
    CRITICAL = "critical"
    NO_DATA = "no_data"


@dataclass(frozen=True, slots=True)
class Settings:
    """Réglages d'un appareil (températures en °C)."""

    warn: float
    danger: float
    delay: timedelta
    critical: timedelta
    silent: timedelta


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

    def update(self, temperature: float | None, reported: datetime | None, now: datetime) -> Status:
        """Prend en compte le dernier relevé connu et renvoie le nouvel état."""
        if temperature is None or reported is None or now - reported >= self.settings.silent:
            # Les débuts d'épisode sont gardés : un capteur muet ne prouve pas que le froid est revenu.
            self.temperature = None
            self.status = Status.NO_DATA
            return self.status

        self.temperature = temperature
        self._add_sample(temperature, reported)
        self.over_since = self._since(
            self.over_since, temperature > self.settings.warn, self.settings.warn, reported
        )
        self.danger_since = self._since(
            self.danger_since, temperature >= self.settings.danger, self.settings.danger, reported
        )
        if self.over_since is None:
            self.peak = None
        else:
            self.peak = temperature if self.peak is None else max(self.peak, temperature)
        self.status = self._compute(now)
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
        }

    def load(self, data: dict[str, Any]) -> None:
        """Reprend l'épisode enregistré."""
        for key in ("over_since", "danger_since"):
            value = data.get(key)
            setattr(self, key, datetime.fromisoformat(value) if value else None)
        self.peak = data.get("peak")
