import requests


def get_route(
    start: tuple[float, float],
    end: tuple[float, float],
) -> tuple[float, float]:
    start_lat, start_lon = start
    end_lat, end_lon = end
    url = (
        "https://router.project-osrm.org/route/v1/driving/"
        f"{start_lon},{start_lat};{end_lon},{end_lat}?overview=false"
    )

    response = requests.get(url, timeout=10)
    response.raise_for_status()
    route = response.json()["routes"][0]
    return route["distance"] / 1000, route["duration"] / 60
