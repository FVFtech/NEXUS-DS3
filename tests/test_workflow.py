from __future__ import annotations

from helpers import approve_bound

import tempfile
import unittest
from pathlib import Path

from nexus.config import Settings
from nexus.db import Database
from nexus.domain import ApprovalDecision
from nexus.workflow import WorkflowService


class WorkflowTests(unittest.TestCase):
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

    def test_full_workflow(self):
        intent = self.svc.create_transfer_intent(self.institution_id, self.operator_id, {
            "source_account_id": self.source,
            "destination_account_id": self.destination,
            "amount_minor": 2500,
            "currency": "USD",
            "memo": "invoice 1001",
            "provider_hint": "deterministic-test",
        }, "idem-1", "corr-1")
        self.assertEqual(intent["state"], "RECEIVED")
        policy = self.svc.evaluate_policy_and_compliance(self.institution_id, intent["transfer_intent_id"], self.operator_id, "corr-2")
        self.assertEqual(policy["decision"], "CLEAR")
        approval = approve_bound(self.svc, self.institution_id, intent["transfer_intent_id"], self.approver_id, ApprovalDecision.APPROVE, "ok", policy["policy_snapshot_id"], "corr-3")
        self.assertEqual(approval["state"], "APPROVED")
        reservation = self.svc.reserve_funds(self.institution_id, intent["transfer_intent_id"], self.operator_id, "corr-4")
        self.assertIn("reservation_id", reservation)
        exec1 = self.svc.execute(self.institution_id, intent["transfer_intent_id"], self.operator_id, "corr-5")
        self.assertEqual(exec1["provider_status"], "ACCEPTED")
        self.assertEqual(self.svc.reconcile(self.institution_id, self.operator_id, "accepted-only"), [])
        self.svc.ingest_receipt(self.institution_id, exec1['provider_execution_id'], 'settled', {'finality_evidence':'synthetic-settlement'}, self.operator_id, 'settled')
        rec = self.svc.reconcile(self.institution_id, self.operator_id, "corr-6")
        self.assertTrue(rec)

    def test_duplicate_transfer_intent_conflict(self):
        payload = {
            "source_account_id": self.source,
            "destination_account_id": self.destination,
            "amount_minor": 1000,
            "currency": "USD",
            "memo": "invoice",
            "provider_hint": "deterministic-test",
        }
        self.svc.create_transfer_intent(self.institution_id, self.operator_id, payload, "idem-x", "corr-x")
        with self.assertRaises(ValueError):
            payload["amount_minor"] = 2000
            self.svc.create_transfer_intent(self.institution_id, self.operator_id, payload, "idem-x", "corr-y")

    def test_self_approval_blocked(self):
        intent = self.svc.create_transfer_intent(self.institution_id, self.operator_id, {
            "source_account_id": self.source,
            "destination_account_id": self.destination,
            "amount_minor": 500,
            "currency": "USD",
            "memo": "invoice",
            "provider_hint": "deterministic-test",
        }, "idem-self", "corr-s")
        policy = self.svc.evaluate_policy_and_compliance(self.institution_id, intent["transfer_intent_id"], self.operator_id, "corr-ss")
        with self.assertRaises(PermissionError):
            approve_bound(self.svc, self.institution_id, intent["transfer_intent_id"], self.operator_id, ApprovalDecision.APPROVE, "nope", policy["policy_snapshot_id"], "corr-sss")
