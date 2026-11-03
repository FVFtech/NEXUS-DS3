
from __future__ import annotations

from http_transport import start_http

import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from threading import Thread

from nexus import api as api_mod
from nexus.api import RequestHandler
from nexus.config import Settings
from nexus.db import Database
from nexus.workflow import WorkflowService
from http.server import ThreadingHTTPServer


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        test_settings = Settings(
            database_path=Path(self.tmp.name) / "nexus.sqlite3",
            session_signing_key="test-key",
            bootstrap_email="operator@nexus.local",
            bootstrap_password="demo-password",
            bootstrap_role="Admin",
        )
        test_db = Database(test_settings)
        test_svc = WorkflowService(test_db, test_settings)
        test_svc.seed_demo()
        api_mod.settings = test_settings
        api_mod.db = test_db
        api_mod.svc = test_svc
        self.base, self.open_http = start_http(self, RequestHandler)
        login = self._post_json("/auth/login", {"email": "operator@nexus.local", "password": "demo-password"})
        approver_login = self._post_json("/auth/login", {"email": "approver@nexus.local", "password": "demo-password"})
        self.token = login["token"]
        self.approver_token = approver_login["token"]

    def tearDown(self):
        self.tmp.cleanup()

    def _post_json(self, path, payload, headers=None):
        req = Request(self.base + path, data=json.dumps(payload).encode(), method="POST", headers={"Content-Type": "application/json", **(headers or {})})
        with self.open_http(req, timeout=10) as resp:
            return json.loads(resp.read().decode())

    def _get(self, path, headers=None):
        req = Request(self.base + path, headers=headers or {})
        with self.open_http(req, timeout=10) as resp:
            return resp.status, resp.read().decode()

    def test_dashboard_and_transfer_flow(self):
        auth = {"Authorization": f"Bearer {self.token}"}
        approver_auth = {"Authorization": f"Bearer {self.approver_token}"}
        with api_mod.db.connect() as conn:
            institution_id = conn.execute("SELECT institution_id FROM institutions LIMIT 1").fetchone()["institution_id"]
            source_id = conn.execute("SELECT account_id FROM accounts WHERE name='Treasury USD' LIMIT 1").fetchone()["account_id"]
            destination_id = conn.execute("SELECT account_id FROM accounts WHERE name='Beneficiary USD' LIMIT 1").fetchone()["account_id"]
        create = self._post_json("/transfer-intents", {
            "institution_id": institution_id,
            "source_account_id": source_id,
            "destination_account_id": destination_id,
            "amount_minor": 1500,
            "currency": "USD",
            "memo": "invoice-2001",
            "provider_hint": "deterministic-test",
            "idempotency_key": "api-idem-1",
        }, headers=auth)
        intent_id = create["transfer_intent_id"]
        ev = self._post_json(f"/transfer-intents/{intent_id}/evaluate", {}, headers=auth)
        envelope = self._post_json(f"/transfer-intents/{intent_id}/approval-envelope", {"decision":"APPROVE", "reason":"ok", "policy_snapshot_id":ev['policy_snapshot_id']}, headers=approver_auth)
        ap = self._post_json(f"/transfer-intents/{intent_id}/approve", {"decision": "APPROVE", "reason": "ok", "policy_snapshot_id": ev["policy_snapshot_id"], "approval_digest":envelope["approval_digest"], "approval_expires_at":envelope["expires_at"]}, headers=approver_auth)
        rs = self._post_json(f"/transfer-intents/{intent_id}/reserve", {}, headers=auth)
        ex = self._post_json(f"/transfer-intents/{intent_id}/execute", {}, headers=auth)
        self.assertEqual(ap["state"], "APPROVED")
        self.assertIn("reservation_id", rs)
        self.assertEqual(ex["provider_status"], "ACCEPTED")
        self.assertEqual(self._get("/dashboard", headers=auth)[0], 200)
        self.assertEqual(self._get("/ledger", headers=auth)[0], 200)
        self.assertEqual(self._get("/audit", headers=auth)[0], 200)

    def test_unauthorized_denied(self):
        with self.assertRaises(HTTPError) as ctx:
            self._get("/dashboard")
        self.assertEqual(ctx.exception.code, 401)
