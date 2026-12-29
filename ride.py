from enum import Enum
from math import asin, cos, radians, sin, sqrt

class RideStatus(Enum):
    REQUESTED = "requested"
    ACCEPTED = "accepted"
    ARRIVED = "arrived"
    IN_PROGRESS = "in_progress"
    AWAITING_PAYMENT = "awaiting_payment"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_DRIVER_FOUND = "no_driver_found"
    
    
ALLOWED_STATUSES = {
    RideStatus.REQUESTED: {
        RideStatus.ACCEPTED,
        RideStatus.CANCELLED,
        RideStatus.NO_DRIVER_FOUND,
    },
    RideStatus.ACCEPTED: {
        RideStatus.ARRIVED,
        RideStatus.CANCELLED,
    },
    RideStatus.ARRIVED: {
        RideStatus.IN_PROGRESS,
        RideStatus.CANCELLED,
    },
    RideStatus.IN_PROGRESS: {
        RideStatus.AWAITING_PAYMENT,
        RideStatus.CANCELLED,
    },
    RideStatus.AWAITING_PAYMENT: {
        RideStatus.COMPLETED,
    },
    RideStatus.COMPLETED: set(),
    RideStatus.CANCELLED: set(),
    RideStatus.NO_DRIVER_FOUND: set(),
}

def change_status(current_status: RideStatus, new_status: RideStatus) -> RideStatus:
    """
    Change the status of a ride if the transition is allowed.

    :param current_status: The current status of the ride.
    :param new_status: The new status to transition to.
    :return: The new status.
    :raises ValueError: If the transition is not allowed.
    """
    if new_status not in ALLOWED_STATUSES[current_status]:
        raise ValueError(
            f"Cannot go from {current_status.value} to {new_status.value}"
        )
    return new_status


class Ride:
    def __init__(self, rider):
        self.rider = rider
        self.driver = None
        self.status = RideStatus.REQUESTED

    def change_status(self, new_status: RideStatus) -> None:
        self.status = change_status(self.status, new_status)

    def accept(self, driver) -> None:
        self.change_status(RideStatus.ACCEPTED)
        self.driver = driver


class Driver:
    def __init__(self, name: str, location: tuple[float, float]) -> None:
        self.name = name
        self.location = location
        self.is_available = True

    def update_location(self, new_location: tuple[float, float]) -> None:
        self.location = new_location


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
    return 2 * 6371 * asin(sqrt(a))


def find_nearest_driver(pickup, drivers, max_km=5):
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


def match_driver(ride, pickup, drivers):
    driver = find_nearest_driver(pickup, drivers)
    if driver is None:
        ride.change_status(RideStatus.NO_DRIVER_FOUND)
        return

    ride.accept(driver)
    driver.is_available = False


pickup = (40.3864, 71.7864)
drivers = [
    Driver("Bobur", (40.3870, 71.7870)),
    Driver("Jasur", (40.3858, 71.7858)),
    Driver("Aziz", (40.3868, 71.7860)),
]
for driver in drivers:
    driver.is_available = False
drivers[0].is_available = True

ali_ride = Ride("Ali")
vali_ride = Ride("Vali")
match_driver(ali_ride, pickup, drivers)
match_driver(vali_ride, pickup, drivers)

print(ali_ride.status.value)
print(vali_ride.status.value)
