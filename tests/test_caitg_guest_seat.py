"""CAITG human guest seat, reconciled from McKay commit 1d260c2 onto main.

The live McKay store already holds meeting and invitation records written by
1d260c2 (CAITG was admitted on 15 Dec 2026). They must stay readable, and the
guest Door must still admit, scope and revoke a CAITG guest.
"""
import hashlib
import http.client
import shutil
import subprocess
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlsplit

from cobble.instance_identity import (HUMAN_GUEST_SEATS, MEETING_NAMES,
                                      PILOT_NAMES, load, operator_allowed,
                                      provision, room_speakers)
from cobble.local_search import build
from cobble.meeting_door import MeetingDoor
from cobble.snug_live import LiveChatService


class CaitgGuestSeatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name) / "private"
        self.store.mkdir(mode=0o700)

    def test_caitg_is_a_meeting_seat_not_a_peer_seat(self):
        self.assertIn("CAITG", MEETING_NAMES)
        self.assertIn("CAITG", HUMAN_GUEST_SEATS)
        self.assertNotIn("CAITG", PILOT_NAMES)  # never a habitat, host or peer seat
        self.assertIn("CAITG", room_speakers("Joe"))

    def test_caitg_cannot_be_a_habitat_operator(self):
        """Puck's #186 finding 1: the guest seat is reserved from operator names."""
        for name in ("CAITG", "caitg", "Caitg"):
            with self.subTest(name=name):
                self.assertFalse(operator_allowed(name))
        with self.assertRaises(ValueError):
            provision(self.store.parent / "impostor", "Seminar Room", operator_name="CAITG")
        self.assertFalse((self.store.parent / "impostor").exists())
        # Sankarshan is a guest elsewhere but legitimately operates his own habitat.
        self.assertTrue(operator_allowed("Sankarshan"))
        self.assertTrue(operator_allowed("Joe"))

    def test_existing_identity_forms_still_load(self):
        """Reserving CAITG changes no existing identity: none names it as operator."""
        for name, kwargs in (("Joe", {}), ("Sankarshan", {}),
                             ("Kolkata Snug", {"operator_name": "Sankarshan"}),
                             ("Study", {"operator_name": "Joe"})):
            with self.subTest(name=name):
                store = self.store.parent / name.replace(" ", "-").lower()
                created = provision(store, name, **kwargs)
                self.assertEqual(load(store)["instance_id"], created["instance_id"])

    def test_registry_written_by_1d260c2_still_loads(self):
        """A CAITG record in the 1d260c2 on-disk format must not corrupt the registry."""
        folder = self.store / "snug" / "doors"
        folder.mkdir(parents=True, mode=0o700)
        now = datetime.now(timezone.utc)
        token = "caitg-legacy-token-" + "x" * 24
        records = {
            hashlib.sha256(token.encode("ascii")).hexdigest(): {
                "room_id": "0123456789abcdef", "speaker": "CAITG",
                "created_utc": (now - timedelta(days=1)).isoformat(),
                "expires_utc": (now + timedelta(days=6)).isoformat(),
                "revoked": False,
                "first_seen_utc": (now - timedelta(hours=20)).isoformat(),
            },
            hashlib.sha256(b"old-sankarshan").hexdigest(): {
                "room_id": "0123456789abcdef", "speaker": "Sankarshan",
                "created_utc": (now - timedelta(days=2)).isoformat(),
                "expires_utc": (now + timedelta(days=5)).isoformat(),
                "revoked": True,
            },
        }
        (folder / "invitations.json").write_text(json.dumps(records, indent=2, sort_keys=True))
        (folder / "invitations.json").chmod(0o600)
        door = MeetingDoor(self.store)
        status = door.status(room_id="0123456789abcdef", speaker="CAITG")
        self.assertTrue(status["open"])
        self.assertTrue(status["arrived"])
        self.assertEqual(door.require(token)["speaker"], "CAITG")
        # Issuing for Sankarshan rewrites the registry and keeps the CAITG record.
        door.issue(room_id="0123456789abcdef")
        self.assertEqual(MeetingDoor(self.store).require(token)["speaker"], "CAITG")

    def test_caitg_and_sankarshan_doors_are_independent(self):
        door = MeetingDoor(self.store)
        caitg = door.issue(room_id="default", speaker="CAITG")
        human = door.issue(room_id="default")
        self.assertEqual(door.require(caitg["token"])["speaker"], "CAITG")
        door.revoke(room_id="default", speaker="CAITG")
        with self.assertRaises(PermissionError):
            door.require(caitg["token"])
        self.assertEqual(door.require(human["token"])["speaker"], "Sankarshan")
        with self.assertRaises(ValueError):
            door.issue(room_id="default", speaker="Unknown")

    def test_existing_caitg_history_turn_reads_and_caitg_may_post(self):
        LiveChatService(self.store, adapters={}).post_operator(text="Joe opens")
        LiveChatService(self.store, adapters={}).post_operator(
            text="Thanks from CAITG", speaker="CAITG")
        history = LiveChatService(self.store, adapters={}).complete_history()
        self.assertEqual([t["speaker"] for t in history], ["Joe", "CAITG"])
        with self.assertRaises(PermissionError):
            LiveChatService(self.store, adapters={}).post_operator(
                text="Impostor", speaker="Nobody")

    def test_guest_door_admits_and_scopes_a_caitg_guest(self):
        index = self.store / "index" / "search.sqlite3"
        build(self.store, index)
        entry = Path(__file__).resolve().parents[1] / "scripts" / "snug_demo_web.py"
        spec = importlib.util.spec_from_file_location("snug_demo_web_caitg", entry)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with module.create_server(self.store, index, port=0, guest_port=0) as server:
            guest_server = server.guest_server
            op, gp = server.server_port, guest_server.server_port
            for s in (server, guest_server):
                threading.Thread(target=s.serve_forever, daemon=True).start()

            def call(port, route, body=None, token=None, guest=False, expected=200):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                headers = {"Content-Type": "application/json",
                           "Origin": f"http://127.0.0.1:{port}"}
                if guest:
                    if token is not None:
                        headers["X-Cobble-Room-Token"] = token
                else:
                    headers["X-Snug-Client"] = "demo-local"
                try:
                    conn.request("POST" if body is not None else "GET", route,
                                 body=json.dumps(body) if body is not None else None,
                                 headers=headers)
                    response = conn.getresponse()
                    raw = response.read()
                    self.assertEqual(response.status, expected, raw)
                    return json.loads(raw)
                finally:
                    conn.close()

            try:
                room = call(op, "/api/live/rooms/create", {"title": "CAITG table"})["id"]
                other = call(op, "/api/live/rooms/create", {"title": "Private"})["id"]
                call(op, "/api/live/post", {"room_id": room, "text": "Joe opens"})
                issued = call(op, "/api/live/rooms/invite",
                              {"room_id": room, "speaker": "CAITG"})
                token = parse_qs(urlsplit(issued["guest_url"]).fragment)["invite"][0]
                self.assertIn("CAITG", issued["notice"])
                status = call(op, f"/api/live/rooms/door?room_id={room}&speaker=CAITG")
                self.assertTrue(status["open"])
                # Default (no speaker) still reports Sankarshan's seat, which is closed.
                self.assertFalse(call(op, f"/api/live/rooms/door?room_id={room}")["open"])
                call(op, f"/api/live/rooms/door?room_id={room}&speaker=Puck", expected=400)
                call(op, f"/api/live/rooms/door?room_id={room}&speaker=CAITG&speaker=CAITG",
                     expected=400)
                session = call(gp, "/api/guest/session", guest=True, token=token)
                self.assertEqual(session["speaker"], "CAITG")
                call(gp, "/api/guest/post", {"text": "CAITG says hello"},
                     guest=True, token=token)
                call(gp, f"/api/guest/session?room_id={other}", guest=True,
                     token=token, expected=404)
                revoked = call(op, "/api/live/rooms/revoke",
                               {"room_id": room, "speaker": "CAITG"})
                self.assertEqual(revoked["revoked_count"], 1)
                call(gp, "/api/guest/session", guest=True, token=token, expected=403)
            finally:
                server.shutdown()
                guest_server.shutdown()


class InviteDialogRaceTests(unittest.TestCase):
    """Puck's #186 finding 2: a bearer link is shown only under its own seat and Room."""

    def test_stale_invite_and_revoke_responses_are_not_shown(self):
        if not shutil.which("node"):
            self.skipTest("Node.js required for the browser-function regression")
        page = (Path(__file__).resolve().parents[1] / "src" / "cobble" / "static"
                / "workbench.html").read_text(encoding="utf-8")
        begin = page.index("let doorSnapshot={open:false,arrived:false};")
        end = page.index("$('invite-close').onclick=", begin)
        handlers = page[begin:end]
        harness = r"""
const nodes={};
const node=id=>nodes[id]||(nodes[id]={id,value:'',textContent:'',disabled:false,hidden:false,open:true,
  classList:{toggle(){}},showModal(){},onchange:null,onclick:null});
const $=id=>node(id);
node('guest-seat').value='CAITG';
let currentRoomId='aaaaaaaaaaaaaaaa', pending=null, currentMeetingTitle='T';
let operatorName='Joe', legacyPuckBridge=false;
const confirm=()=>true;
function copyText(){}
async function fetch(url){
 const room=new URLSearchParams(url.split('?')[1]).get('room_id');
 return {ok:true,json:async()=>({room_id:room,open:true,arrived:false,expires_utc:'x',puck:{}})};
}
function api(route,data){return new Promise((resolve,reject)=>{pending={route,data,resolve,reject}})}
""" + handlers + r"""
async function check(){
 await refreshDoorStatus();
 if($('invite-revoke').disabled)throw Error('Fixture: an open Door should allow Close');
 // 0. A concurrent status refresh must not unlock controls owned by a pending request.
 let done=$('invite-revoke').onclick();
 await refreshDoorStatus();
 if(!$('invite-revoke').disabled||!$('invite-open').disabled||!$('guest-seat').disabled)
  throw Error('Concurrent refresh defeated the pending lock');
 pending.resolve({revoked_count:1});await done;
 if($('invite-revoke').disabled)throw Error('Close not restored from the Door state');
 // 1. Room changes while an invitation is being issued: link must not appear.
 done=$('invite-open').onclick();
 await refreshDoorStatus();
 if(!$('invite-revoke').disabled)throw Error('Concurrent refresh re-enabled Close during issue');
 if(!$('guest-seat').disabled)throw Error('Seat selector not locked while pending');
 if(pending.data.room_id!=='aaaaaaaaaaaaaaaa'||pending.data.speaker!=='CAITG')throw Error('Wrong request');
 currentRoomId='bbbbbbbbbbbbbbbb';
 pending.resolve({guest_url:'http://127.0.0.1:9/#invite=SECRET-A',expires_utc:'x'});await done;
 if($('invite-url').value.includes('SECRET'))throw Error('Stale bearer link shown in another Room');
 if(!$('invite-status').textContent.includes('previous meeting view'))throw Error('No explanation');
 if($('guest-seat').disabled||$('invite-open').disabled)throw Error('Controls left locked');
 // 2. Seat changes (programmatically) while pending: link must not appear.
 done=$('invite-open').onclick();
 $('guest-seat').value='Sankarshan';
 pending.resolve({guest_url:'http://127.0.0.1:9/#invite=SECRET-B',expires_utc:'x'});await done;
 if($('invite-url').value.includes('SECRET'))throw Error('Stale bearer link shown under another seat');
 // 3. Unchanged view: the link is shown.
 done=$('invite-open').onclick();
 pending.resolve({guest_url:'http://127.0.0.1:9/#invite=SECRET-C',expires_utc:'x'});await done;
 if($('invite-url').value!=='http://127.0.0.1:9/#invite=SECRET-C')throw Error('Current link not shown');
 // 4. Stale revoke result does not overwrite the current view.
 $('invite-status').textContent='current';
 done=$('invite-revoke').onclick();
 currentRoomId='cccccccccccccccc';
 pending.resolve({revoked_count:1});await done;
 if($('invite-status').textContent!=='current')throw Error('Stale revoke result shown');
 if($('invite-url').value!=='http://127.0.0.1:9/#invite=SECRET-C')throw Error('Stale revoke cleared current link');
 // 5. Stale error is not shown either.
 done=$('invite-open').onclick();currentRoomId='dddddddddddddddd';
 pending.reject(Error('refused'));await done;
 if($('invite-status').textContent==='refused')throw Error('Stale error shown');
 if($('guest-seat').disabled)throw Error('Controls left locked after error');
}
check().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run(["node", "-"], input=harness, capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

if __name__ == "__main__":
    unittest.main()
