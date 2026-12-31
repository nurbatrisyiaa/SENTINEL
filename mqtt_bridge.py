
import json
import urllib.request
from pathlib import Path
import paho.mqtt.client as mqtt

BASE = Path(__file__).parent

config = json.loads(
    (BASE / "mqtt_config.json").read_text()
)

BROKER = config["host"]
USERNAME = config["username"]
PASSWORD = config["password"]

PORT = 8883
TOPIC = "sentinel/telemetry"

API_URL = "http://127.0.0.1:5000/api/telemetry"

API_TOKEN = (
    BASE / "telemetry.key"
).read_text().strip()


def on_connect(client, userdata, flags,
               reason_code, properties):

    if reason_code == 0:
        print("[MQTT] Secure TLS connection established!")
        client.subscribe(TOPIC)
    else:
        print("[ERROR]", reason_code)


def on_subscribe(client, userdata, mid,
                 reason_codes, properties):

    if any(code.is_failure for code in reason_codes):
        print("[ERROR] Subscription denied")
    else:
        print("[MQTT] Subscription authorized")
        print("[MQTT] Waiting for sensor data...")


def on_message(client, userdata, message):

    if message.retain or len(message.payload) > 4096:
        return

    try:

        data = json.loads(message.payload.decode())

        fields = [
            "door_open", "motion", "armed", "alarm"
        ]

        if not isinstance(data, dict):
            return

        if any(
            not isinstance(data.get(field), bool)
            for field in fields
        ):
            return

        state = {
            field: data[field]
            for field in fields
        }

        request = urllib.request.Request(
            API_URL,
            data=json.dumps(state).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {API_TOKEN}"
            },
            method="POST"
        )

        with urllib.request.urlopen(
            request, timeout=5
        ) as response:

            print("[API]", response.read().decode())

        print("[SENSOR]", state)

    except Exception as error:
        print("[ERROR]", error)


client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2
)

client.username_pw_set(USERNAME, PASSWORD)

client.tls_set(
    ca_certs=str(BASE / "emqx-ca.crt")
)

client.on_connect = on_connect
client.on_subscribe = on_subscribe
client.on_message = on_message

print("[SYSTEM] SENTINEL Secure MQTT Bridge")
print("[MQTT] Connecting to EMQX...")

client.connect(BROKER, PORT, 60)
client.loop_forever()
