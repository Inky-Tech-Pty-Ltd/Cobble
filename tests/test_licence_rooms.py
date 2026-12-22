"""Read-only recognition of existing licence Rooms."""
import hashlib
import http.client
import importlib.util
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from cobble.local_search import build

ROOT = Path(__file__).resolve().parents[1]
NAMES = (
    "LICENSE.md",
    "LICENSE-APACHE-2.0",
    "LICENSE-CC-BY-SA-4.0",
)

spec = importlib.util.spec_from_file_location(
    "licence_test_server", ROOT / "scripts/snug_demo_web.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class LicenceRoomTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "private"
        self.store.mkdir()
        self.index = self.store / "index/search.sqlite3"
        build(self.store, self.index)

        self.server = module.create_server(
            self.store, self.index, 0, guest_port=0)
        self.addCleanup(self.server.server_close)
        self.start_server(self.server)
        self.guest = self.server.guest_server
        self.addCleanup(self.guest.server_close)
        self.start_server(self.guest)

    def start_server(self, server):
        thread = threading.Thread(
            target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)

    def request(self, path, server=None, headers=None):
        server = server or self.server
        conn = http.client.HTTPConnection(
            "127.0.0.1", server.server_port, timeout=5)
        try:
            conn.request("GET", path, headers=headers or {})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def read_room(self, name):
        return self.request(
            "/api/licence?" + urlencode({"name": name}))

    def test_actual_repository_files(self):
        for name in NAMES:
            with self.subTest(name=name):
                raw = (ROOT / name).read_bytes()
                status, room = self.read_room(name)
                self.assertEqual(status, 200)
                self.assertEqual(room["name"], name)
                self.assertEqual(room["path"], name)
                self.assertEqual(room["text"].encode(), raw)
                self.assertEqual(
                    room["sha256"], hashlib.sha256(raw).hexdigest())

    def test_unlisted_paths_refused(self):
        for name in ("README.md", "../LICENSE.md",
                     "/etc/passwd", "LICENSE.md/../README.md", ""):
            with self.subTest(name=name):
                status, result = self.read_room(name)
                self.assertEqual(status, 400)
                self.assertNotIn("text", result)

        for query in ("", "?name=LICENSE.md&name=LICENSE.md",
                      "?name=LICENSE.md&extra=1"):
            self.assertEqual(
                self.request("/api/licence" + query)[0], 400)

    def test_guest_cannot_read_operator_endpoint(self):
        self.assertEqual(self.request(
            "/api/licence?name=LICENSE.md", self.guest)[0], 404)

    def test_untrusted_host_refused(self):
        self.assertEqual(self.request(
            "/api/licence?name=LICENSE.md",
            headers={"Host": "example.invalid"})[0], 403)

    def test_live_read_and_unsafe_objects(self):
        checkout = self.root / "synthetic-checkout"
        static = checkout / "src/cobble/static"
        static.mkdir(parents=True)
        target = checkout / "LICENSE.md"

        with patch.object(module, "STATIC", static):
            target.write_bytes(b"First version\n")
            status, first = self.read_room("LICENSE.md")
            self.assertEqual(status, 200)

            target.write_bytes(b"Second version\n")
            status, second = self.read_room("LICENSE.md")
            self.assertEqual(status, 200)
            self.assertEqual(second["text"], "Second version\n")
            self.assertNotEqual(first["sha256"], second["sha256"])

            target.unlink()
            outside = self.root / "outside.txt"
            outside.write_text("Not admitted")
            target.symlink_to(outside)
            self.assertEqual(self.read_room("LICENSE.md")[0], 400)

            target.unlink()
            target.mkdir()
            self.assertEqual(self.read_room("LICENSE.md")[0], 400)

            target.rmdir()
            target.write_bytes(b"x" * 131073)
            self.assertEqual(self.read_room("LICENSE.md")[0], 400)

            target.unlink()
            self.assertEqual(self.read_room("LICENSE.md")[0], 400)


if __name__ == "__main__":
    unittest.main()
