"""Offline regression tests for the Kolkata delegation boundary."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cobble.instance_identity import adopt_snug
from cobble.invitation_inbox import InvitationInbox
from cobble.peer_door import PeerDoor, PeerPostOutcomeUnknown, permitted_seat
from cobble import puck_peer_bridge as bridge


def bind_seats(store, bindings):
    """Operator step on a legacy store: bind hosted seats explicitly (#137)."""
    fd = os.open(Path(store) / "seat-habitats.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(bindings, stream)


class KolkataPeerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name) / "cobble-data"
        (self.store / "snug/live").mkdir(parents=True)
        (self.store / "index").mkdir()
        (self.store / "index/search.sqlite3").touch()
        identity = adopt_snug(self.store)
        bind_seats(self.store, {"Puck": "Snug"})  # legacy McKay arrangement
        self.inbox = InvitationInbox(self.store)
        self.offer = {
            "recipient_id": identity["instance_id"],
            "host_name": "Joe",
            "title": "Kolkata synthetic meeting",
            "invitation": {
                "speaker": "Puck",
                "host_instance_id": "a" * 32,
                "room_id": "default",
                "guest_url": "http://127.0.0.1:8892/#invite=" + "a" * 48,
                "expires_utc": "2099-01-01T00:00:00+00:00",
            },
        }
        self.inbox.receive(self.offer)
        self.key = self.inbox.list()[0]["id"]
        self.snapshot = {"speaker": "Puck", "host_instance_id": "a" * 32,
                         "meeting": {"id": "default", "convenor": "Joe"}}
        env = patch.dict(os.environ, {"COBBLE_MCP_ALLOW_PUCK_PEER_MEETINGS": "1"})
        env.start()
        self.addCleanup(env.stop)

    def test_identity_is_not_relabelled(self):
        self.assertEqual(PeerDoor(self.store, self.offer["invitation"])._speaker, "Puck")
        self.assertFalse(permitted_seat({"name": "Snug"}, "Rosalind"))
        self.assertFalse(permitted_seat({}, "Puck"))
        with self.assertRaises(PermissionError):
            PeerDoor(self.store, {**self.offer["invitation"], "speaker": "Joe"})

    def test_three_gates_and_withdrawal(self):
        with patch.object(PeerDoor, "read", return_value=self.snapshot):
            with self.assertRaises(PermissionError):
                bridge.delegate(self.store, self.key)
            self.inbox.decide(self.key, True)
            with self.assertRaises(PermissionError):
                bridge.read(self.store, self.key)
            bridge.delegate(self.store, self.key)
            with patch.dict(os.environ, {"COBBLE_MCP_ALLOW_PUCK_PEER_MEETINGS": "0"}):
                with self.assertRaises(PermissionError):
                    bridge.read(self.store, self.key)
            self.assertEqual(bridge.read(self.store, self.key), self.snapshot)
            with patch.object(PeerDoor, "post", return_value={"speaker": "Puck"}) as post:
                self.assertEqual(bridge.post(self.store, self.key, "Judgement"), {"speaker": "Puck"})
                post.assert_called_once_with("Judgement")
            with patch.object(PeerDoor, "read", side_effect=PermissionError("Revoked")):
                with self.assertRaises(PermissionError):
                    bridge.read(self.store, self.key)
            bridge.withdraw(self.store, self.key)
            with self.assertRaises(PermissionError):
                bridge.read(self.store, self.key)

    def test_unknown_post_outcome_reaches_puck_unchanged_and_unretried(self):
        opened = {**self.snapshot, "meeting": {**self.snapshot["meeting"],
                                                "convenor_started": True}}
        with patch.object(PeerDoor, "read", return_value=opened):
            self.inbox.decide(self.key, True)
            bridge.delegate(self.store, self.key)
            with patch.object(PeerDoor, "_request",
                              side_effect=PeerPostOutcomeUnknown("HTTP 502")) as request:
                with self.assertRaises(PeerPostOutcomeUnknown) as caught:
                    bridge.post(self.store, self.key, "Judgement")
                request.assert_called_once()
        self.assertNotIsInstance(caught.exception, PermissionError)
        self.assertIn("do not retry", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
