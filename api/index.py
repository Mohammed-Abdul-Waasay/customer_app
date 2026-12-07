import sys
from pathlib import Path
from threading import RLock
from urllib.parse import parse_qs, urlsplit

# Add the root directory so Python can import shop.py and dsa.py
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server import Handler

# Keep file read/modify/write operations sequential within each function instance.
_store_lock = RLock()


class handler(Handler):
    def request_path(self):
        url = urlsplit(self.path)
        # The rewrite explicitly carries the endpoint, even if the runtime
        # replaces the original request path with the function's filename.
        return parse_qs(url.query).get("route", [url.path])[0]

    def do_GET(self):
        with _store_lock:
            super().do_GET()

    def do_POST(self):
        with _store_lock:
            super().do_POST()
