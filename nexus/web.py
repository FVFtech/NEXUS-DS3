"""ASGI transport for the same authorization and console handlers as local HTTP.

Uvicorn owns sockets, HTTP parsing, and connection limits. Database operations
run in worker threads; this bridge adds no alternate authorization path.
"""
from __future__ import annotations

import asyncio
from email.message import Message
from io import BytesIO

from . import api


class _ASGIHandler(api.RequestHandler):
    def __init__(self, scope, body):
        self.path = scope.get("raw_path", scope["path"].encode()).decode("ascii")
        query = scope.get("query_string", b"")
        if query:
            self.path += "?" + query.decode("ascii")
        self.headers = Message()
        for key, value in scope["headers"]:
            self.headers[key.decode("latin-1")] = value.decode("latin-1")
        if "Content-Length" not in self.headers:
            self.headers["Content-Length"] = str(len(body))
        self.command = scope["method"]
        self.client_address = scope.get("client") or ("unknown", 0)
        self.rfile, self.wfile = BytesIO(body), BytesIO()
        self.status = 500
        self.response_headers = []
        self.request_version = "HTTP/1.1"
        self.close_connection = False

    def send_response(self, code, message=None):
        self.status = int(code)

    def send_header(self, key, value):
        self.response_headers.append((key.lower().encode("ascii"), str(value).encode("latin-1")))

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("Referrer-Policy", "same-origin")
        if api.settings.secure_cookies:
            self.send_header("Strict-Transport-Security", "max-age=31536000")

    def dispatch(self):
        if self.command == "GET":
            self.do_GET()
        elif self.command == "POST":
            self.do_POST()
        else:
            self._json(405, {"error": "method not allowed"})
        return self.status, self.response_headers, self.wfile.getvalue()


async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        while True:
            event = await receive()
            if event["type"] == "lifespan.startup":
                try:
                    await asyncio.to_thread(api.initialize_runtime)
                except Exception:
                    await send({"type": "lifespan.startup.failed", "message": "database initialization failed"})
                    return
                await send({"type": "lifespan.startup.complete"})
            elif event["type"] == "lifespan.shutdown":
                await send({"type": "lifespan.shutdown.complete"})
                return
    if scope["type"] != "http":
        return
    body = bytearray()
    while True:
        event = await receive()
        if event["type"] == "http.disconnect":
            return
        body.extend(event.get("body", b""))
        if len(body) > api.settings.max_request_bytes:
            await send({"type": "http.response.start", "status": 413, "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": b'{"error":"request too large"}'})
            return
        if not event.get("more_body"):
            break
    status, headers, response = await asyncio.to_thread(_ASGIHandler(scope, bytes(body)).dispatch)
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": response})
