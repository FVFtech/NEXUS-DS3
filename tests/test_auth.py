
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from nexus.config import Settings
from nexus.db import Database
from nexus.security import parse_session_token
from nexus.workflow import WorkflowService


class AuthTests(unittest.TestCase):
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
        self.ids = self.svc.seed_demo()

    def tearDown(self):
        self.tmp.cleanup()

    def test_login_issues_signed_session(self):
        result = self.svc.login("operator@nexus.local", "demo-password")
        self.assertIn("token", result)
        claims = parse_session_token(result["token"], self.settings.session_signing_key)
        self.assertIsNotNone(claims)
        self.assertEqual(claims.user_id, result["user_id"])
        self.assertEqual(claims.role, "Admin")

    def test_login_rejects_bad_password(self):
        self.assertIsNone(self.svc.login("operator@nexus.local", "wrong-password"))

if __name__ == '__main__':
    unittest.main()
