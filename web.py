# web.py - web front end for the Event Registration System (stdlib WSGI)
# Run:  python web.py   -> http://localhost:8000
import os
import re
from html import escape
from urllib.parse import parse_qs, urlencode
from wsgiref.simple_server import make_server

from db import init_db
import users
import events
import registrations as regs

MAX_ID = 2**31 - 1
MAX_BODY = 10_000          # bytes accepted per POST

CSS = """
*{box-sizing:border-box}body{font-family:system-ui,sans-serif;margin:0;background:#f4f6fb;color:#1f2937}
header{background:#1e3a8a;color:#fff;padding:14px 24px;display:flex;gap:24px;align-items:center;flex-wrap:wrap}
header h1{font-size:1.1rem;margin:0 16px 0 0}header a{color:#dbeafe;text-decoration:none;font-weight:600}
header a:hover{color:#fff}main{max-width:960px;margin:24px auto;padding:0 16px}
h2{margin-top:0}.card{background:#fff;border-radius:10px;padding:18px;margin-bottom:20px;box-shadow:0 1px 3px #0002}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px;border-bottom:1px solid #e5e7eb}
th{background:#eef2ff}.actions{white-space:nowrap}.actions form,.actions a{display:inline-block;margin-right:4px}
form.row{display:flex;gap:8px;flex-wrap:wrap;align-items:end}label{display:flex;flex-direction:column;font-size:.85rem;gap:3px}
input,select{padding:7px;border:1px solid #cbd5e1;border-radius:6px;font-size:.95rem}
button,.btn{background:#2563eb;color:#fff;border:0;border-radius:6px;padding:7px 12px;cursor:pointer;text-decoration:none;font-size:.9rem}
button.danger{background:#dc2626}button.ghost,.btn.ghost{background:#e5e7eb;color:#111}
.msg{background:#dcfce7;color:#166534;padding:10px 14px;border-radius:8px;margin-bottom:16px}
.err{background:#fee2e2;color:#991b1b;padding:10px 14px;border-radius:8px;margin-bottom:16px}
.empty{color:#6b7280}.full{color:#dc2626;font-weight:600}
"""

USER_COLS = [("user_id", "ID"), ("name", "Name"), ("email", "Email"), ("phone", "Phone")]
EVENT_COLS = [("event_id", "ID"), ("title", "Title"), ("event_date", "Date"),
              ("venue", "Venue"), ("capacity", "Capacity"), ("seats", "Seats left")]
ATTENDEE_COLS = [("user_id", "User ID"), ("name", "Name"), ("email", "Email"),
                 ("phone", "Phone"), ("reg_date", "Registered at")]
USER_EVENT_COLS = [("event_id", "Event ID"), ("title", "Title"), ("event_date", "Date"),
                   ("venue", "Venue"), ("reg_date", "Registered at")]
ALL_REG_COLS = [("reg_id", "Reg ID"), ("user_name", "User"), ("event_title", "Event"),
                ("event_date", "Date"), ("status", "Status"), ("reg_date", "Registered at")]


class Redirect(Exception):
    """Raised by handlers to send the browser somewhere else."""

    def __init__(self, url, msg="", err=""):
        q = urlencode({k: v for k, v in (("msg", msg), ("err", err)) if v})
        self.url = url + ("?" + q if q else "")


# ---------- html helpers ----------

def page(title, body, msg="", err=""):
    banner = ""
    if err:
        banner += f"<div class='err'>Error: {escape(err)}</div>"
    if msg:
        banner += f"<div class='msg'>{escape(msg)}</div>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} - Event Registration</title><style>{CSS}</style></head><body>
<header><h1>Event Registration System</h1><a href="/users">Users</a>
<a href="/events">Events</a><a href="/registrations">Registrations</a></header>
<main>{banner}{body}</main></body></html>"""


def table(rows, cols, extra=None):
    if not rows:
        return "<p class='empty'>Nothing to show.</p>"
    head = "".join(f"<th>{escape(h)}</th>" for _, h in cols)
    head += "<th></th>" if extra else ""
    out = []
    for r in rows:
        cells = "".join(
            f"<td>{escape('-' if r[k] is None else str(r[k]))}</td>" for k, _ in cols)
        if extra:
            cells += f"<td class='actions'>{extra(r)}</td>"
        out.append(f"<tr>{cells}</tr>")
    return f"<table><tr>{head}</tr>{''.join(out)}</table>"


def post_button(action, label, back, fields=None, ask=None, cls=""):
    """A tiny form with one button (used for delete / cancel)."""
    hidden = "".join(f"<input type='hidden' name='{escape(k)}' value='{escape(str(v))}'>"
                     for k, v in {**(fields or {}), "back": back}.items())
    js = f" onsubmit=\"return confirm('{escape(ask)}')\"" if ask else ""
    return (f"<form method='post' action='{escape(action)}'{js}>{hidden}"
            f"<button class='{cls}'>{escape(label)}</button></form>")


def field(name, label, value="", kind="text", required=True, extra=""):
    req = " required" if required else ""
    return (f"<label>{escape(label)}<input type='{kind}' name='{name}' "
            f"value='{escape(str(value))}'{req} {extra}></label>")


def with_seats(rows):
    return [{**dict(r), "seats": regs.seats_left(r["event_id"])} for r in rows]


def to_id(text, label="ID"):
    text = (text or "").strip()
    if not (text.isascii() and text.isdigit() and len(text) <= 10 and 1 <= int(text) <= MAX_ID):
        raise ValueError(f"{label} must be a positive whole number")
    return int(text)


# ---------- users ----------

def users_page(q, f):
    kw = q.get("q", "")
    rows = users.search_users(kw) if kw else users.list_users()

    def acts(r):
        uid = r["user_id"]
        return (f"<a class='btn ghost' href='/users/{uid}'>Events</a>"
                f"<a class='btn ghost' href='/users/{uid}/edit'>Edit</a>"
                + post_button(f"/users/{uid}/delete", "Delete", "/users",
                              ask="Delete this user and all their registrations?", cls="danger"))

    body = f"""<div class='card'><h2>Users</h2>
<form class='row' method='get' action='/users'>{field('q', 'Search name / email', kw, required=False)}
<button>Search</button><a class='btn ghost' href='/users'>Clear</a></form></div>
<div class='card'>{table(rows, USER_COLS, acts)}</div>
<div class='card'><h2>Add user</h2><form class='row' method='post' action='/users/add'>
<input type='hidden' name='back' value='/users'>
{field('name', 'Name')}{field('email', 'Email', kind='text')}
{field('phone', 'Phone (optional)', required=False)}<button>Add</button></form></div>"""
    return page("Users", body, q.get("msg", ""), q.get("err", ""))


def user_add(q, f):
    uid = users.add_user(f.get("name"), f.get("email"), f.get("phone") or None)
    raise Redirect("/users", msg=f"Added user #{uid}")


def user_events_page(q, f, uid):
    u = users.get_user(to_id(uid, "User ID"))
    if u is None:
        raise ValueError("User not found")

    def acts(r):
        return post_button("/registrations/cancel", "Cancel", f"/users/{u['user_id']}",
                           {"user_id": u["user_id"], "event_id": r["event_id"]},
                           ask="Cancel this registration?", cls="danger")

    body = (f"<div class='card'><h2>Events for {escape(u['name'])}</h2>"
            f"{table(regs.list_user_events(u['user_id']), USER_EVENT_COLS, acts)}</div>")
    return page("User events", body, q.get("msg", ""), q.get("err", ""))


def user_edit_page(q, f, uid):
    u = users.get_user(to_id(uid, "User ID"))
    if u is None:
        raise ValueError("User not found")
    here = f"/users/{u['user_id']}/edit"
    body = f"""<div class='card'><h2>Edit user #{u['user_id']}</h2>
<form class='row' method='post' action='{here}'><input type='hidden' name='back' value='{here}'>
{field('name', 'Name', u['name'])}{field('email', 'Email', u['email'])}
{field('phone', 'Phone (blank clears it)', u['phone'] or '', required=False)}
<button>Save</button><a class='btn ghost' href='/users'>Back</a></form></div>"""
    return page("Edit user", body, q.get("msg", ""), q.get("err", ""))


def user_edit(q, f, uid):
    uid = to_id(uid, "User ID")
    if not users.update_user(uid, name=f.get("name", ""), email=f.get("email", ""),
                             phone=f.get("phone", "")):
        raise ValueError("User not found")
    raise Redirect("/users", msg="Updated")


def user_delete(q, f, uid):
    ok = users.delete_user(to_id(uid, "User ID"))
    raise Redirect("/users", msg="Deleted" if ok else "", err="" if ok else "User not found")


# ---------- events ----------

def events_page(q, f):
    kw = q.get("q", "")
    rows = with_seats(events.search_events(kw) if kw else events.list_events())

    def acts(r):
        eid = r["event_id"]
        return (f"<a class='btn ghost' href='/events/{eid}'>Attendees</a>"
                f"<a class='btn ghost' href='/events/{eid}/edit'>Edit</a>"
                + post_button(f"/events/{eid}/delete", "Delete", "/events",
                              ask="Delete this event and all its registrations?", cls="danger"))

    body = f"""<div class='card'><h2>Events</h2>
<form class='row' method='get' action='/events'>{field('q', 'Search title / venue', kw, required=False)}
<button>Search</button><a class='btn ghost' href='/events'>Clear</a></form></div>
<div class='card'>{table(rows, EVENT_COLS, acts)}</div>
<div class='card'><h2>Add event</h2><form class='row' method='post' action='/events/add'>
<input type='hidden' name='back' value='/events'>
{field('title', 'Title')}{field('event_date', 'Date', kind='date')}{field('venue', 'Venue')}
{field('capacity', 'Capacity', kind='number', extra="min='1' max='100000'")}<button>Add</button></form></div>"""
    return page("Events", body, q.get("msg", ""), q.get("err", ""))


def event_add(q, f):
    eid = events.add_event(f.get("title"), f.get("event_date"), f.get("venue"), f.get("capacity"))
    raise Redirect("/events", msg=f"Added event #{eid}")


def event_attendees_page(q, f, eid):
    e = events.get_event(to_id(eid, "Event ID"))
    if e is None:
        raise ValueError("Event not found")

    def acts(r):
        return post_button("/registrations/cancel", "Cancel", f"/events/{e['event_id']}",
                           {"user_id": r["user_id"], "event_id": e["event_id"]},
                           ask="Cancel this registration?", cls="danger")

    left = regs.seats_left(e["event_id"])
    body = (f"<div class='card'><h2>{escape(e['title'])}</h2>"
            f"<p>{escape(e['event_date'])} - {escape(e['venue'])} - "
            f"{left} of {e['capacity']} seats left</p>"
            f"{table(regs.list_attendees(e['event_id']), ATTENDEE_COLS, acts)}</div>")
    return page("Attendees", body, q.get("msg", ""), q.get("err", ""))


def event_edit_page(q, f, eid):
    e = events.get_event(to_id(eid, "Event ID"))
    if e is None:
        raise ValueError("Event not found")
    here = f"/events/{e['event_id']}/edit"
    body = f"""<div class='card'><h2>Edit event #{e['event_id']}</h2>
<form class='row' method='post' action='{here}'><input type='hidden' name='back' value='{here}'>
{field('title', 'Title', e['title'])}{field('event_date', 'Date', e['event_date'], kind='date')}
{field('venue', 'Venue', e['venue'])}
{field('capacity', 'Capacity', e['capacity'], kind='number', extra="min='1' max='100000'")}
<button>Save</button><a class='btn ghost' href='/events'>Back</a></form></div>"""
    return page("Edit event", body, q.get("msg", ""), q.get("err", ""))


def event_edit(q, f, eid):
    eid = to_id(eid, "Event ID")
    if not events.update_event(eid, title=f.get("title", ""), event_date=f.get("event_date", ""),
                               venue=f.get("venue", ""), capacity=f.get("capacity", "")):
        raise ValueError("Event not found")
    raise Redirect("/events", msg="Updated")


def event_delete(q, f, eid):
    ok = events.delete_event(to_id(eid, "Event ID"))
    raise Redirect("/events", msg="Deleted" if ok else "", err="" if ok else "Event not found")


# ---------- registrations ----------

def registrations_page(q, f):
    user_opts = "".join(
        f"<option value='{u['user_id']}'>{escape(u['name'])} ({escape(u['email'])})</option>"
        for u in users.list_users())
    event_opts = "".join(
        f"<option value='{e['event_id']}'>{escape(e['title'])} - {escape(e['event_date'])} "
        f"({e['seats']} left)</option>" for e in with_seats(events.list_events()))
    body = f"""<div class='card'><h2>Register a user for an event</h2>
<form class='row' method='post' action='/registrations/register'>
<input type='hidden' name='back' value='/registrations'>
<label>User<select name='user_id' required>{user_opts}</select></label>
<label>Event<select name='event_id' required>{event_opts}</select></label>
<button>Register</button></form></div>
<div class='card'><h2>All registrations</h2>
{table(regs.list_all_registrations(), ALL_REG_COLS)}</div>"""
    return page("Registrations", body, q.get("msg", ""), q.get("err", ""))


def reg_register(q, f):
    uid, eid = to_id(f.get("user_id"), "User ID"), to_id(f.get("event_id"), "Event ID")
    rid = regs.register_user(uid, eid)
    raise Redirect("/registrations", msg=f"Registered (reg #{rid}). Seats left: {regs.seats_left(eid)}")


def reg_cancel(q, f):
    uid, eid = to_id(f.get("user_id"), "User ID"), to_id(f.get("event_id"), "Event ID")
    ok = regs.cancel_registration(uid, eid)
    back = safe_back(f.get("back"), "/registrations")
    raise Redirect(back, msg="Registration cancelled" if ok else "",
                   err="" if ok else "No confirmed registration for that user + event")


# ---------- routing ----------

def r(pattern):
    return re.compile(pattern)


def home(q, f):
    raise Redirect("/events")


ROUTES = [
    ("GET", r("/"), home),
    ("GET", r("/users"), users_page),
    ("POST", r("/users/add"), user_add),
    ("GET", r(r"/users/(\d+)"), user_events_page),
    ("GET", r(r"/users/(\d+)/edit"), user_edit_page),
    ("POST", r(r"/users/(\d+)/edit"), user_edit),
    ("POST", r(r"/users/(\d+)/delete"), user_delete),
    ("GET", r("/events"), events_page),
    ("POST", r("/events/add"), event_add),
    ("GET", r(r"/events/(\d+)"), event_attendees_page),
    ("GET", r(r"/events/(\d+)/edit"), event_edit_page),
    ("POST", r(r"/events/(\d+)/edit"), event_edit),
    ("POST", r(r"/events/(\d+)/delete"), event_delete),
    ("GET", r("/registrations"), registrations_page),
    ("POST", r("/registrations/register"), reg_register),
    ("POST", r("/registrations/cancel"), reg_cancel),
]


def safe_back(url, default="/"):
    # only same-site paths (blocks //evil.com style redirects)
    url = url or default
    return url if url.startswith("/") and not url.startswith("//") else default


def respond(start_response, status, body, headers=()):
    data = body.encode("utf-8")
    start_response(status, [("Content-Type", "text/html; charset=utf-8"),
                            ("Content-Length", str(len(data))), *headers])
    return [data]


def app(environ, start_response):
    method = environ["REQUEST_METHOD"]
    path = environ.get("PATH_INFO") or "/"
    query = {k: v[0] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
    form = {}
    if method == "POST":
        try:
            size = min(int(environ.get("CONTENT_LENGTH") or 0), MAX_BODY)
        except ValueError:
            size = 0
        raw = environ["wsgi.input"].read(size).decode("utf-8", "replace")
        form = {k: v[0].strip() for k, v in parse_qs(raw, keep_blank_values=True).items()}
    for verb, pattern, handler in ROUTES:
        match = pattern.fullmatch(path)
        if verb != method or not match:
            continue
        try:
            return respond(start_response, "200 OK", handler(query, form, *match.groups()))
        except Redirect as red:
            return respond(start_response, "303 See Other", "",
                           [("Location", red.url)])
        except ValueError as e:                 # friendly validation errors
            if method == "POST":
                back = safe_back(form.get("back"))
                sep = "&" if "?" in back else "?"
                return respond(start_response, "303 See Other", "",
                               [("Location", back + sep + urlencode({"err": str(e)}))])
            return respond(start_response, "200 OK", page("Error", "", err=str(e)))
    return respond(start_response, "404 Not Found",
                   page("Not found", "<div class='card'><h2>Page not found</h2></div>"))


def main():
    init_db()
    if os.environ.get("SEED_DEMO") == "1":      # demo data on a fresh database
        import seed
        seed.seed()
    port = int(os.environ.get("PORT", 8000))
    host = "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"
    with make_server(host, port, app) as server:
        print(f"Serving on http://{host}:{port}  (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nBye!")


if __name__ == "__main__":
    main()
