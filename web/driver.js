const loginForm = document.getElementById("login-form");
const usernameInput = document.getElementById("username");
const passwordInput = document.getElementById("password");
const loginButton = document.getElementById("login-button");
const message = document.getElementById("message");
const rideList = document.getElementById("ride-list");
const locationToggle = document.getElementById("location-toggle");
const locationMessage = document.getElementById("location-message");

let token = null;
let ridePollTimer = null;
let activeRideId = null;
let acceptingRideId = null;
let rideActionPending = false;
let resetMessage = null;
let locationWatchId = null;
let pendingPosition = null;
let locationUpdateInProgress = false;
const STEPS = [
  { label: "Arrived", status: "arrived" },
  { label: "Start ride", status: "in_progress" },
  { label: "Finish ride", status: "awaiting_payment" },
  { label: "Payment received", status: "completed" },
];
const NEXT_STEP = {
  accepted: 0,
  arrived: 1,
  in_progress: 2,
  awaiting_payment: 3,
};
let stepIndex = 0;

async function login(username, password) {
  message.textContent = "";
  try {
    const response = await fetch("/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await response.json();
    if (!response.ok) {
      message.textContent =
        typeof data.detail === "string"
          ? data.detail
          : "Check your username (3-30 characters) and password (8-128 characters).";
      return;
    }

    token = data.access_token;
    passwordInput.value = "";
    locationToggle.disabled = false;
    locationMessage.textContent = "Location sharing is off.";
    if (ridePollTimer) {
      clearTimeout(ridePollTimer);
      ridePollTimer = null;
    }
    rideList.textContent = "";
    await syncWithServer();
  } catch (error) {
    message.textContent =
      error instanceof Error ? error.message : String(error);
  }
}

async function authFetch(url, options = {}) {
  if (!token) {
    throw new Error("Log in before loading rides.");
  }

  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(url, { ...options, headers });
  if (response.status === 401) {
    token = null;
    activeRideId = null;
    acceptingRideId = null;
    rideActionPending = false;
    stepIndex = 0;
    resetMessage = null;
    stopLocationSharing("Your login expired. Location sharing stopped.");
    if (ridePollTimer) {
      clearTimeout(ridePollTimer);
      ridePollTimer = null;
    }
    rideList.textContent = "";
    message.textContent = "Your login expired. Please log in again.";
  }
  return response;
}

function showCurrentRide(data) {
  if (data.ride_id === null) {
    return false;
  }
  if (!Object.prototype.hasOwnProperty.call(NEXT_STEP, data.status)) {
    message.textContent = "The server returned an unknown ride status.";
    scheduleRideSync();
    return true;
  }

  activeRideId = data.ride_id;
  acceptingRideId = null;
  stepIndex = NEXT_STEP[data.status];
  resetMessage = null;
  showStepButton();
  message.textContent =
    `Restored ride ${activeRideId}. Next: ${STEPS[stepIndex].label}.`;
  return true;
}

async function loadRides() {
  ridePollTimer = null;
  if (!token || activeRideId !== null || acceptingRideId !== null) {
    return;
  }

  try {
    const currentResponse = await authFetch("/driver/rides/current");
    if (activeRideId !== null || acceptingRideId !== null) {
      return;
    }
    if (!token || activeRideId !== null || acceptingRideId !== null) {
      return;
    }
    if (currentResponse.status === 401) {
      return;
    }

    const currentRide = await currentResponse.json();
    if (activeRideId !== null || acceptingRideId !== null) {
      return;
    }
    if (!token || activeRideId !== null || acceptingRideId !== null) {
      return;
    }
    if (!currentResponse.ok) {
      message.textContent =
        typeof currentRide.detail === "string"
          ? currentRide.detail
          : "Couldn't check your current ride.";
      ridePollTimer = setTimeout(loadRides, 5000);
      return;
    }
    if (showCurrentRide(currentRide)) {
      return;
    }

    const response = await authFetch("/driver/rides/available");
    if (activeRideId !== null || acceptingRideId !== null) {
      return;
    }
    if (!token || activeRideId !== null || acceptingRideId !== null) {
      return;
    }
    if (response.status === 401) {
      return;
    }

    const data = await response.json();
    if (activeRideId !== null || acceptingRideId !== null) {
      return;
    }
    if (!token || activeRideId !== null || acceptingRideId !== null) {
      return;
    }
    if (!response.ok) {
      rideList.textContent = "";
      message.textContent =
        typeof data.detail === "string"
          ? data.detail
          : "Couldn't load the waiting rides.";
      if (response.status >= 500) {
        ridePollTimer = setTimeout(loadRides, 5000);
      }
      return;
    }

    rideList.textContent = "";
    for (const ride of data) {
      const item = document.createElement("li");
      const details = document.createElement("span");
      const [lat, lon] = ride.pickup;
      details.textContent = `Ride ${ride.ride_id} - pickup ${lat}, ${lon}`;

      const acceptButton = document.createElement("button");
      acceptButton.type = "button";
      acceptButton.textContent = "Accept";
      acceptButton.addEventListener("click", () => acceptRide(ride.ride_id));

      item.append(details, acceptButton);
      rideList.append(item);
    }

    if (resetMessage !== null) {
      message.textContent = resetMessage;
    } else {
      message.textContent = data.length
        ? `${data.length} waiting ride(s).`
        : "No rides waiting right now.";
    }
    ridePollTimer = setTimeout(loadRides, 3000);
  } catch (error) {
    if (!token || activeRideId !== null || acceptingRideId !== null) {
      return;
    }
    message.textContent =
      error instanceof Error ? error.message : String(error);
    ridePollTimer = setTimeout(loadRides, 5000);
  }
}

function scheduleRideSync(delay = 5000) {
  if (!token) {
    return;
  }

  if (ridePollTimer) {
    clearTimeout(ridePollTimer);
  }
  ridePollTimer = setTimeout(() => {
    ridePollTimer = null;
    if (rideActionPending) {
      scheduleRideSync(delay);
      return;
    }
    syncWithServer();
  }, delay);
}

async function syncWithServer() {
  if (!token) {
    return;
  }

  const hadActiveRide = activeRideId !== null;
  if (ridePollTimer) {
    clearTimeout(ridePollTimer);
    ridePollTimer = null;
  }

  try {
    const response = await authFetch("/driver/rides/current");
    if (response.status === 401) {
      return;
    }
    if (rideActionPending) {
      return;
    }

    const data = await response.json();
    if (rideActionPending) {
      return;
    }
    if (!response.ok) {
      message.textContent =
        typeof data.detail === "string"
          ? data.detail
          : "Couldn't check your current ride.";
      scheduleRideSync();
      return;
    }

    if (showCurrentRide(data)) {
      return;
    }

    activeRideId = null;
    acceptingRideId = null;
    stepIndex = 0;
    resetMessage = hadActiveRide ? "This ride has ended." : null;
    rideList.textContent = "";
    await loadRides();
  } catch (error) {
    if (!token) {
      return;
    }

    message.textContent =
      `Couldn't confirm your current ride: ${
        error instanceof Error ? error.message : String(error)
      }. Retrying...`;
    scheduleRideSync();
  }
}

async function acceptRide(rideId) {
  if (!token || activeRideId !== null || acceptingRideId !== null) {
    return;
  }

  acceptingRideId = rideId;
  resetMessage = null;
  if (ridePollTimer) {
    clearTimeout(ridePollTimer);
    ridePollTimer = null;
  }
  message.textContent = `Accepting ride ${rideId}...`;

  try {
    const response = await authFetch(`/rides/${rideId}/accept`, {
      method: "POST",
    });
    if (response.status === 401) {
      return;
    }

    const data = await response.json();
    if (response.status === 409) {
      acceptingRideId = null;
      await syncWithServer();
      return;
    }
    if (!response.ok) {
      acceptingRideId = null;
      message.textContent =
        typeof data.detail === "string"
          ? data.detail
          : "Couldn't accept the ride.";
      if (response.status >= 500) {
        ridePollTimer = setTimeout(loadRides, 5000);
      }
      return;
    }

    activeRideId = rideId;
    acceptingRideId = null;
    stepIndex = 0;
    if (ridePollTimer) {
      clearTimeout(ridePollTimer);
      ridePollTimer = null;
    }
    rideList.textContent = "";
    message.textContent = `You accepted ride ${rideId}.`;
    showStepButton();
  } catch (error) {
    acceptingRideId = null;
    if (!token) {
      return;
    }
    await syncWithServer();
  }
}

function showStepButton() {
  rideList.textContent = "";
  if (activeRideId === null || stepIndex >= STEPS.length) {
    return;
  }

  const step = STEPS[stepIndex];
  const item = document.createElement("li");
  const details = document.createElement("span");
  details.textContent = `Active ride ${activeRideId}`;

  const stepButton = document.createElement("button");
  stepButton.type = "button";
  stepButton.textContent = step.label;

  stepButton.addEventListener("click", async () => {
    if (!token || activeRideId === null || rideActionPending) {
      return;
    }

    rideActionPending = true;
    if (ridePollTimer) {
      clearTimeout(ridePollTimer);
      ridePollTimer = null;
    }
    stepButton.disabled = true;
    message.textContent = `Updating ride ${activeRideId}: ${step.label}...`;

    try {
      const response = await authFetch(
        `/rides/${activeRideId}/status?new_status=${encodeURIComponent(step.status)}`,
        { method: "POST" },
      );
      if (response.status === 401) {
        rideActionPending = false;
        return;
      }

      const data = await response.json();
      if (response.status === 409) {
        rideActionPending = false;
        await syncWithServer();
        return;
      }
      if (!response.ok) {
        rideActionPending = false;
        stepButton.disabled = false;
        message.textContent =
          typeof data.detail === "string"
            ? data.detail
            : `Couldn't update the ride: ${step.label}.`;
        scheduleRideSync();
        return;
      }

      rideActionPending = false;
      stepIndex += 1;
      if (stepIndex >= STEPS.length) {
        await syncWithServer();
        return;
      }

      message.textContent = `Ride ${activeRideId}: ${step.label}.`;
      showStepButton();
    } catch {
      rideActionPending = false;
      if (!token) {
        return;
      }
      await syncWithServer();
    }
  });

  const actions = document.createElement("div");
  actions.className = "ride-actions";
  actions.append(stepButton);

  if (stepIndex < 3) {
    const cancelButton = document.createElement("button");
    cancelButton.type = "button";
    cancelButton.id = "cancel-ride";
    cancelButton.textContent = "Cancel ride";
    cancelButton.addEventListener("click", cancelActiveRide);
    actions.append(cancelButton);
  }

  item.append(details, actions);
  rideList.append(item);
  scheduleRideSync();
}

async function cancelActiveRide() {
  if (
    !token ||
    activeRideId === null ||
    stepIndex >= 3 ||
    rideActionPending ||
    !window.confirm("Cancel this ride?")
  ) {
    return;
  }

  const rideId = activeRideId;
  rideActionPending = true;
  if (ridePollTimer) {
    clearTimeout(ridePollTimer);
    ridePollTimer = null;
  }
  message.textContent = `Cancelling ride ${rideId}...`;

  try {
    const response = await authFetch(
      `/rides/${rideId}/status?new_status=cancelled`,
      { method: "POST" },
    );
    if (response.status === 401) {
      rideActionPending = false;
      return;
    }

    const data = await response.json();
    rideActionPending = false;
    if (response.status === 409) {
      await syncWithServer();
      return;
    }
    if (!response.ok) {
      message.textContent =
        typeof data.detail === "string"
          ? data.detail
          : "Couldn't cancel the ride.";
      scheduleRideSync();
      return;
    }

    await syncWithServer();
  } catch {
    rideActionPending = false;
    if (token) {
      await syncWithServer();
    }
  }
}

function stopLocationSharing(status = "Location sharing is off.") {
  if (locationWatchId !== null) {
    navigator.geolocation.clearWatch(locationWatchId);
    locationWatchId = null;
  }
  pendingPosition = null;
  locationToggle.textContent = "Share my location";
  locationToggle.disabled = !token;
  locationMessage.textContent = status;
}

async function flushLocationUpdate() {
  if (locationUpdateInProgress || !token || locationWatchId === null) {
    return;
  }

  locationUpdateInProgress = true;
  while (pendingPosition && token && locationWatchId !== null) {
    const position = pendingPosition;
    pendingPosition = null;
    const latitude = position.coords.latitude;
    const longitude = position.coords.longitude;

    try {
      const response = await authFetch(
        `/drivers/me/location?lat=${encodeURIComponent(latitude)}&lon=${encodeURIComponent(longitude)}`,
        { method: "PUT" },
      );
      if (response.status === 401) {
        break;
      }

      const data = await response.json();
      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : "Couldn't update your location.",
        );
      }
      if (locationWatchId !== null) {
        locationMessage.textContent =
          `Location shared at ${latitude.toFixed(5)}, ${longitude.toFixed(5)}.`;
      }
    } catch (error) {
      if (token) {
        locationMessage.textContent =
          error instanceof Error ? error.message : String(error);
      }
    }
  }
  locationUpdateInProgress = false;
}

function toggleLocationSharing() {
  if (locationWatchId !== null) {
    stopLocationSharing();
    return;
  }
  if (!token) {
    locationMessage.textContent = "Log in before sharing your location.";
    return;
  }
  if (!navigator.geolocation) {
    locationMessage.textContent =
      "This browser does not support location sharing.";
    return;
  }
  if (!window.isSecureContext) {
    locationMessage.textContent =
      "Location sharing requires HTTPS or localhost.";
    return;
  }

  locationToggle.disabled = true;
  locationMessage.textContent = "Waiting for location permission...";
  try {
    locationWatchId = navigator.geolocation.watchPosition(
      (position) => {
        pendingPosition = position;
        void flushLocationUpdate();
      },
      (error) => {
        stopLocationSharing(`Couldn't get your location: ${error.message}`);
      },
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 },
    );
    locationToggle.textContent = "Stop sharing";
    locationToggle.disabled = false;
    locationMessage.textContent = "Waiting for your current location...";
  } catch (error) {
    stopLocationSharing(
      error instanceof Error
        ? error.message
        : "Couldn't start location sharing.",
    );
  }
}

locationToggle.addEventListener("click", toggleLocationSharing);

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginButton.disabled = true;
  await login(usernameInput.value.trim(), passwordInput.value);
  loginButton.disabled = false;
});
