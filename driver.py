class Driver:
    def __init__(self, name: str, location: tuple[float, float]) -> None:
        self.name = name
        self.location = location
        self.is_available = True
        self.ratings: list[int] = []

    def update_location(self, new_location: tuple[float, float]) -> None:
        self.location = new_location

    def add_rating(self, stars: int) -> None:
        if not 1 <= stars <= 5:
            raise ValueError("stars must be between 1 and 5")
        self.ratings.append(stars)

    def average_rating(self) -> float | None:
        if not self.ratings:
            return None
        return sum(self.ratings) / len(self.ratings)
