from enum import Enum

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
