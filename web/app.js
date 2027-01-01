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
const registerButton = document.getElementById("register-button");
const loginMessage = document.getElementById("login-message");
const selectionHelp = document.getElementById("selection-help");
const statusMessage = document.getElementById("status");
const rideSummary = document.getElementById("ride-summary");
const fareValue = document.getElementById("fare");
const fareNote = document.getElementById("fare-note");
const rideStatusValue = document.getElementById("ride-status");
const cancelRideButton = document.getElementById("cancel-ride");
const splitFarePanel = document.getElementById("split-fare-panel");
const splitRidersInput = document.getElementById("split-riders");
const splitFareButton = document.getElementById("split-fare");
const splitResult = document.getElementById("split-result");
const sosPanel = document.getElementById("sos-panel");
const sosButton = document.getElementById("send-sos");
const sosMessage = document.getElementById("sos-message");
const ratingPanel = document.getElementById("rating-panel");
const ratingStarsInput = document.getElementById("rating-stars");
const rateDriverButton = document.getElementById("rate-driver");
const ratingMessage = document.getElementById("rating-message");
const sharedStartValue = document.getElementById("shared-start-value");
const chooseSharedStartButton = document.getElementById("choose-shared-start");
const sharedRidersList = document.getElementById("shared-riders");
const addSharedRiderButton = document.getElementById("add-shared-rider");
const optimizeSharedRouteButton = document.getElementById("optimize-shared-route");
const sharedMapHint = document.getElementById("shared-map-hint");
const sharedRouteMessage = document.getElementById("shared-route-message");
const sharedRouteResults = document.getElementById("shared-route-results");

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
const CANCELLABLE_RIDE_STATUSES = new Set([
  "requested",
  "accepted",
  "arrived",
  "in_progress",
]);

let pickup = null;
let dropoff = null;
let pickupMarker = null;
let dropoffMarker = null;
let driverMarker = null;
let routeLine = null;
let rideCreated = false;
let rideInProgress = false;
let activeRideId = null;
let currentRideId = null;
let currentRideStatus = null;
let ratingSubmitted = false;
let ratingPending = false;
let cancelPending = false;
let pollTimer = null;
let token = null;
let sharedRouteStart = null;
let sharedRiders = [{ pickup: null, dropoff: null }];
let sharedMapTarget = null;
let sharedRoutePending = false;
let sharedRouteMarkers = [];
let sharedRouteLine = null;
let optimizedSharedStops = null;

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

function updateRideControls() {
  const canCancelRide =
    currentRideId !== null &&
    CANCELLABLE_RIDE_STATUSES.has(currentRideStatus);
  cancelRideButton.hidden = !canCancelRide;
  cancelRideButton.disabled = !canCancelRide || cancelPending;
  splitFarePanel.hidden = currentRideId === null;
  sosPanel.hidden =
    currentRideId === null || !TRACKED_RIDE_STATUSES.has(currentRideStatus);
  ratingPanel.hidden =
    currentRideId === null ||
    currentRideStatus !== "completed";
  rateDriverButton.disabled = ratingSubmitted || ratingPending;
}

function setRideStatus(status) {
  currentRideStatus = status;
  rideStatusValue.textContent =
    FRIENDLY_RIDE_STATUSES[status] || `Ride status: ${status}`;
  updateRideControls();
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
  if (sharedRoutePending) {
    return;
  }

  if (sharedMapTarget) {
    setSharedPoint(sharedMapTarget, event.latlng);
    sharedMapTarget = null;
    sharedMapHint.textContent =
      "Choose another point, or optimize the route when all locations are set.";
    return;
  }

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
  currentRideId = null;
  currentRideStatus = null;
  ratingSubmitted = false;
  ratingPending = false;
  cancelPending = false;
  rideCreated = false;
  rideSummary.hidden = true;
  rideStatusValue.textContent = "";
  splitResult.textContent = "";
  sosMessage.textContent = "";
  ratingMessage.textContent = "";
  updateRideControls();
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

function formatSharedPoint(point) {
  return point
    ? `${point.lat.toFixed(5)}, ${point.lon.toFixed(5)}`
    : "Not selected";
}

function invalidateSharedRoute() {
  optimizedSharedStops = null;
  sharedRouteResults.replaceChildren();
  sharedRouteMessage.textContent = "";
  sharedRouteMessage.classList.remove("error");
}

function clearSharedRouteLayers() {
  for (const marker of sharedRouteMarkers) {
    map.removeLayer(marker);
  }
  sharedRouteMarkers = [];
  if (sharedRouteLine) {
    map.removeLayer(sharedRouteLine);
    sharedRouteLine = null;
  }
}

function renderSharedRouteLayers() {
  clearSharedRouteLayers();

  if (sharedRouteStart) {
    sharedRouteMarkers.push(
      L.circleMarker(
        [sharedRouteStart.lat, sharedRouteStart.lon],
        { radius: 8, color: "#7645c4", fillOpacity: 0.9 },
      )
        .bindPopup("Vehicle start")
        .addTo(map),
    );
  }

  sharedRiders.forEach((rider, riderIndex) => {
    for (const stopType of ["pickup", "dropoff"]) {
      const point = rider[stopType];
      if (!point) {
        continue;
      }
      sharedRouteMarkers.push(
        L.circleMarker(
          [point.lat, point.lon],
          {
            radius: 7,
            color: stopType === "pickup" ? "#167d63" : "#e36345",
            fillOpacity: 0.9,
          },
        )
          .bindPopup(`Rider ${riderIndex + 1} ${stopType}`)
          .addTo(map),
      );
    }
  });

  if (sharedRouteStart && optimizedSharedStops) {
    const path = [
      [sharedRouteStart.lat, sharedRouteStart.lon],
      ...optimizedSharedStops.map((stop) => stop.location),
    ];
    sharedRouteLine = L.polyline(path, {
      color: "#7645c4",
      weight: 4,
      opacity: 0.8,
    }).addTo(map);
    map.fitBounds(sharedRouteLine.getBounds().pad(0.15), { maxZoom: 15 });
  }
}

function updateSharedRouteControls() {
  chooseSharedStartButton.disabled = sharedRoutePending;
  addSharedRiderButton.disabled =
    sharedRoutePending || sharedRiders.length >= 4;
  optimizeSharedRouteButton.disabled =
    sharedRoutePending ||
    !sharedRouteStart ||
    sharedRiders.some((rider) => !rider.pickup || !rider.dropoff);
}

function setSharedMapTarget(target, label) {
  if (sharedRoutePending) {
    return;
  }
  sharedMapTarget = target;
  sharedMapHint.textContent = `Click the map to set ${label}.`;
}

function setSharedPoint(target, location) {
  const point = { lat: location.lat, lon: location.lng };
  if (target.kind === "start") {
    sharedRouteStart = point;
    sharedStartValue.textContent = formatSharedPoint(point);
  } else if (target.riderIndex < sharedRiders.length) {
    sharedRiders[target.riderIndex][target.stopType] = point;
    renderSharedRiders();
  }

  invalidateSharedRoute();
  renderSharedRouteLayers();
  updateSharedRouteControls();
}

function renderSharedRiders() {
  sharedRidersList.replaceChildren();
  sharedRiders.forEach((rider, riderIndex) => {
    const fieldset = document.createElement("fieldset");
    fieldset.className = "shared-rider";

    const legend = document.createElement("legend");
    legend.textContent = `Rider ${riderIndex + 1}`;
    fieldset.append(legend);

    for (const stopType of ["pickup", "dropoff"]) {
      const stop = document.createElement("div");
      stop.className = "shared-stop";

      const details = document.createElement("div");
      const label = document.createElement("span");
      label.className = "shared-point-label";
      label.textContent = stopType === "pickup" ? "Pickup" : "Drop-off";
      const value = document.createElement("span");
      value.className = "shared-point-value";
      value.textContent = formatSharedPoint(rider[stopType]);
      details.append(label, value);

      const chooseButton = document.createElement("button");
      chooseButton.type = "button";
      chooseButton.textContent = "Choose on map";
      chooseButton.disabled = sharedRoutePending;
      chooseButton.addEventListener("click", () => {
        setSharedMapTarget(
          { kind: "rider", riderIndex, stopType },
          `Rider ${riderIndex + 1} ${stopType}`,
        );
      });

      stop.append(details, chooseButton);
      fieldset.append(stop);
    }

    if (riderIndex > 0) {
      const removeButton = document.createElement("button");
      removeButton.type = "button";
      removeButton.textContent = "Remove rider";
      removeButton.disabled = sharedRoutePending;
      removeButton.addEventListener("click", () => {
        sharedMapTarget = null;
        sharedMapHint.textContent =
          "Choose a point, then click the map to set its location.";
        sharedRiders.splice(riderIndex, 1);
        invalidateSharedRoute();
        renderSharedRiders();
        renderSharedRouteLayers();
        updateSharedRouteControls();
      });
      fieldset.append(removeButton);
    }

    sharedRidersList.append(fieldset);
  });
  updateSharedRouteControls();
}

async function optimizeSharedRoute() {
  if (optimizeSharedRouteButton.disabled) {
    return;
  }

  sharedRoutePending = true;
  sharedMapTarget = null;
  sharedMapHint.textContent = "Route locations are locked while optimizing.";
  sharedRouteMessage.classList.remove("error");
  sharedRouteMessage.textContent = "Calculating the stop order...";
  sharedRouteResults.replaceChildren();
  updateSharedRouteControls();
  renderSharedRiders();

  try {
    const result = await readJson(
      await fetch("/routes/optimize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          start: sharedRouteStart,
          riders: sharedRiders,
        }),
      }),
    );

    if (
      !Array.isArray(result.stops) ||
      result.stops.length !== sharedRiders.length * 2 ||
      result.stops.some(
        (stop) =>
          !Number.isInteger(stop.rider_index) ||
          stop.rider_index < 0 ||
          stop.rider_index >= sharedRiders.length ||
          !["pickup", "dropoff"].includes(stop.stop_type) ||
          !Array.isArray(stop.location) ||
          stop.location.length !== 2 ||
          !stop.location.every(Number.isFinite),
      )
    ) {
      throw new Error("The server returned an invalid stop order.");
    }

    optimizedSharedStops = result.stops;
    result.stops.forEach((stop) => {
      const item = document.createElement("li");
      item.textContent =
        `Rider ${stop.rider_index + 1} ${stop.stop_type} — ` +
        `${stop.location[0].toFixed(5)}, ${stop.location[1].toFixed(5)}`;
      sharedRouteResults.append(item);
    });
    sharedRouteMessage.textContent =
      "Optimized stop order ready. This preview does not book a shared ride.";
    renderSharedRouteLayers();
  } catch (error) {
    sharedRouteMessage.textContent =
      error instanceof Error ? error.message : String(error);
    sharedRouteMessage.classList.add("error");
  } finally {
    sharedRoutePending = false;
    sharedMapHint.textContent =
      "Choose another point, or optimize the route when all locations are set.";
    updateSharedRouteControls();
    renderSharedRiders();
  }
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

async function register(username, password) {
  loginMessage.textContent = "";
  loginMessage.classList.remove("error");

  try {
    const response = await fetch("/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await response.json();

    if (response.status === 409) {
      loginMessage.textContent = "That username is already taken.";
      loginMessage.classList.add("error");
      return;
    }
    if (response.status === 422) {
      loginMessage.textContent =
        "Username must be 3-30 characters and password must be 8-128 characters.";
      loginMessage.classList.add("error");
      return;
    }
    if (!response.ok) {
      loginMessage.textContent =
        typeof data.detail === "string"
          ? data.detail
          : "Couldn't create your account.";
      loginMessage.classList.add("error");
      return;
    }

    await login(username, password);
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
      currentRideId = null;
      currentRideStatus = null;
      ratingSubmitted = false;
      ratingPending = false;
      cancelPending = false;
      if (pollTimer) {
        clearTimeout(pollTimer);
        pollTimer = null;
      }
      loginMessage.textContent = "Your login expired. Please log in again.";
      loginMessage.classList.add("error");
      updateRideControls();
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

registerButton.addEventListener("click", async () => {
  loginButton.disabled = true;
  registerButton.disabled = true;
  await register(loginUsernameInput.value.trim(), loginPasswordInput.value);
  loginButton.disabled = false;
  registerButton.disabled = false;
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
    currentRideId = ride.ride_id;
    currentRideStatus = "requested";
    ratingSubmitted = false;
    ratingPending = false;
    rideSummary.hidden = false;
    fareValue.textContent = `${new Intl.NumberFormat().format(ride.fare)} UZS`;
    fareNote.textContent = ride.approximate
      ? "Approximate distance estimate"
      : `Surge multiplier: ${ride.surge.toFixed(2)}x`;
    setRideStatus("requested");
    splitResult.textContent = "";
    sosMessage.textContent = "";
    ratingMessage.textContent = "";
    setStatus("Ride requested. Finding a nearby driver...");

    const match = await readJson(await authFetch(`/rides/${ride.ride_id}/match`, {
      method: "POST",
    }));

    if (match.status !== "accepted") {
      rideInProgress = false;
      activeRideId = null;
      setRideStatus(match.status);
      setStatus("No nearby driver was found. Clear the route to try again.", true);
      updateButtons();
      return;
    }

    setRideStatus(match.status);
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
    setRideStatus(ride.status);
    if (ride.status === "requested" || ride.status === "awaiting_payment") {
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
      setRideStatus(latestRide.status);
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

async function cancelCurrentRide() {
  const rideId = currentRideId;
  if (
    rideId === null ||
    !CANCELLABLE_RIDE_STATUSES.has(currentRideStatus) ||
    cancelPending ||
    !window.confirm("Cancel this ride?")
  ) {
    return;
  }

  cancelPending = true;
  updateRideControls();
  if (pollTimer) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }

  try {
    const response = await authFetch(
      `/rides/${rideId}/status?new_status=cancelled`,
      { method: "POST" },
    );
    if (response.status === 401) {
      return;
    }
    if (response.status === 409) {
      await pollDriverLocation(rideId);
      return;
    }

    await readJson(response);
    activeRideId = null;
    rideInProgress = false;
    setRideStatus("cancelled");
    setStatus("Ride cancelled.");
    updateButtons();
  } catch (error) {
    setStatus(
      `Couldn't cancel the ride: ${
        error instanceof Error ? error.message : String(error)
      }`,
      true,
    );
    if (token && activeRideId !== null) {
      pollDriverLocation(rideId);
    }
  } finally {
    cancelPending = false;
    updateRideControls();
  }
}

async function splitCurrentFare() {
  if (currentRideId === null) {
    return;
  }

  const riders = Number(splitRidersInput.value);
  if (!Number.isInteger(riders) || riders < 1 || riders > 4) {
    splitResult.textContent = "Enter a whole number from 1 to 4.";
    return;
  }

  splitFareButton.disabled = true;
  splitResult.textContent = "Calculating fare split...";
  try {
    const response = await authFetch(
      `/rides/${currentRideId}/split?riders=${riders}`,
    );
    if (response.status === 401) {
      return;
    }
    const result = await readJson(response);
    splitResult.textContent = result.shares
      .map(
        (share, index) =>
          `Rider ${index + 1}: ${new Intl.NumberFormat().format(share)} UZS`,
      )
      .join(" · ");
  } catch (error) {
    splitResult.textContent =
      error instanceof Error ? error.message : String(error);
  } finally {
    splitFareButton.disabled = false;
  }
}

async function recordSosAlert() {
  if (currentRideId === null || !TRACKED_RIDE_STATUSES.has(currentRideStatus)) {
    return;
  }
  if (!navigator.geolocation) {
    sosMessage.textContent = "This browser does not provide location access.";
    return;
  }

  const rideId = currentRideId;
  sosButton.disabled = true;
  sosMessage.textContent = "Getting your location...";
  try {
    const position = await new Promise((resolve, reject) => {
      navigator.geolocation.getCurrentPosition(resolve, reject, {
        enableHighAccuracy: true,
        timeout: 10000,
        maximumAge: 5000,
      });
    });
    const response = await authFetch(`/rides/${rideId}/sos`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        location: {
          lat: position.coords.latitude,
          lon: position.coords.longitude,
        },
      }),
    });
    if (response.status === 401) {
      return;
    }

    const result = await readJson(response);
    sosMessage.textContent =
      `Alert ${result.alert_id} recorded. Nobody was notified.`;
  } catch (error) {
    sosMessage.textContent =
      error instanceof Error ? error.message : String(error);
  } finally {
    sosButton.disabled = false;
  }
}

async function rateCurrentDriver() {
  if (
    currentRideId === null ||
    currentRideStatus !== "completed" ||
    ratingSubmitted ||
    ratingPending
  ) {
    return;
  }

  const stars = Number(ratingStarsInput.value);
  if (!Number.isInteger(stars) || stars < 1 || stars > 5) {
    ratingMessage.textContent = "Choose a whole number from 1 to 5.";
    return;
  }

  ratingPending = true;
  updateRideControls();
  try {
    const response = await authFetch(
      `/rides/${currentRideId}/rating?stars=${stars}`,
      { method: "POST" },
    );
    if (response.status === 401) {
      return;
    }
    const result = await readJson(response);
    ratingSubmitted = true;
    ratingMessage.textContent = `Thanks for rating your driver ${result.stars} stars.`;
  } catch (error) {
    ratingMessage.textContent =
      error instanceof Error ? error.message : String(error);
  } finally {
    ratingPending = false;
    updateRideControls();
  }
}

riderNameInput.addEventListener("input", updateButtons);
clearButton.addEventListener("click", clearSelection);
cancelRideButton.addEventListener("click", cancelCurrentRide);
splitFareButton.addEventListener("click", splitCurrentFare);
sosButton.addEventListener("click", recordSosAlert);
rateDriverButton.addEventListener("click", rateCurrentDriver);
chooseSharedStartButton.addEventListener("click", () => {
  setSharedMapTarget({ kind: "start" }, "the vehicle start");
});
addSharedRiderButton.addEventListener("click", () => {
  if (sharedRiders.length >= 4 || sharedRoutePending) {
    return;
  }
  sharedRiders.push({ pickup: null, dropoff: null });
  invalidateSharedRoute();
  renderSharedRiders();
  renderSharedRouteLayers();
});
optimizeSharedRouteButton.addEventListener("click", optimizeSharedRoute);
renderSharedRiders();
updateButtons();
