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
