
import json
import sys
import time

from pathlib import Path
from paho.mqtt import publish

BASE = Path(__file__).parent

config = json.loads(
    (BASE / "mqtt_config.json").read_text()
)

if len(sys.argv) != 2 or sys.argv[1] not in ("arm", "disarm"):
    print("Usage: mqtt_control_test.py arm|disarm")
    sys.exit(1)

armed = sys.argv[1] == "arm"

payload = json.dumps({
    "armed": armed,
    "expires_at": int(time.time()) + 45
})

publish.single(
    "sentinel/command",
    payload=payload,
    qos=1,
    retain=False,
    hostname=config["host"],
    port=8883,
    auth={
        "username": config["username"],
        "password": config["password"]
    },
    tls={
        "ca_certs": str(BASE / "emqx-ca.crt")
    }
)

print("[MQTT] Command submitted.")
print("Requested mode:", "ARMED" if armed else "DISARMED")

