"""ADR-010 rehearsal. Temporary fixtures and loopback only, no production inputs.

Run from the repository root with
PYTHONPATH=src python3 -m unittest discover -s tests -p test_habitat_migration.py -v
"""
import http.client
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cobble.instance_identity import adopt_snug, load, provision
from cobble.invitation_inbox import InvitationInbox
from cobble.local_search import build, search
from cobble.peer_seat import Seat

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "migration_workbench", ROOT / "scripts/snug_demo_web.py")
WEB = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WEB)
INDEX = "index/search.sqlite3"
APPROVED = "hosting/inkytech/approved.txt"
EXCLUDED = "hosting/inkytech/excluded.txt"


def bind(store, **seats):
    with (store / "seat-habitats.json").open("x") as stream:
        os.fchmod(stream.fileno(), 0o600)
        json.dump(seats, stream)


def snapshot(store):
    return {p.relative_to(store): p.read_bytes()
            for p in store.rglob("*") if p.is_file()}


class HabitatMigration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.source = root / "mckay/cobble-data"
        self.puck = root / "spion/cobble-puck"
        self.stage = root / "spion/cobble-data"
        (self.source / "snug/live").mkdir(parents=True)
        (self.source / APPROVED).parent.mkdir(parents=True)
        (self.source / APPROVED).write_text("quartzmemory")
        (self.source / EXCLUDED).write_text("violetprivate")
        build(self.source, self.source / INDEX)
        self.snug = adopt_snug(self.source)
        self.puck.parent.mkdir()
        provision(self.puck, "Puck")
        build(self.puck, self.puck / INDEX)
        (self.puck / "mail").mkdir()
        (self.puck / "mail/marker").write_text("stationary")
        env = patch.dict(os.environ, {
            f"COBBLE_MCP_ALLOW_{name.upper()}_PEER_MEETINGS": "1"
            for name in ("Puck", "Horatio")})
        env.start()
        self.addCleanup(env.stop)
        host = root / "joe"
        provision(host, "Joe")
        build(host, host / INDEX)
        self.app = WEB.create_server(host, host / INDEX, port=0, guest_port=0)
        for server in (self.app, self.app.guest_server):
            thread = threading.Thread(target=server.serve_forever,
                                      kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            self.addCleanup(thread.join, 3)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        self.operator("post", text="Synthetic agenda")

    def operator(self, route, **fields):
        port = self.app.server_port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("POST", "/api/live/" + route,
                         json.dumps({"room_id": "default", **fields}),
                         {"Content-Type": "application/json",
                          "X-Snug-Client": "demo-local",
                          "Origin": f"http://127.0.0.1:{port}"})
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            return json.loads(response.read())
        finally:
            conn.close()

    def offer(self, store, name):
        issued = self.operator("rooms/invite", speaker=name, mode="peer")
        return {"recipient_id": load(store)["instance_id"], "host_name": "Joe",
                "title": "Synthetic rehearsal",
                "invitation": {k: issued[k] for k in (
                    "room_id", "speaker", "host_instance_id", "guest_url", "expires_utc")}}

    def accept(self, store, envelope):
        inbox = InvitationInbox(store)
        inbox.receive(envelope)
        key, = [r["id"] for r in inbox.list() if r["state"] == "pending"]
        inbox.decide(key, True)
        seat = Seat(store, envelope["invitation"]["speaker"])
        with self.assertRaises(PermissionError):
            seat.read(key)
        seat.delegate(key)
        return key

    def stage_snug(self):
        # Synthetic allowlist only. Never overlay the resident store.
        self.stage.mkdir(mode=0o700)
        for relative in ("cobble-instance.json", APPROVED):
            target = self.stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.source / relative, target)
        build(self.stage, self.stage / INDEX)
        self.assertEqual(load(self.stage), self.snug)

    def fresh_reader(self, store, name, key):
        # A new interpreter has no previous Seat, Inbox or in-memory grants.
        result = subprocess.run([sys.executable, "-c", """
import sys
from pathlib import Path
from cobble.peer_seat import Seat
print(Seat(Path(sys.argv[1]), sys.argv[2]).read(sys.argv[3])['speaker'])
""", str(store), name, key], env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), name)

    def test_side_by_side_and_pre_reissue_rollback(self):
        offer = self.offer(self.puck, "Puck")
        key = self.accept(self.puck, offer)
        before = snapshot(self.puck)
        self.assertTrue(search(self.source / INDEX, "violetprivate"))
        original = snapshot(self.source)
        self.stage_snug()
        self.assertTrue(search(self.stage / INDEX, "quartzmemory"))
        self.assertFalse(search(self.stage / INDEX, "violetprivate"))
        self.assertFalse((self.stage / EXCLUDED).exists())
        self.assertNotEqual(load(self.stage), load(self.puck))
        bind(self.stage, Puck="Snug")
        self.assertEqual(Seat(self.stage, "Puck").require_habitat(), self.snug)
        with self.assertRaisesRegex(PermissionError, "does not address"):
            InvitationInbox(self.stage).receive(offer)
        with self.assertRaises(PermissionError):
            Seat(self.stage, "Puck").read(key)
        self.fresh_reader(self.puck, "Puck", key)
        self.assertEqual(snapshot(self.puck), before)
        self.stage.rename(self.stage.with_name("offline"))
        self.fresh_reader(self.puck, "Puck", key)
        self.assertEqual(snapshot(self.source), original)
        self.assertEqual(snapshot(self.puck), before)

    def test_reissue_and_revocation_survive_local_rollback(self):
        old = self.accept(self.puck, self.offer(self.puck, "Puck"))
        self.fresh_reader(self.puck, "Puck", old)
        self.stage_snug()
        bind(self.stage, Puck="Snug", Horatio="Snug")
        replacement = self.offer(self.stage, "Puck")
        with self.assertRaisesRegex(PermissionError, "Peer Door refused"):
            Seat(self.puck, "Puck").read(old)
        key = self.accept(self.stage, replacement)
        other = self.accept(self.stage, self.offer(self.stage, "Horatio"))
        for name, own, foreign in (("Puck", key, other), ("Horatio", other, key)):
            seat = Seat(self.stage, name)
            self.fresh_reader(self.stage, name, own)
            with self.assertRaises(PermissionError):
                seat.delegate(foreign)
            with self.assertRaises(PermissionError):
                seat.post(foreign, "Denied")
            seat.post(own, name + " arrived")
        turns = json.dumps(Seat(self.stage, "Horatio").read(other)["turns"])
        for name in ("Puck", "Horatio"):
            self.assertEqual(turns.count(name + " arrived"), 1)
        self.assertNotIn("Denied", turns)
        self.operator("rooms/revoke", speaker="Puck")
        with self.assertRaisesRegex(PermissionError, "Peer Door refused"):
            Seat(self.stage, "Puck").read(key)
        self.fresh_reader(self.stage, "Horatio", other)
        self.stage.rename(self.stage.with_name("offline"))
        with self.assertRaisesRegex(PermissionError, "Peer Door refused"):
            Seat(self.puck, "Puck").read(old)
        restored = self.accept(self.puck, self.offer(self.puck, "Puck"))
        self.fresh_reader(self.puck, "Puck", restored)
