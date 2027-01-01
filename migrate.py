from database import connect


connection = connect()
try:
    columns = {
        row[1] for row in connection.execute("PRAGMA table_info(rides)")
    }
    if "created_at" not in columns:
        connection.execute("ALTER TABLE rides ADD COLUMN created_at TEXT")
        connection.commit()
finally:
    connection.close()
