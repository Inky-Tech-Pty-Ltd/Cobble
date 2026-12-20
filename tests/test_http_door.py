"""The HTTP seat door (#162): token gate, rate limit, audit and the real MCP app."""
import asyncio
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from cobble.http_door import (BearerGate, audit_path, issue_token, revoke_token,
                              stored_digest, token_path)
from cobble.instance_identity import provision

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import seat_http_mcp  # noqa: E402


async def call(app, method="POST", path="/mcp", headers=(), body=b"", host="127.0.0.1:8895"):
    """A minimal ASGI client: one request, collected response."""
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
             "method": method, "path": path, "raw_path": path.encode(), "query_string": b"",
             "scheme": "http", "server": ("127.0.0.1", 8895), "client": ("203.0.113.9", 5555),
             "headers": [(b"host", host.encode())] + [(k.encode(), v.encode()) for k, v in headers]}
    sent = {"done": False}

    async def receive():
        if not sent["done"]:
            sent["done"] = True
            return {"type": "http.request", "body": body, "more_body": False}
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
        self.assertEqual([r["status"] for r in lines], [200, 401])
        self.assertEqual(lines[0]["client"], "203.0.113.9")
        self.assertNotIn(self.token, text)
        self.assertNotIn("wrong", text)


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


if __name__ == "__main__":
    unittest.main()
