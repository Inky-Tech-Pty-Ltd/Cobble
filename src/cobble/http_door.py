"""A token gate for one seat's MCP endpoint over HTTP (#162).

Chatbot colleagues such as Alma Mistral reach tools through connectors that
call in from their supplier's cloud. This gate sits in front of the same three
seat tools as ``scripts/seat_mcp.py`` and admits a request only if it carries
the seat's bearer token. It is written to protect the host (Loch), not only the
token holder.

Token
- Shown once, when issued. Only its SHA-256 is stored, in
  ``<store>/http-door/<seat>.token-sha256``. The folder must be a real
  directory (not a symlink) owned by this user with mode 0700; the file must be
  a regular file owned by this user with no group or world access. Anything
  else refuses every request. The file is opened without following symlinks
  and without blocking, so a FIFO or device cannot stall the server.
- The file's identity (inode, mtime, size, mode, owner) is checked on every
  request and the hash re-read when it changes, so rotation and revocation stop
  new requests at once. Requests already admitted run to completion, bounded by
  ``REQUEST_TIMEOUT``; revocation does not cancel them.

Order of checks, cheapest first
1. A client that has failed authentication ``FAIL_PER_CLIENT`` times in the
   window is refused (429) from memory, without touching the disk.
2. A missing or malformed ``Authorization`` header is refused (401) without
   touching the disk.
3. The token is compared in constant time with the stored hash.
4. Authorised requests then face their own quota (``rate`` per minute) and a
   concurrency cap. Anonymous traffic cannot use up the seat's quota.
5. The body is read in full, up to ``MAX_BODY`` bytes and ``BODY_TIMEOUT``
   seconds, before the MCP app sees it; the app must answer within
   ``REQUEST_TIMEOUT``.

Audit
- JSONL: time, seat, client, method, path (never the query), status and, for
  admitted requests, duration. Never the token or the body.
- Bounded: the file rotates at ``AUDIT_MAX_BYTES`` keeping ``AUDIT_KEEP`` old
  files. Refusals are written individually up to ``REFUSALS_AUDITED`` per
  window; beyond that they are counted and summarised in one line.
- If the audit cannot be written, an authorised request is refused with 503
  before it reaches the tools (fail closed); a refusal is still refused, and a
  warning goes to stderr.
- The recorded status is the HTTP transport outcome. A tool that refuses (for
  example, no delegation) still answers HTTP 200 with an MCP error result, so
  200 in the audit means "reached the tools", not "the tool succeeded".

TLS is terminated in front of this server (Caddy); the server itself listens
only on 127.0.0.1.
"""
import asyncio
from collections import deque
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile
import time

TOKEN_BYTES = 32
TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_-]{43}")   # secrets.token_urlsafe(32)
DEFAULT_RATE = 60          # authorised requests per minute
WINDOW = 60.0
MAX_CONCURRENT = 4         # authorised requests in flight
MAX_BODY = 64 * 1024       # a meeting_post is at most 2000 characters
BODY_TIMEOUT = 10.0
REQUEST_TIMEOUT = 30.0
FAIL_PER_CLIENT = 10       # failed authentications per client per window
MAX_CLIENTS_TRACKED = 4096
REFUSALS_AUDITED = 120     # refusals written individually per window
AUDIT_MAX_BYTES = 1_000_000
AUDIT_KEEP = 3


def _door_dir(store):
    return Path(store) / "http-door"


def token_path(store, seat):
    return _door_dir(store) / f"{seat.lower()}.token-sha256"


def audit_path(store, seat):
    return _door_dir(store) / f"{seat.lower()}-audit.jsonl"


def _digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def check_door_dir(store):
    """The door folder, if it is a private real directory owned by this user."""
    folder = _door_dir(store)
    try:
        info = os.lstat(folder)
    except FileNotFoundError:
        raise PermissionError("No door directory") from None
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o077):
        raise PermissionError("Unsafe door directory")
    return folder


def issue_token(store, seat):
    """Create or replace the seat's token. Returns the token, once."""
    folder = _door_dir(store)
    try:
        os.mkdir(folder, 0o700)
    except FileExistsError:
        pass
    check_door_dir(store)
    token = secrets.token_urlsafe(TOKEN_BYTES)
    # mkstemp: unique name, O_CREAT|O_EXCL (never follows a symlink), mode 0600.
    fd, temp = tempfile.mkstemp(dir=folder, prefix=".token-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(_digest(token) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, token_path(store, seat))   # atomic; replaces a link, never follows it
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return token


def revoke_token(store, seat):
    """Delete the seat's token. New requests are refused from then on.

    Requests already admitted finish (within REQUEST_TIMEOUT). Returns whether
    a token existed."""
    try:
        check_door_dir(store)
    except PermissionError:
        if not _door_dir(store).exists():
            return False
        raise
    try:
        token_path(store, seat).unlink()
        return True
    except FileNotFoundError:
        return False


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size, info.st_mode, info.st_uid)


def stored_digest(store, seat):
    """The stored hash, or None if absent. Unsafe folders or files are refused."""
    check_door_dir(store)
    path = token_path(store, seat)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError:
        raise PermissionError("Unsafe token file") from None
    with os.fdopen(fd) as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_size > 200):
            raise PermissionError("Unsafe token file")
        value = stream.read(200).strip()
    if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise PermissionError("Unsafe token file")
    return value


class TokenCache:
    """stored_digest, re-read only when the file's identity changes."""

    def __init__(self, store, seat):
        self.store, self.seat = store, seat
        self.key = self.value = None

    def get(self):
        check_door_dir(self.store)
        try:
            info = os.stat(token_path(self.store, self.seat), follow_symlinks=False)
        except FileNotFoundError:
            self.key = self.value = None
            return None
        key = _identity(info)
        if key != self.key:
            self.value = stored_digest(self.store, self.seat)
            self.key = key
        return self.value


class AuditLog:
    """Append-only JSONL with size-based rotation. Never follows symlinks."""

    def __init__(self, path, max_bytes=AUDIT_MAX_BYTES, keep=AUDIT_KEEP):
        self.path = Path(path)
        self.max_bytes = max_bytes
        self.keep = keep
        self.warned = 0.0

    def _rotate(self, incoming):
        try:
            size = os.stat(self.path, follow_symlinks=False).st_size
        except FileNotFoundError:
            return
        if size + incoming <= self.max_bytes:
            return
        for n in range(self.keep, 0, -1):
            older = Path(f"{self.path}.{n}")
            newer = Path(f"{self.path}.{n - 1}") if n > 1 else self.path
            if n == self.keep:
                older.unlink(missing_ok=True)
            if os.path.lexists(newer):
                os.replace(newer, older)

    def write(self, record):
        line = json.dumps(record) + "\n"
        try:
            self._rotate(len(line))
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "a") as stream:
                stream.write(line)
            return True
        except OSError as error:
            now = time.monotonic()
            if now - self.warned > 60:
                self.warned = now
                print(f"cobble http door: audit not written ({type(error).__name__})",
                      file=sys.stderr)
            return False


class BearerGate:
    """ASGI middleware in front of one seat's MCP app. See the module docstring."""

    def __init__(self, app, store, seat, rate=DEFAULT_RATE, clock=time.monotonic,
                 max_concurrent=MAX_CONCURRENT, max_body=MAX_BODY,
                 body_timeout=BODY_TIMEOUT, request_timeout=REQUEST_TIMEOUT,
                 fail_per_client=FAIL_PER_CLIENT, refusals_audited=REFUSALS_AUDITED,
                 audit_max_bytes=AUDIT_MAX_BYTES, audit_keep=AUDIT_KEEP):
        self.app = app
        self.store = store
        self.seat = seat
        self.rate = rate
        self.clock = clock
        self.max_concurrent = max_concurrent
        self.max_body = max_body
        self.body_timeout = body_timeout
        self.request_timeout = request_timeout
        self.fail_per_client = fail_per_client
        self.refusals_audited = refusals_audited
        self.tokens = TokenCache(store, seat)
        self.audit = AuditLog(audit_path(store, seat), audit_max_bytes, audit_keep)
        self.recent = deque()          # authorised request times
        self.failures = {}             # client -> deque of failure times
        self.active = 0
        self.refusal_window = None
        self.refusals_written = 0
        self.refusals_suppressed = 0

    # -- records ---------------------------------------------------------
    def _record(self, scope, status, **extra):
        client = scope.get("client") or ("?", 0)
        return {"utc": datetime.now(timezone.utc).isoformat(), "seat": self.seat,
                "client": client[0], "method": scope.get("method"),
                "path": scope.get("path"), "status": status, **extra}

    def _audit_refusal(self, scope, status):
        now = self.clock()
        if self.refusal_window is None or now - self.refusal_window >= WINDOW:
            if self.refusals_suppressed:
                self.audit.write({"utc": datetime.now(timezone.utc).isoformat(),
                                  "seat": self.seat, "event": "refusals-suppressed",
                                  "count": self.refusals_suppressed})
            self.refusal_window = now
            self.refusals_written = 0
            self.refusals_suppressed = 0
        if self.refusals_written < self.refusals_audited:
            self.refusals_written += 1
            self.audit.write(self._record(scope, status))
        else:
            self.refusals_suppressed += 1

    # -- limits ----------------------------------------------------------
    @staticmethod
    def _prune(times, now):
        while times and now - times[0] >= WINDOW:
            times.popleft()

    def _client(self, scope):
        return (scope.get("client") or ("?", 0))[0]

    def _locked_out(self, client):
        times = self.failures.get(client)
        if not times:
            return False
        self._prune(times, self.clock())
        if not times:
            del self.failures[client]
            return False
        return len(times) >= self.fail_per_client

    def _note_failure(self, client):
        times = self.failures.pop(client, None) or deque()
        times.append(self.clock())
        self.failures[client] = times          # most recent last
        while len(self.failures) > MAX_CLIENTS_TRACKED:
            del self.failures[next(iter(self.failures))]

    def _limited(self):
        now = self.clock()
        self._prune(self.recent, now)
        if len(self.recent) >= self.rate:
            return True
        self.recent.append(now)
        return False

    def _authorised(self, scope):
        header = None
        for name, value in scope.get("headers") or []:
            if name == b"authorization":
                header = value
                break
        if not header or not header.startswith(b"Bearer "):
            return False
        try:
            token = header[7:].strip().decode("ascii")
        except UnicodeDecodeError:
            return False
        if not TOKEN_SHAPE.fullmatch(token):
            return False                      # malformed: no disk access
        try:
            expected = self.tokens.get()
        except (PermissionError, OSError):
            return False
        if expected is None:
            return False
        return hmac.compare_digest(_digest(token), expected)

    # -- responses -------------------------------------------------------
    @staticmethod
    async def _refuse(send, status, message):
        body = json.dumps({"error": message}).encode()
        headers = [(b"content-type", b"application/json"),
                   (b"content-length", str(len(body)).encode())]
        if status == 401:
            headers.append((b"www-authenticate", b'Bearer realm="cobble-seat"'))
        if status in (429, 503):
            headers.append((b"retry-after", b"60" if status == 429 else b"5"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    async def _read_body(self, scope, receive):
        """The whole body, or an HTTP status (413 too large, 408 too slow)."""
        for name, value in scope.get("headers") or []:
            if name == b"content-length":
                try:
                    if int(value) > self.max_body:
                        return 413
                except ValueError:
                    return 400
        chunks, size = [], 0

        async def collect():
            nonlocal size
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return 499
                part = message.get("body", b"")
                size += len(part)
                if size > self.max_body:
                    return 413
                chunks.append(part)
                if not message.get("more_body"):
                    return None

        try:
            outcome = await asyncio.wait_for(collect(), self.body_timeout)
        except asyncio.TimeoutError:
            return 408
        return outcome if outcome is not None else b"".join(chunks)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)   # lifespan
            return
        client = self._client(scope)
        if self._locked_out(client):
            self._audit_refusal(scope, 429)
            await self._refuse(send, 429, "Too many failed attempts")
            return
        if not self._authorised(scope):
            self._note_failure(client)
            self._audit_refusal(scope, 401)
            await self._refuse(send, 401, "Unauthorised")
            return
        if self.active >= self.max_concurrent:
            self._audit_refusal(scope, 503)
            await self._refuse(send, 503, "Busy")
            return
        if self._limited():
            self._audit_refusal(scope, 429)
            await self._refuse(send, 429, "Too many requests")
            return
        self.active += 1
        try:
            await self._admit(scope, receive, send)
        finally:
            self.active -= 1

    async def _admit(self, scope, receive, send):
        started = self.clock()
        body = await self._read_body(scope, receive)
        if isinstance(body, int):
            self._audit_refusal(scope, body)
            if body != 499:
                await self._refuse(send, body, {400: "Bad request", 408: "Request body too slow",
                                                413: "Request body too large"}[body])
            return
        if not self.audit.write(self._record(scope, "admitted")):
            await self._refuse(send, 503, "Audit unavailable")
            return
        replayed = {"done": False}

        async def replay():
            if not replayed["done"]:
                replayed["done"] = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        status = {}

        async def watch(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        try:
            await asyncio.wait_for(self.app(scope, replay, watch), self.request_timeout)
        except asyncio.TimeoutError:
            if "code" not in status:
                await self._refuse(send, 504, "Timed out")
                status["code"] = 504
        finally:
            self.audit.write(self._record(scope, status.get("code"),
                                          ms=round((self.clock() - started) * 1000)))
