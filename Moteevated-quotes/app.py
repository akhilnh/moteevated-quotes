"""
Moteevated Quote Intake & Lead Management System
--------------------------------------------------
A real backend replacement for a mailto-based quote form.

Run:
    pip install flask
    python app.py
Then open http://127.0.0.1:5000  (customer quote form)
and   http://127.0.0.1:5000/dashboard  (internal lead dashboard)
"""

import os
import sqlite3
from datetime import datetime
from pathlib import Path

import requests
from flask import Flask, g, render_template, request, redirect, url_for, flash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")  # set a real one via env var when deployed

DB_PATH = Path(__file__).parent / "quotes.db"
EMAIL_LOG_PATH = Path(__file__).parent / "emails_log.txt"

STATUSES = ["New", "Reviewing", "Quoted", "Won", "Lost"]

# ---------- Email config ----------
# Uses Resend (resend.com) — free tier, simplest API for a small app like this.
# Set these as environment variables once you have an account; until then,
# every email is written to emails_log.txt instead, so nothing breaks locally.
RESEND_API_KEY = os.environ.get("RESEND_API_KEY")
FROM_EMAIL = os.environ.get("FROM_EMAIL", "quotes@moteevated.example")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL")  # where YOU get notified of new leads


def send_email(to_address, subject, body):
    """Send an email via Resend if configured; otherwise log it locally.

    This never raises — a broken email send should never block a customer's
    quote submission from being saved.
    """
    if not RESEND_API_KEY:
        with open(EMAIL_LOG_PATH, "a") as f:
            f.write(f"--- {datetime.utcnow().isoformat()} ---\n")
            f.write(f"TO: {to_address}\nSUBJECT: {subject}\n\n{body}\n\n")
        return False

    try:
        response = requests.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {RESEND_API_KEY}"},
            json={
                "from": FROM_EMAIL,
                "to": [to_address],
                "subject": subject,
                "text": body,
            },
            timeout=5,
        )
        return response.ok
    except requests.RequestException:
        # Network hiccup, bad key, etc. — log it and move on rather than crash.
        with open(EMAIL_LOG_PATH, "a") as f:
            f.write(f"--- {datetime.utcnow().isoformat()} (SEND FAILED) ---\n")
            f.write(f"TO: {to_address}\nSUBJECT: {subject}\n\n{body}\n\n")
        return False


# ---------- Database helpers ----------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.execute(
        """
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
        """
    )
    db.commit()
    db.close()


# ---------- Customer-facing quote form ----------

@app.route("/", methods=["GET", "POST"])
def quote_form():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        garment_type = request.form.get("garment_type", "").strip()
        quantity = request.form.get("quantity", "").strip()
        sizes = request.form.get("sizes", "").strip()
        print_locations = ", ".join(request.form.getlist("print_locations"))
        design_notes = request.form.get("design_notes", "").strip()

        errors = []
        if not name:
            errors.append("Name is required.")
        if not email or "@" not in email:
            errors.append("A valid email is required.")
        if not quantity.isdigit():
            errors.append("Quantity must be a number.")

        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("index.html", form=request.form), 400

        db = get_db()
        db.execute(
            """
            INSERT INTO quotes
                (created_at, name, email, phone, garment_type, quantity,
                 sizes, print_locations, design_notes, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'New')
            """,
            (
                datetime.utcnow().isoformat(timespec="seconds"),
                name,
                email,
                phone,
                garment_type,
                int(quantity),
                sizes,
                print_locations,
                design_notes,
            ),
        )
        db.commit()

        # Customer confirmation
        send_email(
            to_address=email,
            subject="We got your quote request — Moteevated",
            body=(
                f"Hi {name},\n\n"
                "Thanks for your quote request. Here's what we received:\n"
                f"- Garment: {garment_type}\n"
                f"- Quantity: {quantity}\n"
                f"- Sizes: {sizes}\n"
                f"- Print locations: {print_locations}\n\n"
                "We'll follow up soon with pricing.\n\n"
                "— Moteevated"
            ),
        )

        # Internal notification, only if an admin address is configured
        if ADMIN_EMAIL:
            send_email(
                to_address=ADMIN_EMAIL,
                subject=f"New quote request: {name}",
                body=(
                    f"New lead from {name} ({email}, {phone}).\n"
                    f"Garment: {garment_type} | Qty: {quantity} | Sizes: {sizes}\n"
                    f"Print locations: {print_locations}\n"
                    f"Notes: {design_notes}\n\n"
                    f"View it: {url_for('dashboard', _external=True)}"
                ),
            )

        return redirect(url_for("thank_you"))

    return render_template("index.html", form={})


@app.route("/thank-you")
def thank_you():
    return render_template("thank_you.html")


# ---------- Internal dashboard ----------

@app.route("/dashboard")
def dashboard():
    status_filter = request.args.get("status", "All")
    db = get_db()
    if status_filter != "All":
        rows = db.execute(
            "SELECT * FROM quotes WHERE status = ? ORDER BY created_at DESC",
            (status_filter,),
        ).fetchall()
    else:
        rows = db.execute("SELECT * FROM quotes ORDER BY created_at DESC").fetchall()

    counts = {
        s: db.execute("SELECT COUNT(*) FROM quotes WHERE status = ?", (s,)).fetchone()[0]
        for s in STATUSES
    }

    return render_template(
        "dashboard.html",
        quotes=rows,
        statuses=STATUSES,
        counts=counts,
        active_filter=status_filter,
    )


@app.route("/dashboard/<int:quote_id>/status", methods=["POST"])
def update_status(quote_id):
    new_status = request.form.get("status")
    if new_status in STATUSES:
        db = get_db()
        db.execute("UPDATE quotes SET status = ? WHERE id = ?", (new_status, quote_id))
        db.commit()
    return redirect(url_for("dashboard"))


init_db()  # runs on import so it works under `python app.py` AND under gunicorn/production

if __name__ == "__main__":
    app.run(debug=True)
