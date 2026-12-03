# test_all.py - automated tests (stdlib unittest, every test uses a throwaway DB)
# Run:  python test_all.py
import io
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import db
import events
import main
import registrations as regs
import users

FUTURE = (date.today() + timedelta(days=30)).isoformat()


class DBTestCase(unittest.TestCase):
    """Each test gets its own empty database file."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_path = db.DB_PATH
        db.DB_PATH = Path(self._tmp.name) / "test.db"
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self._old_path
        self._tmp.cleanup()

    # helpers
    def user(self, n=1):
        return users.add_user(f"User {n}", f"user{n}@example.com")

    def event(self, capacity=2, title="Fest"):
        return events.add_event(title, FUTURE, "Hall", capacity)


class TestUsers(DBTestCase):
    def test_add_and_get(self):
        uid = users.add_user("Asha", "Asha@Example.com", "98765 43210")
        row = users.get_user(uid)
        self.assertEqual(row["email"], "asha@example.com")      # lowercased
        self.assertEqual(row["phone"], "98765 43210")

    def test_blank_phone_is_none(self):
        uid = users.add_user("Asha", "asha@example.com", "   ")
        self.assertIsNone(users.get_user(uid)["phone"])

    def test_duplicate_email_any_case(self):
        users.add_user("A", "a@example.com")
        with self.assertRaises(ValueError):
            users.add_user("B", "A@EXAMPLE.COM")

    def test_bad_input_rejected(self):
        bad = [("", "a@example.com", None),          # empty name
               ("A", "", None),                      # empty email
               ("A", "no-at-sign", None),
               ("A", "a@b", None),                   # no dot in domain
               ("A", "a@b.", None),                  # nothing after the dot
               ("A", "a b@example.com", None),       # space in email
               ("A", "a@example.com", "abc"),        # letters in phone
               ("A", "a@example.com", "12345"),      # phone too short
               ("A", "a@example.com", "1" * 16)]     # phone too long
        for name, email, phone in bad:
            with self.subTest(name=name, email=email, phone=phone):
                with self.assertRaises(ValueError):
                    users.add_user(name, email, phone)
        self.assertEqual(users.list_users(), [])      # nothing was saved

    def test_update_only_given_fields(self):
        uid = users.add_user("Asha", "asha@example.com", "9876543210")
        self.assertTrue(users.update_user(uid, name="Asha K"))
        row = users.get_user(uid)
        self.assertEqual((row["name"], row["email"], row["phone"]),
                         ("Asha K", "asha@example.com", "9876543210"))

    def test_update_can_clear_phone(self):
        uid = users.add_user("A", "a@example.com", "9876543210")
        users.update_user(uid, phone="")
        self.assertIsNone(users.get_user(uid)["phone"])

    def test_update_edge_cases(self):
        a = users.add_user("A", "a@example.com")
        users.add_user("B", "b@example.com")
        self.assertFalse(users.update_user(9999, name="Ghost"))   # no such user
        with self.assertRaises(ValueError):
            users.update_user(a)                                  # nothing to update
        with self.assertRaises(ValueError):
            users.update_user(a, email="b@example.com")           # email taken

    def test_search_name_or_email_any_case(self):
        users.add_user("Asha Rao", "asha@example.com")
        users.add_user("Bharat", "b@work.org")
        self.assertEqual(len(users.search_users("ASHA")), 1)
        self.assertEqual(len(users.search_users("work.org")), 1)
        self.assertEqual(users.search_users("zzz"), [])

    def test_delete(self):
        uid = self.user()
        self.assertTrue(users.delete_user(uid))
        self.assertFalse(users.delete_user(uid))
        self.assertIsNone(users.get_user(uid))


class TestEvents(DBTestCase):
    def test_add_normalizes_date(self):
        eid = events.add_event("Fest", "2026-2-5", "Hall", "10")   # capacity as text
        row = events.get_event(eid)
        self.assertEqual(row["event_date"], "2026-02-05")
        self.assertEqual(row["capacity"], 10)

    def test_bad_input_rejected(self):
        bad = [("", FUTURE, "Hall", 5),              # no title
               ("T", "", "Hall", 5),                 # no date
               ("T", "20-12-2026", "Hall", 5),       # wrong format
               ("T", "2026-13-01", "Hall", 5),       # month 13
               ("T", "2026-02-30", "Hall", 5),       # no such day
               ("T", FUTURE, "", 5),                 # no venue
               ("T", FUTURE, "Hall", 0),
               ("T", FUTURE, "Hall", -3),
               ("T", FUTURE, "Hall", "ten"),
               ("T", FUTURE, "Hall", 1.5),
               ("T", FUTURE, "Hall", None),
               ("T", FUTURE, "Hall", 10**20)]        # too big
        for args in bad:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    events.add_event(*args)
        self.assertEqual(events.list_events(), [])

    def test_list_sorted_by_date(self):
        events.add_event("Later", "2027-05-01", "Hall", 5)
        events.add_event("Sooner", "2027-01-01", "Hall", 5)
        self.assertEqual([e["title"] for e in events.list_events()],
                         ["Sooner", "Later"])

    def test_update(self):
        eid = self.event(capacity=5)
        self.assertTrue(events.update_event(eid, title="New", capacity="8"))
        row = events.get_event(eid)
        self.assertEqual((row["title"], row["capacity"]), ("New", 8))
        self.assertFalse(events.update_event(9999, title="Ghost"))
        with self.assertRaises(ValueError):
            events.update_event(eid)                  # nothing to update

    def test_capacity_cannot_drop_below_booked(self):
        eid = self.event(capacity=3)
        for n in (1, 2):
            regs.register_user(self.user(n), eid)
        with self.assertRaises(ValueError):
            events.update_event(eid, capacity=1)
        self.assertTrue(events.update_event(eid, capacity=2))   # exactly booked is ok

    def test_search_title_or_venue(self):
        events.add_event("Python Workshop", FUTURE, "Lab 2", 5)
        events.add_event("Music Night", FUTURE, "Open Theatre", 5)
        self.assertEqual(len(events.search_events("python")), 1)
        self.assertEqual(len(events.search_events("theatre")), 1)


class TestRegistrations(DBTestCase):
    def test_register_uses_a_seat(self):
        u, e = self.user(), self.event(capacity=2)
        regs.register_user(u, e)
        self.assertEqual(regs.seats_left(e), 1)

    def test_duplicate_registration_rejected(self):
        u, e = self.user(), self.event()
        regs.register_user(u, e)
        with self.assertRaises(ValueError):
            regs.register_user(u, e)

    def test_full_event_rejected(self):
        e = self.event(capacity=1)
        regs.register_user(self.user(1), e)
        with self.assertRaises(ValueError):
            regs.register_user(self.user(2), e)
        self.assertEqual(regs.seats_left(e), 0)

    def test_unknown_user_or_event(self):
        u, e = self.user(), self.event()
        with self.assertRaises(ValueError):
            regs.register_user(9999, e)
        with self.assertRaises(ValueError):
            regs.register_user(u, 9999)
        with self.assertRaises(ValueError):
            regs.seats_left(9999)

    def test_cancel_frees_seat_and_reregister_reuses_row(self):
        u, e = self.user(), self.event(capacity=1)
        reg_id = regs.register_user(u, e)
        self.assertTrue(regs.cancel_registration(u, e))
        self.assertFalse(regs.cancel_registration(u, e))        # already cancelled
        self.assertEqual(regs.seats_left(e), 1)
        self.assertEqual(regs.register_user(u, e), reg_id)      # same row, confirmed again
        self.assertEqual(regs.seats_left(e), 0)

    def test_cancelled_seat_can_go_to_someone_else(self):
        a, b, e = self.user(1), self.user(2), self.event(capacity=1)
        regs.register_user(a, e)
        regs.cancel_registration(a, e)
        regs.register_user(b, e)                                # no "full" error
        self.assertEqual([r["name"] for r in regs.list_attendees(e)], ["User 2"])

    def test_reports(self):
        a, b = self.user(1), self.user(2)
        e1, e2 = self.event(title="One"), self.event(title="Two")
        regs.register_user(a, e1)
        regs.register_user(b, e1)
        regs.register_user(a, e2)
        regs.cancel_registration(b, e1)
        self.assertEqual([r["name"] for r in regs.list_attendees(e1)], ["User 1"])
        self.assertEqual({r["title"] for r in regs.list_user_events(a)}, {"One", "Two"})
        self.assertEqual(regs.list_user_events(b), [])          # cancelled isn't listed
        statuses = sorted(r["status"] for r in regs.list_all_registrations())
        self.assertEqual(statuses, ["cancelled", "confirmed", "confirmed"])

    def test_deleting_user_removes_their_registrations(self):
        u, e = self.user(), self.event()
        regs.register_user(u, e)
        users.delete_user(u)
        self.assertEqual(regs.list_all_registrations(), [])
        self.assertEqual(regs.seats_left(e), 2)

    def test_deleting_event_removes_its_registrations(self):
        u, e = self.user(), self.event()
        regs.register_user(u, e)
        events.delete_event(e)
        self.assertEqual(regs.list_all_registrations(), [])
        self.assertEqual(regs.list_user_events(u), [])


class TestDatabaseRules(DBTestCase):
    """The database itself refuses bad data, even if Python code is bypassed."""

    def run_sql(self, sql, params=()):
        with closing(db.get_connection()) as conn, conn:
            conn.execute(sql, params)

    def test_foreign_keys_enforced(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_sql("INSERT INTO registrations (user_id, event_id, reg_date) "
                         "VALUES (999, 999, 'now')")

    def test_one_registration_per_user_and_event(self):
        u, e = self.user(), self.event()
        sql = ("INSERT INTO registrations (user_id, event_id, reg_date) "
               "VALUES (?, ?, 'now')")
        self.run_sql(sql, (u, e))
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_sql(sql, (u, e))

    def test_capacity_check_constraint(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_sql("INSERT INTO events (title, event_date, venue, capacity) "
                         "VALUES ('X', '2030-01-01', 'Y', 0)")

    def test_status_check_constraint(self):
        u, e = self.user(), self.event()
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_sql("INSERT INTO registrations (user_id, event_id, reg_date, status) "
                         "VALUES (?, ?, 'now', 'maybe')", (u, e))


class TestMainMenu(DBTestCase):
    def run_menu(self, *typed):
        """Feed `typed` lines to main_menu(); return everything it printed."""
        lines = iter(typed)

        def fake_input(prompt=""):
            try:
                return next(lines)
            except StopIteration:
                raise EOFError from None

        out = io.StringIO()
        with mock.patch("builtins.input", fake_input), redirect_stdout(out):
            main.main_menu()
        return out.getvalue()

    def test_ask_id_accepts_only_positive_whole_numbers(self):
        with mock.patch("builtins.input", return_value=" 7 "):
            self.assertEqual(main.ask_id("User ID"), 7)
        for text in ["", "abc", "0", "-3", "1.5", "+5", "1_0", "99999999999999999999"]:
            with self.subTest(text=text), \
                    mock.patch("builtins.input", return_value=text):
                with self.assertRaises(ValueError):
                    main.ask_id("User ID")

    def test_full_flow_through_the_menus(self):
        out = self.run_menu(
            "1", "1", "Asha", "asha@example.com", "", "0",    # Users > add user > back
            "2", "1", "Fest", FUTURE, "Hall", "1", "0",       # Events > add event > back
            "3", "1", "1", "1",                               # Registrations > register
            "1", "1", "1",                                    # same again -> duplicate
            "3", "1",                                         # attendees of event 1
            "0",                                              # back
            "0")                                              # exit
        self.assertIn("Added user #1", out)
        self.assertIn("Added event #1", out)
        self.assertIn("Registered (reg #1). Seats left: 0", out)
        self.assertIn("Error: Already registered for this event", out)
        self.assertIn("asha@example.com", out)
        self.assertIn("Bye!", out)

    def test_bad_typing_never_crashes(self):
        out = self.run_menu(
            "x", "9", "",                                     # junk at the main menu
            "1", "3", "abc",                                  # update user: id not a number
            "4", "999999999999",                              # delete user: id too big
            "0",
            "2", "1", "Fest", "2026-13-45", "Hall", "5",      # bad date
            "1", "Fest", FUTURE, "Hall", "lots",              # bad capacity
            "0", "0")
        self.assertIn("Pick a number from the menu", out)
        self.assertIn("must be a positive whole number", out)
        self.assertIn("Date must be YYYY-MM-DD", out)
        self.assertIn("Capacity must be a whole number", out)
        self.assertIn("Bye!", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
