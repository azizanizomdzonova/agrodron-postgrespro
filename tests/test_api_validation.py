"""Проверки HTTP-валидации: запросы с ошибками не должны обращаться к БД."""

from fastapi.testclient import TestClient

from agrodron.main import app

client = TestClient(app)


def test_post_flight_rejects_end_equal_to_start():
    response = client.post(
        "/flights",
        json={
            "field_id": 1,
            "drone_id": 1,
            "pilot_name": "Оператор",
            "started_at": "2026-12-07T10:00:00Z",
            "ended_at": "2026-12-07T10:00:00Z",
        },
    )
    assert response.status_code == 422


def test_post_flight_rejects_unknown_json_field():
    response = client.post(
        "/flights",
        json={
            "field_id": 1,
            "drone_id": 1,
            "pilot_name": "Оператор",
            "started_at": "2026-12-07T10:00:00Z",
            "not_a_real_column": "unexpected",
        },
    )
    assert response.status_code == 422


def test_post_observation_rejects_confidence_above_one():
    response = client.post(
        "/observations",
        json={
            "flight_id": 1,
            "issue_type": "low_ndvi",
            "severity": "high",
            "confidence": 1.2,
            "latitude": 55.75,
            "longitude": 37.61,
            "description": "Проблемная зона",
        },
    )
    assert response.status_code == 422


def test_patch_task_rejects_empty_body():
    response = client.patch("/tasks/1", json={})
    assert response.status_code == 422


def test_patch_task_rejects_unknown_status():
    response = client.patch("/tasks/1", json={"status": "closed"})
    assert response.status_code == 422
