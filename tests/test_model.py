"""Tests du calcul, sans Home Assistant."""

from datetime import UTC, datetime, timedelta

from custom_components.frigo_guard.model import ColdModel, Settings, Status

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
    assert copy.dump() == {**model.dump()}


def test_freezer() -> None:
    model = ColdModel(Settings(-15, -12, timedelta(0), timedelta(hours=2), timedelta(hours=3)))
    assert model.update(-18, T0, T0) is Status.OK
    assert model.update(-14, m(1), m(1)) is Status.WATCH
    assert model.update(-10, m(2), m(2)) is Status.WARM
