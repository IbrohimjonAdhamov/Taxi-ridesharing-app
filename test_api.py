import pytest
from fastapi.testclient import TestClient

from auth import create_password, hash_token
import database
from create_driver import create_driver_account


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


def login_headers(client, username):
    credentials = {"username": username, "password": "correct-password"}
    registration = client.post("/register", json=credentials)
    assert registration.status_code == 200
    login = client.post("/login", json=credentials)
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_unknown_ride_returns_404(client):
    headers = login_headers(client, "readerrider")
    response = client.get("/rides/9999", headers=headers)
    assert response.status_code == 404


def test_map_page_and_script_are_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "Fergana Taxi" in page.text

    script = client.get("/static/app.js")
    assert script.status_code == 200
    assert "/driver-location" in script.text


def test_register_and_login(client):
    credentials = {
        "username": "newrider",
        "password": "correct-password",
    }
    registration = client.post("/register", json=credentials)
    assert registration.status_code == 200
    assert registration.json()["role"] == "rider"

    duplicate = client.post("/register", json=credentials)
    assert duplicate.status_code == 409

    role_override = client.post(
        "/register",
        json={**credentials, "username": "newdriver", "role": "driver"},
    )
    assert role_override.status_code == 422

    successful_login = client.post("/login", json=credentials)
    assert successful_login.status_code == 200
    assert successful_login.json()["role"] == "rider"
    token = successful_login.json()["access_token"]
    assert successful_login.json()["token_type"] == "bearer"

    profile = client.get(
        "/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert profile.status_code == 200
    assert profile.json() == {"username": credentials["username"], "role": "rider"}

    missing_token = client.get("/me")
    fake_token = client.get(
        "/me",
        headers={"Authorization": "Bearer made-up-token"},
    )
    assert missing_token.status_code == 401
    assert fake_token.status_code == 401

    wrong_password = client.post(
        "/login",
        json={**credentials, "password": "wrong-password"},
    )
    unknown_username = client.post(
        "/login",
        json={"username": "unknown", "password": credentials["password"]},
    )
    assert wrong_password.status_code == 401
    assert unknown_username.status_code == 401
    assert wrong_password.json()["detail"] == unknown_username.json()["detail"]
    assert wrong_password.json()["detail"] == "Invalid username or password"


def test_create_ride_saves_rider_id(client):
    credentials = {"username": "rideowner", "password": "correct-password"}
    assert client.post("/register", json=credentials).status_code == 200
    user = database.get_user(credentials["username"])
    assert user is not None

    ride_id = database.create_ride(
        credentials["username"],
        (40.3870, 71.7870),
        (40.4000, 71.8000),
        12000,
        rider_id=user[0],
    )

    connection = database.connect()
    try:
        row = connection.execute(
            "SELECT rider_id FROM rides WHERE id = ?",
            (ride_id,),
        ).fetchone()
    finally:
        connection.close()

    assert row == (user[0],)


def test_expired_session_is_rejected(client):
    credentials = {"username": "sessionuser", "password": "correct-password"}
    assert client.post("/register", json=credentials).status_code == 200
    login = client.post("/login", json=credentials)
    token = login.json()["access_token"]

    connection = database.connect()
    try:
        connection.execute(
            "UPDATE sessions SET expires_at = datetime('now', '-1 second') WHERE token_hash = ?",
            (hash_token(token),),
        )
        connection.commit()
    finally:
        connection.close()

    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_me_documents_bearer_authentication(client):
    document = client.get("/openapi.json").json()
    security = document["paths"]["/me"]["get"]["security"]
    scheme_name = next(iter(security[0]))
    scheme = document["components"]["securitySchemes"][scheme_name]

    assert scheme["type"] == "http"
    assert scheme["scheme"] == "bearer"


def test_match_assigns_bobur(client):
    headers = login_headers(client, "matchrider")
    requested = client.post("/rides", json=RIDE_REQUEST, headers=headers)
    assert requested.status_code == 200
    ride_id = requested.json()["ride_id"]

    matched = client.post(f"/rides/{ride_id}/match", headers=headers)
    assert matched.status_code == 200
    assert matched.json()["driver_name"] == "Bobur"


def test_status_requires_login_and_enforces_role_and_transition(client):
    rider_headers = login_headers(client, "statusrider")
    requested = client.post("/rides", json=RIDE_REQUEST, headers=rider_headers)
    assert requested.status_code == 200
    ride_id = requested.json()["ride_id"]

    no_token = client.post(
        f"/rides/{ride_id}/status",
        params={"new_status": "cancelled"},
    )
    assert no_token.status_code == 401

    other_headers = login_headers(client, "anotherstatusrider")
    other_rider = client.post(
        f"/rides/{ride_id}/status",
        params={"new_status": "cancelled"},
        headers=other_headers,
    )
    assert other_rider.status_code == 404

    for status in ("arrived", "accepted", "no_driver_found", "completed"):
        response = client.post(
            f"/rides/{ride_id}/status",
            params={"new_status": status},
            headers=rider_headers,
        )
        assert response.status_code == 403

    create_driver_account("bobur.driver", "Bobur", "correct-password")
    driver_login = client.post(
        "/login",
        json={"username": "bobur.driver", "password": "correct-password"},
    )
    assert driver_login.status_code == 200
    driver_headers = {
        "Authorization": f"Bearer {driver_login.json()['access_token']}"
    }
    accepted = client.post(f"/rides/{ride_id}/accept", headers=driver_headers)
    assert accepted.status_code == 200

    driver_cannot_skip_payment = client.post(
        f"/rides/{ride_id}/status",
        params={"new_status": "completed"},
        headers=driver_headers,
    )
    assert driver_cannot_skip_payment.status_code == 409
    rider_cancel = client.post(
        f"/rides/{ride_id}/status",
        params={"new_status": "cancelled"},
        headers=rider_headers,
    )
    assert rider_cancel.status_code == 200


def test_completed_ride_releases_driver(client):
    rider_headers = login_headers(client, "completerider")
    requested = client.post("/rides", json=RIDE_REQUEST, headers=rider_headers)
    assert requested.status_code == 200
    ride_id = requested.json()["ride_id"]

    create_driver_account("bobur.driver", "Bobur", "correct-password")
    driver_login = client.post(
        "/login",
        json={"username": "bobur.driver", "password": "correct-password"},
    )
    assert driver_login.status_code == 200
    driver_headers = {
        "Authorization": f"Bearer {driver_login.json()['access_token']}"
    }
    accepted = client.post(f"/rides/{ride_id}/accept", headers=driver_headers)
    assert accepted.status_code == 200

    for status in ("accepted", "no_driver_found"):
        response = client.post(
            f"/rides/{ride_id}/status",
            params={"new_status": status},
            headers=driver_headers,
        )
        assert response.status_code == 403

    for status in ("arrived", "in_progress", "awaiting_payment", "completed"):
        response = client.post(
            f"/rides/{ride_id}/status",
            params={"new_status": status},
            headers=driver_headers,
        )
        assert response.status_code == 200

    drivers = client.get("/drivers")
    assert drivers.status_code == 200
    bobur = next(driver for driver in drivers.json() if driver["name"] == "Bobur")
    assert bobur["is_available"] is True


def test_other_rider_cannot_match_split_track_or_send_sos(client):
    owner_headers = login_headers(client, "rideowner")
    other_headers = login_headers(client, "otherowner")
    requested = client.post("/rides", json=RIDE_REQUEST, headers=owner_headers)
    assert requested.status_code == 200
    ride_id = requested.json()["ride_id"]

    matched = client.post(f"/rides/{ride_id}/match", headers=owner_headers)
    assert matched.status_code == 200
    assert (
        client.get(f"/rides/{ride_id}/split?riders=2", headers=owner_headers).status_code
        == 200
    )
    assert (
        client.get(f"/rides/{ride_id}/driver-location", headers=owner_headers).status_code
        == 200
    )

    sos = client.post(
        f"/rides/{ride_id}/sos",
        json={"location": {"lat": 40.3870, "lon": 71.7870}},
        headers=owner_headers,
    )
    assert sos.status_code == 200
    connection = database.connect()
    try:
        sender = connection.execute(
            "SELECT sender FROM sos_alerts WHERE id = ?",
            (sos.json()["alert_id"],),
        ).fetchone()
    finally:
        connection.close()
    assert sender == ("rider",)

    responses = [
        client.post(f"/rides/{ride_id}/match", headers=other_headers),
        client.get(f"/rides/{ride_id}/split?riders=2", headers=other_headers),
        client.get(f"/rides/{ride_id}/driver-location", headers=other_headers),
        client.post(
            f"/rides/{ride_id}/sos",
            json={"location": {"lat": 40.3870, "lon": 71.7870}},
            headers=other_headers,
        ),
    ]
    assert [response.status_code for response in responses] == [404, 404, 404, 404]


def test_only_linked_driver_can_accept_ride(client):
    rider_headers = login_headers(client, "waitingrider")
    requested = client.post("/rides", json=RIDE_REQUEST, headers=rider_headers)
    assert requested.status_code == 200
    ride_id = requested.json()["ride_id"]

    no_token = client.post(f"/rides/{ride_id}/accept")
    assert no_token.status_code == 401

    rider_attempt = client.post(
        f"/rides/{ride_id}/accept",
        headers=rider_headers,
    )
    assert rider_attempt.status_code == 403

    create_driver_account("bobur.driver", "Bobur", "correct-password")
    driver_login = client.post(
        "/login",
        json={"username": "bobur.driver", "password": "correct-password"},
    )
    assert driver_login.status_code == 200
    driver_headers = {
        "Authorization": f"Bearer {driver_login.json()['access_token']}"
    }

    accepted = client.post(f"/rides/{ride_id}/accept", headers=driver_headers)
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assigned_driver = database.get_ride_driver(ride_id)
    assert assigned_driver is not None
    assert assigned_driver[0] == "Bobur"

    salt, password_hash = create_password("correct-password")
    assert database.create_user(
        "unlinked.driver",
        password_hash,
        salt,
        "driver",
    )
    unlinked_login = client.post(
        "/login",
        json={"username": "unlinked.driver", "password": "correct-password"},
    )
    assert unlinked_login.status_code == 200
    unlinked_headers = {
        "Authorization": f"Bearer {unlinked_login.json()['access_token']}"
    }
    unlinked_attempt = client.post(
        f"/rides/{ride_id}/accept",
        headers=unlinked_headers,
    )
    assert unlinked_attempt.status_code == 403
