"""Offline real-TLS tests; no external network or intelligence calls."""
import importlib.util
import json
import http.client
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest

from cobble.instance_identity import provision
from cobble.internet_door import BridgeServer, certificate_pin, tls_context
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


if __name__ == "__main__":
    unittest.main()
