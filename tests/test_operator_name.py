"""A habitat outside the pilot names its own human operator (#160 item 1, D5).

The operator's name is a label shown to the room. It is never proof of
identity and grants no authority: authority comes from holding the
habitat's own store and console, and identity from its instance ID.
"""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from cobble.instance_identity import (FILENAME, display_name, load,
                                      operator_allowed, provision, room_speakers)
from cobble.local_search import build
from cobble.meeting_door import MeetingDoor
from cobble.snug_live import LiveChatService

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_internet_door as harness  # noqa: E402  (shared web fixtures)

WEB = harness.WEB


class DisplayNameTests(unittest.TestCase):
    def test_plain_names_are_accepted(self):
        for name in ("Bernie", "Hugo", "Tully", "Indika Wickremasinghe",
                     "Mary Jane Smith", "O'Neil", "Jean-Paul", "Zoë", "Kolkata"):
            with self.subTest(name=name):
                self.assertTrue(display_name(name))

    def test_anything_else_is_refused(self):
        for name in ("", " Bernie", "Bernie ", "Two  Spaces", "Four Words Is Too",
                     "-Bernie", "Bernie-", "O''Neil", "Jean--Paul", "R2D2",
                     "bernie@inky.tech", "Bernie\n", "<b>Bernie</b>", "x" * 33,
                     None, 7):
            with self.subTest(name=name):
                self.assertFalse(display_name(name))

    def test_an_operator_cannot_take_an_intelligence_seat(self):
        for name in ("Puck", "Rosalind", "Snug"):
            with self.subTest(name=name):
                self.assertTrue(display_name(name))
                self.assertFalse(operator_allowed(name))
        self.assertTrue(operator_allowed("Joe"))
        self.assertTrue(operator_allowed("Bernie"))

    def test_room_speakers_add_only_the_operator(self):
        speakers = room_speakers("Bernie")
        self.assertIn("Bernie", speakers)
        self.assertIn("Puck", speakers)
        self.assertNotIn("Mallory", speakers)


class ProvisionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_habitat_with_its_own_operator(self):
        store = self.root / "office"
        identity = provision(store, "Inky Office", "Bernie")
        self.assertEqual(set(identity), {"instance_id", "name", "operator_name"})
        self.assertEqual(identity["name"], "Inky Office")
        self.assertEqual(identity["operator_name"], "Bernie")
        self.assertEqual(load(store), identity)
        self.assertEqual(store.stat().st_mode & 0o777, 0o700)
        self.assertEqual((store / FILENAME).stat().st_mode & 0o777, 0o600)

    def test_pilot_forms_are_unchanged(self):
        joe = provision(self.root / "joe", "Joe")
        self.assertEqual(set(joe), {"instance_id", "name"})
        self.assertEqual(load(self.root / "joe"), joe)

    def test_habitat_outside_the_pilot_must_name_its_operator(self):
        with self.assertRaises(ValueError):
            provision(self.root / "office", "Inky Office")
        self.assertFalse((self.root / "office").exists())

    def test_bad_names_create_nothing(self):
        cases = [("Snug", "Bernie"), ("Inky Office", "Puck"), ("Inky Office", "Rosalind"),
                 ("Inky Office", "Snug"), ("Inky Office", "bernie@inky.tech"),
                 ("Inky/Office", "Bernie"), ("Inky Office", "")]
        for name, operator in cases:
            with self.subTest(name=name, operator=operator):
                with self.assertRaises(ValueError):
                    provision(self.root / "office", name, operator)
                self.assertFalse((self.root / "office").exists())

    def test_an_altered_identity_is_refused(self):
        store = self.root / "office"
        provision(store, "Inky Office", "Bernie")
        path = store / FILENAME
        original = json.loads(path.read_text())
        for change in ({"operator_name": "Puck"}, {"operator_name": "Bernie Smith Jones Esq"},
                       {"name": "Snug"}, {"extra": "field"}):
            with self.subTest(change=change):
                path.write_text(json.dumps({**original, **change}))
                with self.assertRaises(ValueError):
                    load(store)


class ConveningTests(unittest.TestCase):
    """Bernie convenes a room in her own habitat, under her own name."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name) / "office"
        provision(self.store, "Inky Office", "Bernie")

    def test_door_accepts_the_operator_as_convenor(self):
        door = MeetingDoor(self.store, convenor="Bernie")
        issued = door.issue(room_id="default", speaker="Sankarshan")
        self.assertTrue(door.status(room_id="default", speaker="Sankarshan")["open"])
        self.assertIn("token", issued)
        with self.assertRaises(ValueError):
            door.issue(room_id="default", speaker="Bernie")  # no seat for the convenor
        for convenor in ("Puck Junior Smith Esq", "bernie@inky.tech", "Rosalind "):
            with self.subTest(convenor=convenor):
                with self.assertRaises(ValueError):
                    MeetingDoor(self.store, convenor=convenor)

    def test_live_service_posts_under_the_operators_name(self):
        service = LiveChatService(self.store, operator_name="Bernie")
        service.post_operator(text="Agenda: continuity rehearsal")
        speakers = [turn["speaker"] for turn in service.complete_history()]
        self.assertEqual(speakers, ["Bernie"])
        with self.assertRaises(PermissionError):
            service.post_operator(text="Not a participant", speaker="Mallory")
        with self.assertRaises(ValueError):
            LiveChatService(self.store, operator_name="bernie@inky.tech")

    def test_console_convenes_as_the_operator(self):
        index = self.store / "index" / "search.sqlite3"
        build(self.store, index)
        app = WEB.create_server(self.store, index, port=0, guest_port=0)
        test = harness.InternetDoorTest()
        test.start(app)
        test.start(app.guest_server)
        self.addCleanup(test.doCleanups)
        headers = {"Content-Type": "application/json", "X-Snug-Client": "demo-local",
                   "Origin": f"http://127.0.0.1:{app.server_port}"}
        status, result = test.call(app.server_port, "/api/live/post",
                                   {"room_id": "default", "text": "Agenda: where are we?"},
                                   headers)
        self.assertEqual(status, 200, result)
        history = LiveChatService(self.store, operator_name="Bernie").complete_history()
        self.assertEqual([turn["speaker"] for turn in history], ["Bernie"])
        status, issued = test.call(app.server_port, "/api/live/rooms/invite",
                                   {"room_id": "default"}, headers)
        self.assertEqual(status, 200, issued)
        self.assertIn("#invite=", issued["guest_url"])


if __name__ == "__main__":
    unittest.main()
