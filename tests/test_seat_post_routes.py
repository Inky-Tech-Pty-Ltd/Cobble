"""Finding 2 of #123: the two ways a guest habitat can post for its seat.

Offline real-TLS tests; no external network or intelligence calls.

* Operator route: the guest's own operator console (``/api/peer/post``).
  It needs only an accepted invitation. It is deliberate, not a bypass.
* Delegated route: ``puck_peer_bridge.post`` (the private MCP entry point).
  It needs acceptance, a local delegation and the local opt-in.

Both routes cross the same Internet Door and stop at the same host-side
checks: revocation, expiry, a closed meeting and the invitation's room scope.
The host cannot tell the routes apart. ``test_host_records_both_routes_alike``
pins that evidence limit so that adding route attribution later is a
deliberate change, not an accident. It is not a promise to keep the routes
indistinguishable.

What these tests can and can't show: a post over the controlled TLS path
establishes a paired transport and a valid, scoped bearer. The host checks the
bearer (digest, expiry, revocation), not the guest's acceptance or delegation,
which are guest-side gates. So nothing here proves local acceptance, unique
human or model authorship, or a stored attestation.
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from cobble.instance_identity import adopt_snug, provision
from cobble.invitation_inbox import InvitationInbox
from cobble.local_search import build
from cobble import puck_peer_bridge as bridge
from cobble.snug_live import _digest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_internet_door as harness  # noqa: E402  (shared real-TLS fixtures)

WEB = harness.WEB
OPT_IN = "COBBLE_MCP_ALLOW_PUCK_PEER_MEETINGS"


def bind_seats(store, bindings):
    """Operator step on a legacy store: bind hosted seats explicitly (#137)."""
    fd = os.open(Path(store) / "seat-habitats.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(bindings, stream)


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI required for test certificates")
class SeatPostRoutesTest(unittest.TestCase):
    # Borrow the Internet Door fixtures without re-running that module's tests.
    cert = harness.InternetDoorTest.cert
    start = harness.InternetDoorTest.start
    bridge = harness.InternetDoorTest.bridge
    call = harness.InternetDoorTest.call

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # Host: a Joe-convened pilot habitat, as on Loch.
        self.host = self.root / "host"
        self.host_id = provision(self.host, "Joe")
        index = self.host / "index/search.sqlite3"
        build(self.host, index)
        self.app = WEB.create_server(self.host, index, port=0, guest_port=0)
        self.start(self.app)
        self.start(self.app.guest_server)
        # Guest: the established Snug habitat holding Puck's seat, as on McKay.
        self.guest = self.root / "guest" / "cobble-data"
        (self.guest / "snug/live").mkdir(parents=True)
        guest_index = self.guest / "index/search.sqlite3"
        build(self.guest, guest_index)
        self.guest_id = adopt_snug(self.guest)
        bind_seats(self.guest, {"Puck": "Snug"})  # legacy McKay arrangement
        self.console = WEB.create_server(self.guest, guest_index, port=0)
        self.start(self.console)
        host_cert, guest_cert = self.cert("host"), self.cert("guest")
        gateway = self.bridge("gateway", self.app.guest_server.server_port,
                              host_cert, guest_cert)
        self.relay = self.bridge("relay", gateway.server_port, guest_cert, host_cert)
        self.inbox = InvitationInbox(self.guest)
        self.opt_in("0")
        self.operator(self.app, "/api/live/post",
                      {"room_id": "default", "text": "Synthetic agenda"})

    # -- fixtures ----------------------------------------------------------

    def opt_in(self, value):
        env = patch.dict(os.environ, {OPT_IN: value})
        env.start()
        self.addCleanup(env.stop)

    def operator(self, server, path, data, expect=200):
        status, result = self.call(server.server_port, path, data, {
            "Content-Type": "application/json", "X-Snug-Client": "demo-local",
            "Origin": f"http://127.0.0.1:{server.server_port}"})
        if expect is not None:
            self.assertEqual(status, expect, result)
        return status, result

    def invite(self, room_id="default"):
        _, issued = self.operator(self.app, "/api/live/rooms/invite",
                                  {"room_id": room_id, "speaker": "Puck", "mode": "peer"})
        token = issued["guest_url"].split("#invite=")[1]
        invite = {k: issued[k] for k in ("room_id", "speaker", "host_instance_id",
                                         "guest_url", "expires_utc")}
        # One-machine fixture: the relay stands in for the host's guest port.
        invite["guest_url"] = f"http://127.0.0.1:{self.relay.server_port}/#invite={token}"
        before = {item["id"] for item in self.inbox.list()}
        self.inbox.receive({"recipient_id": self.guest_id["instance_id"],
                            "host_name": "Joe", "title": "Synthetic meeting",
                            "invitation": invite})
        key = next(item["id"] for item in self.inbox.list() if item["id"] not in before)
        return key

    def console_post(self, key, text):
        """The guest operator's deliberate post, as the console sends it."""
        status, _ = self.operator(self.console, "/api/peer/post",
                                  {"id": key, "text": text}, expect=None)
        return status == 200

    def delegated_post(self, key, text):
        try:
            bridge.post(self.guest, key, text)
            return True
        except PermissionError:
            return False

    def host_turns(self, room_id="default"):
        status, session = self.call(
            self.app.server_port, "/api/live/session?room_id=" + room_id)
        self.assertEqual(status, 200, session)
        turns = session.get("turns", session.get("history"))
        self.assertIsInstance(turns, list, sorted(session))
        return turns

    def posted(self, text, room_id="default"):
        return [t for t in self.host_turns(room_id) if t.get("question") == text]

    def expire_host_invitations(self):
        # No concurrent requests are running; the real guest guard rereads it.
        registry = self.host / "snug/doors/invitations.json"
        records = json.loads(registry.read_text())
        for item in records.values():
            item["expires_utc"] = "2000-01-01T00:00:00+00:00"
        registry.write_text(json.dumps(records))

    # -- operator route ----------------------------------------------------

    def test_operator_route_needs_acceptance_only(self):
        key = self.invite()
        self.assertFalse(self.console_post(key, "BEFORE-ACCEPTANCE"))
        self.inbox.decide(key, True)
        # Accepted, with no delegation and the MCP opt-in off: deliberate.
        self.assertTrue(self.console_post(key, "Console contribution"))
        [turn] = self.posted("Console contribution")
        self.assertEqual(turn["speaker"], "Puck")
        # The same state does not open the delegated route.
        self.assertFalse(self.delegated_post(key, "NO-DELEGATION"))
        self.assertEqual(self.posted("BEFORE-ACCEPTANCE") + self.posted("NO-DELEGATION"), [])

    def test_operator_route_stops_at_revocation(self):
        key = self.invite()
        self.inbox.decide(key, True)
        self.assertTrue(self.console_post(key, "Before revocation"))
        self.operator(self.app, "/api/live/rooms/revoke",
                      {"room_id": "default", "speaker": "Puck"})
        self.assertFalse(self.console_post(key, "AFTER-REVOCATION"))
        self.assertEqual(self.posted("AFTER-REVOCATION"), [])

    def test_operator_route_stops_at_expiry(self):
        key = self.invite()
        self.inbox.decide(key, True)
        self.assertTrue(self.console_post(key, "Before expiry"))
        self.expire_host_invitations()
        self.assertFalse(self.console_post(key, "AFTER-EXPIRY"))
        self.assertEqual(self.posted("AFTER-EXPIRY"), [])

    def test_operator_route_stops_when_meeting_closes(self):
        key = self.invite()
        self.inbox.decide(key, True)
        self.assertTrue(self.console_post(key, "Before closing"))
        self.operator(self.app, "/api/live/rooms/configure",
                      {"room_id": "default", "state": "closed"})
        self.assertFalse(self.console_post(key, "AFTER-CLOSE"))
        self.operator(self.app, "/api/live/rooms/configure",
                      {"room_id": "default", "state": "open"})
        self.assertEqual(self.posted("AFTER-CLOSE"), [])

    def test_operator_route_cannot_reach_another_room(self):
        _, created = self.operator(self.app, "/api/live/rooms/create",
                                   {"title": "Unrelated private room"})
        room = created.get("room", created)
        other = room.get("id", room.get("room_id"))
        self.operator(self.app, "/api/live/post", {"room_id": other, "text": "Other agenda"})
        key = self.invite()
        self.inbox.decide(key, True)
        # The console names an invitation, never a room; the bearer scope
        # decides. test_internet_door covers forged room selectors directly.
        self.assertTrue(self.console_post(key, "Scoped contribution"))
        self.assertEqual(len(self.posted("Scoped contribution")), 1)
        self.assertEqual(self.posted("Scoped contribution", other), [])
        status, _ = self.operator(self.console, "/api/peer/post",
                                  {"id": key, "text": "x", "room_id": other}, expect=None)
        self.assertNotEqual(status, 200)

    # -- delegated route ---------------------------------------------------

    def test_delegated_route_gates_over_real_tls(self):
        # test_kolkata_peer.test_three_gates_and_withdrawal covers the same
        # gates with the Door mocked; this runs them across the real Door.
        key = self.invite()
        self.opt_in("1")
        with self.assertRaises(PermissionError):
            bridge.delegate(self.guest, key)  # not yet accepted
        self.inbox.decide(key, True)
        self.assertFalse(self.delegated_post(key, "NO-DELEGATION"))
        bridge.delegate(self.guest, key)
        self.assertTrue(self.delegated_post(key, "Delegated contribution"))
        with patch.dict(os.environ, {OPT_IN: "0"}):
            self.assertFalse(self.delegated_post(key, "OPT-IN-OFF"))
        bridge.withdraw(self.guest, key)
        self.assertFalse(self.delegated_post(key, "WITHDRAWN"))
        self.assertEqual(len(self.posted("Delegated contribution")), 1)
        for text in ("NO-DELEGATION", "OPT-IN-OFF", "WITHDRAWN"):
            self.assertEqual(self.posted(text), [], text)

    def test_delegated_route_stops_at_host_revocation(self):
        key = self.invite()
        self.opt_in("1")
        self.inbox.decide(key, True)
        bridge.delegate(self.guest, key)
        self.assertTrue(self.delegated_post(key, "Before revocation"))
        self.operator(self.app, "/api/live/rooms/revoke",
                      {"room_id": "default", "speaker": "Puck"})
        self.assertFalse(self.delegated_post(key, "REVOKED-BUT-DELEGATED"))
        self.assertEqual(self.posted("REVOKED-BUT-DELEGATED"), [])

    # -- evidence limit ----------------------------------------------------

    def test_host_records_both_routes_alike(self):
        """Evidence limit, pinned on purpose (see module docstring).

        A turn proves that the paired habitat posted through an accepted,
        unrevoked, unexpired invitation for this seat and room. It does not
        prove which route, or which intelligence, wrote the words.
        """
        key = self.invite()
        self.opt_in("1")
        self.inbox.decide(key, True)
        bridge.delegate(self.guest, key)
        self.assertTrue(self.console_post(key, "Route A"))
        self.assertTrue(self.delegated_post(key, "Route B"))
        [a], [b] = self.posted("Route A"), self.posted("Route B")
        # Fields that vary with the text or the moment, not with the route.
        varying = {"turn_id", "created_utc", "question", "context_sha256"}
        same = lambda t: {k: v for k, v in t.items() if k not in varying}  # noqa: E731
        self.assertEqual(same(a), same(b))
        self.assertEqual((a["speaker"], a["provider"]), ("Puck", "operator"))
        # The context digest covers only the words and the seat, so it
        # carries no route either.
        for turn, text in ((a, "Route A"), (b, "Route B")):
            self.assertEqual(turn["context_sha256"],
                             _digest({"operator_message": text, "speaker": "Puck"}))


if __name__ == "__main__":
    unittest.main()
