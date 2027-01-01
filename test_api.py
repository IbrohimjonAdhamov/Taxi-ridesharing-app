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
    assert "/routes/optimize" in script.text
    assert 'id="optimize-shared-route"' in page.text

    driver_page = client.get("/driver")
    assert driver_page.status_code == 200
    assert 'id="ride-list"' in driver_page.text
    assert 'src="driver.js"' in driver_page.text

    driver_script = client.get("/driver.js")
    assert driver_script.status_code == 200
    assert "async function loadRides()" in driver_script.text


def test_shared_route_optimization_returns_ordered_stops(client):
    response = client.post(
        "/routes/optimize",
        json={
            "start": {"lat": 0, "lon": 0},
            "riders": [
                {
                    "pickup": {"lat": 0, "lon": 1},
                    "dropoff": {"lat": 0, "lon": 2},
                }
            ],
        },
    )

    assert response.status_code == 200
    assert response.json()["stops"] == [
        {"rider_index": 0, "stop_type": "pickup", "location": [0, 1]},
        {"rider_index": 0, "stop_type": "dropoff", "location": [0, 2]},
    ]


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

    bobur = database.get_driver("Bobur")
    assert bobur is not None
    assert bobur[4] == 1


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


def test_driver_updates_only_their_own_location(client):
    rider_headers = login_headers(client, "locationrider")
    rider_attempt = client.put(
        "/drivers/me/location",
        params={"lat": 40.41, "lon": 71.81},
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
    updated = client.put(
        "/drivers/me/location",
        params={"lat": 40.41, "lon": 71.81},
        headers=driver_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["location"] == [40.41, 71.81]

    invalid_location = client.put(
        "/drivers/me/location",
        params={"lat": 91, "lon": 71.81},
        headers=driver_headers,
    )
    assert invalid_location.status_code == 422

    assert client.get("/drivers").status_code == 404


def test_rider_can_rate_only_their_completed_ride_once(client):
    rider_headers = login_headers(client, "ratingrider")
    other_rider_headers = login_headers(client, "otherratingrider")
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

    unfinished = client.post(
        f"/rides/{ride_id}/rating",
        params={"stars": 5},
        headers=rider_headers,
    )
    assert unfinished.status_code == 409

    accepted = client.post(f"/rides/{ride_id}/accept", headers=driver_headers)
    assert accepted.status_code == 200
    for status in ("arrived", "in_progress", "awaiting_payment", "completed"):
        response = client.post(
            f"/rides/{ride_id}/status",
            params={"new_status": status},
            headers=driver_headers,
        )
        assert response.status_code == 200

    rating = client.post(
        f"/rides/{ride_id}/rating",
        params={"stars": 5},
        headers=rider_headers,
    )
    assert rating.status_code == 200
    assert rating.json() == {"ride_id": ride_id, "stars": 5}

    duplicate = client.post(
        f"/rides/{ride_id}/rating",
        params={"stars": 4},
        headers=rider_headers,
    )
    assert duplicate.status_code == 409

    other_rider = client.post(
        f"/rides/{ride_id}/rating",
        params={"stars": 5},
        headers=other_rider_headers,
    )
    assert other_rider.status_code == 404

    connection = database.connect()
    try:
        saved_rating = connection.execute(
            "SELECT ride_id, driver_id, stars FROM ratings WHERE ride_id = ?",
            (ride_id,),
        ).fetchone()
    finally:
        connection.close()
    bobur = database.get_driver("Bobur")
    assert bobur is not None
    assert saved_rating == (ride_id, bobur[0], 5)


def test_available_rides_are_driver_only_and_hide_accepted_rides(client):
    no_token = client.get("/driver/rides/available")
    assert no_token.status_code == 401
    no_token_current = client.get("/driver/rides/current")
    assert no_token_current.status_code == 401

    rider_headers = login_headers(client, "available-rider")
    rider_access = client.get(
        "/driver/rides/available",
        headers=rider_headers,
    )
    assert rider_access.status_code == 403
    rider_current = client.get(
        "/driver/rides/current",
        headers=rider_headers,
    )
    assert rider_current.status_code == 403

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

    available = client.get(
        "/driver/rides/available",
        headers=driver_headers,
    )
    assert available.status_code == 200
    assert available.json() == [
        {"ride_id": ride_id, "pickup": [40.3870, 71.7870]}
    ]

    accepted = client.post(f"/rides/{ride_id}/accept", headers=driver_headers)
    assert accepted.status_code == 200
    after_accept = client.get(
        "/driver/rides/available",
        headers=driver_headers,
    )
    assert after_accept.status_code == 200
    assert after_accept.json() == []

    current = client.get("/driver/rides/current", headers=driver_headers)
    assert current.status_code == 200
    assert current.json() == {"ride_id": ride_id, "status": "accepted"}

    for status in ("arrived", "in_progress", "awaiting_payment"):
        changed = client.post(
            f"/rides/{ride_id}/status",
            params={"new_status": status},
            headers=driver_headers,
        )
        assert changed.status_code == 200
        current = client.get("/driver/rides/current", headers=driver_headers)
        assert current.status_code == 200
        assert current.json() == {"ride_id": ride_id, "status": status}

    completed = client.post(
        f"/rides/{ride_id}/status",
        params={"new_status": "completed"},
        headers=driver_headers,
    )
    assert completed.status_code == 200
    current = client.get("/driver/rides/current", headers=driver_headers)
    assert current.status_code == 200
    assert current.json() == {"ride_id": None, "status": None}

    cancelled_request = client.post(
        "/rides",
        json=RIDE_REQUEST,
        headers=rider_headers,
    )
    cancelled_ride_id = cancelled_request.json()["ride_id"]
    accepted = client.post(
        f"/rides/{cancelled_ride_id}/accept",
        headers=driver_headers,
    )
    assert accepted.status_code == 200
    cancelled = client.post(
        f"/rides/{cancelled_ride_id}/status",
        params={"new_status": "cancelled"},
        headers=rider_headers,
    )
    assert cancelled.status_code == 200
    current = client.get("/driver/rides/current", headers=driver_headers)
    assert current.status_code == 200
    assert current.json() == {"ride_id": None, "status": None}
