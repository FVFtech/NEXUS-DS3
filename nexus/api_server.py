from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from urllib.parse import urlparse

from .config import Settings
from .service import NexusService
from .serialization import to_jsonable

class NexusHTTPServer(ThreadingHTTPServer):
    service: NexusService
    thread: threading.Thread | None = None

class NexusRequestHandler(BaseHTTPRequestHandler):
    server_version = "NexusHTTP/0.2"

    def log_message(self, format: str, *args) -> None:
        return

    def _service(self) -> NexusService:
        return self.server.service  # type: ignore[attr-defined]

    def _send_json(self, status: int, payload) -> None:
        body = json.dumps(to_jsonable(payload), indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        service = self._service()
        if path == "/healthz":
            return self._send_json(200, {"ok": True})
        if path == "/v1/accounts":
            snapshot = service.snapshot()
            return self._send_json(200, {"accounts": snapshot["accounts"], "balances": snapshot["balances"]})
        if path == "/v1/snapshot":
            return self._send_json(200, service.snapshot())
        return self._send_json(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/v1/transfer-intents":
            return self._send_json(404, {"error": "not found"})
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length) or b"{}")
        result = self._service().submit_transfer(payload)
        return self._send_json(200, result)

def serve(settings: Settings | None = None, background: bool = False) -> NexusHTTPServer:
    settings = settings or Settings.from_env()
    server = NexusHTTPServer((settings.host, settings.port), NexusRequestHandler)
    server.service = NexusService(settings)
    if background:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        server.thread = thread
        thread.start()
        return server
    print(f"Nexus API listening on http://{server.server_address[0]}:{server.server_address[1]}")
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return server

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Nexus HTTP API")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--no-seed", action="store_true")
    args = parser.parse_args(argv)
    base = Settings.from_env()
    settings = Settings(
        host=args.host or base.host,
        port=args.port or base.port,
        database_url=args.database_url or base.database_url,
        demo_seed=not args.no_seed if args.no_seed else base.demo_seed,
        log_level=base.log_level,
    )
    serve(settings, background=False)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
