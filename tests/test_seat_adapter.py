"""Offline tests for the restricted three-tool seat adapter."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cobble.instance_identity import adopt_snug, provision
from cobble.invitation_inbox import InvitationInbox
from cobble.peer_door import PeerDoor, PeerPostOutcomeUnknown
from cobble.seat_adapter import FIELD_CHARS, MAX_LIMIT, PAGE_CHARS, SeatAdapter

ROOT = Path(__file__).resolve().parents[1]
OPT_IN = "COBBLE_MCP_ALLOW_ROSALIND_PEER_MEETINGS"


def turns(n, answer="ok"):
    return [{"turn_id": f"t{i}", "created_utc": "2026-12-05T00:00:00Z", "status": "completed",
             "speaker": "Joe", "provider": "operator", "question": f"q{i}", "answer": answer,
             "authorised_voice": False} for i in range(n)]


class SeatAdapterTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.store = self.tmp / "cobble-rosalind"
        identity = provision(self.store, "Rosalind")
        self.inbox = InvitationInbox(self.store)
        self.inbox.receive({
            "recipient_id": identity["instance_id"], "host_name": "Joe", "title": "Rehearsal",
            "invitation": {"speaker": "Rosalind", "host_instance_id": "a" * 32,
                           "room_id": "default",
                           "guest_url": "http://127.0.0.1:8892/#invite=" + "a" * 48,
                           "expires_utc": "2099-01-01T00:00:00+00:00"}})
        self.key = self.inbox.list()[0]["id"]
        self.snapshot = {"speaker": "Rosalind", "host_instance_id": "a" * 32,
                         "meeting": {"id": "default", "convenor": "Joe", "title": "Rehearsal",
                                     "standing_orders": "Be brief."},
                         "turns": turns(3), "room_output": "nothing yet"}
        env = patch.dict(os.environ, {OPT_IN: "1"})
        env.start()
        self.addCleanup(env.stop)
        self.adapter = SeatAdapter(self.store, "Rosalind")
        with patch.object(PeerDoor, "read", return_value=self.snapshot):
            self.inbox.decide(self.key, True)
            self.adapter.seat.delegate(self.key)

    def read(self, snapshot=None, **kw):
        with patch.object(PeerDoor, "read", return_value=snapshot or self.snapshot):
            return self.adapter.meeting_read(self.key, **kw)

    def test_startup_rejects_unknown_seat_and_wrong_habitat(self):
        with self.assertRaises(ValueError):
            SeatAdapter(self.store, "Stranger")
        snug = self.tmp / "cobble-data"
        (snug / "snug/live").mkdir(parents=True)
        (snug / "index").mkdir()
        (snug / "index/search.sqlite3").touch()
        adopt_snug(snug)
        with self.assertRaisesRegex(PermissionError, "Expected established Rosalind habitat"):
            SeatAdapter(snug, "Rosalind")
        with self.assertRaisesRegex(PermissionError, "Expected established Puck habitat"):
            SeatAdapter(self.store, "Puck")

    def test_opt_in_is_checked_on_every_tool(self):
        with patch.dict(os.environ, {OPT_IN: "0"}):
            with self.assertRaisesRegex(PermissionError, "disabled locally"):
                self.adapter.meeting_list()
            with self.assertRaisesRegex(PermissionError, "disabled locally"):
                self.read()
            with self.assertRaisesRegex(PermissionError, "disabled locally"):
                self.adapter.meeting_post(self.key, "hello")

    def test_list_shows_only_delegated_unexpired_invitations_without_secrets(self):
        listed = self.adapter.meeting_list()
        self.assertEqual(listed["seat"], "Rosalind")
        self.assertEqual([i["id"] for i in listed["invitations"]], [self.key])
        self.assertNotIn("invite=", json.dumps(listed))
        self.assertNotIn("guest_url", json.dumps(listed))
        self.adapter.seat.withdraw(self.key)
        self.assertEqual(self.adapter.meeting_list()["invitations"], [])

    def test_expiry_is_checked_locally_before_any_network_call(self):
        path = self.store / "peer-invitations.json"
        records = json.loads(path.read_text())
        records[self.key]["invitation"]["expires_utc"] = "2020-01-01T00:00:00+00:00"
        path.write_text(json.dumps(records))
        self.assertEqual(self.adapter.meeting_list()["invitations"], [])
        with patch.object(PeerDoor, "read", side_effect=AssertionError("network")) as read, \
                patch.object(PeerDoor, "post", side_effect=AssertionError("network")) as post:
            with self.assertRaisesRegex(PermissionError, "expired"):
                self.adapter.meeting_read(self.key)
            with self.assertRaisesRegex(PermissionError, "expired"):
                self.adapter.meeting_post(self.key, "hello")
            read.assert_not_called()
            post.assert_not_called()

    def test_read_pages_by_stable_turn_cursor(self):
        many = {**self.snapshot, "turns": turns(60)}
        newest = self.read(many)
        self.assertEqual([t["turn_id"] for t in newest["turns"]], [f"t{i}" for i in range(40, 60)])
        self.assertTrue(newest["earlier_available"])
        self.assertIsNone(newest["next"])
        forward = self.read(many, after="t5", limit=10)
        self.assertEqual(forward["first"], "t6")
        self.assertEqual(forward["next"], "t15")
        self.assertEqual(self.read(many, after="t59")["turns"], [])
        with self.assertRaisesRegex(ValueError, "Unknown cursor"):
            self.read(many, after="nope")
        for bad in (0, MAX_LIMIT + 1, "5", True):
            with self.assertRaises(ValueError):
                self.read(many, limit=bad)

    def test_read_bounds_what_reaches_the_model(self):
        long = {**self.snapshot, "turns": turns(30, answer="x" * (FIELD_CHARS * 3)),
                "room_output": "y" * 100000}
        page = self.read(long, limit=MAX_LIMIT)
        self.assertTrue(all(len(t["answer"]) <= FIELD_CHARS + 20 for t in page["turns"]))
        text = sum(len(t["answer"]) + len(t["question"]) for t in page["turns"])
        self.assertLessEqual(text, PAGE_CHARS + FIELD_CHARS + 40)
        self.assertLess(len(page["turns"]), 30)
        self.assertIsNotNone(page["first"])
        self.assertLess(len(json.dumps(page)), 64000)

    def test_newest_page_keeps_the_newest_turns_under_text_pressure(self):
        # Puck's #143 follow-up: the default page must end at the newest turn.
        long = {**self.snapshot, "turns": turns(30, answer="x" * (FIELD_CHARS * 3))}
        page = self.read(long, limit=MAX_LIMIT)
        self.assertEqual(page["turns"][-1]["turn_id"], "t29")
        self.assertIsNone(page["next"])
        self.assertTrue(page["earlier_available"])
        ids = [t["turn_id"] for t in page["turns"]]
        self.assertEqual(ids, [f"t{i}" for i in range(30 - len(ids), 30)])
        back = self.read(long, after=f"t{29 - len(ids)}", limit=MAX_LIMIT)
        self.assertEqual(back["turns"][0]["turn_id"], f"t{30 - len(ids)}")

    def test_post_reports_unknown_outcomes_and_never_retries(self):
        with patch.object(PeerDoor, "read", return_value=self.snapshot), \
                patch.object(PeerDoor, "post", return_value={"speaker": "Rosalind",
                                                             "turn_id": "t9"}) as post:
            self.assertEqual(self.adapter.meeting_post(self.key, "Judgement"),
                             {"status": "posted", "speaker": "Rosalind", "turn_id": "t9"})
            post.assert_called_once_with("Judgement")
        for failure in (PeerPostOutcomeUnknown("HTTP 403"), PeerPostOutcomeUnknown("no response"),
                        RuntimeError("unverified"), TimeoutError(), OSError("reset")):
            with patch.object(PeerDoor, "read", return_value=self.snapshot), \
                    patch.object(PeerDoor, "post", side_effect=failure) as post:
                outcome = self.adapter.meeting_post(self.key, "Judgement")
                self.assertEqual((outcome["status"], outcome["retry"]), ("unknown", False))
                post.assert_called_once()


class SeatServerTest(unittest.TestCase):
    """The protocol surface: exactly three tools, nothing from the private server."""

    def setUp(self):
        try:
            import mcp  # noqa: F401
        except ImportError:
            self.skipTest("MCP SDK not installed")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name) / "cobble-rosalind"
        provision(self.store, "Rosalind")

    def test_server_registers_exactly_three_tools(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import seat_mcp
        tools = asyncio.run(seat_mcp.build(SeatAdapter(self.store, "Rosalind")).list_tools())
        self.assertEqual(sorted(t.name for t in tools),
                         ["meeting_list", "meeting_post", "meeting_read"])
        self.assertNotIn("cobble.memory_access", sys.modules.get("seat_mcp").__dict__)

    def test_stdio_protocol_lists_three_tools(self):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        env.pop("COBBLE_MCP_ALLOW_ROSALIND_PEER_MEETINGS", None)
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                        "clientInfo": {"name": "test", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ]
        proc = subprocess.Popen(
            [sys.executable, str(ROOT / "scripts/seat_mcp.py"), "--seat", "Rosalind",
             "--store", str(self.store)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env)
        try:
            for message in messages:
                proc.stdin.write(json.dumps(message) + "\n")
                proc.stdin.flush()
            replies = {}
            while 2 not in replies:
                line = proc.stdout.readline()
                if not line:
                    self.fail("server exited: " + proc.stderr.read()[-2000:])
                reply = json.loads(line)
                replies[reply.get("id")] = reply
            names = sorted(t["name"] for t in replies[2]["result"]["tools"])
            self.assertEqual(names, ["meeting_list", "meeting_post", "meeting_read"])
        finally:
            proc.kill()
            proc.wait(timeout=5)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                stream.close()

    def test_wrong_seat_refuses_to_start(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/seat_mcp.py"), "--seat", "Puck",
             "--store", str(self.store)],
            capture_output=True, text=True, timeout=30,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, stdin=subprocess.DEVNULL)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Expected established Puck habitat", result.stderr)


if __name__ == "__main__":
    unittest.main()
