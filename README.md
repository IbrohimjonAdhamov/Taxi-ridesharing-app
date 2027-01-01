# Fergana Taxi

A small FastAPI taxi booking demo with a map-based rider page, a driver dashboard, SQLite storage, fare estimates, and ride status tracking.

## Requirements

- Python 3.10 or newer
- Internet access for OpenStreetMap map tiles and OSRM road-route estimates. If OSRM is unavailable, the app estimates distance using a straight-line fallback.

## Install and run

From the project directory, create and activate a virtual environment, then install the dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Start the app:

```powershell
python -m uvicorn api:app --reload
```

Open:

- Rider page: <http://127.0.0.1:8000/>
- Driver dashboard: <http://127.0.0.1:8000/driver>
- Interactive API docs: <http://127.0.0.1:8000/docs>

The app creates `taxi.db` next to the source files and seeds three driver records (Bobur, Jasur, and Aziz) when it starts. The database is ignored by Git and should not be committed.

### Create accounts

Riders can create an account with **Sign up** on the rider page; registration creates rider accounts only. `POST /register` is also available in `/docs`.

To create a driver login, run this in another terminal while the app has been started at least once:

```powershell
python create_driver.py
```

The script prompts for a username, password, and one of the existing driver names that does not already have an account. Then log in at `/driver`.

## Booking and ride status

The rider selects pickup and drop-off points on the map and requests a ride. The server estimates the fare in UZS and creates the ride as `requested`. The rider page asks the server to match an available nearby driver. A ride created through the API can also be accepted from the driver dashboard while it is still `requested`.

The normal driver status sequence is:

```text
requested → accepted → arrived → in_progress → awaiting_payment → completed
```

Drivers advance through one status button at a time. The driver page checks the server for the current ride after login and periodically while a ride is active, so it can restore the next step after a refresh and notice when a ride ends. Riders and drivers can cancel eligible rides from their pages. Riders can also split the fare, record an SOS alert, and rate the driver after completion. SOS alerts are only stored by the app; they do not notify anyone.

Drivers can opt in to sharing browser geolocation from the dashboard; the rider page polls the latest saved driver location.

## Tests

```powershell
python -m pytest -q
```

## Not finished

- Payment is not processed. “Payment received” only changes the ride status to `completed`.
- SOS alerts do not contact emergency services or notify a person.
- The shared-route planner previews an optimized stop order for up to four riders, but does not book, group, or assign a shared ride.
- Driver location sharing requires the driver to keep the dashboard open, grant browser location permission, and opt in. The seeded coordinates remain until a location update is sent.
- The rider page does not restore an in-progress ride after a page refresh.
