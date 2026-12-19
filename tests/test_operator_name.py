"""A habitat outside the pilot names its own operator (#160 item 1, D5).

The operator's name is a label shown to the room. It is never proof of
identity and grants no authority: authority comes from holding the
habitat's own store and console, and identity from its instance ID.
"""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from cobble.instance_identity import (FILENAME, adopt_snug, display_name,
                                      legacy_bridge_eligible, load, operator_allowed,
                                      provision, room_speakers)
from cobble.local_search import build
from cobble.meeting_door import MeetingDoor
from cobble.snug_live import LiveChatService

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_internet_door as harness  # noqa: E402  (shared web fixtures)

WEB = harness.WEB


class DisplayNameTests(unittest.TestCase):
    def test_plain_names_are_accepted(self):
        for name in ("Bernie", "Hugo", "Tully", "Indika Wickremasinghe",
                     "Mary Jane Smith", "O'Neil", "Jean-Paul", "Zoë", "Kolkata",
                     "संकर्षण", "সঙ্কর্ষণ", "Nguyễn Văn An", "Zoe\u0301"):
            with self.subTest(name=name):
                self.assertTrue(display_name(name))

    def test_anything_else_is_refused(self):
        for name in ("", " Bernie", "Bernie ", "Two  Spaces", "Four Words Is Too",
                     "-Bernie", "Bernie-", "O''Neil", "Jean--Paul", "R2D2",
                     "\u0301Bernie", "Bernie'",
                     "bernie@inky.tech", "Bernie\n", "<b>Bernie</b>", "x" * 33,
                     None, 7):
            with self.subTest(name=name):
                self.assertFalse(display_name(name))

    def test_an_operator_cannot_take_a_reserved_seat(self):
        for name in ("Puck", "Rosalind", "Snug", "puck", "PUCK", "rosalind", "sNUG"):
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


class LegacyBridgeTests(unittest.TestCase):
    """The legacy Puck bridge belongs to deployments, never to a name."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def snug(self):
        store = self.root / "legacy" / "cobble-data"
        (store / "snug" / "live").mkdir(parents=True)
        build(store, store / "index" / "search.sqlite3")
        return store

    def test_eligible_forms_are_exactly_the_old_ones(self):
        self.assertTrue(legacy_bridge_eligible(None))
        self.assertTrue(legacy_bridge_eligible(provision(self.root / "joe", "Joe")))
        self.assertTrue(legacy_bridge_eligible(adopt_snug(self.snug())))
        for identity in (provision(self.root / "puck", "Puck"),
                         provision(self.root / "office", "Inky Office", "Joe"),
                         provision(self.root / "joe2", "Joe", "Joe"),
                         provision(self.root / "bernie", "Inky Office", "Bernie")):
            with self.subTest(identity=identity):
                self.assertFalse(legacy_bridge_eligible(identity))

    def console(self, store):
        index = store / "index" / "search.sqlite3"
        if not index.exists():
            build(store, index)
        app = WEB.create_server(store, index, port=0, guest_port=0)
        test = harness.InternetDoorTest()
        test.start(app)
        test.start(app.guest_server)
        self.addCleanup(test.doCleanups)
        headers = {"Content-Type": "application/json", "X-Snug-Client": "demo-local",
                   "Origin": f"http://127.0.0.1:{app.server_port}"}
        return lambda path, data=None: test.call(app.server_port, path, data,
                                                 headers if data is not None else
                                                 {k: v for k, v in headers.items()
                                                  if k != "Content-Type"})

    def test_new_operator_called_joe_cannot_issue_the_legacy_grant(self):
        store = self.root / "office"
        provision(store, "Inky Office", "Joe")
        call = self.console(store)
        status, health = call("/api/health")
        self.assertEqual(status, 200, health)
        self.assertIs(health["legacy_puck_bridge"], False)
        status, result = call("/api/live/rooms/invite", {"room_id": "default", "speaker": "Puck"})
        self.assertEqual(status, 400, result)
        self.assertIn("Legacy Puck bridge", result["error"])
        status, result = call("/api/live/rooms/invite",
                              {"room_id": "default", "speaker": "Puck", "mode": "peer"})
        self.assertEqual(status, 200, result)  # peer mode is independent of the bridge

    def test_original_joe_pilot_keeps_the_legacy_capability(self):
        store = self.root / "joe"
        provision(store, "Joe")
        status, health = self.console(store)("/api/health")
        self.assertEqual(status, 200, health)
        self.assertIs(health["legacy_puck_bridge"], True)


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


class InvitationLifetimeTests(unittest.TestCase):
    def test_invitations_last_fourteen_days(self):
        from datetime import datetime, timedelta, timezone
        with TemporaryDirectory() as tmp:
            store = Path(tmp) / "office"
            provision(store, "Inky Office", "Bernie")
            issued = MeetingDoor(store, convenor="Bernie").issue(room_id="default", speaker="Sankarshan")
            expires = datetime.fromisoformat(issued["expires_utc"])
            remaining = expires - datetime.now(timezone.utc)
            self.assertGreater(remaining, timedelta(days=13, hours=23))
            self.assertLessEqual(remaining, timedelta(days=14))


class NewColleagueSeatTests(unittest.TestCase):
    """Alma and Horatio can hold seats exactly as Rosalind and Puck do (#163)."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_each_can_have_its_own_seat_store(self):
        from cobble.peer_seat import Seat
        for name in ("Alma", "Horatio"):
            with self.subTest(name=name):
                store = self.root / name.lower()
                provision(store, name)
                seat = Seat(store, name)
                self.assertEqual(seat.require_habitat()["name"], name)
                self.assertEqual(seat.opt_in, f"COBBLE_MCP_ALLOW_{name.upper()}_PEER_MEETINGS")

    def test_a_host_can_invite_them(self):
        store = self.root / "office"
        provision(store, "Inky Office", "Bernie")
        door = MeetingDoor(store, convenor="Bernie")
        for name in ("Alma", "Horatio"):
            with self.subTest(name=name):
                self.assertIn("token", door.issue(room_id="default", speaker=name))

    def test_names_are_reserved_from_operators(self):
        for name in ("Alma", "horatio"):
            with self.subTest(name=name):
                self.assertFalse(operator_allowed(name))

    def test_the_roster_stays_closed(self):
        from cobble.peer_seat import Seat
        store = self.root / "mallory"
        with self.assertRaises(ValueError):
            provision(store, "Mallory")
        with self.assertRaises(ValueError):
            Seat(self.root / "x", "Mallory")
