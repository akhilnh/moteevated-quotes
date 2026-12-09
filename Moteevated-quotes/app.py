"""Moteevated quote intake and lead management application."""
import hmac
import os
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import requests
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(exist_ok=True)
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=16 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "").lower() == "true",
)
DB_PATH = Path(os.environ.get("DATABASE_PATH", str(INSTANCE_DIR / "quotes.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
EMAIL_LOG_PATH = Path(os.environ.get("EMAIL_LOG_PATH", str(INSTANCE_DIR / "emails_log.txt")))
RESEND_API_KEY = os.environ.get("RESEND_API_KEY")
FROM_EMAIL = os.environ.get("FROM_EMAIL", "")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
STATUSES = ["New", "Reviewing", "Quoted", "Won", "Lost"]


def csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def protect_post_requests():
    if request.method == "POST":
        submitted = request.form.get("_csrf_token", "")
        expected = session.get("_csrf_token", "")
        if not expected or not submitted or not hmac.compare_digest(submitted, expected):
            abort(400, description="Form verification failed. Please go back and try again.")


def dashboard_is_configured():
    return bool(ADMIN_USERNAME and ADMIN_PASSWORD)


def require_dashboard_login():
    if not dashboard_is_configured():
        abort(503, description="Dashboard disabled: configure ADMIN_USERNAME and ADMIN_PASSWORD.")
    if not session.get("dashboard_authenticated"):
        return redirect(url_for("login", next=request.path))
    return None


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=15)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DB_PATH, timeout=15) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""
            CREATE TABLE IF NOT EXISTS quotes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT,
                garment_type TEXT,
                quantity INTEGER,
                sizes TEXT,
                print_locations TEXT,
                design_notes TEXT,
                status TEXT NOT NULL DEFAULT 'New'
            )
        """)


def send_email(to_address, subject, body):
    """Send via Resend; log a failure without losing the saved enquiry."""
    if RESEND_API_KEY and FROM_EMAIL:
        try:
            response = requests.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {RESEND_API_KEY}"},
                json={"from": FROM_EMAIL, "to": [to_address], "subject": subject, "text": body},
                timeout=8,
            )
            if response.ok:
                return True
            failure = f"Resend returned HTTP {response.status_code}: {response.text[:500]}"
        except requests.RequestException as exc:
            failure = f"Resend request failed: {exc}"
    else:
        failure = "Email not configured; message was not sent."
    try:
        with EMAIL_LOG_PATH.open("a", encoding="utf-8") as log:
            log.write(f"--- {datetime.now(timezone.utc).isoformat()} ---\n")
            log.write(f"TO: {to_address}\nSUBJECT: {subject}\nSTATUS: {failure}\n\n{body}\n\n")
    except OSError:
        app.logger.exception("Could not write email fallback log")
    app.logger.warning("Email delivery failed: %s", failure)
    return False


@app.route("/", methods=["GET", "POST"])
def quote_form():
    if request.method == "POST":
        values = {
            key: request.form.get(key, "").strip()[:4000]
            for key in ("name", "email", "phone", "garment_type", "quantity", "sizes", "design_notes")
        }
        locations = [value[:100] for value in request.form.getlist("print_locations")[:10]]
        errors = []
        if not values["name"]:
            errors.append("Name is required.")
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", values["email"]):
            errors.append("A valid email is required.")
        if not values["quantity"].isdigit() or not (1 <= int(values["quantity"] or "0") <= 100000):
            errors.append("Quantity must be between 1 and 100,000.")
        if errors:
            for error in errors:
                flash(error, "error")
            return render_template("index.html", form=values), 400

        quantity = int(values["quantity"])
        print_locations = ", ".join(locations)
        with get_db() as db:
            db.execute("""
                INSERT INTO quotes
                (created_at, name, email, phone, garment_type, quantity, sizes, print_locations, design_notes, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'New')
            """, (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                values["name"], values["email"], values["phone"], values["garment_type"],
                quantity, values["sizes"], print_locations, values["design_notes"],
            ))

        send_email(
            values["email"], "We got your quote request — Moteevated",
            f"Hi {values['name']},\n\nThanks for your quote request.\n"
            f"Garment: {values['garment_type']}\nQuantity: {quantity}\nSizes: {values['sizes']}\n"
            f"Print locations: {print_locations}\n\nWe'll follow up soon.\n\n— Moteevated",
        )
        if ADMIN_EMAIL:
            send_email(
                ADMIN_EMAIL, f"New quote request: {values['name']}",
                f"New lead: {values['name']} ({values['email']}, {values['phone']})\n"
                f"Garment: {values['garment_type']} | Quantity: {quantity}\n"
                f"Print locations: {print_locations}\nNotes: {values['design_notes']}",
            )
        return redirect(url_for("thank_you"))
    return render_template("index.html", form={})


@app.route("/thank-you")
def thank_you():
    return render_template("thank_you.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if not dashboard_is_configured():
        abort(503, description="Dashboard disabled: configure ADMIN_USERNAME and ADMIN_PASSWORD.")
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if hmac.compare_digest(username.encode("utf-8"), ADMIN_USERNAME.encode("utf-8")) and hmac.compare_digest(password.encode("utf-8"), ADMIN_PASSWORD.encode("utf-8")):
            session.clear()
            session["dashboard_authenticated"] = True
            csrf_token()
            destination = request.args.get("next", "")
            if not destination.startswith("/") or destination.startswith("//"):
                destination = url_for("dashboard")
            return redirect(destination)
        flash("Incorrect username or password.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
def dashboard():
    denied = require_dashboard_login()
    if denied:
        return denied
    status_filter = request.args.get("status", "All")
    if status_filter not in ["All", *STATUSES]:
        abort(400, description="Unknown status filter.")
    db = get_db()
    if status_filter == "All":
        rows = db.execute("SELECT * FROM quotes ORDER BY created_at DESC").fetchall()
    else:
        rows = db.execute(
            "SELECT * FROM quotes WHERE status = ? ORDER BY created_at DESC", (status_filter,)
        ).fetchall()
    counts = {
        status: db.execute("SELECT COUNT(*) FROM quotes WHERE status = ?", (status,)).fetchone()[0]
        for status in STATUSES
    }
    return render_template(
        "dashboard.html", quotes=rows, statuses=STATUSES, counts=counts, active_filter=status_filter
    )


@app.route("/dashboard/<int:quote_id>/status", methods=["POST"])
def update_status(quote_id):
    denied = require_dashboard_login()
    if denied:
        return denied
    new_status = request.form.get("status")
    if new_status not in STATUSES:
        abort(400, description="Unknown status.")
    with get_db() as db:
        cursor = db.execute("UPDATE quotes SET status = ? WHERE id = ?", (new_status, quote_id))
        if cursor.rowcount == 0:
            abort(404)
    return redirect(url_for("dashboard"))


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "").lower() == "true")
