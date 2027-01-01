import sqlite3

import pytest

import database
from create_driver import create_driver_account


def test_init_db_migrates_existing_driver_table(tmp_path, monkeypatch):
    database_path = tmp_path / "legacy.db"
    monkeypatch.setattr(database, "DB_PATH", database_path)
    connection = sqlite3.connect(database_path)
    try:
        connection.execute(
            """
            CREATE TABLE drivers (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                is_available INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        connection.execute(
            "INSERT INTO drivers (name, latitude, longitude) VALUES (?, ?, ?)",
            ("Bobur", 40.3870, 71.7870),
        )
        connection.execute(
            """
            CREATE TABLE ratings (
                id INTEGER PRIMARY KEY,
                driver_id INTEGER NOT NULL,
                stars INTEGER NOT NULL
            )
            """
        )
        connection.execute(
            "INSERT INTO ratings (driver_id, stars) VALUES (?, ?)",
            (1, 5),
        )
        connection.commit()
    finally:
        connection.close()

    database.init_db()

    connection = database.connect()
    try:
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(drivers)")
        }
        index_exists = connection.execute(
            """
            SELECT 1
            FROM pragma_index_list('drivers')
            WHERE name = 'idx_drivers_user_id' AND "unique" = 1
            """
        ).fetchone()
        indexed_columns = connection.execute(
            "PRAGMA index_info(idx_drivers_user_id)"
        ).fetchall()
        rating_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(ratings)")
        }
        rating_index_exists = connection.execute(
            """
            SELECT 1
            FROM pragma_index_list('ratings')
            WHERE name = 'idx_ratings_ride_id' AND "unique" = 1
            """
        ).fetchone()
        rating_indexed_columns = connection.execute(
            "PRAGMA index_info(idx_ratings_ride_id)"
        ).fetchall()
        legacy_rating = connection.execute(
            "SELECT ride_id FROM ratings WHERE id = 1"
        ).fetchone()
        driver = connection.execute(
            "SELECT name, user_id FROM drivers WHERE name = ?",
            ("Bobur",),
        ).fetchone()
    finally:
        connection.close()

    assert "user_id" in columns
    assert index_exists == (1,)
    assert [row[2] for row in indexed_columns] == ["user_id"]
    assert driver == ("Bobur", None)
    assert "ride_id" in rating_columns
    assert rating_index_exists == (1,)
    assert [row[2] for row in rating_indexed_columns] == ["ride_id"]
    assert legacy_rating == (None,)


def test_create_driver_account_links_existing_driver(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "drivers.db")
    database.init_db()
    database.add_driver("Bobur", 40.3870, 71.7870)

    user_id = create_driver_account("bobur.driver", "Bobur", "correct-password")

    connection = database.connect()
    try:
        user = connection.execute(
            """
            SELECT users.username, users.role, drivers.user_id
            FROM drivers
            JOIN users ON drivers.user_id = users.id
            WHERE drivers.name = ?
            """,
            ("Bobur",),
        ).fetchone()
    finally:
        connection.close()

    assert user == ("bobur.driver", "driver", user_id)
    with pytest.raises(ValueError, match="already has an account"):
        create_driver_account("another.driver", "Bobur", "another-password")


def test_get_available_rides_filters_recent_requested_and_orders_oldest_first(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "available-rides.db")
    database.init_db()
    ride_ids = [
        database.create_ride(
            "Rider",
            (40.38 + index / 100, 71.78 + index / 100),
            (40.40, 71.80),
            10000,
        )
        for index in range(3)
    ]

    connection = database.connect()
    try:
        connection.execute(
            "UPDATE rides SET created_at = datetime('now', '-4 minutes') WHERE id = ?",
            (ride_ids[0],),
        )
        connection.execute(
            "UPDATE rides SET created_at = datetime('now', '-2 minutes') WHERE id = ?",
            (ride_ids[1],),
        )
        connection.execute(
            "UPDATE rides SET created_at = datetime('now', '-6 minutes') WHERE id = ?",
            (ride_ids[2],),
        )
        connection.commit()
    finally:
        connection.close()

    available = database.get_available_rides()

    assert [ride[0] for ride in available] == ride_ids[:2]
    assert available[0][1:] == pytest.approx((40.38, 71.78))
    assert available[1][1:] == pytest.approx((40.39, 71.79))
