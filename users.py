# users.py - CRUD + search for users
import re
import sqlite3
from contextlib import closing

from db import get_connection

EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}")   # name@site.tld

# Pattern used below: `with closing(get_connection()) as conn, conn:`
#   closing -> connection always closed, `conn` -> commit / rollback


def _clean(value, label):
    # strip and make sure it isn't empty
    value = (value or "").strip()
    if not value:
        raise ValueError(f"{label} can't be empty")
    return value


def _check_email(email):
    # no spaces, one @, a dot in the domain, 2+ characters after the last dot
    if not EMAIL_RE.fullmatch(email):
        raise ValueError("Enter a valid email")


def _check_phone(phone):
    """Phone is optional: blank -> None, else 7-15 digits (+ - ( ) space allowed)."""
    phone = (phone or "").strip()
    if not phone:
        return None
    digits = sum(c in "0123456789" for c in phone)
    if not re.fullmatch(r"\+?[0-9\s\-()]+", phone) or not 7 <= digits <= 15:
        raise ValueError("Phone needs 7-15 digits (+, space, - and ( ) are fine)")
    return phone


def add_user(name, email, phone=None):
    """Insert a user, return new user_id."""
    name = _clean(name, "Name")
    email = _clean(email, "Email").lower()   # lowercase = case-insensitive unique
    _check_email(email)
    phone = _check_phone(phone)
    try:
        with closing(get_connection()) as conn, conn:
            cur = conn.execute(
                "INSERT INTO users (name, email, phone) VALUES (?, ?, ?)",
                (name, email, phone))
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("That email is already registered") from None


def get_user(user_id):
    """One user row, or None."""
    with closing(get_connection()) as conn:
        return conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()


def list_users():
    with closing(get_connection()) as conn:
        return conn.execute("SELECT * FROM users ORDER BY user_id").fetchall()


def update_user(user_id, name=None, email=None, phone=None):
    """Update only the fields given. True if the user existed."""
    fields = {}
    if name is not None:
        fields["name"] = _clean(name, "Name")
    if email is not None:
        fields["email"] = _clean(email, "Email").lower()
        _check_email(fields["email"])
    if phone is not None:
        fields["phone"] = _check_phone(phone)   # "" clears the phone
    if not fields:
        raise ValueError("Nothing to update")
    sets = ", ".join(f"{col} = ?" for col in fields)  # column names are hard-coded above
    try:
        with closing(get_connection()) as conn, conn:
            cur = conn.execute(f"UPDATE users SET {sets} WHERE user_id = ?",
                               (*fields.values(), user_id))
            return cur.rowcount > 0
    except sqlite3.IntegrityError:
        raise ValueError("That email is already registered") from None


def delete_user(user_id):
    """Delete a user (their registrations go too). True if deleted."""
    with closing(get_connection()) as conn, conn:
        cur = conn.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        return cur.rowcount > 0


def search_users(keyword):
    """Match name or email, case-insensitive."""
    like = f"%{keyword.strip()}%"
    with closing(get_connection()) as conn:
        return conn.execute(
            "SELECT * FROM users WHERE name LIKE ? OR email LIKE ? "
            "ORDER BY user_id", (like, like)).fetchall()
