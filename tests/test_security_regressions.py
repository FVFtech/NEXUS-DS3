"""Boundary tests derived from the independent audit reproductions."""
from __future__ import annotations

from http_transport import start_http

from http_transport import run_async
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from nexus import api
from nexus.config import Settings
from nexus.db import Database
from nexus.security import new_session_token
from nexus.workflow import WorkflowService


class SecurityRegressions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(Path(self.tmp.name) / "test.sqlite3", "test-key", "admin@test.local", "password")
        self.db = Database(self.settings)
        self.svc = WorkflowService(self.db, self.settings)
        self.ids = self.svc.seed_demo()
        api.settings, api.db, api.svc = self.settings, self.db, self.svc
        self.base, self.open_http = start_http(self, api.RequestHandler)
        self.admin = self.svc.login("admin@test.local", "password")["token"]
        self.viewer_id = self.svc.create_user(self.ids["institution_id"], "viewer@test.local", "Viewer", "password")
        self.viewer = self.svc.login("viewer@test.local", "password")["token"]
        self.other = self.svc.create_institution("Other Bank", "USD", "US")
        self.svc.create_user(self.other, "other@test.local", "Admin", "password")
        self.other_token = self.svc.login("other@test.local", "password")["token"]

    def tearDown(self):
        self.tmp.cleanup()

    def request(self, path, payload=None, token=None, headers=None):
        hdr = {"Content-Type": "application/json", **(headers or {})}
        if token:
            hdr["Authorization"] = "Bearer " + token
        req = Request(self.base + path, data=json.dumps(payload).encode() if payload is not None else None, headers=hdr)
        try:
            response = self.open_http(req, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.code, response.read(), response.headers

    def intent(self):
        return self.svc.create_transfer_intent(self.ids["institution_id"], self.ids["operator_id"], {
            "source_account_id": self.ids["source_account_id"],
            "destination_account_id": self.ids["destination_account_id"],
            "amount_minor": 100, "currency": "USD", "memo": "test",
        }, "audit-test", "audit-test")["transfer_intent_id"]

    def test_cross_institution_reads_and_provisioning_denied(self):
        transfer = self.intent()
        self.assertEqual(self.request(f"/transfer-intents/{transfer}", token=self.other_token)[0], 404)
        self.assertEqual(self.request(f"/transfer-intents/{transfer}/workflow", token=self.other_token)[0], 404)
        code, _, _ = self.request("/accounts", {"institution_id": self.ids["institution_id"], "name": "Injected", "currency": "USD"}, self.other_token)
        self.assertEqual(code, 403)
        code, _, _ = self.request("/users", {"institution_id": self.ids["institution_id"], "email": "evil@evil", "role": "Admin", "password": "password"}, self.other_token)
        self.assertEqual(code, 403)

    def test_viewer_cannot_mutate_financial_workflow(self):
        transfer = self.intent()
        for action in ("evaluate", "approve", "reserve", "execute", "approval-envelope"):
            with self.subTest(action=action):
                self.assertEqual(self.request(f"/transfer-intents/{transfer}/{action}", {}, self.viewer)[0], 403)
        self.assertEqual(self.request("/reconciliation/run", {}, self.viewer)[0], 403)
        self.assertEqual(self.request("/provider-executions/missing/receipts", {"event_type": "settled"}, self.viewer)[0], 403)
        self.assertEqual(self.request("/accounts", {}, self.viewer)[0], 403)
        self.assertEqual(self.request("/transfer-intents", {}, self.viewer)[0], 403)

    def test_revoked_and_unknown_sessions_denied(self):
        code, _, _ = self.request("/auth/logout", {}, self.viewer)
        self.assertEqual(code, 200)
        self.assertEqual(self.request("/dashboard", token=self.viewer)[0], 401)
        now = datetime.now(timezone.utc)
        forged = new_session_token({"session_id": "not-persisted", "user_id": self.viewer_id, "role": "Viewer", "institution_id": self.ids["institution_id"], "issued_at": now.isoformat(), "expires_at": (now + timedelta(hours=1)).isoformat()}, "test-key")
        self.assertEqual(self.request("/dashboard", token=forged)[0], 401)

    def test_dev_login_disabled_and_configuration_fails_closed(self):
        self.settings.allow_dev_session_login = False
        self.assertEqual(self.request("/auth/login", {"email": "admin@test.local", "password": "password"})[0], 403)
        self.assertIsNone(self.svc.login("admin@test.local", "password"))
        with self.assertRaises(ValueError):
            Settings(Path("/tmp/no"), "weak", "a", "b", environment="production")

    def test_cookie_mutation_requires_csrf(self):
        cookies = {"Cookie": f"nexus_token={self.admin}"}
        self.assertEqual(self.request("/auth/logout", {}, headers=cookies)[0], 403)
        code, body, _ = self.request("/auth/csrf", headers=cookies)
        self.assertEqual(code, 200)
        csrf = json.loads(body)["csrf_token"]
        self.assertEqual(self.request("/auth/logout", {}, headers={**cookies, "X-CSRF-Token": csrf})[0], 200)

    def test_console_escapes_account_name(self):
        self.svc.create_account(self.ids["institution_id"], "<script>alert(1)</script>", "USD")
        code, body, headers = self.request("/ledger", token=self.admin)
        self.assertEqual(code, 200)
        self.assertNotIn(b"<script>alert(1)</script>", body)
        self.assertIn(b"&lt;script&gt;", body)
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_oversized_and_malformed_requests_rejected_without_details(self):
        self.settings.max_request_bytes = 5
        self.assertEqual(self.request("/auth/login", {"oversized": True})[0], 413)
        self.settings.max_request_bytes = 1000
        code, body, _ = self.request("/transfer-intents", {}, self.admin)
        self.assertEqual(code, 400)
        self.assertNotIn(b"KeyError", body)

    def test_asgi_transport_uses_authorization_and_readiness(self):
        from nexus.web import app
        async def invoke(path):
            messages = []
            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}
            async def send(message):
                messages.append(message)
            await app({"type": "http", "path": path, "method": "GET", "headers": [], "query_string": b""}, receive, send)
            return messages
        self.assertEqual(run_async(invoke("/dashboard"))[0]["status"], 401)
        self.assertEqual(run_async(invoke("/readyz"))[0]["status"], 200)


if __name__ == "__main__":
    unittest.main()
