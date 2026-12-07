import pytest
from pydantic import ValidationError

from agrodron.schemas import FlightCreate, ObservationIn, TaskUpdate


def valid_flight(**overrides):
    data = {
        "field_id": 1,
        "drone_id": 1,
        "pilot_name": "Оператор",
        "started_at": "2026-12-07T10:00:00Z",
    }
    data.update(overrides)
    return FlightCreate(**data)


def test_valid_flight():
    flight = valid_flight()
    assert flight.flight_status == "planned"
    assert flight.ended_at is None


def test_flight_end_must_be_later_than_start():
    with pytest.raises(ValidationError):
        valid_flight(ended_at="2026-12-07T10:00:00Z")


def test_completed_flight_requires_end_time():
    with pytest.raises(ValidationError):
        valid_flight(flight_status="completed")


def test_flight_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        valid_flight(unexpected="value")


def test_flight_requires_timezone():
    with pytest.raises(ValidationError):
        valid_flight(started_at="2026-12-07T10:00:00")


def valid_observation(**overrides):
    data = {
        "flight_id": 1,
        "issue_type": "low_ndvi",
        "severity": "high",
        "confidence": 0.9,
        "latitude": 55.75,
        "longitude": 37.61,
        "description": "Проблемная зона на поле",
    }
    data.update(overrides)
    return ObservationIn(**data)


def test_observation_confidence_must_be_between_zero_and_one():
    with pytest.raises(ValidationError):
        valid_observation(confidence=1.5)


@pytest.mark.parametrize("latitude", [-91, 91])
def test_observation_rejects_invalid_latitude(latitude):
    with pytest.raises(ValidationError):
        valid_observation(latitude=latitude)


@pytest.mark.parametrize("longitude", [-181, 181])
def test_observation_rejects_invalid_longitude(longitude):
    with pytest.raises(ValidationError):
        valid_observation(longitude=longitude)


def test_observation_rejects_blank_description():
    with pytest.raises(ValidationError):
        valid_observation(description="   ")


def test_task_update_requires_at_least_one_field():
    with pytest.raises(ValidationError):
        TaskUpdate()


def test_task_update_rejects_unknown_status():
    with pytest.raises(ValidationError):
        TaskUpdate(status="closed")


def test_task_update_rejects_zero_agronomist_id():
    with pytest.raises(ValidationError):
        TaskUpdate(agronomist_id=0)


def test_task_update_accepts_unassigning_agronomist():
    update = TaskUpdate(agronomist_id=None)
    assert "agronomist_id" in update.model_fields_set
