from contextlib import asynccontextmanager
from pathlib import Path
import sqlite3

import requests
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from auth import create_password, create_token, hash_token, verify_password
from database import (
    add_driver,
    add_ride_rating,
    add_sos_alert,
    accept_ride,
    change_ride_status,
    count_free_drivers,
    count_waiting_rides,
    create_ride,
    create_session,
    create_user,
    get_available_rides,
    get_current_ride,
    get_driver_by_user_id,
    get_drivers as fetch_drivers,
    get_ride_fare,
    get_ride_driver,
    get_ride_pickup,
    get_ride_participants,
    get_ride_rider_id,
    get_ride_status,
    get_session_user,
    get_user,
    init_db,
    update_location,
)
from fare import estimate_fare, split_fare, surge_multiplier
from matching import distance_km
from optimizer import best_route
from ride import RideStatus
from routing import get_route
from sos import ALLOWED_SOS_STATUSES


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    add_driver("Bobur", 40.3870, 71.7870)
    add_driver("Jasur", 40.3858, 71.7858)
    add_driver("Aziz", 40.3868, 71.7860)
    yield


app = FastAPI(lifespan=lifespan)
WEB_DIR = Path(__file__).with_name("web")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
bearer = HTTPBearer(auto_error=False)

TRACKABLE_STATUSES = {
    RideStatus.ACCEPTED,
    RideStatus.ARRIVED,
    RideStatus.IN_PROGRESS,
}

ALLOWED_STATUSES_BY_ROLE = {
    "rider": {RideStatus.CANCELLED},
    "driver": {
        RideStatus.ARRIVED,
        RideStatus.IN_PROGRESS,
        RideStatus.AWAITING_PAYMENT,
        RideStatus.COMPLETED,
        RideStatus.CANCELLED,
    },
}


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=30)
    password: str = Field(min_length=8, max_length=128)


@app.get("/", include_in_schema=False)
def map_screen():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/driver", include_in_schema=False)
def driver_screen():
    return FileResponse(WEB_DIR / "driver.html")


@app.get("/driver.js", include_in_schema=False)
def driver_script():
    return FileResponse(WEB_DIR / "driver.js", media_type="text/javascript")


@app.post("/register")
def register(credentials: Credentials):
    salt, password_hash = create_password(credentials.password)
    if not create_user(credentials.username, password_hash, salt, "rider"):
        raise HTTPException(status_code=409, detail="Username is already registered")
    return {"username": credentials.username, "role": "rider"}


@app.post("/login")
def login(credentials: Credentials):
    user = get_user(credentials.username)
    if user is None or not verify_password(credentials.password, user[2], user[1]):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password",
        )

    token = create_token()
    create_session(user[0], hash_token(token))
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": credentials.username,
        "role": user[3],
    }


def current_user(
    auth: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> tuple[int, str, str]:
    if auth is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_session_user(hash_token(auth.credentials))
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_own_ride(ride_id: int, user: tuple[int, str, str]) -> None:
    rider_id = get_ride_rider_id(ride_id)
    if rider_id != user[0]:
        raise HTTPException(status_code=404, detail="Ride not found")


def require_driver(
    user: tuple[int, str, str] = Depends(current_user),
) -> tuple[int, str, str]:
    if user[2] != "driver":
        raise HTTPException(status_code=403, detail="Driver account required")
    return user


@app.get("/driver/rides/available")
def available_rides(
    user: tuple[int, str, str] = Depends(require_driver),
):
    return [
        {
            "ride_id": ride_id,
            "pickup": (latitude, longitude),
        }
        for ride_id, latitude, longitude in get_available_rides()
    ]


@app.get("/driver/rides/current")
def current_driver_ride(
    user: tuple[int, str, str] = Depends(require_driver),
):
    driver = get_driver_by_user_id(user[0])
    if driver is None:
        raise HTTPException(
            status_code=403,
            detail="No driver is linked to this account",
        )

    ride = get_current_ride(driver[0])
    if ride is None:
        return {"ride_id": None, "status": None}
    ride_id, status = ride
    return {"ride_id": ride_id, "status": status}


@app.get("/me")
def read_current_user(
    user: tuple[int, str, str] = Depends(current_user),
):
    return {"username": user[1], "role": user[2]}


class Point(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class RideRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    rider_name: str = Field(min_length=1)
    pickup: Point
    dropoff: Point


class SOSRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: Point


class RiderRoute(BaseModel):
    pickup: Point
    dropoff: Point


class RouteOptimizationRequest(BaseModel):
    start: Point
    riders: list[RiderRoute] = Field(min_length=1, max_length=4)


def driver_to_dict(row: tuple[int, str, float, float, int]) -> dict[str, object]:
    _, name, lat, lon, is_available = row
    return {
        "name": name,
        "location": (lat, lon),
        "is_available": bool(is_available),
    }


@app.post("/routes/optimize")
def optimize_shared_route(request: RouteOptimizationRequest):
    start = (request.start.lat, request.start.lon)
    riders = [
        (
            (rider.pickup.lat, rider.pickup.lon),
            (rider.dropoff.lat, rider.dropoff.lon),
        )
        for rider in request.riders
    ]
    stops = best_route(start, riders)
    return {
        "stops": [
            {
                "rider_index": rider_index,
                "stop_type": stop_type,
                "location": location,
            }
            for rider_index, stop_type, location in stops
        ]
    }


@app.put("/drivers/me/location")
def update_driver_location(
    user: tuple[int, str, str] = Depends(require_driver),
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
):
    driver = get_driver_by_user_id(user[0])
    if driver is None:
        raise HTTPException(
            status_code=403,
            detail="No driver is linked to this account",
        )
    if not update_location(driver[0], lat, lon):
        raise HTTPException(status_code=404, detail="Driver not found")

    row = get_driver_by_user_id(user[0])
    if row is None:
        raise HTTPException(status_code=404, detail="Driver not found")
    return driver_to_dict(row)


@app.post("/rides")
def request_ride(
    ride_request: RideRequest,
    user: tuple[int, str, str] = Depends(current_user),
):
    pickup = (ride_request.pickup.lat, ride_request.pickup.lon)
    dropoff = (ride_request.dropoff.lat, ride_request.dropoff.lon)

    try:
        distance, _ = get_route(pickup, dropoff)
        approximate = False
    except requests.RequestException:
        distance = distance_km(pickup, dropoff)
        approximate = True

    surge = surge_multiplier(count_waiting_rides() + 1, count_free_drivers())
    fare = round(estimate_fare(distance, surge))
    ride_id = create_ride(
        ride_request.rider_name,
        pickup,
        dropoff,
        fare,
        rider_id=user[0],
    )
    return {
        "ride_id": ride_id,
        "fare": fare,
        "approximate": approximate,
        "surge": surge,
    }


@app.get("/rides/{ride_id}")
def read_ride(
    ride_id: int,
    user: tuple[int, str, str] = Depends(current_user),
):
    require_own_ride(ride_id, user)
    status = get_ride_status(ride_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    return {"ride_id": ride_id, "status": status.value}


@app.post("/rides/{ride_id}/rating")
def rate_ride(
    ride_id: int,
    stars: int = Query(ge=1, le=5),
    user: tuple[int, str, str] = Depends(current_user),
):
    if user[2] != "rider":
        raise HTTPException(status_code=403, detail="Rider account required")

    participants = get_ride_participants(ride_id)
    if participants is None or participants[0] != user[0]:
        raise HTTPException(status_code=404, detail="Ride not found")

    if get_ride_status(ride_id) is not RideStatus.COMPLETED:
        raise HTTPException(
            status_code=409,
            detail="Only completed rides can be rated",
        )

    driver_id = participants[1]
    if driver_id is None:
        raise HTTPException(status_code=409, detail="Ride has no assigned driver")

    try:
        add_ride_rating(ride_id, driver_id, stars)
    except sqlite3.IntegrityError as error:
        raise HTTPException(
            status_code=409,
            detail="This ride has already been rated",
        ) from error

    return {"ride_id": ride_id, "stars": stars}


@app.get("/rides/{ride_id}/driver-location")
def driver_location(
    ride_id: int,
    user: tuple[int, str, str] = Depends(current_user),
):
    require_own_ride(ride_id, user)
    status = get_ride_status(ride_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    if status not in TRACKABLE_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="Driver location is unavailable for this ride status",
        )

    driver = get_ride_driver(ride_id)
    if driver is None:
        raise HTTPException(status_code=409, detail="Ride has no assigned driver")
    driver_name, lat, lon = driver
    return {"driver_name": driver_name, "location": (lat, lon)}


@app.post("/rides/{ride_id}/sos")
def create_sos_alert(
    ride_id: int,
    sos_request: SOSRequest,
    user: tuple[int, str, str] = Depends(current_user),
):
    require_own_ride(ride_id, user)
    status = get_ride_status(ride_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    if status not in ALLOWED_SOS_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="SOS alerts are not allowed for this ride status",
        )

    alert_id = add_sos_alert(
        ride_id,
        "rider",
        sos_request.location.lat,
        sos_request.location.lon,
    )
    return {"alert_id": alert_id}


@app.get("/rides/{ride_id}/split")
def split_ride_fare(
    ride_id: int,
    riders: int = Query(ge=1, le=4),
    user: tuple[int, str, str] = Depends(current_user),
):
    require_own_ride(ride_id, user)
    fare = get_ride_fare(ride_id)
    if fare is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    return {
        "ride_id": ride_id,
        "fare": fare,
        "shares": split_fare(fare, riders),
    }


@app.post("/rides/{ride_id}/accept")
def accept_requested_ride(
    ride_id: int,
    user: tuple[int, str, str] = Depends(require_driver),
):
    driver = get_driver_by_user_id(user[0])
    if driver is None:
        raise HTTPException(
            status_code=403,
            detail="No driver is linked to this account",
        )
    if get_ride_status(ride_id) is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    if not accept_ride(ride_id, driver[0]):
        raise HTTPException(
            status_code=409,
            detail="Ride or driver is no longer available",
        )
    return {"ride_id": ride_id, "status": RideStatus.ACCEPTED.value}


@app.post("/rides/{ride_id}/status")
def update_ride_status(
    ride_id: int,
    new_status: RideStatus,
    user: tuple[int, str, str] = Depends(current_user),
):
    participants = get_ride_participants(ride_id)
    if participants is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    rider_id, assigned_driver_id = participants

    if user[2] == "rider":
        is_own_ride = rider_id == user[0]
    elif user[2] == "driver":
        driver = get_driver_by_user_id(user[0])
        is_own_ride = driver is not None and assigned_driver_id == driver[0]
    else:
        is_own_ride = False

    if not is_own_ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    if new_status not in ALLOWED_STATUSES_BY_ROLE.get(user[2], set()):
        raise HTTPException(
            status_code=403,
            detail="Your role cannot set this ride status",
        )

    try:
        changed = change_ride_status(ride_id, new_status)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    if not changed:
        if get_ride_status(ride_id) is None:
            raise HTTPException(status_code=404, detail="Ride not found")
        raise HTTPException(
            status_code=409,
            detail="Ride status changed before the update could be applied",
        )
    return {"ride_id": ride_id, "status": new_status.value}


@app.post("/rides/{ride_id}/match")
def match_ride(
    ride_id: int,
    user: tuple[int, str, str] = Depends(current_user),
):
    require_own_ride(ride_id, user)
    pickup = get_ride_pickup(ride_id)
    if pickup is None:
        raise HTTPException(status_code=404, detail="Ride not found")

    status = get_ride_status(ride_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    if status is not RideStatus.REQUESTED:
        raise HTTPException(status_code=409, detail="Ride is not requested")

    def distance_to_pickup(row: tuple[int, str, float, float, int]) -> float:
        return distance_km(pickup, (row[2], row[3]))

    nearby = sorted(
        [
            row
            for row in fetch_drivers()
            if row[4] and distance_to_pickup(row) <= 5
        ],
        key=distance_to_pickup,
    )

    for driver in nearby:
        if accept_ride(ride_id, driver[0]):
            return {
                "ride_id": ride_id,
                "status": RideStatus.ACCEPTED.value,
                "driver_name": driver[1],
            }

    status = get_ride_status(ride_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    if status is not RideStatus.REQUESTED:
        raise HTTPException(status_code=409, detail="Ride is no longer requested")

    try:
        changed = change_ride_status(ride_id, RideStatus.NO_DRIVER_FOUND)
    except ValueError as error:
        status = get_ride_status(ride_id)
        if status is None:
            raise HTTPException(
                status_code=404,
                detail="Ride not found",
            ) from error
        raise HTTPException(
            status_code=409,
            detail="Ride status changed during matching",
        ) from error

    if not changed:
        status = get_ride_status(ride_id)
        if status is None:
            raise HTTPException(status_code=404, detail="Ride not found")
        raise HTTPException(
            status_code=409,
            detail="Ride status changed during matching",
        )

    return {
        "ride_id": ride_id,
        "status": RideStatus.NO_DRIVER_FOUND.value,
        "driver_name": None,
    }
