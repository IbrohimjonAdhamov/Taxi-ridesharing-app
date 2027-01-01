const loginForm = document.getElementById("login-form");
const usernameInput = document.getElementById("username");
const passwordInput = document.getElementById("password");
const loginButton = document.getElementById("login-button");
const message = document.getElementById("message");
const rideList = document.getElementById("ride-list");

let token = null;
let ridePollTimer = null;
let activeRideId = null;
let acceptingRideId = null;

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
    if (ridePollTimer) {
      clearTimeout(ridePollTimer);
      ridePollTimer = null;
    }
    rideList.textContent = "";
    await loadRides();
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
    if (ridePollTimer) {
      clearTimeout(ridePollTimer);
      ridePollTimer = null;
    }
    rideList.textContent = "";
    message.textContent = "Your login expired. Please log in again.";
  }
  return response;
}

async function loadRides() {
  ridePollTimer = null;
  if (!token || activeRideId !== null || acceptingRideId !== null) {
    return;
  }

  try {
    const response = await authFetch("/driver/rides/available");
    if (!token || activeRideId !== null || acceptingRideId !== null) {
      return;
    }
    if (response.status === 401) {
      return;
    }

    const data = await response.json();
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

    message.textContent = data.length
      ? `${data.length} waiting ride(s).`
      : "No rides waiting right now.";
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

async function acceptRide(rideId) {
  if (!token || activeRideId !== null || acceptingRideId !== null) {
    return;
  }

  acceptingRideId = rideId;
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
      rideList.textContent = "";
      message.textContent =
        "Ride is no longer available, or you're already busy.";
      ridePollTimer = setTimeout(loadRides, 1500);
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
    if (ridePollTimer) {
      clearTimeout(ridePollTimer);
      ridePollTimer = null;
    }
    rideList.textContent = "";
    message.textContent = `You accepted ride ${rideId}.`;
  } catch (error) {
    acceptingRideId = null;
    if (!token) {
      return;
    }
    message.textContent =
      error instanceof Error ? error.message : String(error);
    ridePollTimer = setTimeout(loadRides, 5000);
  }
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginButton.disabled = true;
  await login(usernameInput.value.trim(), passwordInput.value);
  loginButton.disabled = false;
});
