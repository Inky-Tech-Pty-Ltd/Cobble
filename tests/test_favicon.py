"""The console favicon must be loadable under the console's own CSP.

The icon is a same-origin file. Local attachment previews also need blob:
for images and PDF objects. Neither directive should admit remote URLs.
"""
import http.client
import importlib.util
from pathlib import Path
import tempfile
import threading
import unittest

from cobble.local_search import build

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "src" / "cobble" / "static" / "workbench.html"
ICON = ROOT / "src" / "cobble" / "static" / "cobble-favicon.png"


class FaviconTests(unittest.TestCase):
    def test_page_uses_a_same_origin_icon_not_a_data_uri(self):
        page = PAGE.read_text(encoding="utf-8")
        self.assertIn('<link rel="icon" type="image/png" href="/assets/cobble-favicon.png">', page)
        self.assertNotIn("data:image", page)
        self.assertEqual(ICON.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    def test_console_serves_the_icon_and_keeps_its_strict_csp(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "private"
            store.mkdir(mode=0o700)
            index = store / "index" / "search.sqlite3"
            build(store, index)
            spec = importlib.util.spec_from_file_location(
                "snug_demo_web_favicon", ROOT / "scripts" / "snug_demo_web.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            with module.create_server(store, index, port=0) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
                    conn.request("GET", "/assets/cobble-favicon.png",
                                 headers={"Host": f"127.0.0.1:{server.server_port}"})
                    response = conn.getresponse()
                    body = response.read()
                    conn.close()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("Content-Type"), "image/png")
                    self.assertEqual(body, ICON.read_bytes())
                    csp = response.getheader("Content-Security-Policy")
                    directives = [part.split() for part in csp.split(";") if part.strip()]
                    self.assertEqual([d[1:] for d in directives if d[0] == "img-src"],
                                     [["'self'", "blob:"]])
                    self.assertEqual([d[1:] for d in directives if d[0] == "object-src"],
                                     [["blob:"]])
                    self.assertNotIn("data:", csp)
                finally:
                    server.shutdown()
                    getattr(server, "guest_server", None) and server.guest_server.shutdown()


if __name__ == "__main__":
    unittest.main()
