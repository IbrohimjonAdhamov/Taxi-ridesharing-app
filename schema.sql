CREATE TABLE IF NOT EXISTS drivers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    is_available INTEGER NOT NULL DEFAULT 1
        CHECK (is_available IN (0, 1)),
    user_id INTEGER,
    FOREIGN KEY (user_id) REFERENCES users (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_drivers_user_id
    ON drivers (user_id);

CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER PRIMARY KEY,
    ride_id INTEGER NOT NULL,
    driver_id INTEGER NOT NULL,
    stars INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
    FOREIGN KEY (ride_id) REFERENCES rides (id),
    FOREIGN KEY (driver_id) REFERENCES drivers (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ratings_ride_id
    ON ratings (ride_id);

CREATE TABLE IF NOT EXISTS rides (
    id INTEGER PRIMARY KEY,
    rider_name TEXT NOT NULL,
    driver_id INTEGER,
    pickup_latitude REAL NOT NULL,
    pickup_longitude REAL NOT NULL,
    dropoff_latitude REAL NOT NULL,
    dropoff_longitude REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'requested'
        CHECK (
            status IN (
                'requested',
                'accepted',
                'arrived',
                'in_progress',
                'awaiting_payment',
                'completed',
                'cancelled',
                'no_driver_found'
            )
        ),
    fare INTEGER NOT NULL,
    created_at TEXT,
        rider_id INTEGER,
        FOREIGN KEY (driver_id) REFERENCES drivers (id),
        FOREIGN KEY (rider_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS sos_alerts (
    id INTEGER PRIMARY KEY,
    ride_id INTEGER NOT NULL,
    sender TEXT NOT NULL CHECK (sender IN ('rider', 'driver')),
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ride_id) REFERENCES rides (id)
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash BLOB NOT NULL,
    salt BLOB NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('rider', 'driver'))
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY NOT NULL,
    user_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id)
);
