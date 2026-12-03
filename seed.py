# seed.py - fill the database with demo data
# Run once:  python seed.py     (does nothing if data already exists)
from db import init_db
import users
import events
import registrations as regs

USERS = [  # name, email, phone
    ("Asha Rao",     "asha@example.com",   "9876500001"),
    ("Bharat Kumar", "bharat@example.com", "9876500002"),
    ("Chitra Nair",  "chitra@example.com", "9876500003"),
    ("Dev Patel",    "dev@example.com",    "9876500004"),
    ("Esha Singh",   "esha@example.com",   None),
]

EVENTS = [  # title, date, venue, capacity
    ("Tech Fest",       "2026-12-20", "Main Auditorium",  3),    # ends up full
    ("Python Workshop", "2027-01-15", "Computer Lab 2",  30),
    ("Cultural Night",  "2027-02-10", "Open Air Theatre", 100),
]

# (index into USERS, index into EVENTS)
SIGN_UPS = [(0, 0), (1, 0), (2, 0),      # Tech Fest: 3 of 3 seats taken
            (0, 1), (1, 1), (3, 1),      # Python Workshop
            (4, 2), (3, 2)]              # Cultural Night
CANCELS = [(3, 2)]                       # Dev cancels Cultural Night


def seed():
    init_db()
    if users.list_users() or events.list_events():
        print("Database already has data - nothing added.")
        return
    uids = [users.add_user(*u) for u in USERS]       # ids come back from the DB
    eids = [events.add_event(*e) for e in EVENTS]
    for u, e in SIGN_UPS:
        regs.register_user(uids[u], eids[e])
    for u, e in CANCELS:
        regs.cancel_registration(uids[u], eids[e])
    print(f"Added {len(uids)} users, {len(eids)} events and "
          f"{len(SIGN_UPS)} registrations ({len(CANCELS)} of them cancelled).")


if __name__ == "__main__":
    seed()
