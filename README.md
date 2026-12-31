# SENTINEL

**IoT Security Management System | v1.0.0**

SENTINEL is an IoT security prototype designed to monitor motion and door activity, trigger a local intrusion alarm, and provide remote security control through a web dashboard. It combines ESP32-C3 firmware, encrypted MQTT communication, a Python backend, persistent event storage, and a responsive black-and-amber interface.

The system was developed and functionally tested using Wokwi before physical hardware implementation.

## Features

- Real-time door and motion monitoring
- Physical and dashboard-based ARM/DISARM control
- Local buzzer alarm when an armed system detects motion or an open door
- MQTT communication over TLS through EMQX Cloud
- Separate MQTT device and bridge accounts with topic-based permissions
- Admin login, session-based authentication, and protected control requests
- Live system status and heartbeat-based offline detection
- SQLite activity history, filtering, and CSV export
- MQTT reconnection and clock resynchronization
- Persistent ARM/DISARM state using ESP32 non-volatile storage (NVS)

## System Architecture

```mermaid
flowchart TD
    A["PIR Sensor / Door Switch / Button"] --> B["ESP32-C3 · MicroPython"]
    B --> C["Local Buzzer"]
    B -->|"Telemetry · MQTT over TLS"| D["EMQX Cloud"]
    D --> E["Python MQTT Bridge"]
    E -->|"Authenticated local HTTP"| F["Flask Backend"]
    F <--> G[("SQLite")]
    H["Web Dashboard"] <-->|"Local HTTP · Session / API"| F
    F -->|"ARM/DISARM command · MQTT over TLS"| D
    D -->|"Command subscription"| B
```

The ESP32 handles local sensor monitoring and alarm logic. The broker exchanges messages between the firmware and Python processes; the MQTT bridge forwards telemetry to the Flask API. The dashboard polls the backend and submits control requests, while the firmware validates command expiry and reports its actual security state.

## Technology Stack

| Layer | Technology |
| --- | --- |
| Embedded system | ESP32-C3, MicroPython |
| Hardware simulation | Wokwi |
| IoT messaging | MQTT, EMQX Cloud, TLS |
| Backend | Python, Flask, Paho MQTT |
| Frontend | HTML, CSS, JavaScript |
| Database | SQLite |
| Development tools | VS Code, Git, GitHub |

## Hardware Configuration

| Component | ESP32-C3 GPIO |
| --- | --- |
| PIR motion sensor output | GPIO 8 |
| Door sensor (simulated slide switch) | GPIO 4 |
| Physical ARM/DISARM button | GPIO 7 |
| Buzzer (PWM) | GPIO 5 |

Refer to `firmware/diagram.json` for the simulation wiring. The simulated inputs and pins should be checked against the specifications of the physical board and sensors before real-world use.

## Project Structure

```text
SENTINEL/
├── firmware/
│   ├── main.py
│   ├── secure_mqtt.py
│   ├── emqx_ca.py
│   └── diagram.json
├── static/
│   ├── script.js
│   └── style.css
├── templates/
│   ├── index.html
│   ├── login.html
│   └── history.html
├── app.py
├── auth.py
├── mqtt_bridge.py
├── mqtt_control.py
├── mqtt_control_test.py
├── mqtt_config.example.json
├── requirements.txt
├── .gitignore
└── README.md
```

A public CA certificate may also be included. Local credentials, authentication files, database files, and private keys are intentionally excluded from version control.

## Getting Started

### 1. Prepare the local Python environment

Open a PowerShell terminal in the project folder. Python 3.12 was used for development.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Configure MQTT

Create an EMQX deployment that supports TLS and configure two authenticated users with the following permissions:

| Username | Publish | Subscribe |
| --- | --- | --- |
| sentinel_device | sentinel/telemetry | sentinel/command |
| sentinel_bridge | sentinel/command | sentinel/telemetry |

Deny other topic access by default. Use different strong passwords for the two accounts.

Create a local configuration file from the example:

```powershell
Copy-Item mqtt_config.example.json mqtt_config.json
```

Fill in the deployment's broker host and bridge account credentials in the local file. Place the public CA certificate supplied by the broker in the project root as `emqx-ca.crt`. Do not disable certificate validation or commit credentials to Git.

### 3. Create a local administrator

```powershell
.\.venv\Scripts\python.exe auth.py
```

Follow the interactive setup instructions. Keep generated authentication data and local application keys private.

### 4. Prepare the firmware in Wokwi

Create a MicroPython ESP32-C3 simulation in Wokwi using the contents of the `firmware/` directory.

- Replace the placeholder broker hostname in `secure_mqtt.py` with your own deployment hostname.
- Use the correct public CA certificate for that deployment. If necessary, regenerate the Python certificate module from the downloaded certificate in the project folder:

  ```powershell
  .\.venv\Scripts\python.exe -c "from pathlib import Path; Path('emqx_ca.py').write_text('CA_PEM = ' + repr(Path('emqx-ca.crt').read_text().strip()), encoding='utf-8')"
  ```

  Copy the generated module into the Wokwi project.
- Ensure the MicroPython MQTT dependency (`umqtt.simple`) is available in the simulation.
- Start the simulation and enter the **device account password** when prompted in the serial monitor.

The firmware is intended to run on MicroPython, not the desktop Python virtual environment.

### 5. Run the backend

Open two terminals in the project folder.

**Terminal 1 — Flask dashboard**

```powershell
.\.venv\Scripts\python.exe app.py
```

**Terminal 2 — MQTT bridge**

```powershell
.\.venv\Scripts\python.exe mqtt_bridge.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) and sign in using the local administrator account.

With the simulation and both Python processes running, the dashboard should receive sensor updates and enable the remote controls.

### Optional: Command-line control test

Use a separate terminal while the firmware is connected:

```powershell
.\.venv\Scripts\python.exe mqtt_control_test.py arm
.\.venv\Scripts\python.exe mqtt_control_test.py disarm
```

Confirm the resulting mode through device telemetry rather than relying solely on the MQTT publication acknowledgment.

## MQTT Topics

| Topic | Purpose |
| --- | --- |
| `sentinel/telemetry` | Door, motion, armed state and alarm status |
| `sentinel/command` | Remote ARM/DISARM requests with an expiry timestamp |

Example telemetry:

```json
{
  "door_open": false,
  "motion": false,
  "armed": true,
  "alarm": false
}
```

The firmware sends updates when the state changes and periodic heartbeats approximately every 20 seconds. The dashboard considers the device offline after 60 seconds without fresh telemetry.

## Functional Testing

The following behaviors were manually verified during development using the Wokwi simulation and local backend:

| Test | Result |
| --- | --- |
| Motion and door detection | Passed |
| Local and remote ARM/DISARM | Passed |
| Intrusion alarm activation and deactivation | Passed |
| Admin login/logout and unauthorized telemetry rejection | Passed |
| TLS MQTT connection and topic authorization | Passed |
| Activity history and CSV export | Passed |
| Offline detection and recovery after bridge restart | Passed |
| Local alarm operation without the MQTT bridge | Passed |
| ESP32 reboot and reconnection | Passed |
| Command expiry rejection and clock resynchronization | Passed |
| Persistent security state after simulated device reset | Passed |

These results reflect manual development tests, not an independent security audit or certification.

## Security and Limitations

- Keep the Flask development server bound to the local machine; do not expose it directly to the internet.
- Never commit broker passwords, admin credentials, tokens, application keys, or databases containing real activity records.
- The firmware requires a device password after startup and uses network time synchronization for certificate and command-time checks.
- Offline detection is heartbeat-based, so it is not instantaneous.
- Synchronous network operations can temporarily delay local processing. Longer-duration tests, full connectivity-loss tests, hardware validation, and stronger replay protection remain future work.
- NVS state restoration has been tested within the simulation; persistence across entirely new simulator sessions and physical power interruptions has not been validated.

**SENTINEL is an educational IoT prototype, not a production-ready or certified security system.**

## Roadmap

- Physical ESP32-C3 hardware implementation and electrical validation
- Extended connectivity-loss and power-interruption testing
- Improved non-blocking network and synchronization handling
- Automated software tests and expanded security testing
- Production deployment design with stronger operational safeguards

---

Developed as a hands-on Information Technology portfolio project exploring embedded systems, IoT networking, software engineering, and secure full-stack application development.
