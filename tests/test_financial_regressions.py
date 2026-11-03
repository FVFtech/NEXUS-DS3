"""Regression checks for audit findings; exercise real service/database boundaries."""

import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from nexus.config import Settings
from nexus.db import Database
from nexus.domain import ApprovalDecision
from nexus.workflow import WorkflowService


class FinancialRegressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(
            Path(self.tmp.name) / "nexus.sqlite3",
            "test-key",
            "admin@test.local",
            "password",
        )
        self.db = Database(self.settings)
        self.svc = WorkflowService(self.db, self.settings)
        self.ids = self.svc.seed_demo()
        self.inst = self.ids["institution_id"]
        self.actor = self.ids["operator_id"]
        self.approver = self.ids["approver_id"]

    def tearDown(self):
        self.tmp.cleanup()

    def create(self, key="op", amount=2500):
        return self.svc.create_transfer_intent(
            self.inst,
            self.actor,
            {
                "source_account_id": self.ids["source_account_id"],
                "destination_account_id": self.ids["destination_account_id"],
                "amount_minor": amount,
                "currency": "USD",
                "memo": "invoice",
            },
            key,
            key,
        )["transfer_intent_id"]

    def approve(self, i):
        p = self.svc.evaluate_policy_and_compliance(self.inst, i, self.actor, "eval")
        e = self.svc.build_approval_envelope(
            self.inst, i, p["policy_snapshot_id"], self.approver, "APPROVE", "ok"
        )
        self.svc.approve(
            self.inst,
            i,
            self.approver,
            ApprovalDecision.APPROVE,
            "ok",
            p["policy_snapshot_id"],
            "approve",
            approval_digest=e["approval_digest"],
            approval_expires_at=e["expires_at"],
        )
        return p, e

    def ready(self, key="op"):
        i = self.create(key)
        self.approve(i)
        self.svc.reserve_funds(self.inst, i, self.actor, "reserve")
        return i

    def test_rejects_invalid_amounts_at_ingress(self):
        for a in [-1, 0, 1.5, True, "12", 2**63]:
            with self.subTest(amount=a), self.assertRaises(ValueError):
                self.create(str(a), a)

    def test_execution_requires_approved_reservation(self):
        i = self.create()
        self.svc.evaluate_policy_and_compliance(self.inst, i, self.actor, "e")
        with self.assertRaises(ValueError):
            self.svc.execute(self.inst, i, self.actor, "execute")

    def test_viewer_cannot_initiate_financial_work(self):
        self.actor = self.svc.create_user(
            self.inst, "viewer@test.local", "Viewer", "password"
        )
        with self.assertRaises(PermissionError):
            self.create()

    def test_repeated_and_concurrent_execution_uses_one_command(self):
        i = self.ready()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(
                pool.map(
                    lambda n: self.svc.execute(self.inst, i, self.actor, str(n)),
                    range(4),
                )
            )
        refs = {r.get("provider_command_id") for r in results}
        self.assertEqual(len(refs), 1)
        with self.db.connect() as c:
            self.assertEqual(
                c.execute("select count(*) as n from provider_commands").fetchone()[
                    "n"
                ],
                1,
            )

    def test_command_survives_ambiguous_external_timeout(self):
        i = self.ready()
        original = self.svc.adapter

        class TimeoutAdapter:
            capabilities = original.capabilities

            def submit(self, *a, **k):
                raise TimeoutError("external response lost")

        self.svc.adapter = TimeoutAdapter()
        r = self.svc.execute(self.inst, i, self.actor, "e")
        self.assertEqual(r["provider_status"], "UNKNOWN")
        with self.db.connect() as c:
            self.assertEqual(
                c.execute("select count(*) as n from provider_commands").fetchone()[
                    "n"
                ],
                1,
            )
        self.svc.adapter = original
        replay = self.svc.execute(self.inst, i, self.actor, "retry")
        self.assertEqual(replay["provider_command_id"], r["provider_command_id"])
        self.assertEqual(replay["provider_status"], "UNKNOWN")

    def test_acceptance_is_not_settlement(self):
        i = self.ready()
        self.svc.execute(self.inst, i, self.actor, "e")
        self.assertEqual(self.svc.reconcile(self.inst, self.actor, "r"), [])
        self.assertEqual(self.svc.get_intent_state(i), "EXTERNAL_PENDING")

    def test_settlement_posts_and_reconciles_once(self):
        i = self.ready()
        e = self.svc.execute(self.inst, i, self.actor, "e")
        self.svc.ingest_receipt(
            self.inst,
            e["provider_execution_id"],
            "settled",
            {"finality_evidence": "synthetic-settlement"},
            self.actor,
            "receipt",
        )
        self.assertEqual(len(self.svc.reconcile(self.inst, self.actor, "r")), 1)
        self.assertEqual(self.svc.reconcile(self.inst, self.actor, "r2"), [])
        with self.db.connect() as c:
            src = self.svc.ledger.balance_for_account(
                c, self.ids["source_account_id"]
            ).available_minor
            dst = self.svc.ledger.balance_for_account(
                c, self.ids["destination_account_id"]
            ).available_minor
            reserve = self.svc.ledger.balance_for_account(
                c, self.ids["reserved_account_id"]
            ).reserved_minor
            self.assertEqual((src, dst, reserve), (100000000 - 2500, 2500, 0))

    def test_cancel_after_submission_does_not_claim_cancellation(self):
        i = self.ready()
        self.svc.execute(self.inst, i, self.actor, "e")
        with self.assertRaises(ValueError):
            self.svc.cancel_intent(self.inst, i, self.actor, "cancel")

    def test_cancel_reservation_releases_funds(self):
        i = self.ready()
        self.svc.cancel_intent(self.inst, i, self.actor, "cancel")
        with self.db.connect() as c:
            self.assertEqual(
                self.svc.ledger.balance_for_account(
                    c, self.ids["source_account_id"]
                ).available_minor,
                100000000,
            )

    def test_other_institution_cannot_ingest_receipts_or_reconcile(self):
        i = self.ready()
        e = self.svc.execute(self.inst, i, self.actor, "e")
        other = self.svc.create_institution("Other", "USD", "US")
        actor = self.svc.create_user(other, "other@test.local", "Admin", "password")
        with self.assertRaises(LookupError):
            self.svc.ingest_receipt(
                other, e["provider_execution_id"], "settled", {}, actor, "r"
            )
        self.assertEqual(self.svc.reconcile(other, actor, "r"), [])

    def test_expired_approval_rejected(self):
        i = self.create()
        p = self.svc.evaluate_policy_and_compliance(self.inst, i, self.actor, "e")
        e = self.svc.build_approval_envelope(
            self.inst,
            i,
            p["policy_snapshot_id"],
            self.approver,
            "APPROVE",
            "ok",
            expires_at="2000-01-01T00:00:00+00:00",
        )
        with self.assertRaises(ValueError):
            self.svc.approve(
                self.inst,
                i,
                self.approver,
                ApprovalDecision.APPROVE,
                "ok",
                p["policy_snapshot_id"],
                "a",
                approval_digest=e["approval_digest"],
                approval_expires_at=e["expires_at"],
            )

    def test_final_state_cannot_be_reopened(self):
        i = self.ready()
        e = self.svc.execute(self.inst, i, self.actor, "e")
        self.svc.ingest_receipt(
            self.inst, e["provider_execution_id"], "settled", {}, self.actor, "r"
        )
        self.svc.reconcile(self.inst, self.actor, "r")
        with self.assertRaises(ValueError):
            self.svc.evaluate_policy_and_compliance(self.inst, i, self.actor, "e")
        self.svc.ingest_receipt(
            self.inst, e["provider_execution_id"], "ack", {}, self.actor, "late"
        )
        self.assertEqual(self.svc.get_intent_state(i), "RECONCILED")

    def test_conflicting_provider_evidence_blocks_reconciliation(self):
        i = self.ready()
        e = self.svc.execute(self.inst, i, self.actor, "e")
        self.svc.ingest_receipt(
            self.inst, e["provider_execution_id"], "settled", {}, self.actor, "settled"
        )
        self.svc.ingest_receipt(
            self.inst,
            e["provider_execution_id"],
            "reject",
            {"reason": "conflicting provider result"},
            self.actor,
            "reject",
        )
        self.assertEqual(self.svc.reconcile(self.inst, self.actor, "r"), [])
        with self.db.connect() as c:
            self.assertEqual(
                self.svc.ledger.balance_for_account(
                    c, self.ids["destination_account_id"]
                ).available_minor,
                0,
            )

    def test_changed_policy_version_blocks_execution(self):
        i = self.ready()
        self.svc.policy.version = "revoked-v2"
        with self.assertRaises(ValueError):
            self.svc.execute(self.inst, i, self.actor, "e")
        with self.db.connect() as c:
            self.assertEqual(
                c.execute("select count(*) as n from provider_commands").fetchone()[
                    "n"
                ],
                0,
            )

    def test_material_change_invalidates_approval(self):
        i = self.create()
        self.approve(i)
        with self.db.transaction() as c:
            c.execute(
                "UPDATE transfer_intents SET amount_minor=? WHERE transfer_intent_id=?",
                (2600, i),
            )
        with self.assertRaises(ValueError):
            self.svc.reserve_funds(self.inst, i, self.actor, "reserve")

    def test_expired_approval_blocks_reserved_execution(self):
        i = self.ready()
        with self.db.transaction() as c:
            c.execute(
                "UPDATE approvals SET expires_at=? WHERE transfer_intent_id=?",
                ("2000-01-01T00:00:00+00:00", i),
            )
        with self.assertRaises(ValueError):
            self.svc.execute(self.inst, i, self.actor, "execute")

    def test_receipt_wrong_amount_is_not_accepted(self):
        i = self.ready()
        e = self.svc.execute(self.inst, i, self.actor, "e")
        with self.assertRaises(ValueError):
            self.svc.ingest_receipt(
                self.inst,
                e["provider_execution_id"],
                "settled",
                {"amount_minor": 2501},
                self.actor,
                "receipt",
            )
        self.assertEqual(self.svc.get_intent_state(i), "EXTERNAL_PENDING")
        self.assertEqual(self.svc.reconcile(self.inst, self.actor, "r"), [])

    def test_process_crash_retains_command_and_recovery_never_resubmits(self):
        i = self.ready()
        original = self.svc.adapter

        class CrashingAdapter:
            capabilities = original.capabilities

            def submit(self, *args, **kwargs):
                raise SystemExit("process stopped after submission may have happened")

        self.svc.adapter = CrashingAdapter()
        with self.assertRaises(SystemExit):
            self.svc.execute(self.inst, i, self.actor, "e")
        with self.db.transaction() as c:
            self.assertEqual(
                c.execute("SELECT command_state FROM provider_commands").fetchone()[
                    "command_state"
                ],
                "SENDING",
            )
            c.execute(
                "UPDATE provider_commands SET leased_until=?",
                ("2000-01-01T00:00:00+00:00",),
            )
        recovered = WorkflowService(self.db, self.settings)
        self.assertEqual(recovered.resume_pending_workflows(), 1)
        self.assertEqual(
            recovered.execute(self.inst, i, self.actor, "retry")["provider_status"],
            "UNKNOWN",
        )
        with self.db.connect() as c:
            self.assertEqual(
                c.execute("SELECT COUNT(*) AS n FROM provider_commands").fetchone()[
                    "n"
                ],
                1,
            )
            self.assertEqual(
                c.execute("SELECT COUNT(*) AS n FROM provider_executions").fetchone()[
                    "n"
                ],
                0,
            )

    def test_concurrent_reservations_do_not_overspend(self):
        from nexus.ledger import LedgerError

        intents = [
            self.create("reserve-1", 60000000),
            self.create("reserve-2", 60000000),
        ]
        for i in intents:
            self.approve(i)

        def reserve(i):
            try:
                self.svc.reserve_funds(self.inst, i, self.actor, "reserve")
                return True
            except LedgerError:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(reserve, intents)), [False, True])
        with self.db.connect() as c:
            self.assertEqual(
                self.svc.ledger.balance_for_account(
                    c, self.ids["source_account_id"]
                ).available_minor,
                40000000,
            )

    def test_foreign_account_cannot_be_used_by_local_intent(self):
        other = self.svc.create_institution("Other", "USD", "US")
        foreign = self.svc.create_account(other, "Foreign cash", "USD")
        self.ids["destination_account_id"] = foreign
        with self.assertRaises(ValueError):
            self.create()

    def test_policy_block_cannot_be_overridden_by_approver(self):
        from nexus.policy import PolicyResult
        from nexus.domain import ComplianceDecision

        i = self.create()
        self.svc.policy.evaluate = lambda *args, **kwargs: PolicyResult(
            "v1",
            ComplianceDecision.BLOCK,
            ["institution restriction"],
            ["manual investigation"],
        )
        p = self.svc.evaluate_policy_and_compliance(self.inst, i, self.actor, "e")
        self.assertEqual(p["decision"], "BLOCK")
        with self.assertRaises(ValueError):
            self.svc.approve(
                self.inst,
                i,
                self.approver,
                ApprovalDecision.APPROVE,
                "override",
                p["policy_snapshot_id"],
                "a",
            )
        self.assertEqual(self.svc.get_intent_state(i), "REJECTED")
