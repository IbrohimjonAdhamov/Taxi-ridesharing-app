import pytest
from fastapi.testclient import TestClient

import database


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    import api

    monkeypatch.setattr(api, "get_route", lambda start, end: (2.0, 5.0))
    with TestClient(api.app) as test_client:
        yield test_client


RIDE_REQUEST = {
    "rider_name": "Test Rider",
    "pickup": {"lat": 40.3870, "lon": 71.7870},
    "dropoff": {"lat": 40.4000, "lon": 71.8000},
}


def test_unknown_ride_returns_404(client):
    response = client.get("/rides/9999")
    assert response.status_code == 404


def test_match_assigns_bobur(client):
    requested = client.post("/rides", json=RIDE_REQUEST)
    assert requested.status_code == 200
    ride_id = requested.json()["ride_id"]

    matched = client.post(f"/rides/{ride_id}/match")
    assert matched.status_code == 200
    assert matched.json()["driver_name"] == "Bobur"


def test_requested_ride_cannot_jump_to_completed(client):
    requested = client.post("/rides", json=RIDE_REQUEST)
    assert requested.status_code == 200
    ride_id = requested.json()["ride_id"]

    response = client.post(
        f"/rides/{ride_id}/status",
        params={"new_status": "completed"},
    )
    assert response.status_code == 409


def test_completed_ride_releases_driver(client):
    requested = client.post("/rides", json=RIDE_REQUEST)
    assert requested.status_code == 200
    ride_id = requested.json()["ride_id"]

    matched = client.post(f"/rides/{ride_id}/match")
    assert matched.status_code == 200
    assert matched.json()["driver_name"] == "Bobur"

    for status in ("arrived", "in_progress", "awaiting_payment", "completed"):
        response = client.post(
            f"/rides/{ride_id}/status",
            params={"new_status": status},
        )
        assert response.status_code == 200

    drivers = client.get("/drivers")
    assert drivers.status_code == 200
    bobur = next(driver for driver in drivers.json() if driver["name"] == "Bobur")
    assert bobur["is_available"] is True
