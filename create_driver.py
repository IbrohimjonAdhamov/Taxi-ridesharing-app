import sqlite3
from getpass import getpass

from auth import create_password
from database import connect, init_db


def create_driver_account(
    username: str,
    driver_name: str,
    password: str,
) -> int:
    if not 3 <= len(username) <= 30:
        raise ValueError("Username must be between 3 and 30 characters")
    if not 8 <= len(password) <= 128:
        raise ValueError("Password must be between 8 and 128 characters")

    salt, password_hash = create_password(password)
    connection = connect()
    try:
        with connection:
            driver = connection.execute(
                "SELECT id, user_id FROM drivers WHERE name = ?",
                (driver_name,),
            ).fetchone()
            if driver is None:
                raise ValueError(f"Driver {driver_name!r} does not exist")
            if driver[1] is not None:
                raise ValueError(f"Driver {driver_name!r} already has an account")

            cursor = connection.execute(
                """
                INSERT INTO users (username, password_hash, salt, role)
                VALUES (?, ?, ?, 'driver')
                """,
                (username, password_hash, salt),
            )
            user_id = cursor.lastrowid
            if user_id is None:
                raise RuntimeError("Driver account insert did not return an id")

            cursor = connection.execute(
                """
                UPDATE drivers
                SET user_id = ?
                WHERE id = ? AND user_id IS NULL
                """,
                (user_id, driver[0]),
            )
            if cursor.rowcount == 0:
                raise ValueError(f"Driver {driver_name!r} already has an account")
            return user_id
    except sqlite3.IntegrityError as error:
        if "users.username" in str(error):
            raise ValueError(f"Username {username!r} is already registered") from error
        if "drivers.user_id" in str(error):
            raise ValueError(f"Driver {driver_name!r} already has an account") from error
        raise
    finally:
        connection.close()


def main() -> None:
    init_db()
    username = input("Username for the driver: ").strip()
    driver_name = input("Existing driver name: ").strip()
    password = getpass("Password: ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise ValueError("Passwords do not match")

    user_id = create_driver_account(username, driver_name, password)
    print(f"Created driver account {username!r} (user id {user_id}).")


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        raise SystemExit(f"Could not create driver account: {error}") from error
