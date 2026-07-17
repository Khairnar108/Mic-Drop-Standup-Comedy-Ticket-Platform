"""
Mic Drop — Standup Comedy Ticket Platform
A simple Flask app: browse shows, book seats, get a ticket stub.
Uses SQLite for storage (fine for a single instance / demo;
see README for the RDS swap needed before running on Auto Scaling).
"""

import os
import sqlite3
import uuid
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, flash, g # type: ignore

DB_PATH = os.path.join(os.path.dirname(__file__), "tickets.db")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")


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
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS shows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            comedian TEXT NOT NULL,
            tagline TEXT NOT NULL,
            venue TEXT NOT NULL,
            show_date TEXT NOT NULL,
            show_time TEXT NOT NULL,
            price REAL NOT NULL,
            total_seats INTEGER NOT NULL,
            seats_left INTEGER NOT NULL,
            image TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS bookings (
            id TEXT PRIMARY KEY,
            show_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            seats INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (show_id) REFERENCES shows (id)
        );
        """
    )
    # Seed sample shows only if table is empty
    count = db.execute("SELECT COUNT(*) FROM shows").fetchone()[0]
    if count == 0:
        sample_shows = [
            ("Rhea Kapoor", "Live, unfiltered, and probably about her mother",
             "The Laugh Cellar, Pune", "2026-08-02", "8:00 PM", 499.0, 120, 120, "mic1.svg"),
            ("Dev Malhotra", "Corporate life, translated into jokes",
             "Blue Room Comedy Club, Mumbai", "2026-08-09", "9:00 PM", 599.0, 90, 90, "mic2.svg"),
            ("Ayesha Noor", "Award-winning storytelling, zero filter",
             "Openmic Arena, Bengaluru", "2026-08-15", "7:30 PM", 699.0, 150, 150, "mic3.svg"),
            ("Karan Bhatia", "Observational chaos, straight from the suburbs",
             "The Punchline, Delhi", "2026-08-22", "8:30 PM", 449.0, 100, 100, "mic4.svg"),
        ]
        db.executemany(
            """INSERT INTO shows
               (comedian, tagline, venue, show_date, show_time, price, total_seats, seats_left, image)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            sample_shows,
        )
        db.commit()
    db.close()


# ---------- Routes ----------

@app.route("/")
def home():
    db = get_db()
    shows = db.execute(
        "SELECT * FROM shows ORDER BY show_date ASC"
    ).fetchall()
    return render_template("index.html", shows=shows)


@app.route("/show/<int:show_id>")
def show_detail(show_id):
    db = get_db()
    show = db.execute("SELECT * FROM shows WHERE id = ?", (show_id,)).fetchone()
    if show is None:
        return render_template("404.html"), 404
    return render_template("show_detail.html", show=show)


@app.route("/show/<int:show_id>/book", methods=["GET", "POST"])
def book_show(show_id):
    db = get_db()
    show = db.execute("SELECT * FROM shows WHERE id = ?", (show_id,)).fetchone()
    if show is None:
        return render_template("404.html"), 404

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        seats = request.form.get("seats", "1")

        try:
            seats = int(seats)
        except ValueError:
            seats = 0

        if not name or not email:
            flash("Please fill in your name and email.", "error")
            return render_template("booking.html", show=show)

        if seats < 1 or seats > 8:
            flash("You can book between 1 and 8 seats.", "error")
            return render_template("booking.html", show=show)

        if seats > show["seats_left"]:
            flash(f"Only {show['seats_left']} seats left for this show.", "error")
            return render_template("booking.html", show=show)

        booking_id = str(uuid.uuid4())[:8].upper()
        db.execute(
            "INSERT INTO bookings (id, show_id, name, email, seats, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (booking_id, show_id, name, email, seats, datetime.utcnow().isoformat()),
        )
        db.execute(
            "UPDATE shows SET seats_left = seats_left - ? WHERE id = ?",
            (seats, show_id),
        )
        db.commit()
        return redirect(url_for("confirmation", booking_id=booking_id))

    return render_template("booking.html", show=show)


@app.route("/confirmation/<booking_id>")
def confirmation(booking_id):
    db = get_db()
    booking = db.execute(
        "SELECT bookings.*, shows.comedian, shows.venue, shows.show_date, shows.show_time, shows.price "
        "FROM bookings JOIN shows ON bookings.show_id = shows.id WHERE bookings.id = ?",
        (booking_id,),
    ).fetchone()
    if booking is None:
        return render_template("404.html"), 404
    return render_template("confirmation.html", booking=booking)


@app.route("/health")
def health():
    # Target group health check endpoint for the ALB
    return {"status": "ok"}, 200


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
else:
    # Also initialize when run under gunicorn
    init_db()
