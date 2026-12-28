"""Tests du calcul, sans Home Assistant."""

from datetime import UTC, datetime, timedelta

from custom_components.frigo_guard.model import (
    Advice,
    ColdModel,
    DailyEnergyTracker,
    Settings,
    Status,
)

T0 = datetime(2026, 12, 24, 16, 0, tzinfo=UTC)


def m(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def make() -> ColdModel:
    return ColdModel(Settings(5, 8, timedelta(minutes=20), timedelta(hours=2), timedelta(hours=3)))


def test_cold_is_ok() -> None:
    assert make().update(4, T0, T0) is Status.OK


def test_door_opening_does_not_alert() -> None:
    model = make()
    model.update(9, m(0), m(0))
    assert model.update(9, m(10), m(10)) is Status.OK
    assert model.update(4, m(15), m(15)) is Status.OK
    assert model.over_since is None and model.peak is None


def test_escalation_and_recovery() -> None:
    model = make()
    model.update(6, m(0), m(0))
    assert model.update(6, m(20), m(20)) is Status.WATCH
    model.update(8, m(30), m(30))
    assert model.status is Status.WATCH
    assert model.update(8.4, m(50), m(50)) is Status.WARM
    assert model.update(8.2, m(150), m(150)) is Status.CRITICAL
    assert model.peak == 8.4
    assert model.minutes_over(m(150)) == 150
    assert model.update(4.5, m(160), m(160)) is Status.OK
    assert model.minutes_over(m(160)) == 0


def test_hysteresis_keeps_episode() -> None:
    model = make()
    model.update(8.0, m(0), m(0))
    model.update(7.9, m(10), m(10))
    assert model.update(8.1, m(20), m(20)) is Status.WARM
    model.update(7.5, m(30), m(30))
    assert model.danger_since is None and model.status is Status.WATCH


def test_silent_sensor_is_not_reassuring() -> None:
    model = make()
    model.update(9, m(0), m(0))
    assert model.update(9, m(0), m(180)) is Status.NO_DATA
    assert model.update(None, None, m(181)) is Status.NO_DATA
    assert model.trend is None
    # Au retour, l'épisode reprend à son vrai début.
    assert model.update(9, m(190), m(190)) is Status.CRITICAL


def test_trend() -> None:
    model = make()
    model.update(7.6, m(0), m(0))
    model.update(8.0, m(10), m(10))
    assert model.trend is None
    model.update(8.0, m(10), m(12))  # même relevé relu : ignoré
    assert len(model.samples) == 2
    model.update(8.4, m(20), m(20))
    assert model.trend == 2.4
    model.update(4, m(300), m(300))
    assert len(model.samples) == 1


def test_dump_and_load() -> None:
    model = make()
    model.update(9, m(0), m(0))
    copy = make()
    copy.load(model.dump())
    assert copy.update(9, m(125), m(125)) is Status.CRITICAL
    assert copy.over_since == model.over_since and copy.peak == model.peak


def test_freezer() -> None:
    model = ColdModel(Settings(-15, -12, timedelta(0), timedelta(hours=2), timedelta(hours=3)))
    assert model.update(-18, T0, T0) is Status.OK
    assert model.update(-14, m(1), m(1)) is Status.WATCH
    assert model.update(-10, m(2), m(2)) is Status.WARM


def run(model: ColdModel, temperature: float, start: float, stop: float) -> None:
    """Un relevé par minute."""
    for minute in range(int(start), int(stop) + 1):
        model.update(temperature, m(minute), m(minute))


def test_pause_silences_all_but_critical() -> None:
    model = make()
    model.paused_until = m(180)
    model.update(9, m(0), m(0))
    assert model.update(9, m(30), m(30)) is Status.PAUSED
    assert model.update(9, m(121), m(121)) is Status.CRITICAL
    model.update(6, m(122), m(122))
    assert model.status is Status.PAUSED
    assert model.update(6, m(181), m(181)) is Status.WATCH
    assert model.paused_until is None


def test_last_incident() -> None:
    model = make()
    run(model, 6, 0, 30)
    model.update(4, m(31), m(31))
    assert model.last_incident is None  # seulement « à surveiller »
    run(model, 9, 40, 70)
    model.update(4, m(80), m(80))
    assert model.last_incident == {
        "start": m(40).isoformat(),
        "end": m(80).isoformat(),
        "peak": 9,
    }


def test_average_and_advice() -> None:
    model = make()
    run(model, 3, 0, 50)
    assert model.history.average is None
    run(model, 5, 51, 101)
    assert 3.9 <= model.history.average <= 4.1
    assert model.advice is Advice.LEARNING
    run(model, 7, 102, 1600)
    assert model.advice is Advice.TOO_WARM
    assert model.history.high == 7
    assert 24 <= len(model.history.curve) <= 25
    assert model.history.minutes <= 25 * 60
    run(model, 0.5, 1601, 3200)
    assert model.advice is Advice.TOO_COLD
    run(model, 3, 3201, 4800)
    assert model.advice is Advice.GOOD


def test_silence_is_not_averaged() -> None:
    model = make()
    run(model, 4, 0, 60)
    model.update(None, None, m(61))
    model.update(4, m(300), m(300))
    assert model.history.minutes == 60


def test_time_to_danger_and_freeze() -> None:
    model = make()
    for minute, value in ((0, 4), (10, 4.5), (20, 5)):
        model.update(value, m(minute), m(minute))
    assert model.trend == 3 and model.minutes_to_danger == 60
    model.update(-1, m(30), m(30))
    assert model.minutes_to_danger is None
    assert model.freeze_risk(m(40)) is False
    assert model.freeze_risk(m(50)) is True


def test_daily_energy_no_false_alarm_before_check_hour() -> None:
    tracker = DailyEnergyTracker(minimum=0.3, check_hour=20)
    morning = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
    tracker.update(0.05, morning)
    assert tracker.is_low(0.05, morning) is False
    evening = datetime(2026, 12, 24, 20, 0, tzinfo=UTC)
    tracker.update(0.05, evening)
    assert tracker.is_low(0.05, evening) is True
    tracker.update(0.35, evening)
    assert tracker.is_low(0.35, evening) is False


def test_daily_energy_midnight_reset_healthy_day() -> None:
    tracker = DailyEnergyTracker(minimum=0.3, check_hour=20)
    evening = datetime(2026, 12, 24, 23, 55, tzinfo=UTC)
    tracker.update(1.1, evening)
    assert tracker.is_low(1.1, evening) is False
    after_midnight = datetime(2026, 12, 25, 0, 5, tzinfo=UTC)
    tracker.update(0.0, after_midnight)
    assert tracker.yesterday == 1.1
    assert tracker.is_low(0.0, after_midnight) is False


def test_daily_energy_midnight_carryover_on_outage() -> None:
    tracker = DailyEnergyTracker(minimum=0.3, check_hour=20)
    evening = datetime(2026, 12, 24, 21, 0, tzinfo=UTC)
    tracker.update(0.02, evening)
    assert tracker.is_low(0.02, evening) is True
    # À minuit, le compteur repart à 0 : l'alerte reste active tant que la conso reste basse.
    after_midnight = datetime(2026, 12, 25, 0, 5, tzinfo=UTC)
    tracker.update(0.0, after_midnight)
    assert tracker.yesterday == 0.02
    assert tracker.is_low(0.0, after_midnight) is True
    # Dès que l'appareil reconsomme suffisamment, l'alerte s'éteint sans attendre 20 h.
    morning = datetime(2026, 12, 25, 10, 0, tzinfo=UTC)
    tracker.update(0.31, morning)
    assert tracker.is_low(0.31, morning) is False


def test_daily_energy_disabled_unknown_gap_and_dump() -> None:
    disabled = DailyEnergyTracker(minimum=0, check_hour=20)
    evening = datetime(2026, 12, 24, 22, 0, tzinfo=UTC)
    disabled.update(0.0, evening)
    assert disabled.is_low(0.0, evening) is False
    assert disabled.is_low(None, evening) is None

    tracker = DailyEnergyTracker(minimum=0.3, check_hour=20)
    tracker.update(0.05, evening)
    copy = DailyEnergyTracker(minimum=0.3, check_hour=20)
    copy.load(tracker.dump())
    assert copy.dump() == tracker.dump()
    # Après plusieurs jours d'arrêt, la veille n'est plus utilisée.
    days_later = datetime(2026, 12, 28, 8, 0, tzinfo=UTC)
    copy.update(0.0, days_later)
    assert copy.yesterday is None
    assert copy.is_low(0.0, days_later) is False
