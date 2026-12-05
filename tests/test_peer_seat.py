"""Offline tests for the reusable peer seat and its Puck aliases."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cobble.instance_identity import adopt_snug
from cobble.invitation_inbox import InvitationInbox
from cobble.peer_door import PeerDoor, SEAT_HABITATS, permitted_seat
from cobble.peer_seat import Seat
from cobble import puck_peer_bridge as bridge


class PeerSeatTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name) / "cobble-data"
        (self.store / "snug/live").mkdir(parents=True)
        (self.store / "index").mkdir()
        (self.store / "index/search.sqlite3").touch()
        self.identity = identity = adopt_snug(self.store)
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
        for mapping in ({"Rosalind": "Nowhere"}, {"Stranger": "Snug"},
                        {"Rosalind": "rosalind"}):
            with patch.dict(SEAT_HABITATS, mapping, clear=True):
                with self.assertRaises(ValueError):
                    Seat(self.store, next(iter(mapping)))

    def test_a_habitat_may_take_its_own_seat(self):
        seat = Seat(self.store, "Rosalind")
        self.assertEqual(seat.habitat, "Rosalind")
        self.assertEqual(seat.opt_in, "COBBLE_MCP_ALLOW_ROSALIND_PEER_MEETINGS")
        self.assertEqual(seat._folder(), self.store / "rosalind-peer-delegations")
        with self.assertRaisesRegex(PermissionError, "Expected established Rosalind habitat"):
            seat.require_habitat()  # this test store is Snug's
        with patch.dict(SEAT_HABITATS, {}, clear=True):
            with self.assertRaises(ValueError):
                Seat(self.store, "Rosalind")

    def test_permitted_seat_follows_mapping(self):
        self.assertTrue(permitted_seat({"name": "Snug"}, "Puck"))
        self.assertTrue(permitted_seat({"name": "Rosalind"}, "Rosalind"))
        self.assertFalse(permitted_seat({}, "Rosalind"))
        self.assertFalse(permitted_seat({"name": None}, "Rosalind"))
        self.assertFalse(permitted_seat({"name": "Snug"}, "Rosalind"))
        with patch.dict(SEAT_HABITATS, {"Rosalind": "Snug"}):
            self.assertTrue(permitted_seat({"name": "Snug"}, "Rosalind"))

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
        with patch.dict(SEAT_HABITATS, {"Rosalind": "Snug"}):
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
        with patch.dict(SEAT_HABITATS, {"Puck": "Joe"}):
            seat = Seat(self.store, "Puck")  # mapping valid, store wrong: constructs
            with self.assertRaisesRegex(PermissionError, "Expected established Joe habitat"):
                seat.require_habitat()
            with self.assertRaisesRegex(PermissionError, "Expected established Joe habitat"):
                seat.read(self.key)

    def test_two_seats_delegate_independently(self):
        with patch.dict(SEAT_HABITATS, {"Rosalind": "Snug"}):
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
