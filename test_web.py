# test_web.py - tests for the web layer (calls the WSGI app directly, no server)
import io
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import db
import events
import registrations as regs
import users
import web

FUTURE = (date.today() + timedelta(days=30)).isoformat()


class TestWeb(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_path = db.DB_PATH
        db.DB_PATH = Path(self._tmp.name) / "test.db"
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self._old_path
        self._tmp.cleanup()

    def call(self, method, url, form=None):
        """Return (status code, headers dict, body text)."""
        parts = urlparse(url)
        body = urlencode(form or {}).encode()
        env = {"REQUEST_METHOD": method, "PATH_INFO": parts.path,
               "QUERY_STRING": parts.query, "CONTENT_LENGTH": str(len(body)),
               "wsgi.input": io.BytesIO(body)}
        seen = {}

        def start_response(status, headers):
            seen["status"], seen["headers"] = status, dict(headers)

        html = b"".join(web.app(env, start_response)).decode()
        return int(seen["status"][:3]), seen["headers"], html

    def test_pages_load(self):
        for path in ["/users", "/events", "/registrations", "/users?q=x", "/events?q=x"]:
            with self.subTest(path=path):
                self.assertEqual(self.call("GET", path)[0], 200)
        self.assertEqual(self.call("GET", "/")[0], 303)
        self.assertEqual(self.call("GET", "/nope")[0], 404)

    def test_add_user_then_listed(self):
        code, head, _ = self.call("POST", "/users/add", {
            "name": "Asha", "email": "ASHA@example.com", "phone": "", "back": "/users"})
        self.assertEqual(code, 303)
        self.assertIn("Added", head["Location"])
        self.assertIn("asha@example.com", self.call("GET", "/users")[2])

    def test_validation_error_goes_back_with_message(self):
        code, head, _ = self.call("POST", "/users/add", {
            "name": "A", "email": "bad", "back": "/users"})
        self.assertEqual(code, 303)
        err = parse_qs(urlparse(head["Location"]).query)["err"][0]
        self.assertEqual(err, "Enter a valid email")
        self.assertIn("Enter a valid email", self.call("GET", head["Location"])[2])

    def test_html_is_escaped(self):
        users.add_user("<script>x</script>", "x@example.com")
        html = self.call("GET", "/users")[2]
        self.assertNotIn("<script>x</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_event_add_edit_delete(self):
        self.call("POST", "/events/add", {"title": "Fest", "event_date": FUTURE,
                                          "venue": "Hall", "capacity": "5", "back": "/events"})
        self.assertEqual(events.get_event(1)["title"], "Fest")
        self.call("POST", "/events/1/edit", {"title": "Fest 2", "event_date": FUTURE,
                                             "venue": "Hall", "capacity": "8", "back": "/events/1/edit"})
        self.assertEqual(events.get_event(1)["capacity"], 8)
        self.assertEqual(self.call("GET", "/events/1/edit")[0], 200)
        self.call("POST", "/events/1/delete", {"back": "/events"})
        self.assertIsNone(events.get_event(1))

    def test_register_full_and_cancel(self):
        u1 = users.add_user("A", "a@example.com")
        u2 = users.add_user("B", "b@example.com")
        e = events.add_event("Fest", FUTURE, "Hall", 1)
        form = {"user_id": u1, "event_id": e, "back": "/registrations"}
        self.assertIn("Registered", self.call("POST", "/registrations/register", form)[1]["Location"])
        full = self.call("POST", "/registrations/register", {**form, "user_id": u2})
        self.assertIn("err=", full[1]["Location"])               # event is full
        self.assertIn("A", self.call("GET", f"/events/{e}")[2])
        self.call("POST", "/registrations/cancel", {"user_id": u1, "event_id": e,
                                                    "back": f"/events/{e}"})
        self.assertEqual(regs.seats_left(e), 1)

    def test_delete_user_and_missing_ids(self):
        u = users.add_user("A", "a@example.com")
        self.call("POST", f"/users/{u}/delete", {"back": "/users"})
        self.assertIsNone(users.get_user(u))
        self.assertIn("User not found", self.call("GET", f"/users/{u}/edit")[2])
        self.assertIn("must be a positive whole number",
                      self.call("GET", "/users/99999999999999/edit")[2])

    def test_back_cannot_leave_the_site(self):
        _, head, _ = self.call("POST", "/users/add", {"name": "", "email": "", "back": "//evil.com"})
        self.assertTrue(head["Location"].startswith("/?"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
