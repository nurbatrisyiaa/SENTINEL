
from flask import session
from mqtt_control import send_command
import csv
import io
from flask import Response
import secrets
from auth import auth, get_secret, login_required
from flask import Flask, render_template, request, jsonify
from pathlib import Path
import sqlite3

app = Flask(__name__)
app.secret_key = get_secret()
app.register_blueprint(auth)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax"
)
DB = Path(__file__).with_name("sentinel.db")
TOKEN_FILE = Path(__file__).with_name("telemetry.key")

if not TOKEN_FILE.exists():
    TOKEN_FILE.write_text(secrets.token_hex(32))

API_TOKEN = TOKEN_FILE.read_text().strip()

OFFLINE_TIMEOUT = 60


def init_db():
    with sqlite3.connect(DB) as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                door_open INTEGER NOT NULL,
                motion INTEGER NOT NULL,
                armed INTEGER NOT NULL,
                alarm INTEGER NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS device_status (
                id INTEGER PRIMARY KEY,
                door_open INTEGER NOT NULL,
                motion INTEGER NOT NULL,
                armed INTEGER NOT NULL,
                alarm INTEGER NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)


@app.route("/")
@login_required
def dashboard():
    return render_template("index.html")


@app.route("/api/telemetry", methods=["POST"])
def telemetry():

    provided = request.headers.get("Authorization", "")
    expected = f"Bearer {API_TOKEN}"

    if not secrets.compare_digest(
        provided.encode(), expected.encode()
    ):
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json(silent=True)
    fields = ["door_open", "motion", "armed", "alarm"]

    if not isinstance(data, dict) or any(
        not isinstance(data.get(field), bool)
        for field in fields
    ):
        return jsonify({"error": "Invalid sensor data"}), 400

    values = tuple(int(data[field]) for field in fields)

    with sqlite3.connect(DB) as conn:

        conn.execute("BEGIN IMMEDIATE")

        previous = conn.execute("""
            SELECT door_open, motion, armed, alarm
            FROM device_status
            WHERE id = 1
        """).fetchone()

        if previous != values:
            conn.execute("""
                INSERT INTO events
                (door_open, motion, armed, alarm)
                VALUES (?, ?, ?, ?)
            """, values)

        conn.execute("""
            INSERT INTO device_status
            (id, door_open, motion, armed, alarm)
            VALUES (1, ?, ?, ?, ?)

            ON CONFLICT(id) DO UPDATE SET
                door_open = excluded.door_open,
                motion = excluded.motion,
                armed = excluded.armed,
                alarm = excluded.alarm,
                timestamp = CURRENT_TIMESTAMP
        """, values)

    return jsonify({"message": "Data saved successfully"})


@app.route("/api/status")
@login_required
def status():

    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row

        device = conn.execute("""
            SELECT *,
            CAST(strftime('%s', 'now') AS INTEGER) -
            CAST(strftime('%s', timestamp) AS INTEGER)
            AS seconds_ago
            FROM device_status
            WHERE id = 1
        """).fetchone()

        rows = conn.execute("""
            SELECT * FROM events
            ORDER BY id DESC
            LIMIT 10
        """).fetchall()

    online = (
        device is not None
        and 0 <= device["seconds_ago"] <= OFFLINE_TIMEOUT
    )

    return jsonify({
        "online": online,
        "status": dict(device) if device else None,
        "events": [dict(row) for row in rows]
    })


@app.route("/history")
@login_required
def history():

    selected = request.args.get("filter", "all")

    filters = {
        "all": "",
        "alert": "WHERE alarm = 1",
        "door": "WHERE door_open = 1",
        "motion": "WHERE motion = 1",
        "armed": "WHERE armed = 1",
        "disarmed": "WHERE armed = 0"
    }

    if selected not in filters:
        selected = "all"

    condition = filters[selected]

    page = max(1, request.args.get(
        "page", 1, type=int
    ))

    per_page = 15

    with sqlite3.connect(DB) as conn:

        conn.row_factory = sqlite3.Row

        total = conn.execute(
            f"SELECT COUNT(*) FROM events {condition}"
        ).fetchone()[0]

        total_pages = max(
            1, (total + per_page - 1) // per_page
        )

        page = min(page, total_pages)

        events = conn.execute(f"""
            SELECT * FROM events
            {condition}
            ORDER BY id DESC
            LIMIT ? OFFSET ?
        """, (
            per_page,
            (page - 1) * per_page
        )).fetchall()

    return render_template(
        "history.html",
        events=events,
        selected=selected,
        total=total,
        page=page,
        total_pages=total_pages
    )


@app.route("/history/export")
@login_required
def export_history():

    selected = request.args.get("filter", "all")

    filters = {
        "all": "",
        "alert": "WHERE alarm = 1",
        "door": "WHERE door_open = 1",
        "motion": "WHERE motion = 1",
        "armed": "WHERE armed = 1",
        "disarmed": "WHERE armed = 0"
    }

    if selected not in filters:
        selected = "all"

    condition = filters[selected]

    with sqlite3.connect(DB) as conn:

        conn.row_factory = sqlite3.Row

        events = conn.execute(f"""
            SELECT * FROM events
            {condition}
            ORDER BY id DESC
        """).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Event ID",
        "Timestamp (UTC)",
        "Door Status",
        "Motion Status",
        "Security Mode",
        "Alarm Status"
    ])

    for event in events:

        writer.writerow([
            event["id"],
            event["timestamp"],
            "Open" if event["door_open"] else "Closed",
            "Detected" if event["motion"] else "Clear",
            "Armed" if event["armed"] else "Disarmed",
            "Active" if event["alarm"] else "Off"
        ])

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
                f"attachment; filename=sentinel_{selected}.csv",
            "Cache-Control": "no-store"
        }
    )


@app.route("/api/control", methods=["POST"])
@login_required
def control():

    token = session.get("csrf", "")
    provided = request.headers.get("X-CSRF-Token", "")

    if not token or not secrets.compare_digest(
        provided.encode(), token.encode()
    ):
        return jsonify({"error": "Invalid authorization"}), 403

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid command"}), 400

    target = data.get("armed")

    if type(target) is not bool:
        return jsonify({"error": "Invalid security mode"}), 400

    with sqlite3.connect(DB) as conn:

        device = conn.execute("""
            SELECT
                CAST(strftime('%s', 'now') AS INTEGER) -
                CAST(strftime('%s', timestamp) AS INTEGER)
            FROM device_status
            WHERE id = 1
        """).fetchone()

    if (
        device is None
        or device[0] is None
        or not 0 <= device[0] <= OFFLINE_TIMEOUT
    ):
        return jsonify({"error": "Device offline"}), 409

    try:

        send_command(target)

        return jsonify({
            "message": "Command submitted",
            "armed": target
        }), 202

    except Exception as error:

        print("[CONTROL ERROR]", error)

        return jsonify({
            "error": "Unable to submit MQTT command"
        }), 502

if __name__ == "__main__":
    init_db()
    app.run(port=5000)
