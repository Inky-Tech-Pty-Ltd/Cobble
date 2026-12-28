"""Synthetic only. No live habitat or external services."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import preview_candidate as candidate


class PreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name).resolve()
        self.room = candidate.MeetingCatalog(self.source).create(title="A private room")["id"]
        candidate.web.LiveChatService(self.source, meeting_id=self.room).post_operator(text="Hello")
        self.live = self.source / "snug/live"
        self.turn = next(self.live.rglob("turns/*.json"))

    def test_isolated_session(self):
        record = json.loads(self.turn.read_text())
        record.update(payload={"secret": "excluded"}, context={"secret": "excluded"})
        self.turn.write_text(json.dumps(record))
        for extra in ["snug/doors/invitations.json", "mail/credentials.json", "snug/live/key"]:
            file = self.source / extra
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_text("excluded")

        def contents():
            return {p: p.read_bytes() for p in self.source.rglob("*") if p.is_file()}

        before = contents()
        original = candidate.web.HTML
        with candidate.preview(self.source, 0) as server:
            store = candidate.web.HTML.parent
            self.assertEqual(store.stat().st_mode & 0o777, 0o700)
            self.assertIsNone(server.guest_server)
            self.assertEqual(server.server_address[0], "127.0.0.1")
            for name in ["snug/doors/invitations.json", "mail/credentials.json", "snug/live/key"]:
                self.assertFalse((store / name).exists())
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def get(path):
                    conn = HTTPConnection(*server.server_address, timeout=3)
                    try:
                        conn.request("GET", path)
                        response = conn.getresponse()
                        self.assertEqual(response.status, 200)
                        return response.read()
                    finally:
                        conn.close()

                page = get("/")
                self.assertIn(b"PREVIEW", page)
                self.assertIn(b"<body data-preview-pave>", page)
                self.assertIn(b'id="screen-pave"', page)
                self.assertIn(b'US$10 for one month', page)
                self.assertNotIn(b"<body data-preview-pave>", original.read_bytes())
                self.assertIn(b"A private room", get("/api/live/rooms"))
                data = get("/api/live/session?room_id=" + self.room)
                self.assertNotIn(b"excluded", data)
                self.assertEqual(json.loads(data)["turns"][0]["question"], "Hello")
                candidate.MeetingCatalog(store).create(title="Preview only")
                self.assertIn(b"Preview only", get("/api/live/rooms"))
            finally:
                server.shutdown()
                thread.join()
        self.assertFalse(store.exists())
        self.assertEqual(before, contents())

    def test_refuses_symlinked_history(self):
        self.turn.rename(self.source / "private")
        self.turn.symlink_to(self.source / "private")
        with self.assertRaises(OSError), candidate.preview(self.source, 0):
            self.fail("Followed a link")

    def test_refuses_empty_store(self):
        with self.assertRaises(ValueError), candidate.preview(self.turn.parent, 0):
            self.fail("Launched an empty preview")


class PaveControls(unittest.TestCase):
    def test_simulated_controls(self):
        import shutil
        import subprocess
        if not shutil.which('node'):
            self.skipTest("Node required")
        html = candidate.web.HTML.read_text()
        handlers = html[html.index('function openPave()'):html.index('function drawTownTree(')]
        harness = """
const assert=require('node:assert/strict'), nodes={};
const $=id=>nodes[id]??={showModal(){this.open=true},close(){this.open=false}};
let screen;
const isPhone=()=>false,setScreen=name=>screen=name;
"""
        checks = """
$('pave-offer').onclick();
assert.equal(screen,'pave');
assert($('market-offers').open && $('town-square-menu').open);
$('pave-share').onclick();
assert($('pave-intro').open);
$('pave-intro').querySelectorAll=()=>['Include my contact details','Puck'].map(textContent=>({parentElement:{textContent}}));
$('pave-review').onclick();
assert.equal($('pave-selection').textContent,'My contact details · Puck');
$('pave-done').onclick();assert(!$('pave-intro').open);
$('pave-visit').onclick();assert($('pave-ticket').open);
$('pave-back').onclick();assert(!$('pave-ticket').open);
$('pave-placeholder').hidden=true;
$('pave-copy').onclick();assert($('pave-draft').hidden);
$('pave-copy').onclick();assert(!$('pave-draft').hidden);
"""
        subprocess.run(['node','-e',harness+handlers+checks],check=True)
