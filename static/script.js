
let deviceOnline = false;
let currentArmed = null;
let submitting = false;
let pending = null;

const armButton = document.getElementById("arm-button");
const disarmButton = document.getElementById("disarm-button");
const controlMessage = document.getElementById("control-message");

function updateButtons() {

    const blocked =
        !deviceOnline || submitting || pending !== null;

    armButton.disabled = blocked || currentArmed === true;
    disarmButton.disabled = blocked || currentArmed === false;
}

function checkControlStatus(online, armed) {

    const previousOnline = deviceOnline;

    deviceOnline = online;
    currentArmed = online ? armed : null;

    if (!online) {

        pending = null;
        controlMessage.textContent = "Device offline.";

    } else if (pending !== null) {

        if (armed === pending.target) {

            controlMessage.textContent =
                armed
                ? "Device reports ARMED."
                : "Device reports DISARMED.";

            pending = null;

        } else if (Date.now() > pending.deadline) {

            controlMessage.textContent =
                "No confirmation received from device.";

            pending = null;
        }

    } else if (!previousOnline) {

        controlMessage.textContent = "Remote control ready.";
    }

    updateButtons();
}

async function sendControl(target) {

    if (!deviceOnline || submitting ||
        pending !== null || currentArmed === target) {
        return;
    }

    if (!target && !confirm("Disarm SENTINEL?")) {
        return;
    }

    submitting = true;
    updateButtons();

    controlMessage.textContent = "Sending command...";

    try {

        const response = await fetch("/api/control", {

            method: "POST",

            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token":
                    document.getElementById("csrf-token").value
            },

            body: JSON.stringify({
                armed: target
            })
        });

        if (response.status === 401) {
            window.location.href = "/login";
            return;
        }

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Command failed");
        }

        pending = {
            target: target,
            deadline: Date.now() + 25000
        };

        controlMessage.textContent =
            "Command submitted. Waiting for device status...";

    } catch (error) {

        controlMessage.textContent = error.message;

    } finally {

        submitting = false;
        updateButtons();
    }
}

armButton.addEventListener("click", () => sendControl(true));
disarmButton.addEventListener("click", () => sendControl(false));


async function updateDashboard() {

    const amber = "#D9A441";
    const green = "#4ADE80";
    const red = "#EF4444";
    const gray = "#A0A0A0";

    function update(id, label, color) {

        const element = document.getElementById(id);
        element.textContent = label;
        element.style.color = color;
    }

    function clearSensors() {

        ["door", "motion", "armed", "alarm"].forEach(id => {
            update(id, "--", gray);
        });
    }

    try {

        const response = await fetch("/api/status", {
            cache: "no-store"
        });

        if (response.status === 401) {
            window.location.href = "/login";
            return;
        }

        if (!response.ok) {
            throw new Error("API unavailable");
        }

        const data = await response.json();
        const status = data.status;

        if (!status) {

            update("system-status", "AWAITING CONNECTION", amber);
            clearSensors();
            checkControlStatus(false, null);
            return;
        }

        if (!data.online) {

            update("system-status", "DEVICE OFFLINE", red);

            document.getElementById("connection").textContent =
                "No data received for " +
                status.seconds_ago + " seconds";

            clearSensors();
            checkControlStatus(false, null);

        } else {

            update("door",
                status.door_open ? "OPEN" : "CLOSED",
                status.door_open ? red : green);

            update("motion",
                status.motion ? "DETECTED" : "CLEAR",
                status.motion ? red : green);

            update("armed",
                status.armed ? "ARMED" : "DISARMED",
                amber);

            update("alarm",
                status.alarm ? "ACTIVE" : "OFF",
                status.alarm ? red : green);

            update("system-status",
                status.alarm ? "SECURITY ALERT" :
                status.armed ? "SYSTEM SECURED" : "DISARMED",
                status.alarm ? red : amber);

            document.getElementById("connection").textContent =
                "Simulation online | Last seen: " +
                status.seconds_ago + "s ago";

            checkControlStatus(true, Boolean(status.armed));
        }

        const log = document.getElementById("event-log");
        log.replaceChildren();

        data.events.forEach(event => {

            const row = document.createElement("p");

            row.textContent =
                event.timestamp + " UTC | " +
                (event.alarm ? "Security alert" : "Status update") +
                " | Door: " +
                (event.door_open ? "Open" : "Closed");

            row.style.color = event.alarm ? red : gray;

            log.appendChild(row);
        });

    } catch (error) {

        update("system-status", "SERVER OFFLINE", red);

        document.getElementById("connection").textContent =
            "Unable to connect to Flask server.";

        clearSensors();
        checkControlStatus(false, null);
    }
}

updateDashboard();
setInterval(updateDashboard, 1000);
