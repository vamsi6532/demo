# build_static.py - builds a read-only copy of the site into docs/ (for GitHub Pages)
# Run:  python build_static.py     (uses a throwaway DB filled with the demo data)
import io
import re
import tempfile
from pathlib import Path

import db

OUT = Path(__file__).with_name("docs")
BANNER = ("<div class='msg'>Read-only demo snapshot (GitHub Pages can't run Python). "
          "Run <b>python web.py</b> for the full interactive app.</div>")


def local(path):
    # "/events/3" -> "events-3.html", "/" -> "index.html"
    name = path.strip("/").replace("/", "-")
    return (name or "index") + ".html"


def fix(html):
    html = re.sub(r"<form.*?</form>", "", html, flags=re.S)            # no forms on a static site
    html = re.sub(r"<a class='btn ghost' href='/[^']*/edit'>Edit</a>", "", html)
    html = re.sub(r"<div class='card'><h2>(?:Add user|Add event|Register a user for an event)"
                  r"</h2>\s*</div>", "", html)                          # now-empty cards
    html = re.sub(r"""href=(['"])(/[^'"]*)\1""",
                  lambda m: f"href='{local(m.group(2))}'", html)       # links -> .html files
    return html.replace("<main>", "<main>" + BANNER, 1)


def main():
    tmp = tempfile.TemporaryDirectory()
    db.DB_PATH = Path(tmp.name) / "snapshot.db"       # never touches your real events.db
    import seed
    import web
    import events
    import users
    seed.seed()

    def get(path):
        env = {"REQUEST_METHOD": "GET", "PATH_INFO": path, "QUERY_STRING": "",
               "wsgi.input": io.BytesIO(b"")}
        return b"".join(web.app(env, lambda status, headers: None)).decode()

    pages = ["/users", "/events", "/registrations"]
    pages += [f"/events/{e['event_id']}" for e in events.list_events()]
    pages += [f"/users/{u['user_id']}" for u in users.list_users()]
    OUT.mkdir(exist_ok=True)
    for path in pages:
        (OUT / local(path)).write_text(fix(get(path)), encoding="utf-8")
    (OUT / "index.html").write_text(fix(get("/events")), encoding="utf-8")
    print(f"Wrote {len(pages) + 1} pages to {OUT}")
    tmp.cleanup()


if __name__ == "__main__":
    main()
