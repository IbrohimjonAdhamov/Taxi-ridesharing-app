from contextlib import asynccontextmanager
from typing import Literal

import requests
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from database import (
    add_driver,
    add_rating as store_rating,
    add_sos_alert,
    accept_ride,
    change_ride_status,
    count_free_drivers,
    count_waiting_rides,
    create_ride,
    get_average_rating,
    get_driver,
    get_drivers as fetch_drivers,
    get_ride_fare,
    get_ride_driver,
    get_ride_pickup,
    get_ride_status,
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

TRACKABLE_STATUSES = {
    RideStatus.ACCEPTED,
    RideStatus.ARRIVED,
    RideStatus.IN_PROGRESS,
}


class Point(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class RideRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    rider_name: str = Field(min_length=1)
    pickup: Point
    dropoff: Point


class SOSRequest(BaseModel):
    sender: Literal["rider", "driver"]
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


@app.get("/drivers")
def get_drivers():
    return [driver_to_dict(row) for row in fetch_drivers()]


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


@app.put("/drivers/{name}/location")
def update_driver_location(
    name: str,
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
):
    if not update_location(name, lat, lon):
        raise HTTPException(status_code=404, detail=f"Driver '{name}' not found")

    row = get_driver(name)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Driver '{name}' not found")
    return driver_to_dict(row)


@app.post("/drivers/{name}/ratings")
def rate_driver(name: str, stars: int = Query(ge=1, le=5)):
    if not store_rating(name, stars):
        raise HTTPException(status_code=404, detail=f"Driver '{name}' not found")

    return {
        "name": name,
        "average_rating": get_average_rating(name),
    }


@app.post("/rides")
def request_ride(ride_request: RideRequest):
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
    ride_id = create_ride(ride_request.rider_name, pickup, dropoff, fare)
    return {
        "ride_id": ride_id,
        "fare": fare,
        "approximate": approximate,
        "surge": surge,
    }


@app.get("/rides/{ride_id}")
def read_ride(ride_id: int):
    status = get_ride_status(ride_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    return {"ride_id": ride_id, "status": status.value}


@app.get("/rides/{ride_id}/driver-location")
def driver_location(ride_id: int):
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
def create_sos_alert(ride_id: int, sos_request: SOSRequest):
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
        sos_request.sender,
        sos_request.location.lat,
        sos_request.location.lon,
    )
    return {"alert_id": alert_id}


@app.get("/rides/{ride_id}/split")
def split_ride_fare(ride_id: int, riders: int = Query(ge=1, le=4)):
    fare = get_ride_fare(ride_id)
    if fare is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    return {
        "ride_id": ride_id,
        "fare": fare,
        "shares": split_fare(fare, riders),
    }


@app.post("/rides/{ride_id}/accept")
def accept_requested_ride(ride_id: int, driver_name: str):
    driver = get_driver(driver_name)
    if driver is None:
        raise HTTPException(
            status_code=404,
            detail=f"Driver '{driver_name}' not found",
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
def update_ride_status(ride_id: int, new_status: RideStatus):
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
def match_ride(ride_id: int):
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
