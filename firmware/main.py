import ntptime
import time
import sys
import network
import json
from esp32 import NVS
from machine import Pin, PWM
from time import sleep, ticks_ms, ticks_diff
from secure_mqtt import connect_secure


# =====================================
# HARDWARE CONFIGURATION
# =====================================

pir = Pin(8, Pin.IN, Pin.PULL_DOWN)
door = Pin(4, Pin.IN, Pin.PULL_UP)
button = Pin(7, Pin.IN, Pin.PULL_UP)

buzzer = PWM(Pin(5), freq=1000, duty_u16=0)


# =====================================
# MQTT CONFIGURATION
# =====================================

TOPIC = b"sentinel/telemetry"
COMMAND_TOPIC = b"sentinel/command"

device_password = None
mqtt_client = None

last_sent = None
last_publish = ticks_ms()
last_attempt = None


# =====================================
# SYSTEM VARIABLES
# =====================================

state_nvs = None
saved_armed = None
armed = False

try:
    state_nvs = NVS("sentinel")
    stored = state_nvs.get_i32("armed")

    if stored in (0, 1):
        armed = bool(stored)
        saved_armed = armed

    print("[STORAGE] Security state restored")

except OSError:
    print("[STORAGE] No readable saved state")

last_pir = None
last_door = None
last_alarm = None
last_wifi = None

raw_button = button.value()
stable_button = raw_button
changed_at = ticks_ms()

def set_armed(target):

    global armed, last_sent, saved_armed

    armed = bool(target)
    last_sent = None

    if saved_armed == armed:
        return

    try:

        if state_nvs is None:
            raise OSError("Storage unavailable")

        state_nvs.set_i32("armed", int(armed))
        state_nvs.commit()

        saved_armed = armed

        print("[STORAGE] Security state saved")

    except Exception as error:

        print("[STORAGE ERROR]", error)
        print("[WARNING] State may not survive reboot")

# =====================================
# REMOTE COMMAND HANDLER
# =====================================

def on_command(topic, message):

    global armed, last_sent

    if topic != COMMAND_TOPIC:
        return

    try:

        data = json.loads(message.decode())

        if not isinstance(data, dict):
            return

        target = data.get("armed")
        expiry = data.get("expires_at")

        if type(target) is not bool:
            return

        if type(expiry) is not int:
            return

        now = int(time.time())

        if time.gmtime(0)[0] == 2000:
            now += 946684800

        remaining = expiry - now

        # Resynchronize clock if necessary
        if remaining < 0 or remaining > 60:

            print("[TIME] Clock mismatch detected")
            print("[TIME] Resynchronizing...")

            ntptime.settime()

            now = int(time.time())

            if time.gmtime(0)[0] == 2000:
                now += 946684800

            remaining = expiry - now

            print("[TIME] Clock synchronized")

        print("[DEBUG] ESP32 time:", now)
        print("[DEBUG] Command expiry:", expiry)
        print("[DEBUG] Remaining seconds:", remaining)

        # Reject invalid commands after synchronization
        if remaining < 0 or remaining > 60:
            print("[MQTT] Expired command rejected")
            return

        set_armed(target)

        if armed:
            print("[REMOTE] SYSTEM ARMED")
        else:
            print("[REMOTE] SYSTEM DISARMED")

    except Exception as error:

        print("[COMMAND ERROR]", error)
        sys.print_exception(error)

# =====================================
# SYSTEM INITIALIZATION
# =====================================

print("============================")
print("SENTINEL SECURITY SYSTEM")
print("Version 1.0")
print("============================")

print("[SYSTEM] All devices ready")
if armed:
    print("[MODE] ARMED")
else:
    print("[MODE] DISARMED")


# =====================================
# WI-FI CONNECTION
# =====================================

wlan = network.WLAN()
wlan.active(True)

print("[WIFI] Connecting...")

wlan.connect("Wokwi-GUEST", "")


# =====================================
# MAIN LOOP
# =====================================

while True:

    motion = bool(pir.value())
    door_state = bool(door.value())
    button_state = button.value()


    # ---------------------------------
    # PHYSICAL ARM / DISARM BUTTON
    # ---------------------------------

    if button_state != raw_button:

        raw_button = button_state
        changed_at = ticks_ms()

    if ticks_diff(ticks_ms(), changed_at) >= 30:

        if raw_button != stable_button:

            stable_button = raw_button

            if stable_button == 0:

                set_armed(not armed)

                if armed:
                    print("[MODE] SYSTEM ARMED")
                else:
                    print("[MODE] SYSTEM DISARMED")


    # ---------------------------------
    # MOTION DETECTION
    # ---------------------------------

    if motion != last_pir:

        if motion:
            print("[SENSOR] Motion detected!")
        else:
            print("[SENSOR] No motion")

        last_pir = motion


    # ---------------------------------
    # DOOR DETECTION
    # ---------------------------------

    if door_state != last_door:

        if door_state:
            print("[SENSOR] Door opened!")
        else:
            print("[SENSOR] Door closed")

        last_door = door_state


    # ---------------------------------
    # ALARM CONTROL
    # ---------------------------------

    alarm = bool(armed and (motion or door_state))

    if alarm != last_alarm:

        if alarm:

            buzzer.duty_u16(32768)
            print("[ALARM] INTRUSION DETECTED!")

        else:

            buzzer.duty_u16(0)
            print("[ALARM] OFF")

        last_alarm = alarm


    # ---------------------------------
    # WI-FI STATUS
    # ---------------------------------

    connected = wlan.isconnected()

    if connected != last_wifi:

        if connected:

            print("[WIFI] Connected!")
            print("[IP]", wlan.ifconfig()[0])

        else:

            print("[WIFI] Offline")
            mqtt_client = None

        last_wifi = connected


    # ---------------------------------
    # SECURE MQTT CONNECTION
    # ---------------------------------

    if connected:

        if mqtt_client is None:

            if (
                last_attempt is None
                or ticks_diff(
                    ticks_ms(), last_attempt
                ) >= 5000
            ):

                last_attempt = ticks_ms()

                try:

                    print("[MQTT] Connecting...")

                    if device_password is None:

                        device_password = input(
                            "Enter MQTT device password: "
                        ).encode()

                    mqtt_client = connect_secure(
                        device_password,
                        on_command
                    )

                    last_sent = None

                    print("[MQTT] Connected!")

                except Exception as error:

                    print("[MQTT CONNECTION ERROR]", error)
                    sys.print_exception(error)
                    mqtt_client = None


        # -----------------------------
        # TRANSMIT SENSOR DATA
        # -----------------------------

        if mqtt_client is not None:

            data = {
                "door_open": door_state,
                "motion": motion,
                "armed": armed,
                "alarm": alarm
            }

            payload = json.dumps(data)

            if (
                payload != last_sent
                or ticks_diff(
                    ticks_ms(), last_publish
                ) >= 20000
            ):

                try:

                    mqtt_client.publish(
                        TOPIC,
                        payload.encode()
                    )

                    last_sent = payload
                    last_publish = ticks_ms()

                    print("[MQTT] Data transmitted")

                except Exception as error:

                    print("[MQTT PUBLISH ERROR]", error)
                    sys.print_exception(error)
                    mqtt_client = None


    # ---------------------------------
    # RECEIVE REMOTE COMMANDS
    # ---------------------------------

    if mqtt_client is not None:

        try:

            mqtt_client.check_msg()

        except Exception as error:

            print("[MQTT RECEIVE ERROR]", error)
            sys.print_exception(error)
            mqtt_client = None


    sleep(0.02)

