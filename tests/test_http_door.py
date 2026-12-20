"""The HTTP seat door (#162): token gate, rate limit, audit and the real MCP app."""
import asyncio
import contextlib
import http.client
import io
import json
import logging
import os
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch

from cobble.http_door import (BearerGate, audit_path, issue_token, revoke_token,
                              stored_digest, token_path)
from cobble.instance_identity import provision
from cobble.invitation_inbox import InvitationInbox
from cobble.peer_door import PeerDoor
from cobble.seat_adapter import SeatAdapter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import seat_http_mcp  # noqa: E402


async def call(app, method="POST", path="/mcp", headers=(), body=b"", host="127.0.0.1:8895",
               client="203.0.113.9", chunks=None, stall=False):
    """A minimal ASGI client: one request, collected response."""
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
             "method": method, "path": path, "raw_path": path.encode(), "query_string": b"",
             "scheme": "http", "server": ("127.0.0.1", 8895), "client": (client, 5555),
             "headers": [(b"host", host.encode())] + [(k.encode(), v.encode()) for k, v in headers]}
    parts = list(chunks) if chunks is not None else [body]

    async def receive():
        if stall:
            await asyncio.sleep(3600)
        if parts:
            part = parts.pop(0)
            return {"type": "http.request", "body": part, "more_body": bool(parts)}
        await asyncio.sleep(3600)

    out = {"status": None, "body": b""}

    async def send(message):
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
        elif message["type"] == "http.response.body":
            out["body"] += message.get("body", b"")

    await app(scope, receive, send)
    return out["status"], out["body"]


async def ok_app(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"inner"})


class GateTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name)
        self.token = issue_token(self.store, "Alma")
        self.now = [0.0]
        self.gate = BearerGate(ok_app, self.store, "Alma", rate=3, clock=lambda: self.now[0])

    def run_call(self, token=None, **kw):
        headers = [("authorization", f"Bearer {token}")] if token is not None else []
        return asyncio.run(call(self.gate, headers=headers, **kw))

    def test_only_the_hash_is_stored_privately(self):
        path = token_path(self.store, "Alma")
        self.assertNotIn(self.token, path.read_text())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)

    def test_right_token_passes(self):
        self.assertEqual(self.run_call(self.token), (200, b"inner"))

    def test_missing_wrong_or_malformed_tokens_are_refused(self):
        for token in (None, "", "nope", self.token + "x", self.token[:-1]):
            with self.subTest(token=token):
                status, _ = self.run_call(token)
                self.assertEqual(status, 401)
        status, _ = asyncio.run(call(self.gate, headers=[("authorization", self.token)]))
        self.assertEqual(status, 401)   # no "Bearer " scheme

    def test_rotation_and_revocation_take_effect_at_once(self):
        new = issue_token(self.store, "Alma")
        self.assertEqual(self.run_call(self.token)[0], 401)
        self.assertEqual(self.run_call(new)[0], 200)
        revoke_token(self.store, "Alma")
        self.assertEqual(self.run_call(new)[0], 401)

    def test_unsafe_token_file_refuses_everything(self):
        os.chmod(token_path(self.store, "Alma"), 0o644)
        with self.assertRaises(PermissionError):
            stored_digest(self.store, "Alma")
        self.assertEqual(self.run_call(self.token)[0], 401)

    def test_rate_limit(self):
        for _ in range(3):
            self.assertEqual(self.run_call(self.token)[0], 200)
        self.assertEqual(self.run_call(self.token)[0], 429)
        self.now[0] = 61.0
        self.assertEqual(self.run_call(self.token)[0], 200)

    def test_audit_records_every_request_without_secrets(self):
        self.run_call(self.token)
        self.run_call("wrong")
        text = audit_path(self.store, "Alma").read_text()
        lines = [json.loads(line) for line in text.splitlines()]
        self.assertEqual([r["status"] for r in lines], ["admitted", 200, 401])
        self.assertIn("ms", lines[1])
        self.assertEqual(lines[0]["client"], "203.0.113.9")
        self.assertNotIn(self.token, text)
        self.assertNotIn("wrong", text)


class IngressTests(unittest.TestCase):
    """Puck's #166 item 2: the limits protect Loch, not just the token holder."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name)
        self.token = issue_token(self.store, "Alma")
        self.now = [0.0]

    def gate(self, app=ok_app, **kw):
        options = dict(rate=5, clock=lambda: self.now[0])
        options.update(kw)
        return BearerGate(app, self.store, "Alma", **options)

    def go(self, gate, token=None, **kw):
        headers = list(kw.pop("headers", []))
        if token is not None:
            headers.append(("authorization", f"Bearer {token}"))
        return asyncio.run(call(gate, headers=headers, **kw))

    def test_failed_clients_are_locked_out_without_reading_the_token(self):
        gate = self.gate(fail_per_client=3)
        wrong = "A" * 43
        for _ in range(3):
            self.assertEqual(self.go(gate, wrong)[0], 401)
        with patch.object(gate.tokens, "get", side_effect=AssertionError("token read")):
            self.assertEqual(self.go(gate, wrong)[0], 429)
            self.assertEqual(self.go(gate, self.token)[0], 429)   # even with the right token
        self.now[0] = 61.0
        self.assertEqual(self.go(gate, self.token)[0], 200)

    def test_malformed_headers_never_read_the_token(self):
        gate = self.gate()
        with patch.object(gate.tokens, "get", side_effect=AssertionError("token read")):
            for token in (None, "", "short", "x" * 500, "A" * 42 + "!"):
                with self.subTest(token=token):
                    self.assertEqual(self.go(gate, token, client=f"198.51.100.{len(token or '')}")[0],
                                     401)

    def test_anonymous_flood_does_not_use_the_seats_quota(self):
        gate = self.gate(rate=3, fail_per_client=1000)
        for i in range(200):
            self.go(gate, "B" * 43, client=f"192.0.2.{i % 250}")
        for _ in range(3):
            self.assertEqual(self.go(gate, self.token, client="10.9.9.9")[0], 200)
        self.assertEqual(self.go(gate, self.token, client="10.9.9.9")[0], 429)

    def test_refusal_audit_is_capped_and_summarised(self):
        gate = self.gate(refusals_audited=5, fail_per_client=1000)
        for i in range(50):
            self.go(gate, "C" * 43, client=f"192.0.2.{i}")
        lines = audit_path(self.store, "Alma").read_text().splitlines()
        self.assertEqual(len(lines), 5)
        self.now[0] = 61.0
        self.go(gate, "C" * 43)
        records = [json.loads(line) for line in audit_path(self.store, "Alma").read_text().splitlines()]
        self.assertEqual(records[5], {**records[5], "event": "refusals-suppressed", "count": 45})

    def test_audit_rotates_within_a_bound(self):
        gate = self.gate(rate=10000, audit_max_bytes=2000, audit_keep=2, refusals_audited=10000,
                         fail_per_client=10000)
        for i in range(300):
            self.go(gate, self.token if i % 2 else "D" * 43)
        folder = audit_path(self.store, "Alma").parent
        logs = sorted(p.name for p in folder.iterdir() if "audit" in p.name)
        self.assertEqual(logs, ["alma-audit.jsonl", "alma-audit.jsonl.1", "alma-audit.jsonl.2"])
        self.assertTrue(all((folder / name).stat().st_size <= 2000 for name in logs))

    def test_oversized_bodies_are_refused_before_the_app(self):
        seen = []

        async def app(scope, receive, send):
            seen.append(await receive())
            await ok_app(scope, receive, send)

        gate = self.gate(app, max_body=1000)
        big = [("content-length", "5000")]
        self.assertEqual(self.go(gate, self.token, headers=big, body=b"x" * 5000)[0], 413)
        self.assertEqual(self.go(gate, self.token, chunks=[b"x" * 600, b"x" * 600])[0], 413)
        self.assertEqual(seen, [])
        self.assertEqual(self.go(gate, self.token, chunks=[b"x" * 400, b"y" * 400])[0], 200)
        self.assertEqual(seen[0]["body"], b"x" * 400 + b"y" * 400)

    def test_slow_bodies_and_slow_apps_are_cut_off(self):
        async def slow_app(scope, receive, send):
            await asyncio.sleep(5)

        self.assertEqual(self.go(self.gate(body_timeout=0.05), self.token, stall=True)[0], 408)
        self.assertEqual(self.go(self.gate(slow_app, request_timeout=0.05), self.token)[0], 504)

    def test_concurrency_is_capped(self):
        release = asyncio.Event

        async def scenario():
            gate_open = release()

            async def held(scope, receive, send):
                await gate_open.wait()
                await ok_app(scope, receive, send)

            gate = self.gate(held, max_concurrent=2)
            auth = [("authorization", f"Bearer {self.token}")]
            first = [asyncio.create_task(call(gate, headers=auth)) for _ in range(2)]
            await asyncio.sleep(0.05)
            third = await call(gate, headers=auth)
            gate_open.set()
            return third, [await t for t in first]

        third, first = asyncio.run(scenario())
        self.assertEqual(third[0], 503)
        self.assertEqual([r[0] for r in first], [200, 200])

    def test_audit_failure_fails_closed_for_admitted_requests(self):
        reached = []

        async def app(scope, receive, send):
            reached.append(True)
            await ok_app(scope, receive, send)

        gate = self.gate(app)
        with patch.object(gate.audit, "write", return_value=False):
            self.assertEqual(self.go(gate, self.token)[0], 503)
            self.assertEqual(self.go(gate, "E" * 43)[0], 401)
        self.assertEqual(reached, [])


class TokenStorageTests(unittest.TestCase):
    """Puck's #166 item 3: the token folder and file are checked, never followed."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name)
        self.token = issue_token(self.store, "Alma")
        self.gate = BearerGate(ok_app, self.store, "Alma")

    def status(self):
        return asyncio.run(call(self.gate, headers=[("authorization", f"Bearer {self.token}")]))[0]

    def test_open_folder_refuses(self):
        os.chmod(token_path(self.store, "Alma").parent, 0o755)
        with self.assertRaises(PermissionError):
            stored_digest(self.store, "Alma")
        self.assertEqual(self.status(), 401)

    def test_symlinked_token_or_folder_refuses(self):
        path = token_path(self.store, "Alma")
        real = self.store / "elsewhere"
        os.replace(path, real)
        path.symlink_to(real)
        self.assertEqual(self.status(), 401)
        path.unlink()
        folder = path.parent
        os.replace(folder, self.store / "door-real")
        folder.symlink_to(self.store / "door-real")
        self.assertEqual(self.status(), 401)
        with self.assertRaises(PermissionError):
            issue_token(self.store, "Alma")

    def test_fifo_token_refuses_without_blocking(self):
        path = token_path(self.store, "Alma")
        path.unlink()
        os.mkfifo(path, 0o600)
        started = time.monotonic()
        self.assertEqual(self.status(), 401)
        self.assertLess(time.monotonic() - started, 2)

    def test_issue_never_writes_through_a_planted_link(self):
        victim = self.store / "victim"
        victim.write_text("keep")
        path = token_path(self.store, "Alma")
        path.unlink()
        path.symlink_to(victim)
        new = issue_token(self.store, "Alma")
        self.assertEqual(victim.read_text(), "keep")
        self.assertFalse(path.is_symlink())
        self.assertFalse([p for p in path.parent.iterdir() if p.suffix == ".tmp"])
        self.token = new
        self.assertEqual(self.status(), 200)

    def test_audit_never_follows_a_planted_link(self):
        victim = self.store / "victim"
        victim.write_text("keep")
        audit_path(self.store, "Alma").symlink_to(victim)
        self.status()
        self.assertEqual(victim.read_text(), "keep")

    def test_revoke_reports_whether_a_token_existed(self):
        self.assertTrue(revoke_token(self.store, "Alma"))
        self.assertFalse(revoke_token(self.store, "Alma"))
        self.assertEqual(self.status(), 401)


class RealAppTests(unittest.TestCase):
    """The gate in front of the real MCP app offers exactly the three seat tools."""

    def test_tools_list_through_the_gate(self):
        with TemporaryDirectory() as tmp:
            store = Path(tmp) / "rosalind"
            provision(store, "Rosalind")
            token = issue_token(store, "Rosalind")
            app = seat_http_mcp.make_app(store, "Rosalind", "loch.inky.tech")
            headers = [("authorization", f"Bearer {token}"),
                       ("content-type", "application/json"),
                       ("accept", "application/json, text/event-stream"),
                       ("mcp-protocol-version", "2025-06-18")]

            async def scenario():
                inner = app.app
                startup, shutdown, stopped = asyncio.Event(), asyncio.Event(), asyncio.Event()
                queue = [{"type": "lifespan.startup"}]

                async def receive():
                    if queue:
                        return queue.pop(0)
                    await shutdown.wait()
                    return {"type": "lifespan.shutdown"}

                async def send(message):
                    if message["type"] == "lifespan.startup.complete":
                        startup.set()
                    if message["type"] == "lifespan.shutdown.complete":
                        stopped.set()

                task = asyncio.create_task(inner({"type": "lifespan", "asgi": {"version": "3.0"}},
                                                 receive, send))
                await asyncio.wait_for(startup.wait(), 10)
                try:
                    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode()
                    listed = await call(app, headers=headers, body=body, host="loch.inky.tech")
                    refused = await call(app, headers=headers[1:], body=body, host="loch.inky.tech")
                    stranger = await call(app, headers=headers, body=body, host="evil.example")
                finally:
                    shutdown.set()
                    await asyncio.wait_for(task, 10)
                return listed, refused, stranger

            listed, refused, stranger = asyncio.run(scenario())
            self.assertEqual(listed[0], 200, listed[1][:300])
            payload = json.loads(listed[1])
            names = sorted(tool["name"] for tool in payload["result"]["tools"])
            self.assertEqual(names, ["meeting_list", "meeting_post", "meeting_read"])
            self.assertEqual(refused[0], 401)
            self.assertNotEqual(stranger[0], 200)   # DNS-rebinding protection


ALMA_OPT_IN = "COBBLE_MCP_ALLOW_ALMA_PEER_MEETINGS"


class ListenerTests(unittest.TestCase):
    """Puck's #166 item 4: Alma's seat over a real loopback listener, synthetic data only.

    The peer host is replaced by a fixed snapshot (PeerDoor patched), so no live
    meeting or private data is involved. Caddy is not exercised here."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "cobble-alma"
        identity = provision(self.store, "Alma")
        inbox = InvitationInbox(self.store)
        inbox.receive({
            "recipient_id": identity["instance_id"], "host_name": "Joe", "title": "Synthetic",
            "invitation": {"speaker": "Alma", "host_instance_id": "a" * 32, "room_id": "default",
                           "guest_url": "http://127.0.0.1:8892/#invite=" + "b" * 48,
                           "expires_utc": "2099-01-01T00:00:00+00:00"}})
        self.key = inbox.list()[0]["id"]
        self.snapshot = {"speaker": "Alma", "host_instance_id": "a" * 32,
                         "meeting": {"id": "default", "convenor": "Joe", "title": "Synthetic",
                                     "standing_orders": "Be brief."},
                         "turns": [{"turn_id": "t0", "created_utc": "2026-12-20T00:00:00Z",
                                    "status": "completed", "speaker": "Joe",
                                    "provider": "operator", "question": "Hello, Alma?",
                                    "answer": "", "authorised_voice": False}],
                         "room_output": "nothing yet"}
        env = patch.dict(os.environ, {ALMA_OPT_IN: "1"})
        env.start()
        self.addCleanup(env.stop)
        reads = patch.object(PeerDoor, "read", return_value=self.snapshot)
        posts = patch.object(PeerDoor, "post", return_value={"speaker": "Alma", "turn_id": "t1"})
        reads.start()
        self.posts = posts.start()
        self.addCleanup(reads.stop)
        self.addCleanup(posts.stop)
        inbox.decide(self.key, True)
        self.adapter = SeatAdapter(self.store, "Alma")
        self.adapter.seat.delegate(self.key)
        self.token = issue_token(self.store, "Alma")

        import uvicorn
        self.logs = io.StringIO()
        handler = logging.StreamHandler(self.logs)
        handler.setLevel(logging.DEBUG)
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "mcp"):
            logger = logging.getLogger(name)
            logger.addHandler(handler)
            self.addCleanup(logger.removeHandler, handler)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        self.port = sock.getsockname()[1]
        options = {k: v for k, v in seat_http_mcp.SERVER_OPTIONS.items() if k != "host"}
        config = uvicorn.Config(seat_http_mcp.make_app(self.store, "Alma", "loch.inky.tech"),
                                log_config=None, **options)
        self.server = uvicorn.Server(config)
        stderr = io.StringIO()
        self.stderr = stderr

        def run():
            with contextlib.redirect_stderr(stderr):
                self.server.run(sockets=[sock])

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 10)
        self.addCleanup(setattr, self.server, "should_exit", True)
        for _ in range(200):
            if self.server.started:
                break
            time.sleep(0.02)
        self.assertTrue(self.server.started)

    def rpc(self, method, params=None, token="right", host="loch.inky.tech", ident=[0]):
        ident[0] += 1
        headers = {"Host": host, "Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream",
                   "MCP-Protocol-Version": "2025-06-18",
                   "X-Forwarded-For": "203.0.113.50"}
        if token:
            headers["Authorization"] = f"Bearer {self.token if token == 'right' else token}"
        body = {"jsonrpc": "2.0", "id": ident[0], "method": method}
        if params is not None:
            body["params"] = params
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request("POST", "/mcp?probe=1", json.dumps(body), headers)
            response = connection.getresponse()
            raw = response.read()
        finally:
            connection.close()
        return response.status, (json.loads(raw) if raw.startswith(b"{") else raw)

    def tool(self, name, **arguments):
        status, reply = self.rpc("tools/call", {"name": name, "arguments": arguments})
        self.assertEqual(status, 200, reply)
        result = reply["result"]
        text = "".join(part.get("text", "") for part in result.get("content", []))
        data = result.get("structuredContent")
        if data is None and not result.get("isError"):
            data = json.loads(text)
        return result.get("isError", False), data, text

    def test_alma_reads_and_posts_in_a_delegated_meeting(self):
        error, listed, _ = self.tool("meeting_list")
        self.assertFalse(error)
        self.assertEqual([i["id"] for i in listed["invitations"]], [self.key])
        error, page, _ = self.tool("meeting_read", invitation_id=self.key)
        self.assertFalse(error)
        self.assertEqual(page["turns"][0]["question"], "Hello, Alma?")
        error, posted, _ = self.tool("meeting_post", invitation_id=self.key, text="Hello, Joe.")
        self.assertFalse(error)
        self.assertEqual(posted["status"], "posted")
        self.posts.assert_called_once_with("Hello, Joe.")

    def test_refusals_over_http(self):
        # Each refusal is HTTP 200 (transport) carrying an MCP error result (tool);
        # the SDK reports it without detail, so the adapter's checks are asserted
        # by what did not happen: nothing was posted.
        # Unknown or other-seat invitation.
        error, _, text = self.tool("meeting_read", invitation_id="c" * 64)
        self.assertTrue(error, text)
        # Withdrawn delegation.
        self.adapter.seat.withdraw(self.key)
        error, _, _ = self.tool("meeting_post", invitation_id=self.key, text="late")
        self.assertTrue(error)
        self.adapter.seat.delegate(self.key)
        # Opt-in switched off in the serving process.
        with patch.dict(os.environ, {ALMA_OPT_IN: "0"}):
            error, _, _ = self.tool("meeting_list")
            self.assertTrue(error)
            error, _, _ = self.tool("meeting_post", invitation_id=self.key, text="off")
            self.assertTrue(error)
        self.posts.assert_not_called()
        self.assertFalse(self.tool("meeting_list")[0])   # and back on
        # Another seat's token, no token, a stranger's Host header.
        rosalind = self.root / "cobble-rosalind"
        provision(rosalind, "Rosalind")
        other = issue_token(rosalind, "Rosalind")
        self.assertEqual(self.rpc("tools/list", token=other)[0], 401)
        self.assertEqual(self.rpc("tools/list", token=None)[0], 401)
        self.assertNotEqual(self.rpc("tools/list", host="evil.example")[0], 200)

    def test_no_secret_reaches_any_log(self):
        self.tool("meeting_list")
        self.rpc("tools/list", token="F" * 43)
        self.tool("meeting_post", invitation_id=self.key, text="Hello, Joe.")
        self.server.should_exit = True
        time.sleep(0.3)
        audit = audit_path(self.store, "Alma").read_text()
        records = [json.loads(line) for line in audit.splitlines()]
        self.assertEqual({r["client"] for r in records}, {"203.0.113.50"})   # via the proxy header
        self.assertTrue(all(r["path"] == "/mcp" for r in records))          # never the query
        for text in (audit, self.logs.getvalue(), self.stderr.getvalue()):
            self.assertNotIn(self.token, text)
            self.assertNotIn("F" * 43, text)
            self.assertNotIn("Hello, Joe.", text)
            self.assertNotIn("invite=", text)


if __name__ == "__main__":
    unittest.main()
