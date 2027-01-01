from database import connect, init_db


init_db()
connection = connect()
try:
    columns = {
        row[1] for row in connection.execute("PRAGMA table_info(rides)")
    }
    if "created_at" not in columns:
        connection.execute("ALTER TABLE rides ADD COLUMN created_at TEXT")
        connection.commit()
    if "rider_id" not in columns:
        connection.execute(
            "ALTER TABLE rides ADD COLUMN rider_id INTEGER REFERENCES users(id)"
        )
        connection.commit()
finally:
    connection.close()
