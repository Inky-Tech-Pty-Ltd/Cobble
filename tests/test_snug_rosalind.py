"""Keyless integration: Snug's legacy identity remains Joe-operated, not renamed."""
from contextlib import ExitStack
import http.client
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import unittest

from cobble.instance_identity import adopt_snug, load, provision
from cobble.local_search import build
from cobble.meeting_door import MeetingDoor


class SnugRosalindTests(unittest.TestCase):
    def test_adopt_existing_without_rewriting_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "cobble-data"
            history = store / "snug" / "live" / "default"
            history.mkdir(parents=True)
            original = history / "historical.json"
            original.write_text('{"speaker":"Joe","body":"Original history"}')
            build(store, store / "index" / "search.sqlite3")
            self.assertIsNone(load(store))
            identity = adopt_snug(store)
            self.assertEqual(load(store), identity)
            self.assertEqual(identity["name"], "Snug")
            self.assertEqual(identity["operator_name"], "Joe")
            self.assertEqual(original.read_text(), '{"speaker":"Joe","body":"Original history"}')
            self.assertEqual((store / "cobble-instance.json").stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                adopt_snug(store)
            with self.assertRaises(ValueError):
                provision(Path(tmp) / "bad-snug", "Snug")
            with self.assertRaises(PermissionError):
                adopt_snug(Path(tmp) / "wrong-store")

    def test_invite_reciprocally_but_remain_independent(self):
        entry = Path(__file__).resolve().parents[1] / "scripts" / "snug_demo_web.py"
        spec = importlib.util.spec_from_file_location("snug_rosalind_web", entry)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        def request(server, path, data=None):
            port = server.server_port
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                headers = {"Origin": f"http://127.0.0.1:{port}",
                           "X-Snug-Client": "demo-local",
                           "Content-Type": "application/json"}
                conn.request("POST" if data is not None else "GET", path,
                             json.dumps(data) if data is not None else None, headers)
                response = conn.getresponse()
                return response.status, json.loads(response.read())
            finally:
                conn.close()

        def ok(server, path, data=None):
            status, payload = request(server, path, data)
            self.assertEqual(status, 200, payload)
            return payload

        def start(stack, server):
            for listener in (server, server.guest_server):
                stack.callback(listener.server_close)
                thread = threading.Thread(target=listener.serve_forever, daemon=True)
                thread.start()
                stack.callback(thread.join, 5)
                stack.callback(listener.shutdown)

        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            root = Path(tmp)
            snug, rosalind = root / "cobble-data", root / "rosalind"
            (snug / "snug" / "live").mkdir(parents=True)
            build(snug, snug / "index" / "search.sqlite3")
            adopted = adopt_snug(snug)
            newcomer = provision(rosalind, "Rosalind")
            build(rosalind, rosalind / "index" / "search.sqlite3")
            self.assertNotEqual(adopted["instance_id"], newcomer["instance_id"])

            snug_server = module.create_server(snug, snug / "index" / "search.sqlite3",
                                               port=0, guest_port=0)
            ros_server = module.create_server(rosalind, rosalind / "index" / "search.sqlite3",
                                              port=0, guest_port=0)
            start(stack, snug_server)
            start(stack, ros_server)
            self.assertEqual(ok(snug_server, "/api/health")["operator_name"], "Joe")
            self.assertEqual(ok(snug_server, "/api/health")["instance"], adopted)
            self.assertEqual(ok(ros_server, "/api/health")["operator_name"], "Rosalind")

            for host, recipient, seat, convenor in (
                    (snug_server, ros_server, "Rosalind", "Joe"),
                    (ros_server, snug_server, "Snug", "Rosalind")):
                room = ok(host, "/api/live/rooms/create",
                          {"title": convenor + " invites " + seat})["id"]
                ok(host, "/api/live/post", {"room_id": room, "text": "Shared agenda"})
                before_rooms = ok(recipient, "/api/live/rooms")["rooms"]
                ok(host, "/api/peer/invite", {
                    "room_id": room, "speaker": seat,
                    "port": recipient.guest_server.server_port})
                invitations = ok(recipient, "/api/peer/invitations")["invitations"]
                pending = [inv for inv in invitations if inv["state"] == "pending"]
                self.assertEqual(len(pending), 1)
                self.assertEqual(pending[0]["host_name"], convenor)
                key = pending[0]["id"]
                self.assertEqual(request(recipient, "/api/peer/session", {"id": key})[0], 400)
                ok(recipient, "/api/peer/decide", {"id": key, "accept": True})
                session = ok(recipient, "/api/peer/session", {"id": key})
                self.assertEqual(session["meeting"]["convenor"], convenor)
                self.assertEqual(session["room_output"]["agenda"], "Shared agenda")
                self.assertEqual(ok(recipient, "/api/peer/post", {
                    "id": key, "text": "Greetings from " + seat})["speaker"], seat)
                self.assertEqual(ok(recipient, "/api/live/rooms")["rooms"], before_rooms)
                self.assertEqual(ok(host, "/api/live/session?room_id=" + room)["turns"][-1]["speaker"], seat)
                ok(host, "/api/live/rooms/revoke", {"room_id": room, "speaker": seat})
                self.assertEqual(request(recipient, "/api/peer/session", {"id": key})[0], 400)

            self.assertEqual(MeetingDoor(snug, convenor="Joe").convenor, "Joe")
            self.assertEqual(load(snug), adopted)
            self.assertEqual(load(rosalind), newcomer)


if __name__ == "__main__":
    unittest.main()
