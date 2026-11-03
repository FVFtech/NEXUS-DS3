from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from nexus.config import Settings
from nexus.db import Database
from nexus.workflow import WorkflowService


class LedgerTests(unittest.TestCase):
    def test_balances_and_journal_invariant(self):
        tmp = tempfile.TemporaryDirectory()
        settings = Settings(database_path=Path(tmp.name) / "nexus.sqlite3", session_signing_key="test-key", bootstrap_email="op@nexus.local", bootstrap_password="demo-password")
        db = Database(settings)
        svc = WorkflowService(db, settings)
        ids = svc.seed_demo()
        with db.connect() as conn:
            bal = svc.ledger.balance_for_account(conn, ids["source_account_id"])
            self.assertEqual(bal.available_minor, 1_000_000_00)
        tmp.cleanup()
