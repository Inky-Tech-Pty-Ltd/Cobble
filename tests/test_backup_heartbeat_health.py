"""Offline tests for the heartbeat's local control-plane observation."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "heartbeat", Path(__file__).resolve().parents[1] / "scripts/send_mckay_backup_heartbeat.py")
heartbeat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(heartbeat)


class HeartbeatHealthTests(unittest.TestCase):
    def test_readiness_and_control_plane_are_distinct_in_report(self):
        class Handler(BaseHTTPRequestHandler):
            control = b'{"status":"ok","details":{"consecutive_failures":0}}'
            control_status = 200
            def log_message(self, *args):
                pass
            def do_GET(self):
                data = b"ready" if self.path == "/readyz" else self.control
                self.send_response(200 if self.path == "/readyz" else self.control_status)
                self.end_headers()
                self.wfile.write(data)

        sources = {name: {"indexed": 1, "freshness": "counts_and_mtimes_match"}
                   for name in ("chatgpt", "github")}
        sources.update({name: {"indexed": 1, "freshness": "not_checked"}
                        for name in ("inkytech", "villagelink")})
        corpus = {"body": {"state": "local_store_reachable", "disk_free_bytes": 1,
                           "disk_total_bytes": 2}, "index": {"state": "readable"},
                  "sources": sources, "chatgpt_imports": {"state": "present"}}
        original = http.client.HTTPConnection
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with tempfile.TemporaryDirectory() as temp:
                    report = Path(temp) / "watchdog.json"
                    report.write_text(json.dumps({"status": "OK_LOCAL_AND_PROVIDER_SYNC",
                        "checked_at_local": "2026-12-03T07:00:00", "alerts": [], "archives": []}))
                    cases = [
                        (b'{"status":"ok","details":{"consecutive_failures":0}}', "ok", "OK"),
                        (b'{"status":"error","details":{"consecutive_failures":2}}', "not_ok", "WARNING"),
                        (b'{"status":"error"}', "not_ok", "WARNING"),
                        (b'{"status":"ok","details":{"consecutive_failures":1}}', "not_ok", "WARNING"),
                        (b'{"status":"ok"}', "unknown", "WARNING"),
                        (b'{"status":"ok","details":{"consecutive_failures":true}}', "unknown", "WARNING"),
                        (b'{}', "unknown", "WARNING"),
                        (b'not-json', "unknown", "WARNING"),
                        (b'x' * 16385, "unknown", "WARNING"),
                    ]
                    for payload, expected, overall in cases:
                        with self.subTest(payload=payload[:100]):
                            Handler.control = payload
                            with patch.object(heartbeat.subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(corpus))), \
                                 patch.object(heartbeat.http.client, "HTTPConnection", side_effect=lambda *a, **k: original("127.0.0.1", server.server_port, timeout=3)):
                                observed = heartbeat.collect_local_health()
                            self.assertEqual(observed["local_tunnel"], "ready")
                            self.assertEqual(observed["control_plane"], expected)
                            status, _, body = heartbeat.report_summary(report, "2026-12-03", local_health=observed)
                            self.assertEqual(status, overall)
                            self.assertIn("not a remote round trip", body)
                            self.assertIn("not tested", body)
                    Handler.control_status = 503
                    with patch.object(heartbeat.subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(corpus))), \
                         patch.object(heartbeat.http.client, "HTTPConnection", side_effect=lambda *a, **k: original("127.0.0.1", server.server_port, timeout=3)):
                        observed = heartbeat.collect_local_health()
                    self.assertEqual(observed["control_plane"], "unavailable")
                    self.assertEqual(heartbeat.report_summary(report, "2026-12-03", local_health=observed)[0], "WARNING")
            finally:
                server.shutdown()
                worker.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
