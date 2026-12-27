"""Offline candidate checks using a fresh operator store."""
import base64
from http.client import HTTPConnection
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snug_demo_web as web
from cobble.local_search import build
from cobble.snug_live import LiveChatService, attachment_manifest


class AttachmentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Path(temp.name)
        index = self.store / "index/search.sqlite3"
        build(self.store, index)
        self.server = web.create_server(self.store, index, 0, guest_port=0)
        for server in (self.server, self.server.guest_server):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        self.room = web.MeetingCatalog(self.store).create()["id"]
        self.file = {"name": "notes.txt", "data": base64.b64encode(bytes(range(256))).decode()}
        self.post = dict(room_id=self.room, text="**Hello**", files=[self.file])

    def request(self, route, data=None, guest=False, expected=200):
        server = self.server.guest_server if guest else self.server
        conn = HTTPConnection(*server.server_address, timeout=3)
        try:
            conn.request("POST" if data else "GET", "/api/live/" + route,
                         json.dumps(data) if data else None,
                         {"Origin": "http://127.0.0.1:" + str(server.server_port),
                          "Content-Type": "application/json", "X-Snug-Client": "demo-local"})
            response = conn.getresponse()
            body = response.read()
            self.assertEqual(response.status, expected, body[:160])
            if expected == 200:
                return json.loads(body)
        finally:
            conn.close()

    def test_private_round_trip(self):
        turn = self.request("post-files", self.post)["turn"]
        selector = dict(room_id=self.room, turn_id=turn["turn_id"], index=0)
        session = self.request("session?room_id=" + self.room)
        self.assertEqual(session["turns"][0]["attachments"][0]["size"], 256)
        self.assertNotIn(self.file["data"], json.dumps(session))
        self.assertEqual(self.request("attachment", selector), self.file)
        self.request("attachment", dict(selector, room_id="default"), expected=400)
        self.request("attachment", dict(selector, index=-1), expected=400)
        self.request("attachment", selector, guest=True, expected=404)
        fresh = LiveChatService(self.store, meeting_id=self.room, adapters={})
        self.assertEqual(fresh.attachment(turn["turn_id"], 0), self.file)
        self.assertNotIn("notes.txt", str(fresh._history(fresh.complete_history())))
        self.assertNotIn(self.file["data"], str(fresh._history(fresh.complete_history())))
        path = fresh._path("attachments", turn["turn_id"])
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        record = json.loads(path.read_text())
        record["files"][0]["data"] = "YWJj"
        path.write_text(json.dumps(record))
        self.request("attachment", selector, expected=400)

    def test_operator_assets(self):
        for asset in ["compose.js", "table_files.js"]:
            conn = HTTPConnection(*self.server.server_address, timeout=3)
            try:
                conn.request("GET", "/" + asset)
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                self.assertIn("javascript", response.getheader("Content-Type"))
                self.assertEqual(response.read(), (web.STATIC / asset).read_bytes())
            finally:
                conn.close()

    def test_unicode_budget(self):
        text = "😀" * 2500
        post = dict(room_id=self.room, text=text)
        self.assertEqual(self.request("post", post)["turn"]["question"], text)
        self.request("post", dict(post, text=text+"a"), expected=400)

    def test_fail_closed(self):
        for files in [[], [dict(self.file, name="../a")], [dict(self.file, data="!")], [self.file]*9]:
            self.request("post-files", dict(self.post, files=files), expected=400)
        self.request("post", self.post, expected=400)
        with patch("cobble.snug_live.MAX_ATTACHMENT_BYTES", 255):
            with self.assertRaises(ValueError):
                attachment_manifest([self.file])
        web.MeetingCatalog(self.store).configure(meeting_id=self.room, state="closed")
        self.request("post-files", self.post, expected=400)
        self.assertEqual(self.request("session?room_id="+self.room)["turns"], [])


class PresentationTests(unittest.TestCase):
    def test_controls(self):
        page = web.HTML.read_text()
        menu = page.split('id="meeting-options" hidden>')[1].split("</div>")[0]
        self.assertTrue(menu.startswith('<select id="meeting-state"'))
        for state in ["open", "adjourned", "closed"]:
            self.assertIn(f'value="{state}">Meeting {state}</option>', menu)
        self.assertNotIn("standing-orders-button", menu)
        self.assertIn("<span>At the table</span>", page)
        self.assertIn("railGrip.setPointerCapture", page)
        self.assertIn("railGrip.onkeydown", page)

    def test_markdown(self):
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("Requires Node for workbench functions")
        page = web.HTML.read_text()
        code = page[page.index("function inlineMarkdown"):page.index("function fileButton")]
        harness = r"""
const assert=require("node:assert/strict");
const make=(localName,textContent)=>({localName,textContent,childNodes:[],
 append(...items){this.childNodes.push(...items)}});
const box=markdown('# Agenda\n\n- **one**\n- two\n\n> three\n\n[ok](https://example.org)\n[bad](javascript:alert)\n<img src=x>\n\n~~~\n**raw**\n~~~\n|a|b|\n|---|---|\n|1|2|'.replaceAll('~~~',String.fromCharCode(96).repeat(3)));
const nodes=[];
function visit(node){
 if(typeof node==='string')return;
 nodes.push(node);node.childNodes.forEach(visit);
}
visit(box);
for(const tag of ['h1','ul','strong','blockquote','pre','table'])assert(nodes.some(n=>n.localName===tag));
assert.equal(nodes.filter(n=>n.localName==='a').length,1);
assert.equal(nodes.find(n=>n.localName==='a').rel,'noopener noreferrer');
assert(!nodes.some(n=>n.localName==='img'));
assert.equal(nodes.find(n=>n.localName==='code').textContent,'**raw**');
"""
        subprocess.run(["node", "-e", code + harness], check=True)
