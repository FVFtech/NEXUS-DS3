
from __future__ import annotations

from helpers import approve_bound

import tempfile
import unittest
from pathlib import Path

from nexus.config import Settings
from nexus.db import Database
from nexus.domain import ApprovalDecision, ComplianceDecision
from nexus.workflow import WorkflowService


class Phase4PolicyComplianceRoutingTests(unittest.TestCase):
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

    def _intent(self, amount=2500, memo='invoice 42'):
        return self.svc.create_transfer_intent(self.institution_id, self.operator_id, {
            'source_account_id': self.source,
            'destination_account_id': self.destination,
            'amount_minor': amount,
            'currency': 'USD',
            'memo': memo,
            'provider_hint': 'deterministic-test',
        }, f'idem-{amount}-{memo}', f'corr-{amount}-{memo}')

    def test_policy_snapshot_records_version_and_expires(self):
        intent = self._intent(amount=1_500_00)
        result = self.svc.evaluate_policy_and_compliance(self.institution_id, intent['transfer_intent_id'], self.operator_id, 'corr-policy')
        self.assertEqual(result['decision'], ComplianceDecision.REVIEW.value)
        with self.db.connect() as conn:
            row = conn.execute('SELECT * FROM policy_snapshots WHERE transfer_intent_id=?', (intent['transfer_intent_id'],)).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row['policy_version'], 'v1')
        self.assertTrue(row['expires_at'])
        self.assertIn('approver_review', row['reasons_json'])

    def test_re_evaluation_when_material_input_changes(self):
        intent = self._intent(amount=2500)
        first = self.svc.evaluate_policy_and_compliance(self.institution_id, intent['transfer_intent_id'], self.operator_id, 'corr-1')
        with self.db.transaction() as conn:
            conn.execute('UPDATE transfer_intents SET amount_minor=? WHERE transfer_intent_id=?', (2600, intent['transfer_intent_id']))
        second = self.svc.evaluate_policy_and_compliance(self.institution_id, intent['transfer_intent_id'], self.operator_id, 'corr-2')
        self.assertNotEqual(first['policy_snapshot_id'], second['policy_snapshot_id'])
        with self.db.connect() as conn:
            snaps = conn.execute('SELECT COUNT(*) AS n FROM policy_snapshots WHERE transfer_intent_id=?', (intent['transfer_intent_id'],)).fetchone()['n']
        self.assertEqual(snaps, 2)

    def test_compliance_fails_closed_on_sensitive_input(self):
        intent = self._intent(memo='possible sanctions hit')
        decision = self.svc.evaluate_policy_and_compliance(self.institution_id, intent['transfer_intent_id'], self.operator_id, 'corr-compliance')
        self.assertEqual(decision['decision'], ComplianceDecision.REVIEW.value)
        with self.db.connect() as conn:
            case = conn.execute('SELECT * FROM compliance_cases WHERE transfer_intent_id=?', (intent['transfer_intent_id'],)).fetchone()
        self.assertIsNotNone(case)
        self.assertEqual(case['type'], 'SANCTIONS')

    def test_routing_selects_eligible_route_and_records_reasons(self):
        intent = self._intent(amount=2500)
        self.svc.evaluate_policy_and_compliance(self.institution_id, intent['transfer_intent_id'], self.operator_id, 'corr-routing-1')
        route = self.svc.route_transfer(self.institution_id, intent['transfer_intent_id'], self.operator_id, 'corr-routing-2')
        self.assertEqual(route['selected_route']['route_id'], 'bank-default')
        self.assertIn('provider availability', ' '.join(route['reasons']).lower())
        self.assertTrue(route['quote_fresh'])

    def test_route_change_requires_new_approval_when_material_inputs_change(self):
        intent = self._intent(amount=2500)
        policy = self.svc.evaluate_policy_and_compliance(self.institution_id, intent['transfer_intent_id'], self.operator_id, 'corr-route-1')
        approve_bound(self.svc, self.institution_id, intent['transfer_intent_id'], self.approver_id, ApprovalDecision.APPROVE, 'ok', policy['policy_snapshot_id'], 'corr-route-2')
        baseline = self.svc.route_transfer(self.institution_id, intent['transfer_intent_id'], self.operator_id, 'corr-route-3')
        self.assertEqual(baseline['selected_route']['route_id'], 'bank-default')
        with self.db.transaction() as conn:
            conn.execute('UPDATE transfer_intents SET provider_hint=? WHERE transfer_intent_id=?', ('expensive-fast-path', intent['transfer_intent_id']))
        changed = self.svc.route_transfer(self.institution_id, intent['transfer_intent_id'], self.operator_id, 'corr-route-4')
        self.assertTrue(changed['requires_approval'])
        self.assertEqual(changed['policy_decision'], ComplianceDecision.REVIEW.value)

if __name__ == '__main__':
    unittest.main()
