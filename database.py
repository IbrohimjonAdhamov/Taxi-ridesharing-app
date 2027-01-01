import sqlite3
from pathlib import Path

from ride import RideStatus, change_status


DB_PATH = Path(__file__).with_name("taxi.db")


class _RideAcceptanceFailed(Exception):
    pass


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    connection = connect()
    try:
        driver_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(drivers)")
        }
        if driver_columns and "user_id" not in driver_columns:
            connection.execute(
                "ALTER TABLE drivers ADD COLUMN user_id INTEGER REFERENCES users(id)"
            )
            connection.commit()

        rating_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(ratings)")
        }
        if rating_columns and "ride_id" not in rating_columns:
            connection.execute(
                "ALTER TABLE ratings ADD COLUMN ride_id INTEGER REFERENCES rides(id)"
            )
            connection.commit()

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


def create_user(
    username: str,
    password_hash: bytes,
    salt: bytes,
    role: str,
) -> bool:
    connection = connect()
    try:
        connection.execute(
            """
            INSERT INTO users (username, password_hash, salt, role)
            VALUES (?, ?, ?, ?)
            """,
            (username, password_hash, salt, role),
        )
        connection.commit()
        return True
    except sqlite3.IntegrityError:
        connection.rollback()
        return False
    finally:
        connection.close()


def get_user(username: str) -> tuple[int, bytes, bytes, str] | None:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            SELECT id, password_hash, salt, role
            FROM users
            WHERE username = ?
            """,
            (username,),
        )
        return cursor.fetchone()
    finally:
        connection.close()


def create_session(user_id: int, token_hash: str) -> None:
    connection = connect()
    try:
        connection.execute(
            """
            INSERT INTO sessions (token_hash, user_id, expires_at)
            VALUES (?, ?, datetime('now', '+1 day'))
            """,
            (token_hash, user_id),
        )
        connection.commit()
    finally:
        connection.close()


def get_session_user(token_hash: str) -> tuple[int, str, str] | None:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            SELECT users.id, users.username, users.role
            FROM sessions
            JOIN users ON sessions.user_id = users.id
            WHERE sessions.token_hash = ?
                AND sessions.expires_at > datetime('now')
            """,
            (token_hash,),
        )
        return cursor.fetchone()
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


def get_driver_by_user_id(
    user_id: int,
) -> tuple[int, str, float, float, int] | None:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            SELECT id, name, latitude, longitude, is_available
            FROM drivers
            WHERE user_id = ?
            """,
            (user_id,),
        )
        return cursor.fetchone()
    finally:
        connection.close()


def add_ride_rating(ride_id: int, driver_id: int, stars: int) -> None:
    connection = connect()
    try:
        connection.execute(
            """
            INSERT INTO ratings (ride_id, driver_id, stars)
            VALUES (?, ?, ?)
            """,
            (ride_id, driver_id, stars),
        )
        connection.commit()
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


def update_location(driver_id: int, lat: float, lon: float) -> bool:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            UPDATE drivers
            SET latitude = ?, longitude = ?
            WHERE id = ?
            """,
            (lat, lon, driver_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def create_ride(
    rider_name: str,
    pickup: tuple[float, float],
    dropoff: tuple[float, float],
    fare: int,
    rider_id: int | None = None,
) -> int:
    pickup_lat, pickup_lon = pickup
    dropoff_lat, dropoff_lon = dropoff
    connection = connect()
    try:
        cursor = connection.execute(
            """
            INSERT INTO rides (
                rider_name,
                pickup_latitude,
                pickup_longitude,
                dropoff_latitude,
                dropoff_longitude,
                fare,
                created_at,
                rider_id
            )
            VALUES (?, ?, ?, ?, ?, ?, datetime('now'), ?)
            """,
            (
                rider_name,
                pickup_lat,
                pickup_lon,
                dropoff_lat,
                dropoff_lon,
                fare,
                rider_id,
            ),
        )
        connection.commit()
        ride_id = cursor.lastrowid
        if ride_id is None:
            raise RuntimeError("Ride insert did not return an id")
        return ride_id
    finally:
        connection.close()


def add_sos_alert(ride_id: int, sender: str, lat: float, lon: float) -> int:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            INSERT INTO sos_alerts (ride_id, sender, latitude, longitude)
            VALUES (?, ?, ?, ?)
            """,
            (ride_id, sender, lat, lon),
        )
        connection.commit()
        alert_id = cursor.lastrowid
        if alert_id is None:
            raise RuntimeError("SOS alert insert did not return an id")
        return alert_id
    finally:
        connection.close()


def get_ride_status(ride_id: int) -> RideStatus | None:
    connection = connect()
    try:
        cursor = connection.execute(
            "SELECT status FROM rides WHERE id = ?",
            (ride_id,),
        )
        row = cursor.fetchone()
        return RideStatus(row[0]) if row is not None else None
    finally:
        connection.close()


def get_current_ride(driver_id: int) -> tuple[int, str] | None:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            SELECT id, status
            FROM rides
            WHERE driver_id = ?
                AND status IN (?, ?, ?, ?)
            ORDER BY id DESC
            LIMIT 1
            """,
            (
                driver_id,
                RideStatus.ACCEPTED.value,
                RideStatus.ARRIVED.value,
                RideStatus.IN_PROGRESS.value,
                RideStatus.AWAITING_PAYMENT.value,
            ),
        )
        row = cursor.fetchone()
        return (row[0], row[1]) if row is not None else None
    finally:
        connection.close()


def get_ride_rider_id(ride_id: int) -> int | None:
    connection = connect()
    try:
        cursor = connection.execute(
            "SELECT rider_id FROM rides WHERE id = ?",
            (ride_id,),
        )
        row = cursor.fetchone()
        return row[0] if row is not None else None
    finally:
        connection.close()


def get_ride_participants(
    ride_id: int,
) -> tuple[int | None, int | None] | None:
    connection = connect()
    try:
        cursor = connection.execute(
            "SELECT rider_id, driver_id FROM rides WHERE id = ?",
            (ride_id,),
        )
        return cursor.fetchone()
    finally:
        connection.close()


def get_ride_pickup(ride_id: int) -> tuple[float, float] | None:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            SELECT pickup_latitude, pickup_longitude
            FROM rides
            WHERE id = ?
            """,
            (ride_id,),
        )
        row = cursor.fetchone()
        return (row[0], row[1]) if row is not None else None
    finally:
        connection.close()


def get_ride_fare(ride_id: int) -> int | None:
    connection = connect()
    try:
        cursor = connection.execute(
            "SELECT fare FROM rides WHERE id = ?",
            (ride_id,),
        )
        row = cursor.fetchone()
        return row[0] if row is not None else None
    finally:
        connection.close()


def get_ride_driver(ride_id: int) -> tuple[str, float, float] | None:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            SELECT drivers.name, drivers.latitude, drivers.longitude
            FROM rides
            JOIN drivers ON rides.driver_id = drivers.id
            WHERE rides.id = ?
            """,
            (ride_id,),
        )
        row = cursor.fetchone()
        return (row[0], row[1], row[2]) if row is not None else None
    finally:
        connection.close()


def count_waiting_rides() -> int:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            SELECT COUNT(*)
            FROM rides
            WHERE status = ?
                AND created_at >= datetime('now', '-5 minutes')
            """,
            (RideStatus.REQUESTED.value,),
        )
        return cursor.fetchone()[0]
    finally:
        connection.close()


def get_available_rides() -> list[tuple[int, float, float]]:
    connection = connect()
    try:
        cursor = connection.execute(
            """
            SELECT id, pickup_latitude, pickup_longitude
            FROM rides
            WHERE status = ?
                AND created_at >= datetime('now', '-5 minutes')
            ORDER BY created_at ASC
            """,
            (RideStatus.REQUESTED.value,),
        )
        return cursor.fetchall()
    finally:
        connection.close()


def count_free_drivers() -> int:
    connection = connect()
    try:
        cursor = connection.execute(
            "SELECT COUNT(*) FROM drivers WHERE is_available = 1"
        )
        return cursor.fetchone()[0]
    finally:
        connection.close()


def change_ride_status(ride_id: int, new_status: RideStatus) -> bool:
    if new_status is RideStatus.ACCEPTED:
        raise ValueError("Accept a ride with accept_ride()")

    connection = connect()
    try:
        with connection:
            cursor = connection.execute(
                "SELECT status, driver_id FROM rides WHERE id = ?",
                (ride_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return False

            current_status = RideStatus(row[0])
            driver_id = row[1]
            updated_status = change_status(current_status, new_status)
            cursor = connection.execute(
                """
                UPDATE rides
                SET status = ?
                WHERE id = ? AND status = ?
                """,
                (updated_status.value, ride_id, current_status.value),
            )
            if cursor.rowcount == 0:
                return False

            if (
                new_status in {RideStatus.COMPLETED, RideStatus.CANCELLED}
                and driver_id is not None
            ):
                connection.execute(
                    "UPDATE drivers SET is_available = 1 WHERE id = ?",
                    (driver_id,),
                )
            return True
    finally:
        connection.close()


def accept_ride(ride_id: int, driver_id: int) -> bool:
    connection = connect()
    try:
        with connection:
            ride_cursor = connection.execute(
                """
                UPDATE rides
                SET driver_id = ?, status = ?
                WHERE id = ? AND status = ?
                """,
                (
                    driver_id,
                    RideStatus.ACCEPTED.value,
                    ride_id,
                    RideStatus.REQUESTED.value,
                ),
            )
            if ride_cursor.rowcount == 0:
                raise _RideAcceptanceFailed

            driver_cursor = connection.execute(
                """
                UPDATE drivers
                SET is_available = 0
                WHERE id = ? AND is_available = 1
                """,
                (driver_id,),
            )
            if driver_cursor.rowcount == 0:
                raise _RideAcceptanceFailed
        return True
    except _RideAcceptanceFailed:
        return False
    finally:
        connection.close()
