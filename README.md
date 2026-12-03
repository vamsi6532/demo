# Event Registration System

A console app **and a website**, both in **pure Python**: only the standard library (`sqlite3`, `datetime`, `re`, `unittest`, `wsgiref`). Nothing to install. Needs Python 3.7 or newer.

## What it does
- **Users**: add, list, update, delete, search
- **Events**: add, list (with seats left), update, delete, search
- **Registrations**: register a user for an event, cancel, attendees of an event, events of a user, all registrations

## How the data is linked
```
users (user_id)  <--  registrations  -->  events (event_id)
                      user_id, event_id
```
One user can join many events, and one event has many users. `registrations` links the two tables with foreign keys, so every registration always points to a real user and a real event.

| Table | Columns |
|---|---|
| users | user_id, name, email (unique), phone |
| events | event_id, title, event_date (YYYY-MM-DD), venue, capacity (> 0) |
| registrations | reg_id, user_id, event_id, reg_date, status (confirmed / cancelled) |

## Rules
- Email is unique (not case-sensitive) and must look like `name@site.com`.
- Phone is optional: 7 to 15 digits, `+`, spaces, `-` and `()` allowed.
- Event dates must be real dates; they are saved as `YYYY-MM-DD`.
- Capacity is 1 to 100000 and can't be lowered below the confirmed registrations.
- A user can't register twice for the same event, and a full event refuses new registrations.
- Cancelling frees the seat. Registering again re-activates the same registration.
- Deleting a user or an event also deletes its registrations (the menu and the website both ask first).

## Run it
```
python seed.py                    # optional: load demo data (only if the database is empty)
python main.py                    # console menu
python web.py                     # website -> http://localhost:8000
python -m unittest discover -v    # run all automated tests
```
The database file `events.db` is created next to the code. Delete it to start fresh.

## Website
`web.py` is a small WSGI app (standard library only) that reuses `users.py`, `events.py` and `registrations.py`.

| Page | What you can do |
|---|---|
| `/users` | search, add, edit, delete, see a user's events |
| `/events` | search, add, edit, delete, see attendees and seats left |
| `/registrations` | register a user for an event, see all registrations |

Validation errors show as a red "Error: ..." banner, same messages as the console menu.

Environment variables (both optional):
- `PORT`: port to listen on (default 8000). When set, the server listens on all interfaces (needed for hosting).
- `SEED_DEMO=1`: load demo data at start-up if the database is empty.

## Put it on GitHub
```
git init
git add .
git commit -m "Event Registration System with web UI"
git branch -M main
git remote add origin https://github.com/<your-username>/event-registration.git
git push -u origin main
```
Create the empty repository on github.com first. Every push runs the tests through GitHub Actions (`.github/workflows/tests.yml`).

## Deploy it (free demo)
GitHub only stores the code (GitHub Pages can't run Python), so the live site is hosted on Render:
1. Sign in at render.com with your GitHub account.
2. **New > Blueprint**, then pick this repository. Render reads `render.yaml`.
3. After the build you get a public `https://<name>.onrender.com` link.

Notes: the free plan sleeps when idle (first load is slow) and the SQLite file resets on restart, so treat it as a demo. Demo data is reloaded automatically because `SEED_DEMO=1` is set in `render.yaml`.

## GitHub Pages (read-only snapshot)
Pages can't run Python, so `build_static.py` writes a read-only copy of the site (built from the demo data) into `docs/`.
1. `python build_static.py` (only needed again if you change the pages).
2. Push, then on GitHub: **Settings > Pages > Source: Deploy from a branch > Branch: `main`, folder `/docs` > Save**.
3. After a minute the site is at `https://<your-username>.github.io/<repo-name>/`.

The snapshot has no forms. For adding, editing and registering, use the Render link or `python web.py`.

## Files
| File | Purpose |
|---|---|
| db.py | connection helper and table definitions |
| users.py | user operations |
| events.py | event operations |
| registrations.py | register / cancel / reports |
| main.py | console menu |
| web.py | website (WSGI app + built-in server) |
| build_static.py | builds the read-only `docs/` site for GitHub Pages |
| docs/ | generated static pages served by GitHub Pages |
| seed.py | demo data |
| test_all.py | tests for the data layer and console menu |
| test_web.py | tests for the website |
| render.yaml | one-click hosting setup for Render |
| .github/workflows/tests.yml | runs the tests on every push |
| .gitignore | keeps `events.db` and caches out of git |
