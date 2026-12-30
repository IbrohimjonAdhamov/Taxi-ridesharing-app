BASE_FEE = 10000
PRICE_PER_KM = 3000


def surge_multiplier(waiting_requests: int, free_drivers: int) -> float:
    if free_drivers == 0:
        return 2.0

    return min(2.0, max(1.0, waiting_requests / free_drivers))


def estimate_fare(distance: float, surge: float) -> float:
    return (BASE_FEE + PRICE_PER_KM * distance) * surge


def split_fare(fare: float, riders: int) -> list[int]:
    if riders < 1:
        raise ValueError("riders must be at least 1")

    total_fare = round(fare)
    base_share = total_fare // riders
    remainder = total_fare % riders
    return [
        base_share + (1 if rider < remainder else 0)
        for rider in range(riders)
    ]
