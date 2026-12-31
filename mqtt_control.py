
import json
import time
import threading

from pathlib import Path
import paho.mqtt.client as mqtt

BASE = Path(__file__).parent


def send_command(armed):

    config = json.loads(
        (BASE / "mqtt_config.json").read_text()
    )

    ready = threading.Event()
    acknowledged = threading.Event()
    result = {}

    def on_connect(client, userdata, flags,
                   reason_code, properties):

        result["connect"] = reason_code
        ready.set()

    def on_publish(client, userdata, mid,
                   reason_code, properties):

        result["publish"] = reason_code
        acknowledged.set()

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        protocol=mqtt.MQTTv5
    )

    client.username_pw_set(
        config["username"],
        config["password"]
    )

    client.tls_set(
        ca_certs=str(BASE / "emqx-ca.crt")
    )

    client.on_connect = on_connect
    client.on_publish = on_publish

    client.connect_timeout = 5

    client.connect_async(config["host"], 8883, 30)
    client.loop_start()

    try:

        if not ready.wait(8):
            raise RuntimeError("MQTT connection timeout")

        if result["connect"].is_failure:
            raise RuntimeError("MQTT connection rejected")

        payload = json.dumps({
            "armed": armed,
            "expires_at": int(time.time()) + 45
        })

        info = client.publish(
            "sentinel/command",
            payload=payload,
            qos=1,
            retain=False
        )

        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError("MQTT publish failed")

        if not acknowledged.wait(6):
            raise RuntimeError("MQTT acknowledgement timeout")

        if result["publish"].is_failure:
            raise RuntimeError("MQTT command rejected")

        if result["publish"] == 16:
            raise RuntimeError("No device subscribed")

    finally:

        client.disconnect()
        client.loop_stop()

