
import ssl
import ntptime

from umqtt.simple import MQTTClient
from emqx_ca import CA_PEM
from binascii import a2b_base64


BROKER = "YOUR_EMQX_HOST"  # Replace with your EMQX broker hostname

CLIENT_ID = b"sentinel-esp-7c9a4e2bdc31"
USERNAME = b"sentinel_device"


def connect_secure(password, callback):

    print("[TIME] Synchronizing clock...")
    ntptime.settime()
    print("[TIME] Clock synchronized")

    context = ssl.SSLContext(
        ssl.PROTOCOL_TLS_CLIENT
    )

    context.verify_mode = ssl.CERT_REQUIRED

    cert_body = "".join(
        line.strip()
        for line in CA_PEM.splitlines()
        if line.strip() and not line.startswith("-----")
    )

    ca_der = a2b_base64(cert_body)

    context.load_verify_locations(cadata=ca_der)

    print("[TLS] Certificate loaded")

    client = MQTTClient(
        CLIENT_ID,
        BROKER,
        port=8883,
        user=USERNAME,
        password=password,
        keepalive=60,
        ssl=context
    )

    client.connect()

    print("[MQTT] Secure connection established!")

    client.set_callback(callback)
    client.subscribe(b"sentinel/command", qos=1)

    print("[MQTT] Control channel subscribed")

    return client


