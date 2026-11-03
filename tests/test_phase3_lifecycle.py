
from __future__ import annotations

from helpers import approve_bound

import tempfile
import unittest
from pathlib import Path

from nexus.config import Settings
from nexus.db import Database
from nexus.domain import ApprovalDecision, TransferState
from nexus.workflow import WorkflowService


class Phase3LifecycleTests(unittest.TestCase):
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

    def _approved_intent(self):
        intent = self.svc.create_transfer_intent(self.institution_id, self.operator_id, {
            "source_account_id": self.source,
            "destination_account_id": self.destination,
            "amount_minor": 2500,
            "currency": "USD",
            "memo": "invoice 9001",
            "provider_hint": "deterministic-test",
        }, "idem-phase3", "corr-1")
        policy = self.svc.evaluate_policy_and_compliance(self.institution_id, intent["transfer_intent_id"], self.operator_id, "corr-2")
        approve_bound(self.svc, self.institution_id, intent["transfer_intent_id"], self.approver_id, ApprovalDecision.APPROVE, "ok", policy["policy_snapshot_id"], "corr-3")
        self.svc.reserve_funds(self.institution_id, intent["transfer_intent_id"], self.operator_id, "corr-4")
        return intent["transfer_intent_id"]

    def test_duplicate_webhook_is_idempotent(self):
        intent_id = self._approved_intent()
        execution = self.svc.execute(self.institution_id, intent_id, self.operator_id, "corr-5")
        r1 = self.svc.ingest_receipt(self.institution_id, execution["provider_execution_id"], "ack", {"provider_reference": execution["provider_reference"], "event_type": "ack", "finality_evidence": "accepted"}, self.operator_id, "corr-6")
        r2 = self.svc.ingest_receipt(self.institution_id, execution["provider_execution_id"], "ack", {"provider_reference": execution["provider_reference"], "event_type": "ack", "finality_evidence": "accepted"}, self.operator_id, "corr-7")
        self.assertFalse(r1["duplicate"])
        self.assertTrue(r2["duplicate"])
        with self.db.connect() as conn:
            receipts = conn.execute("SELECT COUNT(*) AS n FROM provider_receipts WHERE provider_reference=?", (execution["provider_reference"],)).fetchone()["n"]
        self.assertEqual(receipts, 1)

    def test_timeout_does_not_blindly_resubmit(self):
        intent_id = self._approved_intent()
        first = self.svc.execute(self.institution_id, intent_id, self.operator_id, "corr-5", delay_mode=True)
        second = self.svc.execute(self.institution_id, intent_id, self.operator_id, "corr-6", delay_mode=True)
        self.assertEqual(first["provider_reference"], second["provider_reference"])
        self.assertEqual(first["provider_execution_id"], second["provider_execution_id"])
        self.assertEqual(self.svc.get_intent_state(intent_id), TransferState.EXTERNAL_PENDING.value)

    def test_reconciliation_is_idempotent(self):
        intent_id = self._approved_intent()
        execution = self.svc.execute(self.institution_id, intent_id, self.operator_id, "corr-5")
        self.svc.ingest_receipt(self.institution_id, execution["provider_execution_id"], "ack", {"provider_reference": execution["provider_reference"], "event_type": "ack", "finality_evidence": "accepted"}, self.operator_id, "corr-6")
        self.assertEqual(self.svc.reconcile(self.institution_id, self.operator_id, "accepted-only"), [])
        self.svc.ingest_receipt(self.institution_id, execution['provider_execution_id'], 'settled', {'finality_evidence':'synthetic-settlement'}, self.operator_id, 'settled')
        first = self.svc.reconcile(self.institution_id, self.operator_id, "corr-7")
        second = self.svc.reconcile(self.institution_id, self.operator_id, "corr-8")
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 0)

    def test_crash_recovery_resumes_without_duplicate_submission(self):
        intent_id = self._approved_intent()
        execution = self.svc.execute(self.institution_id, intent_id, self.operator_id, "corr-5", delay_mode=True)
        self.assertEqual(execution["provider_status"], "PENDING")
        recovered = WorkflowService(self.db, self.settings)
        recovered.resume_pending_workflows()
        with self.db.connect() as conn:
            n = conn.execute("SELECT COUNT(*) AS n FROM provider_executions WHERE transfer_intent_id=?", (intent_id,)).fetchone()["n"]
        self.assertEqual(n, 1)
        self.assertEqual(recovered.get_intent_state(intent_id), TransferState.EXTERNAL_PENDING.value)

    def test_operator_review_is_required_for_conflicting_evidence(self):
        intent_id = self._approved_intent()
        execution = self.svc.execute(self.institution_id, intent_id, self.operator_id, "corr-5", delay_mode=True)
        self.svc.ingest_receipt(self.institution_id, execution["provider_execution_id"], "reject", {"provider_reference": execution["provider_reference"], "event_type": "reject", "reason": "conflict"}, self.operator_id, "corr-6")
        self.assertEqual(self.svc.get_intent_state(intent_id), TransferState.REVIEW_REQUIRED.value)

if __name__ == '__main__':
    unittest.main()
