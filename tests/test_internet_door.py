"""Offline real-TLS tests; no external network or intelligence calls."""
import importlib.util
import json
import logging
import http.client
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from cobble import peer_door
from cobble.peer_door import PeerPostOutcomeUnknown
from cobble.snug_live import LiveChatService

from cobble.instance_identity import provision
from cobble.internet_door import BridgeServer, PeerSet, certificate_pin, tls_context
from cobble.invitation_inbox import InvitationInbox
from cobble.local_search import build

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("internet_test_workbench",
                                               ROOT / "scripts/snug_demo_web.py")
WEB = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WEB)


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI required for test certificates")
class InternetDoorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.host = self.root / "host"
        self.guest = self.root / "guest"
        self.host_id = provision(self.host, "Rosalind")
        self.guest_id = provision(self.guest, "Sankarshan")
        index = self.host / "index/search.sqlite3"
        build(self.host, index)
        self.app = WEB.create_server(self.host, index, port=0, guest_port=0)
        self.start(self.app)
        self.start(self.app.guest_server)
        self.host_cert = self.cert("host")
        self.guest_cert = self.cert("guest")
        self.other_cert = self.cert("other")
        self.gateway = self.bridge("gateway", self.app.guest_server.server_port,
                                   self.host_cert, self.guest_cert)
        self.relay = self.bridge("relay", self.gateway.server_port,
                                 self.guest_cert, self.host_cert)

    def cert(self, name):
        cert, key = self.root / (name + ".pem"), self.root / (name + ".key")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048",
                        "-nodes", "-days", "1", "-subj", "/CN=" + name,
                        "-addext", "subjectAltName=IP:127.0.0.1",
                        "-keyout", str(key), "-out", str(cert)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return str(cert), str(key)

    def start(self, server):
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        def cleanup():
            server.shutdown()
            server.server_close()
            t.join(timeout=5)
        self.addCleanup(cleanup)

    def bridge(self, mode, target_port, own, peer):
        ctx = tls_context(mode, *own, peer[0])
        server = BridgeServer(("127.0.0.1", 0), mode=mode,
                              target_host="127.0.0.1", target_port=target_port,
                              context=ctx, pin=certificate_pin(peer[0]))
        self.start(server)
        return server

    def call(self, port, path, data=None, headers=None, context=None):
        cls = http.client.HTTPSConnection if context else http.client.HTTPConnection
        kwargs = {"context": context} if context else {}
        conn = cls("127.0.0.1", port, timeout=5, **kwargs)
        try:
            conn.request("GET" if data is None else "POST", path,
                         json.dumps(data) if data is not None else None, headers or {})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def operator(self, path, data):
        status, result = self.call(self.app.server_port, path, data, {
            "Content-Type": "application/json", "X-Snug-Client": "demo-local",
            "Origin": f"http://127.0.0.1:{self.app.server_port}"})
        self.assertEqual(status, 200, result)
        return result

    def test_one_request_per_connection(self):
        # Withdrawal is checked per connection; keep-alive would weaken it.
        from cobble.internet_door import Handler
        self.assertEqual(Handler.protocol_version, "HTTP/1.0")

    def test_peer_filename_trailing_space(self):
        path = self.root / "peers"
        path.write_text("Puck guest.pem   \nRos other.pem\t\n")
        peers = PeerSet(path)
        self.assertEqual(sorted(peers.initial.values()), ["Puck", "Ros"])

    def test_named_gateway(self):
        path = self.root / "peers"
        both = "Puck guest.pem\nRos other.pem\n"
        for invalid in ("", "bad", "Puck host.key", both + "Puck host.pem",
                        both + "Duplicate guest.pem"):
            path.write_text(invalid)
            with self.assertRaises(ValueError):
                PeerSet(path)
        path.write_text(both)
        peers = PeerSet(path)
        gateway = BridgeServer(
            ("127.0.0.1", 0), mode="gateway", target_host="127.0.0.1",
            target_port=self.app.guest_server.server_port,
            context=tls_context("gateway", *self.host_cert, peers), pin=peers)
        self.start(gateway)
        third = self.cert("third")
        token = "SECRET" * 8

        def request(pair, route="/api/guest/identity"):
            ctx = tls_context("relay", *pair, self.host_cert[0])
            return self.call(gateway.server_port, route, context=ctx, headers={
                "X-Cobble-Peer": "pilot-5b", "X-Cobble-Room-Token": token})[0]

        def refused(pair):
            with self.assertRaises((OSError, http.client.RemoteDisconnected)):
                request(pair)

        with self.assertLogs("cobble.internet_door", logging.INFO) as log:
            self.assertEqual(request(self.guest_cert), 200)
            self.assertEqual(request(self.other_cert), 200)
            self.assertEqual(request(self.other_cert, "/" + token), 404)
            refused(third)
            path.write_text("Ros other.pem\nNew third.pem\n")
            refused(self.guest_cert)
            self.assertEqual(request(self.other_cert), 200)
            refused(third)
            path.write_text("Renamed other.pem\n")
            refused(self.other_cert)
            for invalid in ("", both + "bad", both + "Bad host.key"):
                path.write_text(invalid)
                refused(self.guest_cert)
                refused(self.other_cert)
            path.unlink()
            refused(self.other_cert)
        audit = "\n".join(log.output)
        self.assertNotIn(token, audit)
        for name in ("Puck", "Ros"):
            self.assertIn(f"peer={name} route=/api/guest/identity status=200", audit)
        self.assertIn("peer=Ros route=- status=404", audit)
        self.assertIn("peer=Puck route=- status=refused", audit)

    def test_invite_accept_read_post_revoke(self):
        self.operator("/api/live/post", {"room_id": "default", "text": "Synthetic agenda"})
        issued = self.operator("/api/live/rooms/invite",
                               {"room_id": "default", "speaker": "Sankarshan", "mode": "peer"})
        token = issued["guest_url"].split("#invite=")[1]
        # Distinct logical ports on one test machine. On separate machines the
        # relay can bind the host's original guest port without rewriting.
        invite = {k: issued[k] for k in ("room_id", "speaker", "host_instance_id",
                                         "guest_url", "expires_utc")}
        invite["guest_url"] = f"http://127.0.0.1:{self.relay.server_port}/#invite={token}"
        inbox = InvitationInbox(self.guest)
        inbox.receive({"recipient_id": self.guest_id["instance_id"], "host_name": "Rosalind",
                       "title": "Synthetic meeting", "invitation": invite})
        key = inbox.list()[0]["id"]
        with self.assertRaises(PermissionError):
            inbox.session(key)
        inbox.decide(key, True)
        snapshot = inbox.session(key)
        self.assertEqual(snapshot["host_instance_id"], self.host_id["instance_id"])
        self.assertEqual(snapshot["speaker"], "Sankarshan")
        self.assertEqual(inbox.post(key, "Hello over mutually authenticated TLS")["speaker"],
                         "Sankarshan")
        self.assertIn("Hello over mutually authenticated TLS", json.dumps(inbox.session(key)))
        self.operator("/api/live/rooms/revoke", {"room_id": "default", "speaker": "Sankarshan"})
        with self.assertRaises(PermissionError):
            inbox.session(key)
        with self.assertRaises(PermissionError):
            inbox.post(key, "Must be denied")

    def accepted_inbox(self):
        self.operator("/api/live/post", {"room_id": "default", "text": "Synthetic agenda"})
        issued = self.operator("/api/live/rooms/invite",
                               {"room_id": "default", "speaker": "Sankarshan", "mode": "peer"})
        token = issued["guest_url"].split("#invite=")[1]
        invite = {k: issued[k] for k in ("room_id", "speaker", "host_instance_id",
                                         "guest_url", "expires_utc")}
        invite["guest_url"] = f"http://127.0.0.1:{self.relay.server_port}/#invite={token}"
        inbox = InvitationInbox(self.guest)
        inbox.receive({"recipient_id": self.guest_id["instance_id"], "host_name": "Rosalind",
                       "title": "Synthetic meeting", "invitation": invite})
        key = inbox.list()[0]["id"]
        inbox.decide(key, True)
        return inbox, key

    def assert_tabled_once(self, inbox, key, text):
        turns = inbox.session(key)["turns"]
        self.assertEqual(json.dumps(turns).count(text), 1)

    def test_host_failure_after_write_is_unknown_not_refused(self):
        # The host answers 403 when anything raises after its durable write
        # (directory fsync, temp cleanup, re-reading turns). That 403 must not
        # reach the guest as a refusal, or a retry would duplicate the post.
        inbox, key = self.accepted_inbox()
        original = LiveChatService.post_operator

        def fail_after_write(service, **kwargs):
            original(service, **kwargs)
            raise OSError("Synthetic failure after the durable write")

        with patch.object(LiveChatService, "post_operator", fail_after_write):
            with self.assertRaises(PeerPostOutcomeUnknown) as caught:
                inbox.post(key, "TABLED-DESPITE-403")
        self.assertNotIsInstance(caught.exception, PermissionError)
        self.assertEqual(caught.exception.reason, "HTTP 403")
        self.assert_tabled_once(inbox, key, "TABLED-DESPITE-403")

    def test_lost_post_response_is_unknown_not_refused(self):
        inbox, key = self.accepted_inbox()
        original = LiveChatService.post_operator

        def slow_after_write(service, **kwargs):
            result = original(service, **kwargs)
            time.sleep(2)
            return result

        with patch.object(LiveChatService, "post_operator", slow_after_write), \
                patch.object(peer_door, "TIMEOUT", 1):
            with self.assertRaises(PeerPostOutcomeUnknown) as caught:
                inbox.post(key, "TABLED-RESPONSE-LOST")
        self.assertEqual(caught.exception.reason, "no response")
        time.sleep(1.5)  # Let the delayed host request finish before reading.
        self.assert_tabled_once(inbox, key, "TABLED-RESPONSE-LOST")

    def test_refusals_before_any_write_stay_refusals(self):
        # Revocation is caught by the read-only preflight, so it remains a
        # definite PermissionError rather than an unknown outcome.
        inbox, key = self.accepted_inbox()
        self.operator("/api/live/rooms/revoke", {"room_id": "default", "speaker": "Sankarshan"})
        with self.assertRaises(PermissionError):
            inbox.post(key, "NEVER-SENT")

    def test_route_token_and_certificate_denials(self):
        port = self.relay.server_port
        self.assertEqual(self.call(port, "/api/live/session")[0], 404)
        self.assertEqual(self.call(port, "/api/guest/session")[0], 403)
        self.assertEqual(self.call(port, "/api/guest/session", headers={
            "X-Cobble-Room-Token": "a" * 43})[0], 403)
        ctx = tls_context("relay", *self.other_cert, self.host_cert[0])
        with self.assertRaises((OSError, http.client.HTTPException)):
            self.call(self.gateway.server_port, "/api/guest/identity",
                      headers={"X-Cobble-Peer": "pilot-5b"}, context=ctx)
        no_client = ssl.create_default_context(cafile=self.host_cert[0])
        with self.assertRaises((OSError, http.client.HTTPException)):
            self.call(self.gateway.server_port, "/api/guest/identity",
                      headers={"X-Cobble-Peer": "pilot-5b"}, context=no_client)
        # Direct, correctly paired TLS still cannot see the operator surface.
        good = tls_context("relay", *self.guest_cert, self.host_cert[0])
        self.assertEqual(self.call(self.gateway.server_port, "/api/live/session",
                                   context=good)[0], 404)
        self.assertEqual(self.call(port, "/api/guest/identity",
                                   headers={"X-Cobble-Peer": "pilot-5b"})[0], 200)
        self.assertEqual(self.call(port, "/api/guest/post", {"text": "x"},
                                   {"Content-Type": "application/json",
                                    "X-Cobble-Room-Token": "a" * 43})[0], 403)

    def test_room_scope_and_expiry(self):
        self.operator("/api/live/post", {"room_id": "default", "text": "Public pilot agenda"})
        created = self.operator("/api/live/rooms/create", {"title": "Unrelated private room"})
        # Catalog returns the new room object (or a wrapper in newer versions).
        room = created.get("room", created)
        other = room.get("id", room.get("room_id"))
        self.assertIsInstance(other, str)
        self.operator("/api/live/post", {"room_id": other, "text": "PRIVATE-FIXTURE-OTHER-ROOM"})
        issued = self.operator("/api/live/rooms/invite",
                               {"room_id": "default", "speaker": "Sankarshan", "mode": "peer"})
        token = issued["guest_url"].split("#invite=")[1]
        port = self.relay.server_port
        headers = {"X-Cobble-Room-Token": token}
        status, snapshot = self.call(port, "/api/guest/session", headers=headers)
        self.assertEqual(status, 200)
        self.assertEqual(snapshot["meeting"]["id"], "default")
        self.assertNotIn("PRIVATE-FIXTURE-OTHER-ROOM", json.dumps(snapshot))
        # No caller-controlled room selector may override the bearer scope.
        self.assertEqual(self.call(port, "/api/guest/session?room_id=" + other,
                                   headers=headers)[0], 404)
        headers.update({"Origin": f"http://127.0.0.1:{port}",
                        "Content-Type": "application/json"})
        self.assertEqual(self.call(port, "/api/guest/post",
                                   {"text": "FORGED-WRITE", "room_id": other}, headers)[0], 403)
        invite = {k: issued[k] for k in ("room_id", "speaker", "host_instance_id",
                                         "guest_url", "expires_utc")}
        invite["guest_url"] = f"http://127.0.0.1:{port}/#invite={token}"
        invite["room_id"] = other
        inbox = InvitationInbox(self.guest)
        inbox.receive({"recipient_id": self.guest_id["instance_id"], "host_name": "Rosalind",
                       "title": "Tampered room", "invitation": invite})
        with self.assertRaises(PermissionError):
            inbox.decide(inbox.list()[0]["id"], True)
        # Expire the synthetic host record without waiting seven days. No
        # concurrent requests are running; the real guest guard rereads it.
        registry = self.host / "snug/doors/invitations.json"
        records = json.loads(registry.read_text())
        for item in records.values():
            item["expires_utc"] = "2000-01-01T00:00:00+00:00"
        registry.write_text(json.dumps(records))
        self.assertEqual(self.call(port, "/api/guest/session", headers=headers)[0], 403)
        self.assertEqual(self.call(port, "/api/guest/post", {"text": "EXPIRED-WRITE"},
                                   headers)[0], 403)

    def test_pin_and_relay_boundary(self):
        # A certificate can pass chain validation and still fail the pin.
        ctx = tls_context("relay", *self.guest_cert, self.host_cert[0])
        wrong = BridgeServer(("127.0.0.1", 0), mode="relay",
                             target_host="127.0.0.1", target_port=self.gateway.server_port,
                             context=ctx, pin=certificate_pin(self.other_cert[0]))
        self.start(wrong)
        peer_headers = {"X-Cobble-Peer": "pilot-5b"}
        self.assertEqual(self.call(wrong.server_port, "/api/guest/identity",
                                   headers=peer_headers)[0], 502)
        ctx = tls_context("gateway", *self.host_cert, self.guest_cert[0])
        wrong_gateway = BridgeServer(("127.0.0.1", 0), mode="gateway",
                                     target_host="127.0.0.1",
                                     target_port=self.app.guest_server.server_port,
                                     context=ctx, pin=certificate_pin(self.other_cert[0]))
        self.start(wrong_gateway)
        good = tls_context("relay", *self.guest_cert, self.host_cert[0])
        with self.assertRaises((OSError, http.client.HTTPException)):
            self.call(wrong_gateway.server_port, "/api/guest/identity",
                      headers=peer_headers, context=good)
        port = self.relay.server_port
        self.assertEqual(self.call(port, "/api/guest/identity",
                                   headers={**peer_headers, "Host": "untrusted.example"})[0], 403)
        self.assertEqual(self.call(port, "/api/guest/identity",
                                   headers={**peer_headers, "Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.call(port, "/api/guest/invitation", {},
                                   {**peer_headers, "Content-Type": "application/json",
                                    "Origin": "http://untrusted.example"})[0], 403)
        self.assertEqual(self.call(port, "/api/guest/invitation", {},
                                   {**peer_headers, "Content-Type": "application/json",
                                    "Transfer-Encoding": "chunked"})[0], 400)

    def test_pilot_private_envelope_and_operator_flow(self):
        from contextlib import redirect_stdout
        import io
        import sys
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location(
            "pilot_utility", ROOT / "scripts/internet_door_pilot.py")
        pilot = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pilot)
        host = self.root / "cli-host"
        guest = self.root / "cli-guest"

        def command(store, *args):
            with patch.object(pilot, "store_path", return_value=store), \
                    patch.object(sys, "argv", ["pilot", *args]), \
                    redirect_stdout(io.StringIO()) as output:
                pilot.main()
                return output.getvalue()

        command(host, "init", "host")
        command(guest, "init", "guest")
        guest_id = json.loads((guest / "cobble-instance.json").read_text())["instance_id"]
        app = WEB.create_server(host, host / "index/search.sqlite3", port=0, guest_port=0)
        self.start(app)
        self.start(app.guest_server)
        gateway = self.bridge("gateway", app.guest_server.server_port,
                              self.host_cert, self.guest_cert)
        relay = self.bridge("relay", gateway.server_port, self.guest_cert, self.host_cert)
        with patch.object(pilot, "HOST_PORT", app.server_port), \
                patch.object(pilot, "GUEST_PORT", app.guest_server.server_port):
            output = command(host, "offer", guest_id)
            private = host / pilot.FILE_NAME
            self.assertEqual(private.stat().st_mode & 0o777, 0o600)
            envelope = json.loads(private.read_text())
            token = envelope["invitation"]["guest_url"].split("#invite=")[1]
            self.assertNotIn(token, output)
            with self.assertRaises(FileExistsError):
                command(host, "offer", guest_id)
            # One-machine fixture only: the actual two-host pilot uses the
            # same logical port on each host and copies the envelope unchanged.
            envelope["invitation"]["guest_url"] = (
                f"http://127.0.0.1:{relay.server_port}/#invite={token}")
            dest = guest / pilot.FILE_NAME
            dest.write_text(json.dumps(envelope))
            dest.chmod(0o600)
            command(guest, "import")
            with self.assertRaises(PermissionError):
                command(guest, "read")
            self.assertIn("accepted", command(guest, "accept"))
            self.assertIn("Synthetic agenda", command(guest, "read"))
            command(guest, "post", "Synthetic CLI contribution")
            self.assertIn("Synthetic CLI contribution", command(guest, "read"))
            command(host, "revoke")
            with self.assertRaises(PermissionError):
                command(guest, "read")


if __name__ == "__main__":
    unittest.main()
