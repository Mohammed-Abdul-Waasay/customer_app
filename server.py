"""Standalone customer app. Run: python customer_app/server.py (port 8010)."""
import argparse
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import socket
from urllib.parse import urlsplit

from shop import Store, Conflict, discover, match, lab

ROOT = Path(__file__).resolve().parent


class LocalServer(HTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(BaseHTTPRequestHandler):
    store = Store()

    def request_path(self):
        return urlsplit(self.path).path

    def request_scheme(self):
        # Vercel terminates TLS before forwarding requests to the function.
        if os.environ.get("VERCEL") == "1":
            return "https" if self.headers.get("X-Forwarded-Proto") == "https" else "http"
        return "http"

    def token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            return cookie["tidewise_customer"].value if "tidewise_customer" in cookie else None
        except CookieError:
            return None

    def respond(self, status, body, content_type="application/json; charset=utf-8", cookie=None):
        raw = body if isinstance(body, bytes) else json.dumps(body, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie:
            secure = "; Secure" if self.request_scheme() == "https" else ""
            self.send_header("Set-Cookie", f"tidewise_customer={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000{secure}")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        try:
            path = self.request_path()
            if path == "/api/state":
                token, snapshot = self.store.customer(self.token())
                return self.respond(200, snapshot, cookie=token)
            static = {"/": ("index.html", "text/html; charset=utf-8"),
                      "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                      "/style.css": ("style.css", "text/css; charset=utf-8")}
            if path in static:
                filename, mime = static[path]
                return self.respond(200, (ROOT / filename).read_bytes(), mime)
            self.respond(404, {"error": "Not found"})
        except (ValueError, OSError) as exc:
            self.respond(500, {"error": str(exc)})

    def do_POST(self):
        path = self.request_path()
        if path not in ("/api/action", "/api/discover", "/api/match", "/api/lab"):
            return self.respond(404, {"error": "Not found"})
        origin = self.headers.get("Origin")
        if origin and origin != self.request_scheme() + "://" + self.headers.get("Host", ""):
            return self.respond(403, {"error": "Use this customer app's own address."})
        if self.headers.get_content_type() != "application/json":
            return self.respond(415, {"error": "Send JSON data."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 32000:
                raise ValueError("Invalid request size.")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Send a customer request object.")
            token = self.token()
            content = self.store.read()
            if token not in content["customers"]:
                raise Conflict("Refresh the page to start your customer session.")
            if path == "/api/action":
                result = self.store.act(token, body)
            elif path == "/api/discover":
                result = discover(content["catalogue"], body)
            elif path == "/api/match":
                result = match(content["catalogue"], body)
            else:
                result = lab(content["catalogue"], content["customers"][token], body)
            self.respond(200, result)
        except Conflict as exc:
            self.respond(409, {"error": str(exc)})
        except (ValueError, TypeError, KeyError, UnicodeError) as exc:
            self.respond(400, {"error": str(exc)})
        except OSError:
            self.respond(500, {"error": "The customer file could not be saved. Your previous records are unchanged."})

    def do_PUT(self):
        self.respond(405, {"error": "Customers cannot edit the shop catalogue."})


def main():
    parser = argparse.ArgumentParser(description="Tidewise Customer Shop")
    parser.add_argument("--port", type=int, default=8010)
    args = parser.parse_args()
    Handler.store.read()
    with LocalServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Tidewise Customer Shop: http://localhost:{args.port}", flush=True)
        print(f"Independent demo data: {Handler.store.path}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
