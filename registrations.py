# registrations.py - register / cancel / reports
from contextlib import closing
from datetime import datetime

from db import get_connection


def _confirmed(conn, event_id):
    return conn.execute("SELECT COUNT(*) FROM registrations "
                        "WHERE event_id = ? AND status = 'confirmed'",
                        (event_id,)).fetchone()[0]


def seats_left(event_id):
    """Free seats = capacity - confirmed registrations."""
    with closing(get_connection()) as conn:
        ev = conn.execute("SELECT capacity FROM events WHERE event_id = ?",
                          (event_id,)).fetchone()
        if ev is None:
            raise ValueError("Event not found")
        return ev["capacity"] - _confirmed(conn, event_id)


def register_user(user_id, event_id):
    """Register a user; returns reg_id. Runs in BEGIN IMMEDIATE (no double-booking)."""
    with closing(get_connection()) as conn:
        conn.isolation_level = None            # we control the transaction
        conn.execute("BEGIN IMMEDIATE")
        try:
            if conn.execute("SELECT 1 FROM users WHERE user_id = ?",
                            (user_id,)).fetchone() is None:
                raise ValueError("User not found")
            ev = conn.execute("SELECT capacity FROM events WHERE event_id = ?",
                              (event_id,)).fetchone()
            if ev is None:
                raise ValueError("Event not found")
            row = conn.execute("SELECT reg_id, status FROM registrations "
                               "WHERE user_id = ? AND event_id = ?",
                               (user_id, event_id)).fetchone()
            if row and row["status"] == "confirmed":
                raise ValueError("Already registered for this event")
            if _confirmed(conn, event_id) >= ev["capacity"]:
                raise ValueError("Event is full")
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if row:                                  # re-activate cancelled row
                conn.execute("UPDATE registrations SET status = 'confirmed', "
                             "reg_date = ? WHERE reg_id = ?", (now, row["reg_id"]))
                reg_id = row["reg_id"]
            else:
                reg_id = conn.execute(
                    "INSERT INTO registrations (user_id, event_id, reg_date) "
                    "VALUES (?, ?, ?)", (user_id, event_id, now)).lastrowid
            conn.execute("COMMIT")
            return reg_id
        except BaseException:
            conn.execute("ROLLBACK")
            raise


def cancel_registration(user_id, event_id):
    """Mark as cancelled (frees the seat). True if something was cancelled."""
    with closing(get_connection()) as conn, conn:
        cur = conn.execute("UPDATE registrations SET status = 'cancelled' "
                           "WHERE user_id = ? AND event_id = ? "
                           "AND status = 'confirmed'", (user_id, event_id))
        return cur.rowcount > 0


def list_attendees(event_id):
    with closing(get_connection()) as conn:
        return conn.execute(
            "SELECT u.user_id, u.name, u.email, u.phone, r.reg_date "
            "FROM registrations r JOIN users u ON u.user_id = r.user_id "
            "WHERE r.event_id = ? AND r.status = 'confirmed' "
            "ORDER BY r.reg_id", (event_id,)).fetchall()


def list_user_events(user_id):
    with closing(get_connection()) as conn:
        return conn.execute(
            "SELECT e.event_id, e.title, e.event_date, e.venue, r.reg_date "
            "FROM registrations r JOIN events e ON e.event_id = r.event_id "
            "WHERE r.user_id = ? AND r.status = 'confirmed' "
            "ORDER BY e.event_date, e.event_id", (user_id,)).fetchall()


def list_all_registrations():
    with closing(get_connection()) as conn:
        return conn.execute(
            "SELECT r.reg_id, u.name AS user_name, e.title AS event_title, "
            "e.event_date, r.status, r.reg_date "
            "FROM registrations r JOIN users u ON u.user_id = r.user_id "
            "JOIN events e ON e.event_id = r.event_id ORDER BY r.reg_id").fetchall()
