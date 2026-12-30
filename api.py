import requests
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from database import (
    add_driver,
    add_rating as store_rating,
    create_ride,
    get_average_rating,
    get_driver,
    get_drivers as fetch_drivers,
    get_ride_status,
    init_db,
    update_location,
)
from fare import estimate_fare
from matching import distance_km
from routing import get_route


app = FastAPI()


class Point(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class RideRequest(BaseModel):
    rider_name: str = Field(min_length=1)
    pickup: Point
    dropoff: Point


init_db()
add_driver("Bobur", 40.3870, 71.7870)
add_driver("Jasur", 40.3858, 71.7858)
add_driver("Aziz", 40.3868, 71.7860)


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
        distance, _duration_minutes = get_route(pickup, dropoff)
        approximate = False
    except requests.RequestException:
        distance = distance_km(pickup, dropoff)
        approximate = True

    fare = round(estimate_fare(distance, 1.0))
    ride_id = create_ride(ride_request.rider_name, pickup, dropoff, fare)
    return {
        "ride_id": ride_id,
        "fare": fare,
        "approximate": approximate,
    }


@app.get("/rides/{ride_id}")
def read_ride(ride_id: int):
    status = get_ride_status(ride_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Ride not found")
    return {"ride_id": ride_id, "status": status.value}
