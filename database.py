import sqlite3
from pathlib import Path


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(Path(__file__).with_name("taxi.db"))
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    connection = connect()
    try:
        schema = Path(__file__).with_name("schema.sql").read_text(
            encoding="utf-8"
        )
        connection.executescript(schema)
        connection.commit()
    finally:
        connection.close()


def add_driver(name: str, lat: float, lon: float) -> None:
    connection = connect()
    try:
        connection.execute(
            """
            INSERT OR IGNORE INTO drivers (name, latitude, longitude)
            VALUES (?, ?, ?)
            """,
            (name, lat, lon),
        )
        connection.commit()
    finally:
        connection.close()


def get_drivers() -> list[tuple[int, str, float, float, int]]:
    connection = connect()
    try:
        cursor = connection.execute(
            "SELECT id, name, latitude, longitude, is_available FROM drivers"
        )
        return cursor.fetchall()
    finally:
        connection.close()


def get_driver(name: str) -> tuple[int, str, float, float, int] | None:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            SELECT id, name, latitude, longitude, is_available
            FROM drivers
            WHERE name = ?
            """,
            (name,),
        )
        return cursor.fetchone()
    finally:
        connection.close()


def add_rating(name: str, stars: int) -> bool:
    connection = connect()
    try:
        cursor = connection.execute(
            "SELECT id FROM drivers WHERE name = ?",
            (name,),
        )
        driver = cursor.fetchone()
        if driver is None:
            return False

        connection.execute(
            "INSERT INTO ratings (driver_id, stars) VALUES (?, ?)",
            (driver[0], stars),
        )
        connection.commit()
        return True
    finally:
        connection.close()


def get_average_rating(name: str) -> float | None:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            SELECT AVG(ratings.stars)
            FROM ratings
            JOIN drivers ON ratings.driver_id = drivers.id
            WHERE drivers.name = ?
            """,
            (name,),
        )
        row = cursor.fetchone()
        return row[0] if row is not None else None
    finally:
        connection.close()


def update_location(name: str, lat: float, lon: float) -> bool:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            UPDATE drivers
            SET latitude = ?, longitude = ?
            WHERE name = ?
            """,
            (lat, lon, name),
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()
