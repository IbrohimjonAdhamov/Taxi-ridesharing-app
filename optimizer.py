from itertools import permutations
from typing import Literal

from matching import distance_km


Location = tuple[float, float]
RiderStops = tuple[Location, Location]
Stop = tuple[int, Literal["pickup", "dropoff"], Location]


def best_route(start: Location, riders: list[RiderStops]) -> list[Stop]:
    stops: list[Stop] = []
    for rider_index, (pickup, dropoff) in enumerate(riders):
        stops.append((rider_index, "pickup", pickup))
        stops.append((rider_index, "dropoff", dropoff))

    shortest_order: list[Stop] = []
    shortest_distance = float("inf")

    for order in permutations(stops):
        picked_up: set[int] = set()
        current = start
        total_distance = 0.0

        for rider_index, stop_type, location in order:
            if stop_type == "dropoff":
                if rider_index not in picked_up:
                    break
            else:
                picked_up.add(rider_index)

            total_distance += distance_km(current, location)
            current = location
        else:
            if total_distance < shortest_distance:
                shortest_order = list(order)
                shortest_distance = total_distance

    return shortest_order
