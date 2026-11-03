from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from nexus.adapters import DeterministicPaymentAdapter, PaymentIntegrationClass, PaymentRail
from nexus.config import Settings
from nexus.db import Database
from nexus.workflow import WorkflowService


class RuntimeReadinessTests(unittest.TestCase):
    def settings(self, path, **values):
        return Settings(database_path=path, session_signing_key='test-key', bootstrap_email='test@nexus.local', bootstrap_password='test-password', **values)

    def test_unqualified_environments_fail_before_database_creation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'data' / 'nexus.sqlite3'
            for environment in ['production', 'prod', 'mainnet', 'staging', 'sandbox', 'testnet', '', 'unknown']:
                with self.subTest(environment=environment), self.assertRaises(ValueError):
                    Database(self.settings(path, environment=environment))
                self.assertFalse(path.parent.exists())

    def test_service_cannot_bypass_runtime_guard(self):
        settings = Settings(
            database_path=Path('unused.sqlite3'), session_signing_key='x' * 40,
            bootstrap_email='test@nexus.local', bootstrap_password='test-password',
            environment='production', allow_dev_session_login=False,
            database_url='postgresql://runtime@database.invalid/nexus?sslmode=verify-full',
        )
        with self.assertRaises(ValueError):
            WorkflowService(None, settings)

    def test_production_cli_fails_before_writes_but_readonly_validator_still_runs(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'data' / 'nexus.sqlite3'
            environment = {**os.environ, 'NEXUS_ENVIRONMENT': 'production', 'NEXUS_DATABASE_PATH': str(path)}
            result = subprocess.run([sys.executable, '-m', 'nexus.cli', 'seed'], env=environment, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('local simulation only', result.stderr)
            self.assertFalse(path.parent.exists())
            result = subprocess.run([sys.executable, '-m', 'nexus.readiness', '--validate'], env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(path.parent.exists())

    def test_disabling_local_login_prevents_session_creation(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = self.settings(Path(folder) / 'nexus.sqlite3')
            db = Database(settings)
            svc = WorkflowService(db, settings)
            svc.seed_demo()
            settings.allow_dev_session_login = False
            self.assertIsNone(svc.login(settings.bootstrap_email, settings.bootstrap_password))
            with db.connect() as conn:
                self.assertEqual(conn.execute('SELECT count(*) FROM sessions').fetchone()[0], 0)
            settings.allow_dev_session_login = True
            self.assertIsNotNone(svc.login(settings.bootstrap_email, settings.bootstrap_password))
            settings.environment = 'production'
            self.assertIsNone(svc.login(settings.bootstrap_email, settings.bootstrap_password))
            with self.assertRaises(ValueError):
                svc.execute('unused', 'unused', 'unused', 'unused')

    def test_false_and_unknown_local_login_values_fail_closed(self):
        for value in ['0', 'FALSE', 'false', ' False ', 'off', '', 'typo']:
            with self.subTest(value=value), patch.dict('os.environ', {'NEXUS_ALLOW_DEV_SESSION_LOGIN': value}):
                self.assertFalse(Settings.from_env().allow_dev_session_login)

    def test_deterministic_payment_cannot_claim_real_integration(self):
        for integration in [PaymentIntegrationClass.SANDBOX, PaymentIntegrationClass.PRODUCTION]:
            with self.subTest(integration=integration), self.assertRaises(ValueError):
                DeterministicPaymentAdapter(PaymentRail.ACH, integration_class=integration)
        with self.assertRaises(ValueError):
            DeterministicPaymentAdapter(PaymentRail.SWIFT, network_access=True)
        self.assertEqual(DeterministicPaymentAdapter(PaymentRail.ACH).capabilities.integration_class, 'simulated')

    def test_disabled_login_form_is_unavailable_without_opening_a_socket(self):
        from nexus import api
        handler = object.__new__(api.RequestHandler)
        handler.path = '/login'
        responses = []
        handler._json = lambda code, body: responses.append((code, body))
        with patch.object(api.settings, 'allow_dev_session_login', False):
            handler.do_GET()
        self.assertEqual(responses, [(503, {'error': 'local_login_disabled'})])


if __name__ == '__main__':
    unittest.main()
