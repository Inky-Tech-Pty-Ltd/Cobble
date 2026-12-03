"""Experimental, explicitly paired TLS transport for Cobble guest Doors.

Gateway exposes only the existing guest API. Relay is a loopback-only client
adapter, so the existing peer/inbox protocol stays unchanged. Both TLS ends
verify certificates and pin the exact peer certificate. No ambient proxies,
redirects, retries, discovery, operator routes or supplier access.
"""
import argparse
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import re
import socket
import ssl
import threading

ROUTES = {
    ("GET", "/api/guest/identity"): "peer",
    ("POST", "/api/guest/invitation"): "peer",
    ("GET", "/api/guest/session"): "room",
    ("POST", "/api/guest/post"): "room",
}
TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}\Z")
PIN = re.compile(r"[a-f0-9]{64}\Z")
MAX_BODY = 4096
MAX_RESPONSE = 2 * 1024 * 1024
TIMEOUT = 5


def certificate_pin(path):
    with open(path, encoding="ascii") as stream:
        return hashlib.sha256(ssl.PEM_cert_to_DER_cert(stream.read())).hexdigest()


def check_pin(sock, pin):
    cert = sock.getpeercert(binary_form=True)
    if not cert or hashlib.sha256(cert).hexdigest() != pin:
        raise ssl.SSLError("Peer certificate mismatch")


def tls_context(mode, cert, key, trust):
    if mode == "gateway":
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.verify_mode = ssl.CERT_REQUIRED
        context.load_verify_locations(cafile=trust)
    else:
        context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=trust)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    return context


class BridgeServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 16

    def __init__(self, address, *, mode, target_host, target_port, context, pin):
        if mode not in ("gateway", "relay") or not PIN.fullmatch(pin):
            raise ValueError("Explicit mode and certificate pin required")
        if mode == "relay" and address[0] != "127.0.0.1":
            raise ValueError("Relay must listen on loopback")
        if mode == "gateway" and target_host != "127.0.0.1":
            raise ValueError("Gateway must target the local guest listener")
        self.mode = mode
        self.target_host = target_host
        self.target_port = target_port
        self.context = context
        self.pin = pin
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(address, Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        active = request
        try:
            request.settimeout(TIMEOUT)
            if self.mode == "gateway":
                active = self.context.wrap_socket(request, server_side=True)
                check_pin(active, self.pin)
            super().process_request_thread(active, address)
        except (OSError, ValueError):
            self.shutdown_request(active)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        pass  # Do not emit tokens, payloads or peer metadata in tracebacks.


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def reply(self, code, raw):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)

    def fail(self, code):
        self.reply(code, b'{"error":"Guest transport refused or unavailable"}')

    def do_GET(self):
        self.forward()

    def do_POST(self):
        self.forward()

    def forward(self):
        kind = ROUTES.get((self.command, self.path))
        if kind is None:
            self.fail(404)
            return
        server = self.server
        if self.headers.get("Transfer-Encoding") is not None:
            self.fail(400)
            return
        if server.mode == "relay":
            port = server.server_port
            if self.headers.get_all("Host") != [f"127.0.0.1:{port}"]:
                self.fail(403)
                return
            # No browser access to the local peer adapter.
            if self.headers.get("Sec-Fetch-Site") is not None:
                self.fail(403)
                return
        headers = {}
        if kind == "peer":
            if (self.headers.get_all("X-Cobble-Peer") != ["pilot-5b"]
                    or self.headers.get("Origin") is not None):
                self.fail(403)
                return
            headers["X-Cobble-Peer"] = "pilot-5b"
        else:
            tokens = self.headers.get_all("X-Cobble-Room-Token", [])
            if len(tokens) != 1 or not TOKEN.fullmatch(tokens[0]):
                self.fail(403)
                return
            headers["X-Cobble-Room-Token"] = tokens[0]
            if self.command == "POST" and server.mode == "relay":
                if self.headers.get_all("Origin") != [f"http://127.0.0.1:{port}"]:
                    self.fail(403)
                    return
        body = None
        lengths = self.headers.get_all("Content-Length", [])
        if self.command == "POST":
            if (len(lengths) != 1 or not lengths[0].isascii()
                    or not lengths[0].isdigit() or len(lengths[0]) > 5
                    or not 0 < int(lengths[0]) <= MAX_BODY
                    or self.headers.get_all("Content-Type") != ["application/json"]):
                self.fail(400)
                return
            try:
                body = self.rfile.read(int(lengths[0]))
                if len(body) != int(lengths[0]):
                    self.fail(400)
                    return
            except OSError:
                self.fail(400)
                return
            headers["Content-Type"] = "application/json"
        elif lengths and lengths != ["0"]:
            self.fail(400)
            return

        if server.mode == "gateway":
            conn = http.client.HTTPConnection("127.0.0.1", server.target_port,
                                              timeout=TIMEOUT)
            if kind == "room" and self.command == "POST":
                headers["Origin"] = f"http://127.0.0.1:{server.target_port}"
        else:
            conn = http.client.HTTPSConnection(server.target_host, server.target_port,
                                               context=server.context, timeout=TIMEOUT)
        try:
            conn.connect()
            if server.mode == "relay":
                check_pin(conn.sock, server.pin)
            conn.request(self.command, self.path, body=body, headers=headers)
            response = conn.getresponse()
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE or response.status not in (200, 400, 403, 404):
                self.fail(502)
                return
            self.reply(response.status, raw)
        except (OSError, http.client.HTTPException, ValueError):
            # A failed write may have reached the room. Never retry.
            self.fail(502)
        finally:
            conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("gateway", "relay"))
    parser.add_argument("--listen", default="127.0.0.1",
                        help="Gateway bind address; relay is loopback only")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--target-host", default="127.0.0.1")
    parser.add_argument("--target-port", type=int, required=True)
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--peer-cert", required=True,
                        help="Verified out-of-band public certificate of the one authorised peer")
    args = parser.parse_args()
    if not all(1024 <= p <= 65535 for p in (args.port, args.target_port)):
        parser.error("Use non-privileged explicit ports")
    if args.mode == "gateway" and args.port == args.target_port:
        parser.error("Gateway and local guest port must differ")
    context = tls_context(args.mode, args.cert, args.key, args.peer_cert)
    with BridgeServer((args.listen, args.port), mode=args.mode,
                      target_host=args.target_host, target_port=args.target_port,
                      context=context, pin=certificate_pin(args.peer_cert)) as server:
        print(f"Guest-only {args.mode}: {args.listen}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
