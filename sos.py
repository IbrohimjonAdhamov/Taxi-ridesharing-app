from datetime import datetime, timezone

from ride import Ride, RideStatus


ALLOWED_SOS_STATUSES = {
    RideStatus.ACCEPTED,
    RideStatus.ARRIVED,
    RideStatus.IN_PROGRESS,
}


class SOSAlert:
    def __init__(
        self,
        ride: Ride,
        sender: str,
        location: tuple[float, float],
    ) -> None:
        self.ride = ride
        self.sender = sender
        self.location = location
        self.created_at = datetime.now(timezone.utc)


def send_sos(
    ride: Ride,
    sender: str,
    location: tuple[float, float],
) -> SOSAlert:
    if ride.status not in ALLOWED_SOS_STATUSES:
        raise ValueError(f"Cannot send SOS for a ride with status {ride.status.value}")

    return SOSAlert(ride, sender, location)
