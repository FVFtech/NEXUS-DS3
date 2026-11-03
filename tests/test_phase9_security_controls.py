from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from nexus.config import Settings
from nexus.db import Database
from nexus.domain import ApprovalDecision
from nexus.utils import redact_sensitive
from nexus.workflow import WorkflowService


class Phase9SecurityControlsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(
            database_path=Path(self.tmp.name) / "nexus.sqlite3",
            session_signing_key="test-key",
            bootstrap_email="operator@nexus.local",
            bootstrap_password="demo-password",
            bootstrap_role="Admin",
        )
        self.db = Database(self.settings)
        self.svc = WorkflowService(self.db, self.settings)
        ids = self.svc.seed_demo()
        self.institution_id = ids["institution_id"]
        self.operator_id = ids["operator_id"]
        self.approver_id = ids["approver_id"]
        self.source = ids["source_account_id"]
        self.destination = ids["destination_account_id"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_approval_is_bound_to_exact_request_and_expires(self):
        intent = self.svc.create_transfer_intent(self.institution_id, self.operator_id, {
            "source_account_id": self.source,
            "destination_account_id": self.destination,
            "amount_minor": 2500,
            "currency": "USD",
            "memo": "invoice 1001",
            "provider_hint": "deterministic-test",
        }, "idem-phase9", "corr-phase9")
        policy = self.svc.evaluate_policy_and_compliance(self.institution_id, intent["transfer_intent_id"], self.operator_id, "corr-policy")
        envelope = self.svc.build_approval_envelope(self.institution_id, intent["transfer_intent_id"], policy["policy_snapshot_id"], self.approver_id, "APPROVE", "ok")
        self.assertIn("approval_digest", envelope)
        self.assertIn("expires_at", envelope)
        ok = self.svc.approve(self.institution_id, intent["transfer_intent_id"], self.approver_id, ApprovalDecision.APPROVE, "ok", policy["policy_snapshot_id"], "corr-approve", approval_digest=envelope["approval_digest"], approval_expires_at=envelope["expires_at"])
        self.assertEqual(ok["state"], "APPROVED")
        with self.assertRaises(ValueError):
            self.svc.approve(self.institution_id, intent["transfer_intent_id"], self.approver_id, ApprovalDecision.APPROVE, "ok", policy["policy_snapshot_id"], "corr-approve-2", approval_digest="tampered")

    def test_redacts_secrets_and_pii(self):
        sample = {
            "password": "secret",
            "session_token": "abc",
            "email": "operator@nexus.local",
            "nested": {"client_secret": "xyz", "note": "ok"},
        }
        redacted = redact_sensitive(sample)
        self.assertEqual(redacted["password"], "[REDACTED]")
        self.assertEqual(redacted["session_token"], "[REDACTED]")
        self.assertEqual(redacted["email"], "operator@[REDACTED]")
        self.assertEqual(redacted["nested"]["client_secret"], "[REDACTED]")

if __name__ == "__main__":
    unittest.main()
