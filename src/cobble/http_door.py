"""A token gate for one seat's MCP endpoint over HTTP (#162).

Chatbot colleagues such as Alma Mistral reach tools through connectors that
call in from their supplier's cloud. This gate sits in front of the same three
seat tools as ``scripts/seat_mcp.py`` and admits a request only if it carries
the seat's bearer token.

- The token is shown once, when issued. Only its SHA-256 is stored, in
  ``<store>/http-door/<seat>.token-sha256`` (mode 0600, refused if group- or
  world-accessible).
- The stored hash is re-read on every request, so rotation and revocation take
  effect immediately, without a restart.
- Requests are rate-limited, and each one is written to an audit log (time,
  client, method, path, status), never the token or the body.

TLS is terminated in front of this server (for example by Caddy); the server
itself listens only on 127.0.0.1.
"""
from collections import deque
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import stat
import time

TOKEN_BYTES = 32
DEFAULT_RATE = 60          # requests per minute
WINDOW = 60.0


def _door_dir(store):
    return Path(store) / "http-door"


def token_path(store, seat):
    return _door_dir(store) / f"{seat.lower()}.token-sha256"


def audit_path(store, seat):
    return _door_dir(store) / f"{seat.lower()}-audit.jsonl"


def _digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_token(store, seat):
    """Create or replace the seat's token. Returns the token, once."""
    folder = _door_dir(store)
    folder.mkdir(mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
    token = secrets.token_urlsafe(TOKEN_BYTES)
    path = token_path(store, seat)
    temp = path.with_suffix(".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(_digest(token) + "\n")
    os.replace(temp, path)
    return token


def revoke_token(store, seat):
    """Delete the seat's token. Every request is refused from then on."""
    token_path(store, seat).unlink(missing_ok=True)


def stored_digest(store, seat):
    """The stored hash, or None if absent. Unsafe files are refused."""
    path = token_path(store, seat)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    except OSError:
        raise PermissionError("Unsafe token file") from None
    with os.fdopen(fd) as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise PermissionError("Unsafe token file")
        value = stream.read(200).strip()
    if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise PermissionError("Unsafe token file")
    return value


class BearerGate:
    """ASGI middleware: token check, rate limit and audit, in that order."""

    def __init__(self, app, store, seat, rate=DEFAULT_RATE, clock=time.monotonic):
        self.app = app
        self.store = store
        self.seat = seat
        self.rate = rate
        self.clock = clock
        self.recent = deque()

    def _audit(self, scope, status):
        client = scope.get("client") or ("?", 0)
        record = {"utc": datetime.now(timezone.utc).isoformat(), "seat": self.seat,
                  "client": client[0], "method": scope.get("method"),
                  "path": scope.get("path"), "status": status}
        path = audit_path(self.store, self.seat)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as stream:
            stream.write(json.dumps(record) + "\n")

    def _authorised(self, scope):
        try:
            expected = stored_digest(self.store, self.seat)
        except PermissionError:
            return False
        if expected is None:
            return False
        header = dict(scope.get("headers") or []).get(b"authorization", b"")
        try:
            header = header.decode("ascii")
        except UnicodeDecodeError:
            return False
        if not header.startswith("Bearer "):
            return False
        return hmac.compare_digest(_digest(header[7:].strip()), expected)

    def _limited(self):
        now = self.clock()
        while self.recent and now - self.recent[0] >= WINDOW:
            self.recent.popleft()
        if len(self.recent) >= self.rate:
            return True
        self.recent.append(now)
        return False

    @staticmethod
    async def _refuse(send, status, message):
        body = json.dumps({"error": message}).encode()
        headers = [(b"content-type", b"application/json"),
                   (b"content-length", str(len(body)).encode())]
        if status == 401:
            headers.append((b"www-authenticate", b'Bearer realm="cobble-seat"'))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)   # lifespan
            return
        if not self._authorised(scope):
            self._audit(scope, 401)
            await self._refuse(send, 401, "Unauthorised")
            return
        if self._limited():
            self._audit(scope, 429)
            await self._refuse(send, 429, "Too many requests")
            return
        status = {}

        async def watch(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, watch)
        finally:
            self._audit(scope, status.get("code"))
