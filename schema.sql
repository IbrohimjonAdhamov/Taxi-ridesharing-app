CREATE TABLE IF NOT EXISTS drivers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    is_available INTEGER NOT NULL DEFAULT 1
        CHECK (is_available IN (0, 1))
);

CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER PRIMARY KEY,
    driver_id INTEGER NOT NULL,
    stars INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
    FOREIGN KEY (driver_id) REFERENCES drivers (id)
);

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
    FOREIGN KEY (driver_id) REFERENCES drivers (id)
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
