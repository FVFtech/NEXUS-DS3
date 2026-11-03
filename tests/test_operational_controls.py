"""Operational invariants through the real service, database and file boundaries."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from helpers import approve_bound
from nexus.archive import DirectorySink, EvidenceExporter
from nexus.config import Settings
from nexus.controls import InstitutionControls
from nexus.db import Database
from nexus.delivery import DeliveryReceipt, InboxConsumer, OutboxDispatcher
from nexus.domain import ApprovalDecision
from nexus.workflow import WorkflowService


class OperationalControlsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.settings = Settings(Path(self.folder.name) / 'nexus.sqlite3', 'test-key', 'admin@test.local', 'password')
        self.db = Database(self.settings)
        self.service = WorkflowService(self.db, self.settings)
        self.ids = self.service.seed_demo()
        self.inst, self.actor, self.approver = (self.ids[k] for k in ('institution_id', 'operator_id', 'approver_id'))
        self.controls = InstitutionControls(self.service)
        self.sink = DirectorySink(Path(self.folder.name) / 'archive')

    def create(self, key='first', amount=2000):
        return self.service.create_transfer_intent(self.inst, self.actor, {
            'source_account_id': self.ids['source_account_id'],
            'destination_account_id': self.ids['destination_account_id'],
            'amount_minor': amount, 'currency': 'USD',
        }, key, key)['transfer_intent_id']

    def approved(self, key='first', amount=2000):
        intent = self.create(key, amount)
        policy = self.service.evaluate_policy_and_compliance(self.inst, intent, self.actor, key)
        approve_bound(self.service, self.inst, intent, self.approver, ApprovalDecision.APPROVE, 'reviewed', policy['policy_snapshot_id'], key)
        return intent

    def ready(self):
        intent = self.approved()
        self.service.reserve_funds(self.inst, intent, self.actor, 'reserve')
        return intent

    def set_limits(self, maximum=3000, daily=3000):
        proposal = self.controls.propose_limits(self.inst, self.actor, 'USD', maximum, daily, 'risk review', 'limits')
        return self.controls.approve_limits(self.inst, self.approver, proposal['proposal_id'], 'approved')

    def test_pause_blocks_new_submission_and_independent_admin_resumes(self):
        intent = self.ready()
        self.controls.set_paused(self.inst, self.actor, True, 'incident', 'pause')
        with self.assertRaises(PermissionError):
            self.service.execute(self.inst, intent, self.actor, 'execute')
        with self.assertRaises(PermissionError):
            self.controls.set_paused(self.inst, self.actor, False, 'restart', 'resume')
        other = self.service.create_user(self.inst, 'second@test.local', 'Admin', 'password')
        self.controls.set_paused(self.inst, other, False, 'independent review', 'resume')
        self.assertEqual(self.service.execute(self.inst, intent, self.actor, 'execute')['provider_status'], 'ACCEPTED')

    def test_pause_keeps_reconciliation_and_safe_cancellation_available(self):
        intent = self.ready()
        self.controls.set_paused(self.inst, self.actor, True, 'incident', 'pause')
        self.service.cancel_intent(self.inst, intent, self.actor, 'cancel')
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT status FROM reservations').fetchone()['status'], 'RELEASED')
        self.assertEqual(self.service.reconcile(self.inst, self.actor, 'reconcile'), [])

    def test_pause_does_not_hide_the_outcome_of_an_existing_command(self):
        intent = self.ready()
        submitted = self.service.execute(self.inst, intent, self.actor, 'execute')
        self.controls.set_paused(self.inst, self.actor, True, 'incident', 'pause')
        self.assertEqual(self.service.execute(self.inst, intent, self.actor, 'retry'), submitted)

    def test_limits_require_independent_approval_and_cannot_replay_old_policy(self):
        first = self.controls.propose_limits(self.inst, self.actor, 'USD', 1000, 3000, 'review', 'propose')
        with self.assertRaises(PermissionError):
            self.controls.approve_limits(self.inst, self.actor, first['proposal_id'], 'approve')
        self.controls.approve_limits(self.inst, self.approver, first['proposal_id'], 'approve')
        self.set_limits()
        with self.assertRaises(ValueError):
            self.controls.approve_limits(self.inst, self.approver, first['proposal_id'], 'replay')

    def test_limits_block_oversized_transfer_and_daily_rebooking(self):
        self.set_limits()
        intent = self.create('large', 4000)
        self.assertEqual(self.service.evaluate_policy_and_compliance(self.inst, intent, self.actor, 'eval')['decision'], 'BLOCK')
        first = self.ready()
        self.service.cancel_intent(self.inst, first, self.actor, 'cancel')
        second = self.approved('second')
        with self.assertRaises(ValueError):
            self.service.reserve_funds(self.inst, second, self.actor, 'reserve')

    def test_policy_change_invalidates_previously_signed_payment(self):
        intent = self.ready()
        self.set_limits()
        with self.assertRaisesRegex(ValueError, 'limits changed'):
            self.service.execute(self.inst, intent, self.actor, 'execute')

    def test_foreign_principal_cannot_change_institution_controls(self):
        foreign = self.service.create_institution('Other', 'USD', 'US')
        actor = self.service.create_user(foreign, 'other@test.local', 'Admin', 'password')
        with self.assertRaises(PermissionError):
            self.controls.set_paused(self.inst, actor, True, 'attack', 'pause')
        with self.assertRaises(PermissionError):
            self.controls.propose_limits(self.inst, actor, 'USD', 1000, 2000, 'attack', 'propose')

    def test_outbox_crash_replays_identical_event_after_restart(self):
        intent = self.ready()
        self.service.execute(self.inst, intent, self.actor, 'execute')
        sink = self.sink
        class CrashAfterDelivery:
            def publish(self, message_id, payload):
                sink.publish(message_id, payload)
                raise SystemExit('simulated crash before acknowledgement persistence')
        with self.assertRaises(SystemExit):
            OutboxDispatcher(self.db, CrashAfterDelivery()).run_once()
        dispatcher = OutboxDispatcher(Database(self.settings), sink)
        self.assertEqual(dispatcher.run_once(), 1)
        self.assertEqual(dispatcher.run_once(), 0)
        self.assertEqual(len(list((sink.root / 'events').glob('*.json'))), 1)
        event = json.loads(next((sink.root / 'events').glob('*.json')).read_text())
        self.assertEqual(event['institution_id'], self.inst)
        self.assertEqual(event['data']['transfer_intent_id'], intent)

    def test_unacknowledged_delivery_stays_pending(self):
        self.service.execute(self.inst, self.ready(), self.actor, 'execute')
        class WrongAcknowledgement:
            def publish(self, message_id, payload):
                return DeliveryReceipt(message_id, hashlib.sha256(b'wrong').hexdigest())
        with self.assertRaises(ValueError):
            OutboxDispatcher(self.db, WrongAcknowledgement()).run_once()
        with self.db.connect() as conn:
            self.assertIsNone(conn.execute('SELECT published_at FROM outbox_messages').fetchone()['published_at'])

    def test_consumer_replay_conflict_and_handler_rollback(self):
        event = {'schema_version': 1, 'message_id': 'stable-id', 'institution_id': self.inst,
                 'topic': 'payment.submission_started', 'aggregate_type': 'transfer_intent',
                 'aggregate_id': 'intent', 'data': {}}
        consumer = InboxConsumer(self.db, 'trusted-broker', self.inst)
        def failing(conn, record):
            conn.execute("UPDATE institutions SET name='must roll back' WHERE institution_id=?", (self.inst,))
            raise RuntimeError('handler failed')
        with self.assertRaises(RuntimeError):
            consumer.consume(event, failing)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) AS n FROM inbox_messages').fetchone()['n'], 0)
            self.assertNotEqual(conn.execute('SELECT name FROM institutions').fetchone()['name'], 'must roll back')
        self.assertTrue(consumer.consume(event, lambda conn, record: None))
        self.assertFalse(consumer.consume(event, lambda conn, record: self.fail('replayed handler')))
        conflicting = copy.deepcopy(event)
        conflicting['data']['changed'] = True
        with self.assertRaises(ValueError):
            consumer.consume(conflicting, lambda conn, record: None)
        with self.assertRaises(PermissionError):
            InboxConsumer(self.db, 'trusted-broker', 'foreign').consume(event, lambda conn, record: None)

    def test_evidence_export_restart_replay_and_tamper_detection(self):
        self.ready()
        exporter = EvidenceExporter(self.db, self.sink)
        first = exporter.export_batch(self.inst, 'audit', limit=1)
        self.assertEqual(first['exported'], 1)
        self.assertEqual(exporter.export_batch(self.inst, 'audit', limit=1), first)
        next_batch = exporter.export_batch(self.inst, 'audit', after=first['cursor'], limit=1)
        self.assertEqual(next_batch['exported'], 1)
        journals = exporter.export_batch(self.inst, 'journal')
        self.assertEqual(journals['exported'], 2)  # seed and reservation
        entry = next((self.sink.root / self.inst / 'journal').glob('*.json'))
        data = json.loads(entry.read_text())
        self.assertEqual(sum(e['amount_minor'] * (1 if e['direction'] == 'credit' else -1) for e in data['entries']), 0)
        entry.write_text('tampered')
        with self.assertRaisesRegex(ValueError, 'conflict'):
            exporter.export_batch(self.inst, 'journal')

    def test_archive_rejects_path_escape(self):
        for key in ['../escape', '/absolute', 'valid/../../escape']:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.sink.put_once(key, b'evidence')
