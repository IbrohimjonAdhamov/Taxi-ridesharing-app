from collections.abc import Callable
from math import asin, cos, radians, sin, sqrt

from driver import Driver
from ride import Ride, RideStatus


EARTH_RADIUS_KM = 6371


def distance_km(
    point_a: tuple[float, float], point_b: tuple[float, float]
) -> float:
    lat1, lon1 = map(radians, point_a)
    lat2, lon2 = map(radians, point_b)
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    a = (
        sin(delta_lat / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * asin(sqrt(a))


def find_nearest_driver(
    pickup: tuple[float, float],
    drivers: list[Driver],
    max_km: float = 5,
) -> Driver | None:
    best_driver = None
    best_distance = max_km

    for driver in drivers:
        if not driver.is_available:
            continue

        distance = distance_km(pickup, driver.location)
        if distance <= max_km and (
            best_driver is None or distance < best_distance
        ):
            best_driver = driver
            best_distance = distance

    return best_driver


def match_driver(
    ride: Ride,
    pickup: tuple[float, float],
    drivers: list[Driver],
    says_yes: Callable[[Driver], bool],
) -> None:
    candidates = list(drivers)
    while True:
        driver = find_nearest_driver(pickup, candidates)
        if driver is None:
            ride.change_status(RideStatus.NO_DRIVER_FOUND)
            return

        if says_yes(driver):
            ride.accept(driver)
            driver.is_available = False
            return

        candidates.remove(driver)
