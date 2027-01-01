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

Rider accounts are created through `POST /register` in `/docs`; registration creates rider accounts only. Log in on the rider page after registering.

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

Drivers advance through one status button at a time. The driver page checks the server for the current ride after login and periodically while a ride is active, so it can restore the next step after a refresh and notice when a ride ends. Riders can cancel eligible rides through the status API; cancellation is not currently exposed as a rider-page control.

Other API features include driver location updates, fare splitting, route optimization, ride ratings, and SOS alerts.

## Tests

```powershell
python -m pytest -q
```

## Not finished

- There is no rider sign-up form; riders must register through the API.
- Payment is not processed. “Payment received” only changes the ride status to `completed`.
- Rider-side cancellation, rating, and SOS controls are not present in the web UI, although related API endpoints exist.
- Driver GPS is not collected automatically. The seeded coordinates remain in use until a client updates the driver's location through the API.
