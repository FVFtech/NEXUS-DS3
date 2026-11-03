
from __future__ import annotations

import json
import traceback
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from pathlib import Path
from uuid import uuid4

from .config import Settings
from .db import Database
from .domain import ApprovalDecision, Role
from .security import parse_session_token, new_salt
from .workflow import WorkflowService
from .utils import redact_sensitive


settings = Settings.from_env()
db = Database(settings)
svc = WorkflowService(db, settings)


def html_page(title: str, body: str) -> bytes:
    return f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{title}</title><style>
    body{{font-family:system-ui,sans-serif;margin:0;background:#0b1220;color:#e5eefc;}}a{{color:#8cc4ff;text-decoration:none}}.top{{background:#101a31;padding:14px 20px;display:flex;justify-content:space-between;border-bottom:1px solid #22304d}}.wrap{{display:grid;grid-template-columns:240px 1fr;min-height:calc(100vh - 58px)}}.nav{{background:#0f1728;padding:18px;border-right:1px solid #22304d}}.nav a{{display:block;padding:8px 0}}.main{{padding:20px}}.card{{background:#101a31;border:1px solid #22304d;border-radius:12px;padding:16px;margin-bottom:16px}}table{{width:100%;border-collapse:collapse}}th,td{{text-align:left;padding:10px;border-bottom:1px solid #22304d;vertical-align:top}}.muted{{color:#9bb0d3}}input,button,textarea{{width:100%;box-sizing:border-box;padding:10px;border-radius:10px;border:1px solid #2f446b;background:#0b1220;color:#e5eefc}}button{{background:#2c6bcf;border:none;cursor:pointer}}
  </style></head><body>{body}</body></html>""".encode()


def layout(title: str, user_email: str, role: str, content: str) -> bytes:
    env = getattr(settings, "environment", "dev")
    return html_page(title, f"<div class='top'><div><strong>{settings.app_name}</strong> <span class='muted'>| institutional dual-rail OS</span></div><div class='muted'>{env} · {user_email} · {role}</div></div><div class='wrap'><aside class='nav'><a href='/dashboard'>Dashboard</a><a href='/ledger'>Ledger</a><a href='/audit'>Audit</a><a href='/ops'>Ops</a><a href='/tenants'>Tenants</a><a href='/login'>Login</a></aside><main class='main'>{content}</main></div>")


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "NEXUS/0.1"

    def log_message(self, fmt, *args):
        return

    def _json(self, code: int, payload):
        body = json.dumps(payload, indent=2, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _html(self, code: int, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _session(self):
        header = self.headers.get("Authorization")
        token = None
        if header and header.startswith("Bearer "):
            token = header.removeprefix("Bearer ").strip()
        else:
            cookie_header = self.headers.get("Cookie", "")
            if cookie_header:
                cookies = SimpleCookie()
                cookies.load(cookie_header)
                if "nexus_token" in cookies:
                    token = cookies["nexus_token"].value
        if not token:
            return None
        claims = parse_session_token(token, settings.session_signing_key)
        if not claims:
            return None
        with db.connect() as conn:
            user = conn.execute("SELECT * FROM users WHERE user_id=? AND status='ACTIVE'", (claims.user_id,)).fetchone()
            return {"claims": claims, "user": user} if user else None

    def _require(self, roles):
        session = self._session()
        if not session:
            self._json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
            return None
        if session["user"]["role"] not in {r.value for r in roles}:
            self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
            return None
        return session

    def do_GET(self):
        try:
            path = urlparse(self.path).path
            if path == "/healthz":
                return self._json(200, {"ok": True})
            if path == "/login":
                if not settings.local_login_enabled:
                    return self._json(503, {"error": "local_login_disabled"})
                return self._html(200, html_page("Login", f"<div class='card'><h1>Login</h1><p class='muted'>Local development login. External identity-provider login is not implemented.</p><form method='post' action='/auth/login-ui'><label>Email</label><input name='email' value='{settings.bootstrap_email}'><label>Password</label><input type='password' name='password' value=''><div style='margin-top:12px'><button>Sign in</button></div></form></div>"))
            session = self._session()
            if not session:
                return self._json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
            if path == "/dashboard":
                data = svc.dashboard(session["claims"].institution_id)
                body = ["<h1>Dashboard</h1>", f"<div class='card'><div class='tag'>Data provenance</div><p class='muted'>Live API data from the primary application database.</p><p><strong>Environment:</strong> {getattr(settings, 'environment', 'dev')}</p><p><strong>Freshness:</strong> refreshed on request</p><p><strong>Integration status:</strong> connected</p><p><strong>Synthetic data:</strong> demo seeding only</p></div>", f"<div class='card'><strong>Transfers</strong><h2>{len(data['intents'])}</h2></div>", f"<div class='card'><strong>Approvals</strong><h2>{len(data['approvals'])}</h2></div>", f"<div class='card'><strong>Audit</strong><h2>{len(data['audits'])}</h2></div>", "<div class='card'><table><tr><th>ID</th><th>Status</th><th>Amount</th><th>Currency</th><th>Updated</th></tr>"]
                for i in data['intents']:
                    body.append(f"<tr><td><a href='/transfer-intents/{i['transfer_intent_id']}'>{i['transfer_intent_id'][:8]}</a></td><td>{i['state']}</td><td>{i['amount_minor']}</td><td>{i['currency']}</td><td>{i['updated_at']}</td></tr>")
                body.append("</table></div>")
                return self._html(200, layout("Dashboard", session["user"]["email"], session["user"]["role"], ''.join(body)))
            if path == "/ledger":
                with db.connect() as conn:
                    accounts = conn.execute("SELECT * FROM accounts WHERE institution_id=?", (session["claims"].institution_id,)).fetchall()
                body = ["<h1>Ledger</h1><div class='card'><table><tr><th>Account</th><th>Name</th><th>Currency</th><th>Bucket</th><th>Status</th></tr>"]
                for a in accounts:
                    body.append(f"<tr><td>{a['account_id'][:8]}</td><td>{a['name']}</td><td>{a['currency']}</td><td>{a['bucket_kind']}</td><td>{a['status']}</td></tr>")
                body.append("</table></div>")
                return self._html(200, layout("Ledger", session["user"]["email"], session["user"]["role"], ''.join(body)))
            if path == "/audit":
                with db.connect() as conn:
                    audits = conn.execute("SELECT * FROM audit_events WHERE institution_id=? ORDER BY created_at DESC LIMIT 200", (session["claims"].institution_id,)).fetchall()
                body = ["<h1>Audit</h1><div class='card'><table><tr><th>Time</th><th>Type</th><th>Entity</th><th>Event</th><th>Correlation</th></tr>"]
                for a in audits:
                    body.append(f"<tr><td>{a['created_at']}</td><td>{a['entity_type']}</td><td>{a['entity_id'][:8]}</td><td>{a['event_type']}</td><td>{a['correlation_id']}</td></tr>")
                body.append("</table></div>")
                return self._html(200, layout("Audit", session["user"]["email"], session["user"]["role"], ''.join(body)))
            if path == "/ops":
                with db.connect() as conn:
                    provider_count = conn.execute("SELECT COUNT(*) AS n FROM provider_executions").fetchone()["n"]
                    exceptions = conn.execute("SELECT COUNT(*) AS n FROM reconciliation_records WHERE match_status<>'MATCHED'").fetchone()["n"]
                    cases = conn.execute("SELECT COUNT(*) AS n FROM compliance_cases WHERE status='OPEN'").fetchone()["n"]
                body = f"<h1>Operations</h1><div class='card'><h2>Health</h2><p>API healthy</p><p class='muted'>Environment: {getattr(settings, 'environment', 'dev')}</p></div><div class='card'><h2>Provider status</h2><p>{provider_count} executions recorded</p></div><div class='card'><h2>Blockchain status</h2><p class='muted'>Deterministic adapter only until a production integration is authorized</p></div><div class='card'><h2>Compliance review cases</h2><p>{cases} open cases</p></div><div class='card'><h2>Reconciliation exceptions</h2><p>{exceptions} recorded exceptions</p></div><div class='card'><h2>Security incidents and audit evidence</h2><p class='muted'>Audit trail, immutable journal, and evidence export are available</p></div><div class='card'><h2>Recovery actions</h2><p class='muted'>Rollback task definitions, pause consumers, and restore from backup or PITR if needed</p></div>"
                return self._html(200, layout("Ops", session["user"]["email"], session["user"]["role"], body))
            if path == "/tenants":
                with db.connect() as conn:
                    tenants = conn.execute("SELECT * FROM tenants WHERE institution_id=? ORDER BY name", (session["claims"].institution_id,)).fetchall()
                body = ["<h1>Tenants</h1><div class='card'><table><tr><th>ID</th><th>Name</th><th>Status</th></tr>"]
                for t in tenants:
                    body.append(f"<tr><td>{t['tenant_id'][:8]}</td><td>{t['name']}</td><td>{t['status']}</td></tr>")
                body.append("</table></div>")
                return self._html(200, layout("Tenants", session["user"]["email"], session["user"]["role"], ''.join(body)))
            if path.startswith("/transfer-intents/") and path.endswith("/workflow"):
                transfer_id = path.split("/")[2]
                with db.connect() as conn:
                    intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=?", (transfer_id,)).fetchone()
                    approvals = conn.execute("SELECT * FROM approvals WHERE transfer_intent_id=? ORDER BY signed_at", (transfer_id,)).fetchall()
                    reservations = conn.execute("SELECT * FROM reservations WHERE transfer_intent_id=? ORDER BY rowid", (transfer_id,)).fetchall()
                    commands = conn.execute("SELECT * FROM provider_commands WHERE transfer_intent_id=? ORDER BY attempt_no", (transfer_id,)).fetchall()
                    executions = conn.execute("SELECT * FROM provider_executions WHERE transfer_intent_id=? ORDER BY attempt_no", (transfer_id,)).fetchall()
                    receipts = conn.execute("SELECT * FROM provider_receipts WHERE provider_execution_id IN (SELECT provider_execution_id FROM provider_executions WHERE transfer_intent_id=?) ORDER BY received_at", (transfer_id,)).fetchall()
                    audit = conn.execute("SELECT * FROM audit_events WHERE entity_id=? ORDER BY created_at", (transfer_id,)).fetchall()
                    policy = conn.execute("SELECT * FROM policy_snapshots WHERE transfer_intent_id=? ORDER BY created_at DESC LIMIT 1", (transfer_id,)).fetchone()
                    quotes = conn.execute("SELECT * FROM routing_quotes WHERE transfer_intent_id=? ORDER BY created_at DESC", (transfer_id,)).fetchall()
                    compliance = conn.execute("SELECT * FROM compliance_cases WHERE transfer_intent_id=? ORDER BY rowid", (transfer_id,)).fetchall()
                if not intent:
                    return self._json(404, {"error": "not found"})
                return self._json(200, {
                    "intent": redact_sensitive(dict(intent)),
                    "approvals": [redact_sensitive(dict(a)) for a in approvals],
                    "reservations": [redact_sensitive(dict(r)) for r in reservations],
                    "provider_commands": [redact_sensitive(dict(c)) for c in commands],
                    "provider_executions": [redact_sensitive(dict(e)) for e in executions],
                    "provider_receipts": [redact_sensitive(dict(r)) for r in receipts],
                    "policy_snapshot": redact_sensitive(dict(policy)) if policy else None,
                    "routing_quotes": [redact_sensitive(dict(q)) for q in quotes],
                    "compliance_cases": [redact_sensitive(dict(c)) for c in compliance],
                    "audit_events": [redact_sensitive(dict(a)) for a in audit],
                })
            if path.startswith("/transfer-intents/"):
                transfer_id = path.rsplit("/", 1)[-1]
                with db.connect() as conn:
                    intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=?", (transfer_id,)).fetchone()
                    audit = conn.execute("SELECT * FROM audit_events WHERE entity_id=? ORDER BY created_at DESC", (transfer_id,)).fetchall()
                if not intent:
                    return self._json(404, {"error": "not found"})
                body = [f"<div class='card'><h1>Transfer {transfer_id[:8]}</h1><p class='muted'>State: <strong>{intent['state']}</strong></p><p>Source {intent['source_account_id']} → Destination {intent['destination_account_id']}</p><p>Amount minor units: {intent['amount_minor']} {intent['currency']}</p></div>", "<div class='card'><h2>Audit trail</h2>"]
                for a in audit:
                    body.append(f"<div style='margin-bottom:12px'><div><strong>{a['event_type']}</strong> · {a['created_at']}</div><div class='muted'>Actor {a['actor_user_id'] or 'system'} · correlation {a['correlation_id']}</div></div>")
                body.append("</div>")
                return self._html(200, layout("Transfer", session["user"]["email"], session["user"]["role"], ''.join(body)))
            return self._json(404, {"error": "not found"})
        except Exception as exc:
            traceback.print_exc()
            return self._json(500, {"error": "internal_error", "detail": type(exc).__name__, "message": str(exc)})

    def do_POST(self):
        try:
            path = urlparse(self.path).path
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b""
            session = self._session()
            if path == "/auth/login":
                payload = json.loads(raw or b"{}")
                result = svc.login(payload.get("email", ""), payload.get("password", ""))
                return self._json(200, result) if result else self._json(401, {"error": "invalid credentials"})
            if path == "/auth/login-ui":
                fields = parse_qs(raw.decode())
                result = svc.login(fields.get("email", [""])[0], fields.get("password", [""])[0])
                if not result:
                    return self._html(401, html_page("Login", "<div class='card'><p>Invalid credentials</p></div>"))
                self.send_response(303)
                self.send_header("Location", "/dashboard")
                self.send_header("Set-Cookie", f"nexus_token={result['token']}; HttpOnly; SameSite=Lax")
                self.end_headers()
                return
            if not session:
                return self._json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
            if path == "/bootstrap":
                if session["user"]["role"] not in {Role.ADMIN.value}:
                    return self._json(403, {"error": "forbidden"})
                return self._json(200, svc.seed_demo())
            if path == "/institutions":
                if session["user"]["role"] not in {Role.ADMIN.value}:
                    return self._json(403, {"error": "forbidden"})
                payload = json.loads(raw or b"{}")
                return self._json(200, {"institution_id": svc.create_institution(payload["name"], payload["default_currency"], payload["jurisdiction"], payload.get("custody_mode", False))})
            if path == "/tenants":
                if session["user"]["role"] not in {Role.ADMIN.value}:
                    return self._json(403, {"error": "forbidden"})
                payload = json.loads(raw or b"{}")
                return self._json(200, {"tenant_id": svc.create_tenant(payload["institution_id"], payload["name"], payload.get("status", "ACTIVE"))})
            if path == "/accounts":
                payload = json.loads(raw or b"{}")
                return self._json(200, {"account_id": svc.create_account(payload["institution_id"], payload["name"], payload["currency"], payload.get("bucket_kind", "cash"))})
            if path == "/users":
                if session["user"]["role"] not in {Role.ADMIN.value}:
                    return self._json(403, {"error": "forbidden"})
                payload = json.loads(raw or b"{}")
                return self._json(200, {"user_id": svc.create_user(payload["institution_id"], payload["email"], payload["role"], payload["password"] )})
            if path == "/transfer-intents":
                payload = json.loads(raw or b"{}")
                idem = self.headers.get("Idempotency-Key", payload.get("idempotency_key", "")) or ""
                return self._json(200, svc.create_transfer_intent(payload["institution_id"], session["claims"].user_id, payload, idem, correlation_id=idem or payload.get("idempotency_key", "")))
            if path.startswith("/transfer-intents/") and path.endswith("/evaluate"):
                transfer_id = path.split("/")[2]
                return self._json(200, svc.evaluate_policy_and_compliance(session["claims"].institution_id, transfer_id, session["claims"].user_id, correlation_id=transfer_id))
            if path.startswith("/transfer-intents/") and path.endswith("/approve"):
                transfer_id = path.split("/")[2]
                payload = json.loads(raw or b"{}")
                return self._json(200, svc.approve(session["claims"].institution_id, transfer_id, session["claims"].user_id, ApprovalDecision(payload["decision"]), payload["reason"], payload["policy_snapshot_id"], correlation_id=transfer_id, approval_digest=payload.get("approval_digest"), approval_expires_at=payload.get("approval_expires_at")))
            if path.startswith("/transfer-intents/") and path.endswith("/reserve"):
                transfer_id = path.split("/")[2]
                return self._json(200, svc.reserve_funds(session["claims"].institution_id, transfer_id, session["claims"].user_id, correlation_id=transfer_id))
            if path.startswith("/transfer-intents/") and path.endswith("/execute"):
                transfer_id = path.split("/")[2]
                qs = parse_qs(urlparse(self.path).query)
                duplicate_mode = qs.get("duplicate_mode", ["false"])[0].lower() == "true"
                delay_mode = qs.get("delay_mode", ["false"])[0].lower() == "true"
                return self._json(200, svc.execute(session["claims"].institution_id, transfer_id, session["claims"].user_id, correlation_id=transfer_id, duplicate_mode=duplicate_mode, delay_mode=delay_mode))
            if path.startswith("/provider-executions/") and path.endswith("/receipts"):
                provider_execution_id = path.split("/")[2]
                payload = json.loads(raw or b"{}")
                return self._json(200, svc.ingest_receipt(session["claims"].institution_id, provider_execution_id, payload.get("event_type", "ack"), payload, session["claims"].user_id, correlation_id=provider_execution_id))
            if path == "/reconciliation/run":
                return self._json(200, svc.reconcile(session["claims"].institution_id, session["claims"].user_id, correlation_id=session["claims"].session_id))
            return self._json(404, {"error": "not found"})
        except Exception as exc:
            traceback.print_exc()
            return self._json(500, {"error": "internal_error", "detail": type(exc).__name__, "message": str(exc)})


def serve(host: str = "127.0.0.1", port: int = 8000):
    server = ThreadingHTTPServer((host, port), RequestHandler)
    server.serve_forever()
