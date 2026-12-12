"""Offline tests for the reusable peer seat and its Puck aliases."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cobble.instance_identity import adopt_snug, provision
from cobble.invitation_inbox import InvitationInbox
from cobble.peer_door import PeerDoor, permitted_seat, seat_bindings
from cobble.peer_seat import Seat
from cobble import puck_peer_bridge as bridge


def bind_seats(store, bindings):
    """Operator step: write (or replace) this store's hosted-seat bindings."""
    path = Path(store) / "seat-habitats.json"
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(bindings, stream)
    os.replace(tmp, path)


def legacy_snug_store(parent):
    store = Path(parent) / "cobble-data"
    (store / "snug/live").mkdir(parents=True)
    (store / "index").mkdir()
    (store / "index/search.sqlite3").touch()
    return store, adopt_snug(store)


class PeerSeatTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.store, self.identity = legacy_snug_store(self.tmp)
        identity = self.identity
        bind_seats(self.store, {"Puck": "Snug"})  # legacy McKay arrangement, #137
        self.inbox = InvitationInbox(self.store)
        self.inbox.receive({
            "recipient_id": identity["instance_id"],
            "host_name": "Joe",
            "title": "Seat synthetic meeting",
            "invitation": {
                "speaker": "Puck",
                "host_instance_id": "a" * 32,
                "room_id": "default",
                "guest_url": "http://127.0.0.1:8892/#invite=" + "a" * 48,
                "expires_utc": "2099-01-01T00:00:00+00:00",
            },
        })
        self.key = self.inbox.list()[0]["id"]
        self.snapshot = {"speaker": "Puck", "host_instance_id": "a" * 32,
                         "meeting": {"id": "default", "convenor": "Joe"}}
        with patch.object(PeerDoor, "read", return_value=self.snapshot):
            self.inbox.decide(self.key, True)
        env = patch.dict(os.environ, {"COBBLE_MCP_ALLOW_PUCK_PEER_MEETINGS": "1",
                                      "COBBLE_MCP_ALLOW_ROSALIND_PEER_MEETINGS": "1"})
        env.start()
        self.addCleanup(env.stop)

    def test_puck_seat_keeps_legacy_names(self):
        seat = Seat(self.store, "Puck")
        self.assertEqual(seat.habitat, "Snug")
        self.assertEqual(seat.opt_in, "COBBLE_MCP_ALLOW_PUCK_PEER_MEETINGS")
        self.assertEqual(seat._folder(), self.store / "puck-peer-delegations")

    def test_unknown_or_invalid_seat_fails_at_startup(self):
        for name in ("Sankarshan", "Snug", "../Puck", "puck", None, ["Puck"]):
            with self.assertRaises(ValueError):
                Seat(self.store, name)
        for bindings in ({"Rosalind": "Nowhere"}, {"Stranger": "Snug"},
                         {"Rosalind": "rosalind"}, {"Puck": "Puck"}, ["Puck"], "Snug"):
            bind_seats(self.store, bindings)
            with self.assertRaises(ValueError):
                Seat(self.store, "Rosalind")

    def test_a_habitat_may_take_its_own_seat(self):
        seat = Seat(self.store, "Rosalind")
        self.assertEqual(seat.habitat, "Rosalind")
        self.assertEqual(seat.opt_in, "COBBLE_MCP_ALLOW_ROSALIND_PEER_MEETINGS")
        self.assertEqual(seat._folder(), self.store / "rosalind-peer-delegations")
        with self.assertRaisesRegex(PermissionError, "Expected established Rosalind habitat"):
            seat.require_habitat()  # this test store is Snug's
        with patch("cobble.peer_seat.SEATS", ()):
            with self.assertRaises(ValueError):
                Seat(self.store, "Rosalind")

    def test_permitted_seat_follows_operator_bindings(self):
        # Own seat always; another seat only when the operator bound it.
        self.assertTrue(permitted_seat({"name": "Puck"}, "Puck"))
        self.assertTrue(permitted_seat({"name": "Rosalind"}, "Rosalind"))
        self.assertFalse(permitted_seat({"name": "Snug"}, "Puck"))
        self.assertTrue(permitted_seat({"name": "Snug"}, "Puck", {"Puck": "Snug"}))
        self.assertFalse(permitted_seat({}, "Rosalind"))
        self.assertFalse(permitted_seat({"name": None}, "Rosalind"))
        self.assertFalse(permitted_seat({"name": "Snug"}, "Rosalind", {"Puck": "Snug"}))
        self.assertFalse(permitted_seat({"name": "Puck"}, "Rosalind"))
        self.assertTrue(permitted_seat({"name": "Snug"}, "Rosalind", {"Rosalind": "Snug"}))

    def test_an_explicit_binding_overrides_the_own_name_rule(self):
        # {"Puck": "Snug"} means only Snug holds Puck's seat in this store.
        bound = {"Puck": "Snug"}
        self.assertFalse(permitted_seat({"name": "Puck"}, "Puck", bound))
        self.assertTrue(permitted_seat({"name": "Snug"}, "Puck", bound))
        self.assertTrue(permitted_seat({"name": "Rosalind"}, "Rosalind", bound))

    def test_seat_and_peer_door_agree_under_a_binding(self):
        store = self.tmp / "puck-bound-away"
        identity = provision(store, "Puck")
        bind_seats(store, {"Puck": "Snug"})
        with self.assertRaisesRegex(PermissionError, "Expected established Snug habitat"):
            Seat(store, "Puck").require_habitat()
        with self.assertRaises(PermissionError):
            PeerDoor(store, {"speaker": "Puck", "host_instance_id": "a" * 32,
                             "room_id": "default",
                             "guest_url": "http://127.0.0.1:8892/#invite=" + "a" * 48})
        self.assertNotEqual(identity["name"], "Snug")

    def test_running_adapter_refuses_after_a_binding_change(self):
        store, _ = legacy_snug_store(self.tmp / "rebound")
        bind_seats(store, {"Puck": "Snug"})
        seat = Seat(store, "Puck")
        self.assertEqual(seat.require_habitat()["name"], "Snug")
        (store / "seat-habitats.json").unlink()
        with self.assertRaisesRegex(PermissionError, "binding changed since start-up"):
            seat.require_habitat()
        with self.assertRaisesRegex(PermissionError, "binding changed since start-up"):
            seat.read("a" * 64)
        bind_seats(store, {"Puck": "Snug"})
        self.assertEqual(seat.require_habitat()["name"], "Snug")

    def test_independent_puck_habitat_takes_its_own_seat(self):
        # #137: SpionKopje's established identity is Puck, not Snug.
        store = self.tmp / "puck-habitat"
        provision(store, "Puck")
        self.assertEqual(seat_bindings(store), {})
        seat = Seat(store, "Puck")
        self.assertEqual(seat.habitat, "Puck")
        self.assertEqual(seat.require_habitat()["name"], "Puck")
        self.assertEqual(seat.opt_in, "COBBLE_MCP_ALLOW_PUCK_PEER_MEETINGS")
        with self.assertRaisesRegex(PermissionError, "Expected established Rosalind habitat"):
            Seat(store, "Rosalind").require_habitat()

    def test_legacy_snug_needs_an_explicit_binding(self):
        store, identity = legacy_snug_store(self.tmp / "unbound")
        with self.assertRaisesRegex(PermissionError, "Expected established Puck habitat"):
            Seat(store, "Puck").require_habitat()
        with self.assertRaises(PermissionError):
            InvitationInbox(store).receive({
                "recipient_id": identity["instance_id"], "host_name": "Joe",
                "title": "Unbound", "invitation": {
                    "speaker": "Puck", "host_instance_id": "a" * 32, "room_id": "default",
                    "guest_url": "http://127.0.0.1:8892/#invite=" + "a" * 48,
                    "expires_utc": "2099-01-01T00:00:00+00:00"}})
        bind_seats(store, {"Puck": "Snug"})
        self.assertEqual(Seat(store, "Puck").require_habitat()["name"], "Snug")

    def test_unsafe_bindings_are_refused(self):
        path = self.store / "seat-habitats.json"
        os.chmod(path, 0o664)
        with self.assertRaisesRegex(PermissionError, "Unsafe seat bindings"):
            Seat(self.store, "Puck")
        os.chmod(path, 0o600)
        path.write_text(json.dumps({"Puck": "Snug", "pad": "x" * 2000}))
        with self.assertRaisesRegex(ValueError, "Invalid seat bindings"):
            Seat(self.store, "Puck")
        path.unlink()
        target = self.tmp / "elsewhere.json"
        target.write_text('{"Puck": "Snug"}')
        os.chmod(target, 0o600)
        path.symlink_to(target)
        with self.assertRaisesRegex(PermissionError, "Unsafe seat bindings"):
            Seat(self.store, "Puck")

    def test_aliases_and_seat_share_one_delegation(self):
        seat = Seat(self.store, "Puck")
        with patch.object(PeerDoor, "read", return_value=self.snapshot):
            bridge.delegate(self.store, self.key)
            self.assertEqual(seat.read(self.key), self.snapshot)
            seat.withdraw(self.key)
            with self.assertRaises(PermissionError):
                bridge.read(self.store, self.key)
            seat.delegate(self.key)
            self.assertEqual(bridge.read(self.store, self.key), self.snapshot)

    def test_seats_are_isolated(self):
        bind_seats(self.store, {"Puck": "Snug", "Rosalind": "Snug"})
        rosalind = Seat(self.store, "Rosalind")
        with patch.object(PeerDoor, "read", return_value=self.snapshot):
            with self.assertRaisesRegex(PermissionError, "not a Rosalind seat"):
                rosalind.delegate(self.key)
            bridge.delegate(self.store, self.key)
            with self.assertRaisesRegex(PermissionError, "not a Rosalind seat"):
                rosalind.read(self.key)
            with patch.dict(os.environ, {"COBBLE_MCP_ALLOW_PUCK_PEER_MEETINGS": "0"}):
                with self.assertRaisesRegex(PermissionError, "Puck participation disabled"):
                    bridge.read(self.store, self.key)
        self.assertFalse((self.store / "rosalind-peer-delegations").exists())

    def test_habitat_is_checked_separately_from_mapping(self):
        self.assertEqual(Seat(self.store, "Puck").require_habitat()["name"], "Snug")
        bind_seats(self.store, {"Puck": "Joe"})
        seat = Seat(self.store, "Puck")  # binding valid, store wrong: constructs
        with self.assertRaisesRegex(PermissionError, "Expected established Joe habitat"):
            seat.require_habitat()
        with self.assertRaisesRegex(PermissionError, "Expected established Joe habitat"):
            seat.read(self.key)

    def test_two_seats_delegate_independently(self):
        bind_seats(self.store, {"Puck": "Snug", "Rosalind": "Snug"})
        self.inbox.receive({
            "recipient_id": self.identity["instance_id"],
            "host_name": "Joe",
            "title": "Second synthetic meeting",
            "invitation": {
                "speaker": "Rosalind",
                "host_instance_id": "b" * 32,
                "room_id": "default",
                "guest_url": "http://127.0.0.1:8893/#invite=" + "b" * 48,
                "expires_utc": "2099-01-01T00:00:00+00:00",
            },
        })
        other = next(i["id"] for i in self.inbox.list() if i["id"] != self.key)
        theirs = {**self.snapshot, "speaker": "Rosalind", "host_instance_id": "b" * 32}
        rosalind = Seat(self.store, "Rosalind")
        with patch.object(PeerDoor, "read", return_value=theirs):
            self.inbox.decide(other, True)
            rosalind.delegate(other)
        with patch.object(PeerDoor, "read", return_value=self.snapshot):
            bridge.delegate(self.store, self.key)
        self.assertEqual(sorted(p.name for p in (self.store / "rosalind-peer-delegations").iterdir()),
                         [other])
        self.assertEqual(sorted(p.name for p in (self.store / "puck-peer-delegations").iterdir()),
                         [self.key])
        with patch.object(PeerDoor, "post", return_value={"ok": True}) as post:
            self.assertEqual(rosalind.post(other, "From Rosalind"), {"ok": True})
            self.assertEqual(bridge.post(self.store, self.key, "From Puck"), {"ok": True})
            self.assertEqual(post.call_count, 2)
            with self.assertRaisesRegex(PermissionError, "not a Rosalind seat"):
                rosalind.post(self.key, "Cross-seat")
            with self.assertRaisesRegex(PermissionError, "not a Puck seat"):
                bridge.post(self.store, other, "Cross-seat")
            with patch.dict(os.environ, {"COBBLE_MCP_ALLOW_ROSALIND_PEER_MEETINGS": "0"}):
                with self.assertRaisesRegex(PermissionError, "Rosalind participation disabled"):
                    rosalind.post(other, "Disabled")
                bridge.post(self.store, self.key, "Puck unaffected")
            with patch.dict(os.environ, {"COBBLE_MCP_ALLOW_PUCK_PEER_MEETINGS": "0"}):
                with self.assertRaisesRegex(PermissionError, "Puck participation disabled"):
                    bridge.post(self.store, self.key, "Disabled")
                rosalind.post(other, "Rosalind unaffected")
            self.assertEqual(post.call_count, 4)
        rosalind.withdraw(other)
        with self.assertRaisesRegex(PermissionError, "No local Rosalind delegation"):
            rosalind.read(other)
        with patch.object(PeerDoor, "read", return_value=self.snapshot):
            self.assertEqual(bridge.read(self.store, self.key), self.snapshot)


if __name__ == "__main__":
    unittest.main()
