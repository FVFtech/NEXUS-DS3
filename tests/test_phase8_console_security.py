from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

from nexus import api as api_mod
from nexus.api import RequestHandler
from nexus.config import Settings
from nexus.db import Database
from nexus.workflow import WorkflowService


class Phase8ConsoleSecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        test_settings = Settings(
            database_path=Path(self.tmp.name) / "nexus.sqlite3",
            session_signing_key="test-key",
            bootstrap_email="operator@nexus.local",
            bootstrap_password="demo-password",
            bootstrap_role="Admin",
            app_name="NEXUS",
        )
        test_db = Database(test_settings)
        test_svc = WorkflowService(test_db, test_settings)
        test_svc.seed_demo()
        api_mod.settings = test_settings
        api_mod.db = test_db
        api_mod.svc = test_svc
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), RequestHandler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.admin = self._post_json("/auth/login", {"email": "operator@nexus.local", "password": "demo-password"})
        self.approver = self._post_json("/auth/login", {"email": "approver@nexus.local", "password": "demo-password"})

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _post_json(self, path, payload, headers=None):
        req = Request(self.base + path, data=json.dumps(payload).encode(), method="POST", headers={"Content-Type": "application/json", **(headers or {})})
        with urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())

    def _get(self, path, headers=None):
        req = Request(self.base + path, headers=headers or {})
        with urlopen(req, timeout=10) as resp:
            return resp.status, resp.read().decode()

    def test_dashboard_and_ops_show_provenance_and_synthetic_labels(self):
        headers = {"Authorization": f"Bearer {self.admin['token']}"}
        dashboard = self._get("/dashboard", headers=headers)[1]
        ops = self._get("/ops", headers=headers)[1]
        self.assertIn("Data provenance", dashboard)
        self.assertIn("Environment", dashboard)
        self.assertIn("synthetic", dashboard.lower())
        self.assertIn("Provider status", ops)
        self.assertIn("Blockchain status", ops)
        self.assertIn("Reconciliation exceptions", ops)

    def test_tenant_admin_route_requires_admin_role(self):
        admin_headers = {"Authorization": f"Bearer {self.admin['token']}"}
        approver_headers = {"Authorization": f"Bearer {self.approver['token']}"}
        with self.assertRaises(HTTPError) as ctx:
            self._post_json("/tenants", {"institution_id": self.admin["institution_id"], "name": "Retail Ops"}, headers=approver_headers)
        self.assertEqual(ctx.exception.code, 403)
        created = self._post_json("/tenants", {"institution_id": self.admin["institution_id"], "name": "Retail Ops"}, headers=admin_headers)
        self.assertIn("tenant_id", created)
        status, body = self._get("/tenants", headers=admin_headers)
        self.assertEqual(status, 200)
        self.assertIn("Retail Ops", body)

if __name__ == "__main__":
    unittest.main()
