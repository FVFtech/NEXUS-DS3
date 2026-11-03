from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nexus.cli import main
from nexus.config import Settings
from nexus.db import Database


class CLIProvisioningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "admin.sqlite3")
        self.environment = {
            "NEXUS_ENVIRONMENT": "test", "NEXUS_DATABASE_PATH": self.path,
            "NEXUS_ALLOW_LOCAL_ADMIN": "1", "NEXUS_OIDC_ISSUER": "https://identity.example.test/",
            "NEXUS_OIDC_AUDIENCE": "https://nexus.example.test/api", "NEXUS_OIDC_JWKS_URL": "https://identity.example.test/keys",
        }
        self.env = patch.dict(os.environ, self.environment, clear=True)
        self.env.start()
        self.database = Database(Settings.from_env())

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def args(self, name="Bank A"):
        return ["provision-institution", "--name", name, "--currency", "USD", "--jurisdiction", "US", "--email", "admin@bank.test", "--issuer", self.environment["NEXUS_OIDC_ISSUER"], "--subject", "external-subject"]

    def test_atomic_unfunded_institution_and_identity(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(self.args()), 0)
        result = json.loads(output.getvalue())
        self.assertTrue(result["identity_bound"])
        self.assertNotIn("password", output.getvalue())
        with self.database.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) AS n FROM institutions").fetchone()["n"], 1)
            self.assertEqual(conn.execute("SELECT role FROM users WHERE user_id=?", (result["user_id"],)).fetchone()["role"], "Admin")
            self.assertEqual(conn.execute("SELECT user_id FROM oidc_identities WHERE issuer=? AND subject=?", (self.environment["NEXUS_OIDC_ISSUER"], "external-subject")).fetchone()["user_id"], result["user_id"])
            self.assertEqual(conn.execute("SELECT COUNT(*) AS n FROM journal_entries").fetchone()["n"], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) AS n FROM accounts").fetchone()["n"], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) AS n FROM audit_events").fetchone()["n"], 1)

    def test_duplicate_subject_rolls_back_new_institution_and_user(self):
        with contextlib.redirect_stdout(io.StringIO()):
            main(self.args())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(self.args("Bank B"))
        with self.database.connect() as conn:
            for table in ("institutions", "users", "oidc_identities", "audit_events"):
                self.assertEqual(conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"], 1)

    def test_explicit_administration_permission_required(self):
        del os.environ["NEXUS_ALLOW_LOCAL_ADMIN"]
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(self.args())
        with self.database.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) AS n FROM institutions").fetchone()["n"], 0)

    def test_nondev_postgres_tls_enforced(self):
        for dsn in ("postgresql://user:pw@host/db", "postgresql://user:pw@host/db?sslmode=require", "postgresql://user:pw@host/db?sslmode=verify-full&sslmode=disable"):
            with self.subTest(dsn=dsn), self.assertRaises(ValueError):
                Settings(Path("/tmp/unused"), "a" * 40, "a", "b", environment="production", database_url=dsn, allow_dev_session_login=False)
        settings = Settings(Path("/tmp/unused"), "a" * 40, "a", "b", environment="production", database_url="postgresql://user:pw@host/db?sslmode=verify-full", allow_dev_session_login=False)
        self.assertTrue(settings.secure_cookies)


if __name__ == "__main__":
    unittest.main()
