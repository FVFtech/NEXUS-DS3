from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

from nexus import api as api_mod
from nexus.api import RequestHandler
from nexus.config import Settings
from nexus.db import Database
from nexus.domain import ApprovalDecision
from nexus.workflow import WorkflowService


class Phase10VerticalSliceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        settings = Settings(
            database_path=Path(self.tmp.name) / "nexus.sqlite3",
            session_signing_key="test-key",
            bootstrap_email="operator@nexus.local",
            bootstrap_password="demo-password",
            bootstrap_role="Admin",
            app_name="NEXUS",
        )
        db = Database(settings)
        svc = WorkflowService(db, settings)
        ids = svc.seed_demo()
        api_mod.settings = settings
        api_mod.db = db
        api_mod.svc = svc
        self.svc = svc
        self.institution_id = ids["institution_id"]
        self.operator_id = ids["operator_id"]
        self.approver_id = ids["approver_id"]
        self.source = ids["source_account_id"]
        self.destination = ids["destination_account_id"]
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), RequestHandler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.operator = self._post_json("/auth/login", {"email": "operator@nexus.local", "password": "demo-password"})
        self.approver = self._post_json("/auth/login", {"email": "approver@nexus.local", "password": "demo-password"})

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _post_json(self, path, payload, headers=None):
        req = Request(self.base + path, data=json.dumps(payload).encode(), method="POST", headers={"Content-Type": "application/json", **(headers or {})})
        with urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())

    def _get_json(self, path, headers=None):
        req = Request(self.base + path, headers=headers or {})
        with urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())

    def test_first_vertical_slice_end_to_end(self):
        operator_headers = {"Authorization": f"Bearer {self.operator['token']}"}
        approver_headers = {"Authorization": f"Bearer {self.approver['token']}"}
        created = self._post_json(
            "/transfer-intents",
            {
                "institution_id": self.institution_id,
                "source_account_id": self.source,
                "destination_account_id": self.destination,
                "amount_minor": 2500,
                "currency": "USD",
                "memo": "invoice-1001",
                "provider_hint": "deterministic-test",
                "idempotency_key": "phase10-1",
            },
            headers=operator_headers,
        )
        intent_id = created["transfer_intent_id"]
        policy = self._post_json(f"/transfer-intents/{intent_id}/evaluate", {}, headers=operator_headers)
        envelope = self.svc.build_approval_envelope(self.institution_id, intent_id, policy["policy_snapshot_id"], self.approver_id, "APPROVE", "ok")
        approved = self._post_json(
            f"/transfer-intents/{intent_id}/approve",
            {"decision": "APPROVE", "reason": "ok", "policy_snapshot_id": policy["policy_snapshot_id"], "approval_digest": envelope["approval_digest"], "approval_expires_at": envelope["expires_at"]},
            headers=approver_headers,
        )
        reserved = self._post_json(f"/transfer-intents/{intent_id}/reserve", {}, headers=operator_headers)
        first_exec = self._post_json(f"/transfer-intents/{intent_id}/execute?delay_mode=true", {}, headers=operator_headers)
        duplicate_exec = self._post_json(f"/transfer-intents/{intent_id}/execute?delay_mode=true", {}, headers=operator_headers)
        self.assertEqual(first_exec["provider_command_id"], duplicate_exec["provider_command_id"])
        receipt = self._post_json(f"/provider-executions/{first_exec['provider_execution_id']}/receipts", {"event_type": "settled", "finality_evidence": "sandbox-settled"}, headers=operator_headers)
        duplicate_receipt = self._post_json(f"/provider-executions/{first_exec['provider_execution_id']}/receipts", {"event_type": "settled", "finality_evidence": "sandbox-settled"}, headers=operator_headers)
        self.assertTrue(duplicate_receipt["duplicate"])
        recon = self._post_json("/reconciliation/run", {}, headers=operator_headers)
        workflow = self._get_json(f"/transfer-intents/{intent_id}/workflow", headers=operator_headers)
        self.assertEqual(approved["state"], "APPROVED")
        self.assertIn("reservation_id", reserved)
        self.assertEqual(first_exec["provider_status"], "PENDING")
        self.assertEqual(receipt["event_type"], "settled")
        self.assertTrue(recon)
        self.assertEqual(workflow["intent"]["state"], "RECONCILED")
        self.assertEqual(workflow["provider_executions"][0]["provider_status"], "ACCEPTED")
        self.assertGreaterEqual(len(workflow["audit_events"]), 5)

if __name__ == "__main__":
    unittest.main()
