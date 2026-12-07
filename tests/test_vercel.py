"""Deployment regressions: run python -m unittest discover -s tests -v."""
from http.cookies import SimpleCookie
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api.index import handler
from scripts import build_static
from server import LocalServer
from shop import Store


ROOT = Path(__file__).resolve().parent.parent


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        class TestHandler(handler):
            store = Store(Path(directory.name) / "customer_data.txt")

            def log_message(self, *args):
                pass

        self.server = LocalServer(("127.0.0.1", 0), TestHandler)
        thread = Thread(target=self.server.serve_forever, daemon=True)
        thread.start()

        def stop():
            self.server.shutdown()
            self.server.server_close()
            thread.join()

        self.addCleanup(stop)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.enterContext(patch.dict(os.environ, {"VERCEL": "1"}))

    def request(self, endpoint, body=None, cookie="", origin=None):
        headers = {"X-Forwarded-Proto": "https", "Cookie": cookie}
        if origin:
            headers["Origin"] = origin
        if body is not None:
            headers["Content-Type"] = "application/json"
        # Exercise exactly the function destination emitted by the rewrite.
        return urlopen(Request(self.base + "/api/index.py?route=/api/" + endpoint,
                               data=json.dumps(body).encode() if body is not None else None,
                               headers=headers), timeout=5)

    def session(self):
        with self.request("state") as response:
            cookie = SimpleCookie(response.headers["Set-Cookie"])
            self.assertTrue(cookie["tidewise_customer"]["secure"])
            return json.load(response), "tidewise_customer=" + cookie["tidewise_customer"].value

    def test_rewritten_https_session_and_all_frontend_endpoints(self):
        state, cookie = self.session()
        origin = self.base.replace("http://", "https://")
        with self.request("action", {"action": "basket_add", "version": state["version"],
                                     "fish_id": 104, "quantity": 2}, cookie, origin) as response:
            self.assertEqual(json.load(response)["basket_total_cents"], 2000)
        for endpoint, body, key in (("discover", {}, "fishes"),
                                    ("match", {}, "edges"),
                                    ("lab", {"fish_id": 104, "key": "price_cents"}, "tree")):
            with self.subTest(endpoint=endpoint), self.request(endpoint, body, cookie, origin) as response:
                self.assertIn(key, json.load(response))
        with self.request("state", cookie=cookie) as response:
            self.assertEqual(json.load(response)["basket"][0]["quantity"], 2)

    def test_cross_origin_and_insecure_origins_are_rejected(self):
        _, cookie = self.session()
        for origin in ("https://unrelated.example", self.base):
            with self.subTest(origin=origin), self.assertRaises(HTTPError) as error:
                self.request("discover", {}, cookie, origin)
            self.assertEqual(error.exception.code, 403)

    def test_unknown_api_route_is_json_404(self):
        with self.assertRaises(HTTPError) as error:
            self.request("unknown")
        self.assertEqual(error.exception.code, 404)
        self.assertEqual(json.load(error.exception), {"error": "Not found"})

    def test_vercel_database_uses_temporary_directory(self):
        output = subprocess.check_output([sys.executable, "-c", "from shop import DATABASE; print(DATABASE)"],
                                         cwd=ROOT, env=os.environ.copy(), text=True)
        self.assertEqual(Path(output.strip()), Path(tempfile.gettempdir()) / "tidewise-customer" / "customer_data.txt")

    def test_public_build_contains_only_browser_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            assets = ("index.html", "app.js", "style.css")
            for filename in (*assets, "customer_data.txt", "server.py"):
                (root / filename).write_text(filename, encoding="utf-8")
            with patch.object(build_static, "ROOT", root):
                build_static.main()
            self.assertEqual({p.name for p in (root / "public").iterdir()}, set(assets))
            for filename in assets:
                self.assertEqual((root / "public" / filename).read_text(), filename)


if __name__ == "__main__":
    unittest.main()
