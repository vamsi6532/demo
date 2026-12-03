# main.py - console menu for the Event Registration System
from db import init_db
import users
import events
import registrations as regs

# (row key, column header) pairs used by show()
USER_COLS = [("user_id", "ID"), ("name", "Name"),
             ("email", "Email"), ("phone", "Phone")]
EVENT_COLS = [("event_id", "ID"), ("title", "Title"), ("event_date", "Date"),
              ("venue", "Venue"), ("capacity", "Capacity"),
              ("seats", "Seats left")]
ATTENDEE_COLS = [("user_id", "User ID"), ("name", "Name"), ("email", "Email"),
                 ("phone", "Phone"), ("reg_date", "Registered at")]
USER_EVENT_COLS = [("event_id", "Event ID"), ("title", "Title"),
                   ("event_date", "Date"), ("venue", "Venue"),
                   ("reg_date", "Registered at")]
ALL_REG_COLS = [("reg_id", "Reg ID"), ("user_name", "User"),
                ("event_title", "Event"), ("event_date", "Date"),
                ("status", "Status"), ("reg_date", "Registered at")]


# ---------- input / output helpers ----------

def ask(prompt):
    return input(prompt).strip()


MAX_ID = 2**31 - 1   # keeps ids inside SQLite's integer range


def ask_id(label):
    """Prompt for a positive whole-number id."""
    text = ask(f"{label}: ")
    ok = text.isascii() and text.isdigit() and len(text) <= 10
    if not ok or not 1 <= int(text) <= MAX_ID:
        raise ValueError(f"{label} must be a positive whole number")
    return int(text)


def ask_keep(label, current):
    """Show the current value; blank input -> None (= keep it)."""
    shown = "-" if current is None else current
    return ask(f"{label} [{shown}]: ") or None


def confirm(question):
    return ask(f"{question} (y/n): ").lower() in ("y", "yes")


def show(rows, columns):
    """Print rows as an aligned table."""
    if not rows:
        print("(nothing to show)")
        return
    heads = [h for _, h in columns]
    data = [["-" if r[k] is None else str(r[k]) for k, _ in columns]
            for r in rows]
    widths = [max(len(c) for c in col) for col in zip(heads, *data)]

    def line(cells):
        return "  ".join(c.ljust(w) for c, w in zip(cells, widths))

    print(line(heads))
    print(line(["-" * w for w in widths]))
    for row in data:
        print(line(row))


def with_seats(rows):
    """Event rows as dicts, plus a 'seats' key (free seats)."""
    return [{**dict(r), "seats": regs.seats_left(r["event_id"])} for r in rows]


def menu(title, options, back_label="Back"):
    """Loop: print options, run the chosen one, '0' leaves the menu."""
    actions = {str(i): fn for i, (_, fn) in enumerate(options, 1)}
    while True:
        print(f"\n=== {title} ===")
        for i, (label, _) in enumerate(options, 1):
            print(f"{i}. {label}")
        print(f"0. {back_label}")
        choice = ask("Choose: ")
        if choice == "0":
            return
        action = actions.get(choice)
        if action is None:
            print("Pick a number from the menu")
            continue
        try:
            action()
        except ValueError as e:      # validation errors from the modules
            print("Error:", e)


# ---------- users ----------

def ui_add_user():
    uid = users.add_user(ask("Name: "), ask("Email: "),
                         ask("Phone (optional): ") or None)
    print(f"Added user #{uid}")


def ui_list_users():
    show(users.list_users(), USER_COLS)


def ui_update_user():
    uid = ask_id("User ID")
    u = users.get_user(uid)
    if u is None:
        print("User not found")
        return
    print("Leave blank to keep the current value")
    users.update_user(uid, name=ask_keep("Name", u["name"]),
                      email=ask_keep("Email", u["email"]),
                      phone=ask_keep("Phone", u["phone"]))
    print("Updated")


def ui_delete_user():
    uid = ask_id("User ID")
    u = users.get_user(uid)
    if u is None:
        print("User not found")
        return
    if confirm(f"Delete {u['name']} and all their registrations?"):
        users.delete_user(uid)
        print("Deleted")
    else:
        print("Kept")


def ui_search_users():
    show(users.search_users(ask("Search name/email: ")), USER_COLS)


def users_menu():
    menu("Users", [
        ("Add user", ui_add_user),
        ("List users", ui_list_users),
        ("Update user", ui_update_user),
        ("Delete user", ui_delete_user),
        ("Search users", ui_search_users),
    ])


# ---------- events ----------

def ui_add_event():
    eid = events.add_event(ask("Title: "), ask("Date (YYYY-MM-DD): "),
                           ask("Venue: "), ask("Capacity: "))
    print(f"Added event #{eid}")


def ui_list_events():
    show(with_seats(events.list_events()), EVENT_COLS)


def ui_update_event():
    eid = ask_id("Event ID")
    e = events.get_event(eid)
    if e is None:
        print("Event not found")
        return
    print("Leave blank to keep the current value")
    events.update_event(eid, title=ask_keep("Title", e["title"]),
                        event_date=ask_keep("Date", e["event_date"]),
                        venue=ask_keep("Venue", e["venue"]),
                        capacity=ask_keep("Capacity", e["capacity"]))
    print("Updated")


def ui_delete_event():
    eid = ask_id("Event ID")
    e = events.get_event(eid)
    if e is None:
        print("Event not found")
        return
    if confirm(f"Delete '{e['title']}' and all its registrations?"):
        events.delete_event(eid)
        print("Deleted")
    else:
        print("Kept")


def ui_search_events():
    found = events.search_events(ask("Search title/venue: "))
    show(with_seats(found), EVENT_COLS)


def events_menu():
    menu("Events", [
        ("Add event", ui_add_event),
        ("List events", ui_list_events),
        ("Update event", ui_update_event),
        ("Delete event", ui_delete_event),
        ("Search events", ui_search_events),
    ])


# ---------- registrations ----------

def ui_register():
    uid = ask_id("User ID")
    eid = ask_id("Event ID")
    rid = regs.register_user(uid, eid)
    print(f"Registered (reg #{rid}). Seats left: {regs.seats_left(eid)}")


def ui_cancel():
    uid = ask_id("User ID")
    eid = ask_id("Event ID")
    if regs.cancel_registration(uid, eid):
        print("Registration cancelled")
    else:
        print("No confirmed registration for that user + event")


def ui_attendees():
    eid = ask_id("Event ID")
    e = events.get_event(eid)
    if e is None:
        print("Event not found")
        return
    print(f"{e['title']}: {regs.seats_left(eid)} of {e['capacity']} seats left")
    show(regs.list_attendees(eid), ATTENDEE_COLS)


def ui_user_events():
    uid = ask_id("User ID")
    u = users.get_user(uid)
    if u is None:
        print("User not found")
        return
    print(f"Events for {u['name']}:")
    show(regs.list_user_events(uid), USER_EVENT_COLS)


def ui_all_registrations():
    show(regs.list_all_registrations(), ALL_REG_COLS)


def registrations_menu():
    menu("Registrations", [
        ("Register user for event", ui_register),
        ("Cancel registration", ui_cancel),
        ("Attendees of an event", ui_attendees),
        ("Events of a user", ui_user_events),
        ("All registrations", ui_all_registrations),
    ])


# ---------- entry point ----------

def main_menu():
    init_db()
    try:
        menu("Event Registration System", [
            ("Users", users_menu),
            ("Events", events_menu),
            ("Registrations", registrations_menu),
        ], back_label="Exit")
    except (KeyboardInterrupt, EOFError):   # Ctrl+C / Ctrl+D
        pass
    print("\nBye!")


if __name__ == "__main__":
    main_menu()
