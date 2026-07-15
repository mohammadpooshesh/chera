"""Local web app: serves the twin UI and a small JSON API (stdlib only).

Nothing ever leaves the machine — the server binds to localhost and reads
``.chera/twin.json`` from disk, reloading it when the file changes (so
``chera watch`` and the UI cooperate without restarts).
"""

from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from chera.core.ask import ask
from chera.core.store import load_twin, twin_path
from chera.errors import CheraError

DEFAULT_PORT = 7345


def _index_html() -> str:
    return resources.files("chera").joinpath("web/index.html").read_text(encoding="utf-8")


class TwinState:
    """Twin cache that reloads when twin.json changes on disk."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self._twin: dict | None = None
        self._mtime: float | None = None
        self._lock = threading.Lock()

    def twin(self) -> dict | None:
        path = twin_path(self.root)
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return None
        with self._lock:
            if self._twin is None or mtime != self._mtime:
                self._twin = load_twin(self.root)
                self._mtime = mtime
            return self._twin


class CheraHandler(BaseHTTPRequestHandler):
    server_version = "chera"
    state: TwinState  # set by create_server

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - stdlib signature
        pass  # keep the terminal quiet

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: object, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, "application/json; charset=utf-8", body)

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"
        twin = self.state.twin()

        if route == "/":
            self._send(200, "text/html; charset=utf-8", _index_html().encode("utf-8"))
            return
        if route == "/api/twin":
            if twin is None:
                self._send_json({"error": "twin not built yet; run `chera scan`"}, status=404)
                return
            self._send_json(twin)
            return
        if route == "/api/status":
            project = (twin or {}).get("project", {})
            self._send_json(
                {
                    "ready": twin is not None,
                    "scanned_at": project.get("scanned_at"),
                    "head": project.get("head"),
                    "commit_count": project.get("commit_count"),
                    "session_count": project.get("session_count"),
                }
            )
            return
        if route == "/api/ask":
            if twin is None:
                self._send_json({"error": "twin not built yet; run `chera scan`"}, status=404)
                return
            question = (parse_qs(parsed.query).get("q") or [""])[0].strip()
            if not question:
                self._send_json({"error": "missing q parameter"}, status=400)
                return
            self._send_json(ask(twin, question))
            return
        self._send_json({"error": "not found"}, status=404)


def create_server(root: Path, port: int = 0) -> ThreadingHTTPServer:
    state = TwinState(root)
    handler = type("BoundCheraHandler", (CheraHandler,), {"state": state})
    try:
        return ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError as exc:
        raise CheraError(f"could not bind 127.0.0.1:{port}: {exc}") from exc


def serve(root: Path, port: int = DEFAULT_PORT, open_browser: bool = True) -> None:
    server = create_server(root, port)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"chera \u00b7 serving the project twin at {url} (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
