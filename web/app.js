const FERGANA = [40.3864, 71.7864];
const map = L.map("map").setView(FERGANA, 13);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);

const riderNameInput = document.getElementById("rider-name");
const pickupValue = document.getElementById("pickup-value");
const dropoffValue = document.getElementById("dropoff-value");
const requestButton = document.getElementById("request-ride");
const clearButton = document.getElementById("clear-selection");
const loginForm = document.getElementById("login-form");
const loginUsernameInput = document.getElementById("login-username");
const loginPasswordInput = document.getElementById("login-password");
const loginButton = document.getElementById("login-button");
const loginMessage = document.getElementById("login-message");
const selectionHelp = document.getElementById("selection-help");
const statusMessage = document.getElementById("status");
const rideSummary = document.getElementById("ride-summary");
const fareValue = document.getElementById("fare");
const fareNote = document.getElementById("fare-note");
const rideStatusValue = document.getElementById("ride-status");

const FRIENDLY_RIDE_STATUSES = {
  requested: "Looking for a driver.",
  accepted: "Your driver is on the way.",
  arrived: "Your driver has arrived.",
  in_progress: "Your ride is in progress.",
  awaiting_payment: "Your ride is finished. Payment is pending.",
  completed: "Your ride is complete.",
  cancelled: "This ride was cancelled.",
  no_driver_found: "No nearby driver was found.",
};
const TRACKED_RIDE_STATUSES = new Set(["accepted", "arrived", "in_progress"]);

let pickup = null;
let dropoff = null;
let pickupMarker = null;
let dropoffMarker = null;
let driverMarker = null;
let routeLine = null;
let rideCreated = false;
let rideInProgress = false;
let activeRideId = null;
let pollTimer = null;
let token = null;

function formatPoint(point) {
  return `${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}`;
}

function setStatus(message, isError = false) {
  statusMessage.textContent = message;
  statusMessage.classList.toggle("error", isError);
}

function updateButtons() {
  const canStartRide = token && pickup && dropoff && riderNameInput.value.trim();
  requestButton.disabled = Boolean(rideInProgress || rideCreated || !canStartRide);
  clearButton.disabled = Boolean(rideInProgress || (!pickup && !dropoff));
}

function updateRouteDisplay() {
  pickupValue.textContent = pickup ? formatPoint(pickup) : "Click the map to choose";
  dropoffValue.textContent = dropoff ? formatPoint(dropoff) : "Click the map after pickup";

  if (pickup && !dropoff) {
    selectionHelp.textContent = "Pickup set. Click the map again to choose drop-off.";
  } else if (pickup && dropoff) {
    selectionHelp.textContent = "Route selected. Clear it to choose another route.";
  } else {
    selectionHelp.textContent = "Click the map once for pickup, then again for drop-off.";
  }

  if (routeLine) {
    map.removeLayer(routeLine);
    routeLine = null;
  }
  if (pickup && dropoff) {
    routeLine = L.polyline([pickup, dropoff], {
      color: "#1769d2",
      dashArray: "7 8",
      weight: 4,
    }).addTo(map);
  }

  updateButtons();
}

map.on("click", (event) => {
  if (rideCreated || rideInProgress) {
    return;
  }

  const point = event.latlng;
  if (!pickup) {
    pickup = point;
    pickupMarker = L.marker(point).addTo(map).bindPopup("Pickup");
  } else if (!dropoff) {
    dropoff = point;
    dropoffMarker = L.marker(point).addTo(map).bindPopup("Drop-off");
  }
  updateRouteDisplay();
});

function clearSelection() {
  if (rideInProgress) {
    return;
  }

  if (pollTimer) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }

  for (const marker of [pickupMarker, dropoffMarker, driverMarker]) {
    if (marker) {
      map.removeLayer(marker);
    }
  }

  pickup = null;
  dropoff = null;
  pickupMarker = null;
  dropoffMarker = null;
  driverMarker = null;
  activeRideId = null;
  rideCreated = false;
  rideSummary.hidden = true;
  rideStatusValue.textContent = "";
  setStatus("Ready when you are.");
  updateRouteDisplay();
}

async function readJson(response) {
  const body = await response.json();
  if (!response.ok) {
    throw new Error(body.detail || `Request failed (${response.status})`);
  }
  return body;
}

async function login(username, password) {
  loginMessage.textContent = "";
  loginMessage.classList.remove("error");

  try {
    const response = await fetch("/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await response.json();
    if (!response.ok) {
      loginMessage.textContent =
        typeof data.detail === "string"
          ? data.detail
          : "Check your username (3-30 characters) and password (8-128 characters).";
      loginMessage.classList.add("error");
      return;
    }

    token = data.access_token;
    loginPasswordInput.value = "";
    loginMessage.textContent = `Logged in as ${data.username}.`;
    updateButtons();
  } catch (error) {
    loginMessage.textContent =
      error instanceof Error ? error.message : String(error);
    loginMessage.classList.add("error");
  }
}

function authFetch(url, options = {}) {
  if (!token) {
    throw new Error("Log in before requesting or tracking a ride.");
  }

  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);
  return fetch(url, { ...options, headers }).then((response) => {
    if (response.status === 401) {
      token = null;
      rideInProgress = false;
      activeRideId = null;
      if (pollTimer) {
        clearTimeout(pollTimer);
        pollTimer = null;
      }
      loginMessage.textContent = "Your login expired. Please log in again.";
      loginMessage.classList.add("error");
      updateButtons();
    }
    return response;
  });
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginButton.disabled = true;
  await login(loginUsernameInput.value.trim(), loginPasswordInput.value);
  loginButton.disabled = false;
});

requestButton.addEventListener("click", async () => {
  if (!pickup || !dropoff || rideInProgress || rideCreated) {
    return;
  }

  if (!token) {
    setStatus("Log in before requesting a ride.", true);
    return;
  }

  const riderName = riderNameInput.value.trim();
  if (!riderName) {
    setStatus("Enter your name before requesting a ride.", true);
    return;
  }

  rideInProgress = true;
  updateButtons();
  setStatus("Requesting your ride...");

  try {
    const ride = await readJson(await authFetch("/rides", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        rider_name: riderName,
        pickup: { lat: pickup.lat, lon: pickup.lng },
        dropoff: { lat: dropoff.lat, lon: dropoff.lng },
      }),
    }));

    rideCreated = true;
    activeRideId = ride.ride_id;
    rideSummary.hidden = false;
    fareValue.textContent = `${new Intl.NumberFormat().format(ride.fare)} UZS`;
    fareNote.textContent = ride.approximate
      ? "Approximate distance estimate"
      : `Surge multiplier: ${ride.surge.toFixed(2)}x`;
    rideStatusValue.textContent = FRIENDLY_RIDE_STATUSES.requested;
    setStatus("Ride requested. Finding a nearby driver...");

    const match = await readJson(await authFetch(`/rides/${ride.ride_id}/match`, {
      method: "POST",
    }));

    if (match.status !== "accepted") {
      rideInProgress = false;
      activeRideId = null;
      rideStatusValue.textContent =
        FRIENDLY_RIDE_STATUSES[match.status] || `Ride status: ${match.status}`;
      setStatus("No nearby driver was found. Clear the route to try again.", true);
      updateButtons();
      return;
    }

    rideStatusValue.textContent = FRIENDLY_RIDE_STATUSES[match.status];
    setStatus(`Driver ${match.driver_name} assigned. Loading location...`);
    pollDriverLocation(ride.ride_id);
  } catch (error) {
    rideInProgress = false;
    setStatus(error instanceof Error ? error.message : String(error), true);
    updateButtons();
  }
});

async function pollDriverLocation(rideId) {
  try {
    const ride = await readJson(await authFetch(`/rides/${rideId}`));
    rideStatusValue.textContent =
      FRIENDLY_RIDE_STATUSES[ride.status] || `Ride status: ${ride.status}`;
    if (ride.status === "requested") {
      pollTimer = setTimeout(() => pollDriverLocation(rideId), 3000);
      return;
    }
    if (!TRACKED_RIDE_STATUSES.has(ride.status)) {
      rideInProgress = false;
      activeRideId = null;
      setStatus("Driver tracking has stopped.");
      updateButtons();
      return;
    }

    const response = await authFetch(`/rides/${rideId}/driver-location`);
    if (response.status === 409) {
      const latestRide = await readJson(await authFetch(`/rides/${rideId}`));
      rideStatusValue.textContent =
        FRIENDLY_RIDE_STATUSES[latestRide.status] || `Ride status: ${latestRide.status}`;
      rideInProgress = false;
      activeRideId = null;
      setStatus("Driver tracking has stopped.");
      updateButtons();
      return;
    }

    const driver = await readJson(response);
    const [lat, lon] = driver.location;
    const location = [lat, lon];
    if (!driverMarker) {
      driverMarker = L.marker(location).addTo(map).bindPopup("Driver");
      map.setView(location, Math.max(map.getZoom(), 14));
    } else {
      driverMarker.setLatLng(location);
    }
    driverMarker.setPopupContent(`Driver ${driver.driver_name}`);
    setStatus(`Following ${driver.driver_name}. Location updates every 3 seconds.`);
    pollTimer = setTimeout(() => pollDriverLocation(rideId), 3000);
  } catch (error) {
    if (!token) {
      return;
    }
    setStatus(
      `Couldn't refresh driver location: ${error instanceof Error ? error.message : String(error)}. Retrying...`,
      true,
    );
    pollTimer = setTimeout(() => pollDriverLocation(rideId), 5000);
  }
}

riderNameInput.addEventListener("input", updateButtons);
clearButton.addEventListener("click", clearSelection);
updateButtons();
