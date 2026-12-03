# events.py - CRUD + search for events
from contextlib import closing
from datetime import datetime

from db import get_connection

MAX_CAPACITY = 100_000   # sane limit (also keeps numbers inside SQLite's range)


def _clean(value, label):
    value = (value or "").strip()
    if not value:
        raise ValueError(f"{label} can't be empty")
    return value


def _check_date(event_date):
    # must be a real date written as YYYY-MM-DD
    event_date = _clean(event_date, "Date")
    try:
        parsed = datetime.strptime(event_date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Date must be YYYY-MM-DD, e.g. 2026-12-20") from None
    return parsed.date().isoformat()     # "2026-2-5" is saved as "2026-02-05"


def _check_capacity(capacity):
    try:
        number = int(str(capacity).strip())  # "50" or 50 is fine; 1.5, "x", None are not
    except ValueError:
        raise ValueError("Capacity must be a whole number") from None
    if not 1 <= number <= MAX_CAPACITY:
        raise ValueError(f"Capacity must be between 1 and {MAX_CAPACITY}")
    return number


def add_event(title, event_date, venue, capacity):
    """Insert an event, return new event_id."""
    values = (_clean(title, "Title"), _check_date(event_date),
              _clean(venue, "Venue"), _check_capacity(capacity))
    with closing(get_connection()) as conn, conn:
        cur = conn.execute(
            "INSERT INTO events (title, event_date, venue, capacity) "
            "VALUES (?, ?, ?, ?)", values)
        return cur.lastrowid


def get_event(event_id):
    """One event row, or None."""
    with closing(get_connection()) as conn:
        return conn.execute(
            "SELECT * FROM events WHERE event_id = ?", (event_id,)).fetchone()


def list_events():
    """All events, soonest first."""
    with closing(get_connection()) as conn:
        return conn.execute(
            "SELECT * FROM events ORDER BY event_date, event_id").fetchall()


def update_event(event_id, title=None, event_date=None,
                 venue=None, capacity=None):
    """Update only the fields given. True if the event existed."""
    fields = {}
    if title is not None:
        fields["title"] = _clean(title, "Title")
    if event_date is not None:
        fields["event_date"] = _check_date(event_date)
    if venue is not None:
        fields["venue"] = _clean(venue, "Venue")
    if capacity is not None:
        fields["capacity"] = _check_capacity(capacity)
    if not fields:
        raise ValueError("Nothing to update")
    sets = ", ".join(f"{col} = ?" for col in fields)  # column names are hard-coded above
    with closing(get_connection()) as conn, conn:
        if "capacity" in fields:
            # don't shrink below people already confirmed
            booked = conn.execute(
                "SELECT COUNT(*) FROM registrations "
                "WHERE event_id = ? AND status = 'confirmed'",
                (event_id,)).fetchone()[0]
            if fields["capacity"] < booked:
                raise ValueError(f"{booked} people are already registered; "
                                 "capacity can't go below that")
        cur = conn.execute(f"UPDATE events SET {sets} WHERE event_id = ?",
                           (*fields.values(), event_id))
        return cur.rowcount > 0


def delete_event(event_id):
    """Delete an event (its registrations go too). True if deleted."""
    with closing(get_connection()) as conn, conn:
        cur = conn.execute("DELETE FROM events WHERE event_id = ?", (event_id,))
        return cur.rowcount > 0


def search_events(keyword):
    """Match title or venue, case-insensitive."""
    like = f"%{keyword.strip()}%"
    with closing(get_connection()) as conn:
        return conn.execute(
            "SELECT * FROM events WHERE title LIKE ? OR venue LIKE ? "
            "ORDER BY event_date, event_id", (like, like)).fetchall()
