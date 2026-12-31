
import json
import secrets
import getpass

from pathlib import Path
from functools import wraps

from flask import (
    Blueprint, render_template, request,
    session, redirect, url_for, jsonify, abort
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

auth = Blueprint("auth", __name__)

ADMIN_FILE = Path(__file__).with_name("admin.json")
SECRET_FILE = Path(__file__).with_name("sentinel.key")


def get_secret():

    if not SECRET_FILE.exists():
        SECRET_FILE.write_text(secrets.token_hex(32))

    return SECRET_FILE.read_text().strip()


def setup_admin():

    username = input("Username: ").strip() or "admin"
    password = getpass.getpass("Password: ")
    confirm = getpass.getpass("Confirm password: ")

    if len(password) < 12:
        print("Password must have at least 12 characters.")
        return

    if password != confirm:
        print("Passwords do not match.")
        return

    account = {
        "username": username,
        "password_hash": generate_password_hash(password)
    }

    ADMIN_FILE.write_text(json.dumps(account, indent=4))

    print("[SUCCESS] Admin account created.")


def login_required(view):

    @wraps(view)
    def wrapped(*args, **kwargs):

        if not session.get("user"):

            if request.path.startswith("/api/"):
                return jsonify({"error": "Unauthorized"}), 401

            return redirect(url_for("auth.login"))

        return view(*args, **kwargs)

    return wrapped


@auth.route("/login", methods=["GET", "POST"])
def login():

    if session.get("user"):
        return redirect(url_for("dashboard"))

    token = session.setdefault("csrf", secrets.token_hex(32))
    error = None

    if request.method == "POST":

        if not secrets.compare_digest(
            request.form.get("csrf", ""), token
        ):
            abort(400)

        if ADMIN_FILE.exists():

            account = json.loads(ADMIN_FILE.read_text())

            username = request.form.get("username", "")
            password = request.form.get("password", "")

            if (
                username == account["username"]
                and check_password_hash(
                    account["password_hash"], password
                )
            ):
                session.clear()
                session["user"] = username
                session["csrf"] = secrets.token_hex(32)

                return redirect(url_for("dashboard"))

        error = "Invalid username or password."

    return render_template(
        "login.html", error=error, csrf=token
    )


@auth.route("/logout", methods=["POST"])
@login_required
def logout():

    if not secrets.compare_digest(
        request.form.get("csrf", ""),
        session.get("csrf", "")
    ):
        abort(400)

    session.clear()

    return redirect(url_for("auth.login"))


if __name__ == "__main__":
    setup_admin()

