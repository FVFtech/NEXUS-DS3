
from __future__ import annotations

import json
import traceback
import hashlib
import hmac
import sqlite3
from threading import Lock
from html import escape
from datetime import datetime, timezone
from http import HTTPStatus
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .config import Settings
from .db import Database
from .domain import ApprovalDecision, Role
from .security import parse_session_token, SessionClaims
from .workflow import WorkflowService
from .utils import redact_sensitive, sha256_json


settings = Settings.from_env()
db = None
svc = None
_runtime_lock = Lock()
_oidc_verifier = None
_oidc_config = None


def initialize_runtime():
    """Connect explicitly at startup, never mutate the database on import."""
    global db, svc
    with _runtime_lock:
        if db is None:
            db = Database(settings)
        if svc is None:
            svc = WorkflowService(db, settings)


def safe_row(row):
    return {k: escape(str(v), quote=True) if isinstance(v, str) else v for k, v in dict(row).items()}


def html_page(title: str, body: str) -> bytes:
    return f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{title}</title><style>
    body{{font-family:system-ui,sans-serif;margin:0;background:#0b1220;color:#e5eefc;}}a{{color:#8cc4ff;text-decoration:none}}.top{{background:#101a31;padding:14px 20px;display:flex;justify-content:space-between;border-bottom:1px solid #22304d}}.wrap{{display:grid;grid-template-columns:240px 1fr;min-height:calc(100vh - 58px)}}.nav{{background:#0f1728;padding:18px;border-right:1px solid #22304d}}.nav a{{display:block;padding:8px 0}}.main{{padding:20px}}.card{{background:#101a31;border:1px solid #22304d;border-radius:12px;padding:16px;margin-bottom:16px}}table{{width:100%;border-collapse:collapse}}th,td{{text-align:left;padding:10px;border-bottom:1px solid #22304d;vertical-align:top}}.muted{{color:#9bb0d3}}input,button,textarea{{width:100%;box-sizing:border-box;padding:10px;border-radius:10px;border:1px solid #2f446b;background:#0b1220;color:#e5eefc}}button{{background:#2c6bcf;border:none;cursor:pointer}}
  </style></head><body>{body}</body></html>""".encode()


def layout(title: str, user_email: str, role: str, content: str) -> bytes:
    env = escape(getattr(settings, "environment", "dev"))
    user_email, role = escape(user_email), escape(role)
    return html_page(title, f"<div class='top'><div><strong>{escape(settings.app_name)}</strong> <span class='muted'>| institutional dual-rail OS</span></div><div class='muted'>{env} · {user_email} · {role}</div></div><div class='wrap'><aside class='nav'><a href='/dashboard'>Dashboard</a><a href='/ledger'>Ledger</a><a href='/audit'>Audit</a><a href='/ops'>Ops</a><a href='/tenants'>Tenants</a><a href='/login'>Login</a></aside><main class='main'>{content}</main></div>")


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "NEXUS/0.1"

    def log_message(self, fmt, *args):
        return

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        super().end_headers()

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

    def _oidc_session(self, token):
        global _oidc_verifier, _oidc_config
        from .oidc import OIDCVerifier, IdentityError
        config = (settings.openid_issuer, settings.openid_audience, settings.openid_jwks_url, settings.openid_required_scope)
        if not all(config):
            return None
        try:
            with _runtime_lock:
                if _oidc_verifier is None or _oidc_config != config:
                    _oidc_verifier = OIDCVerifier(*config)
                    _oidc_config = config
                verifier = _oidc_verifier
            claims = verifier.verify(token)
            with db.connect() as conn:
                user = conn.execute("SELECT u.* FROM users u JOIN oidc_identities oi ON oi.user_id=u.user_id JOIN institutions i ON i.institution_id=u.institution_id WHERE oi.issuer=? AND oi.subject=? AND u.status='ACTIVE' AND i.status='ACTIVE'", (claims["iss"], claims["sub"])).fetchone()
            if not user or user["tenant_id"] is not None or user["role"] not in {"Admin", "Operator", "Approver", "Viewer", "Reconciler"}:
                return None
            issued = datetime.fromtimestamp(claims["iat"], timezone.utc).isoformat()
            expires = datetime.fromtimestamp(claims["exp"], timezone.utc).isoformat()
            mapped = SessionClaims("oidc:" + sha256_json(token), user["user_id"], user["role"], user["institution_id"], issued, expires)
            return {"claims": mapped, "user": user, "token": token, "external_identity": True}
        except IdentityError:
            return None

    def _session(self):
        header = self.headers.get("Authorization")
        token = None
        if header and header.startswith("Bearer "):
            token = header.removeprefix("Bearer ").strip()
        else:
            cookie_header = self.headers.get("Cookie", "")
            if cookie_header:
                cookies = SimpleCookie()
                try:
                    cookies.load(cookie_header)
                except CookieError:
                    return None
                if "nexus_token" in cookies:
                    token = cookies["nexus_token"].value
        if not token:
            return None
        if header and header.startswith("Bearer ") and "|" not in token and token.count(".") == 2:
            return self._oidc_session(token)
        if settings.environment not in {"dev", "test"}:
            return None
        claims = parse_session_token(token, settings.session_signing_key)
        if not claims:
            return None
        with db.connect() as conn:
            user = conn.execute("SELECT u.* FROM users u JOIN institutions i ON i.institution_id=u.institution_id WHERE u.user_id=? AND u.status='ACTIVE' AND i.status='ACTIVE'", (claims.user_id,)).fetchone()
            record = conn.execute("SELECT * FROM sessions WHERE session_id=? AND user_id=? AND revoked_at IS NULL", (claims.session_id, claims.user_id)).fetchone()
            if not user or not record or user["institution_id"] != claims.institution_id or user["role"] != claims.role:
                return None
            if not hmac.compare_digest(record["token_hash"], sha256_json(token)):
                return None
            expiry = datetime.fromisoformat(str(record["expires_at"]))
            if not expiry.tzinfo or expiry <= datetime.now(timezone.utc):
                return None
            # Tenant-scoped resource ownership is not implemented. Deny rather than
            # grant institution-wide authority to a tenant principal.
            if user["tenant_id"] is not None:
                return None
            if user["role"] not in {"Admin", "Operator", "Approver", "Viewer", "Reconciler"}:
                return None
            return {"claims": claims, "user": user, "token": token}

    def _authorize(self, session, allowed):
        if session["user"]["role"] not in allowed:
            raise PermissionError("operation not permitted")

    def _institution_payload(self, session, payload):
        if payload.get("institution_id", session["claims"].institution_id) != session["claims"].institution_id:
            raise PermissionError("institution mismatch")
        return session["claims"].institution_id

    def _error(self, exc):
        if isinstance(exc, PermissionError):
            return self._json(403, {"error": "forbidden"})
        if isinstance(exc, LookupError) and not isinstance(exc, KeyError):
            return self._json(404, {"error": "not found"})
        if isinstance(exc, (ValueError, KeyError, TypeError, UnicodeError)):
            return self._json(400, {"error": "invalid request"})
        if isinstance(exc, sqlite3.IntegrityError):
            return self._json(409, {"error": "conflict"})
        traceback.print_exc()
        return self._json(500, {"error": "internal_error"})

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
            initialize_runtime()
            if path == "/readyz":
                if settings.environment not in {"dev", "test"} and not all((settings.openid_issuer, settings.openid_audience, settings.openid_jwks_url)):
                    return self._json(503, {"error": "identity configuration required"})
                with db.connect() as conn:
                    conn.execute("SELECT 1").fetchone()
                return self._json(200, {"ok": True, "environment": settings.environment})
            if path == "/login":
                if not settings.allow_dev_session_login or settings.environment not in {"dev", "test"}:
                    return self._json(503, {"error": "local_login_disabled"})
                return self._html(200, html_page("Login", f"<div class='card'><h1>Login</h1><p class='muted'>Local development login. Enterprise browser sign-in requires separate identity-provider qualification.</p><form method='post' action='/auth/login-ui'><label>Email</label><input name='email' value='{escape(settings.bootstrap_email, quote=True)}'><label>Password</label><input type='password' name='password' value=''><div style='margin-top:12px'><button>Sign in</button></div></form></div>"))
            session = self._session()
            if not session:
                return self._json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
            if path == "/auth/csrf":
                csrf = hmac.new(settings.session_signing_key.encode(), ("csrf:" + session["claims"].session_id).encode(), hashlib.sha256).hexdigest()
                return self._json(200, {"csrf_token": csrf})
            if path == "/dashboard":
                data = svc.dashboard(session["claims"].institution_id)
                body = ["<h1>Dashboard</h1>", f"<div class='card'><div class='tag'>Data provenance</div><p class='muted'>Live API data from the primary application database.</p><p><strong>Environment:</strong> {getattr(settings, 'environment', 'dev')}</p><p><strong>Freshness:</strong> refreshed on request</p><p><strong>Integration status:</strong> simulated</p><p><strong>Synthetic data:</strong> demo seeding only</p></div>", f"<div class='card'><strong>Transfers</strong><h2>{len(data['intents'])}</h2></div>", f"<div class='card'><strong>Approvals</strong><h2>{len(data['approvals'])}</h2></div>", f"<div class='card'><strong>Audit</strong><h2>{len(data['audits'])}</h2></div>", "<div class='card'><table><tr><th>ID</th><th>Status</th><th>Amount</th><th>Currency</th><th>Updated</th></tr>"]
                for i in data['intents']:
                    i = safe_row(i)
                    body.append(f"<tr><td><a href='/transfer-intents/{i['transfer_intent_id']}'>{i['transfer_intent_id'][:8]}</a></td><td>{i['state']}</td><td>{i['amount_minor']}</td><td>{i['currency']}</td><td>{i['updated_at']}</td></tr>")
                body.append("</table></div>")
                return self._html(200, layout("Dashboard", session["user"]["email"], session["user"]["role"], ''.join(body)))
            if path == "/ledger":
                with db.connect() as conn:
                    accounts = conn.execute("SELECT * FROM accounts WHERE institution_id=?", (session["claims"].institution_id,)).fetchall()
                body = ["<h1>Ledger</h1><div class='card'><table><tr><th>Account</th><th>Name</th><th>Currency</th><th>Bucket</th><th>Status</th></tr>"]
                for a in accounts:
                    a = safe_row(a)
                    body.append(f"<tr><td>{a['account_id'][:8]}</td><td>{a['name']}</td><td>{a['currency']}</td><td>{a['bucket_kind']}</td><td>{a['status']}</td></tr>")
                body.append("</table></div>")
                return self._html(200, layout("Ledger", session["user"]["email"], session["user"]["role"], ''.join(body)))
            if path == "/audit":
                with db.connect() as conn:
                    audits = conn.execute("SELECT * FROM audit_events WHERE institution_id=? ORDER BY created_at DESC LIMIT 200", (session["claims"].institution_id,)).fetchall()
                body = ["<h1>Audit</h1><div class='card'><table><tr><th>Time</th><th>Type</th><th>Entity</th><th>Event</th><th>Correlation</th></tr>"]
                for a in audits:
                    a = safe_row(a)
                    body.append(f"<tr><td>{a['created_at']}</td><td>{a['entity_type']}</td><td>{a['entity_id'][:8]}</td><td>{a['event_type']}</td><td>{a['correlation_id']}</td></tr>")
                body.append("</table></div>")
                return self._html(200, layout("Audit", session["user"]["email"], session["user"]["role"], ''.join(body)))
            if path == "/ops":
                with db.connect() as conn:
                    provider_count = conn.execute("SELECT COUNT(*) AS n FROM provider_executions pe JOIN transfer_intents ti ON ti.transfer_intent_id=pe.transfer_intent_id WHERE ti.institution_id=?", (session["claims"].institution_id,)).fetchone()["n"]
                    exceptions = conn.execute("SELECT COUNT(*) AS n FROM reconciliation_records r JOIN transfer_intents ti ON ti.transfer_intent_id=r.transfer_intent_id WHERE ti.institution_id=? AND match_status<>'MATCHED'", (session["claims"].institution_id,)).fetchone()["n"]
                    cases = conn.execute("SELECT COUNT(*) AS n FROM compliance_cases cc JOIN transfer_intents ti ON ti.transfer_intent_id=cc.transfer_intent_id WHERE ti.institution_id=? AND cc.status='OPEN'", (session["claims"].institution_id,)).fetchone()["n"]
                body = f"<h1>Operations</h1><div class='card'><h2>Health</h2><p>API healthy</p><p class='muted'>Environment: {getattr(settings, 'environment', 'dev')}</p></div><div class='card'><h2>Provider status</h2><p>{provider_count} executions recorded</p></div><div class='card'><h2>Blockchain status</h2><p class='muted'>Deterministic adapter only until a production integration is authorized</p></div><div class='card'><h2>Compliance review cases</h2><p>{cases} open cases</p></div><div class='card'><h2>Reconciliation exceptions</h2><p>{exceptions} recorded exceptions</p></div><div class='card'><h2>Security incidents and audit evidence</h2><p class='muted'>Audit trail available; archival qualification and evidence export remain gated</p></div><div class='card'><h2>Recovery actions</h2><p class='muted'>Rollback task definitions, pause consumers, and restore from backup or PITR if needed</p></div>"
                return self._html(200, layout("Ops", session["user"]["email"], session["user"]["role"], body))
            if path == "/tenants":
                with db.connect() as conn:
                    tenants = conn.execute("SELECT * FROM tenants WHERE institution_id=? ORDER BY name", (session["claims"].institution_id,)).fetchall()
                body = ["<h1>Tenants</h1><div class='card'><table><tr><th>ID</th><th>Name</th><th>Status</th></tr>"]
                for t in tenants:
                    t = safe_row(t)
                    body.append(f"<tr><td>{t['tenant_id'][:8]}</td><td>{t['name']}</td><td>{t['status']}</td></tr>")
                body.append("</table></div>")
                return self._html(200, layout("Tenants", session["user"]["email"], session["user"]["role"], ''.join(body)))
            if path.startswith("/transfer-intents/") and path.endswith("/workflow"):
                transfer_id = path.split("/")[2]
                with db.connect() as conn:
                    intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=? AND institution_id=?", (transfer_id, session["claims"].institution_id)).fetchone()
                    if not intent:
                        return self._json(404, {"error": "not found"})
                    approvals = conn.execute("SELECT * FROM approvals WHERE transfer_intent_id=? ORDER BY signed_at", (transfer_id,)).fetchall()
                    reservations = conn.execute("SELECT * FROM reservations WHERE transfer_intent_id=? ORDER BY reservation_id", (transfer_id,)).fetchall()
                    commands = conn.execute("SELECT * FROM provider_commands WHERE transfer_intent_id=? ORDER BY attempt_no", (transfer_id,)).fetchall()
                    executions = conn.execute("SELECT * FROM provider_executions WHERE transfer_intent_id=? ORDER BY attempt_no", (transfer_id,)).fetchall()
                    receipts = conn.execute("SELECT * FROM provider_receipts WHERE provider_execution_id IN (SELECT provider_execution_id FROM provider_executions WHERE transfer_intent_id=?) ORDER BY received_at", (transfer_id,)).fetchall()
                    audit = conn.execute("SELECT * FROM audit_events WHERE entity_id=? ORDER BY created_at", (transfer_id,)).fetchall()
                    policy = conn.execute("SELECT * FROM policy_snapshots WHERE transfer_intent_id=? ORDER BY created_at DESC LIMIT 1", (transfer_id,)).fetchone()
                    quotes = conn.execute("SELECT * FROM routing_quotes WHERE transfer_intent_id=? ORDER BY created_at DESC", (transfer_id,)).fetchall()
                    compliance = conn.execute("SELECT * FROM compliance_cases WHERE transfer_intent_id=? ORDER BY compliance_case_id", (transfer_id,)).fetchall()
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
                    intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=? AND institution_id=?", (transfer_id, session["claims"].institution_id)).fetchone()
                    audit = conn.execute("SELECT * FROM audit_events WHERE entity_id=? ORDER BY created_at DESC", (transfer_id,)).fetchall()
                if not intent:
                    return self._json(404, {"error": "not found"})
                intent = safe_row(intent)
                transfer_id = escape(transfer_id, quote=True)
                body = [f"<div class='card'><h1>Transfer {transfer_id[:8]}</h1><p class='muted'>State: <strong>{intent['state']}</strong></p><p>Source {intent['source_account_id']} → Destination {intent['destination_account_id']}</p><p>Amount minor units: {intent['amount_minor']} {intent['currency']}</p></div>", "<div class='card'><h2>Audit trail</h2>"]
                for a in audit:
                    a = safe_row(a)
                    body.append(f"<div style='margin-bottom:12px'><div><strong>{a['event_type']}</strong> · {a['created_at']}</div><div class='muted'>Actor {a['actor_user_id'] or 'system'} · correlation {a['correlation_id']}</div></div>")
                body.append("</div>")
                return self._html(200, layout("Transfer", session["user"]["email"], session["user"]["role"], ''.join(body)))
            return self._json(404, {"error": "not found"})
        except Exception as exc:
            return self._error(exc)

    def do_POST(self):
        try:
            initialize_runtime()
            path = urlparse(self.path).path
            if self.headers.get("Transfer-Encoding"):
                return self._json(400, {"error": "unsupported transfer encoding"})
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > settings.max_request_bytes:
                return self._json(413, {"error": "request too large"})
            raw = self.rfile.read(length) if length else b""
            session = self._session()
            if path in {"/auth/login", "/auth/login-ui"} and (not settings.allow_dev_session_login or settings.environment not in {"dev", "test"}):
                return self._json(403, {"error": "development login disabled"})
            if path == "/auth/login":
                payload = json.loads(raw or b"{}")
                result = svc.login(payload.get("email", ""), payload.get("password", ""))
                return self._json(200, result) if result else self._json(401, {"error": "invalid credentials"})
            if path == "/auth/login-ui":
                origin = self.headers.get("Origin")
                if origin and urlparse(origin).netloc != self.headers.get("Host"):
                    raise PermissionError("cross-origin login denied")
                fields = parse_qs(raw.decode())
                result = svc.login(fields.get("email", [""])[0], fields.get("password", [""])[0])
                if not result:
                    return self._html(401, html_page("Login", "<div class='card'><p>Invalid credentials</p></div>"))
                self.send_response(303)
                self.send_header("Location", "/dashboard")
                self.send_header("Set-Cookie", f"nexus_token={result['token']}; Path=/; HttpOnly; SameSite=Strict" + ("; Secure" if settings.secure_cookies else ""))
                self.end_headers()
                return
            if not session:
                return self._json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
            if not self.headers.get("Authorization", "").startswith("Bearer "):
                # Cookie clients must obtain the session-bound CSRF value from
                # GET /auth/csrf; cross-origin pages cannot read that response.
                expected = hmac.new(settings.session_signing_key.encode(), ("csrf:" + session["claims"].session_id).encode(), hashlib.sha256).hexdigest()
                if not hmac.compare_digest(self.headers.get("X-CSRF-Token", ""), expected):
                    raise PermissionError("CSRF token required")
                origin = self.headers.get("Origin")
                if origin and urlparse(origin).netloc != self.headers.get("Host"):
                    raise PermissionError("cross-origin mutation denied")
            if path == "/auth/logout":
                if session.get("external_identity"):
                    return self._json(403, {"error": "revoke external token through the identity provider or disable the mapped user"})
                with db.transaction() as conn:
                    conn.execute("UPDATE sessions SET revoked_at=? WHERE session_id=?", (datetime.now(timezone.utc).isoformat(), session["claims"].session_id))
                return self._json(200, {"revoked": True})
            if path in {"/controls/execution", "/controls/limits/propose", "/controls/limits/approve"}:
                from .controls import InstitutionControls
                controls = InstitutionControls(svc)
                payload = json.loads(raw or b"{}")
                institution_id = self._institution_payload(session, payload)
                actor_id = session["claims"].user_id
                correlation = session["claims"].session_id
                if path == "/controls/execution":
                    return self._json(200, controls.set_paused(institution_id, actor_id, payload["paused"], payload["reason"], correlation))
                if path == "/controls/limits/propose":
                    return self._json(200, controls.propose_limits(institution_id, actor_id, payload["currency"], payload["max_transfer_minor"], payload["daily_limit_minor"], payload["reason"], correlation))
                return self._json(200, controls.approve_limits(institution_id, actor_id, payload["proposal_id"], correlation))
            if path == "/bootstrap":
                if settings.environment not in {"dev", "test"}:
                    raise PermissionError("demo bootstrap disabled")
                if session["user"]["role"] not in {Role.ADMIN.value}:
                    return self._json(403, {"error": "forbidden"})
                return self._json(200, svc.seed_demo())
            if path == "/institutions":
                # Institution provisioning is a separate control-plane operation.
                return self._json(403, {"error": "use authorized provisioning CLI"})
            if path == "/tenants":
                if session["user"]["role"] not in {Role.ADMIN.value}:
                    return self._json(403, {"error": "forbidden"})
                payload = json.loads(raw or b"{}")
                return self._json(200, {"tenant_id": svc.create_tenant(self._institution_payload(session, payload), payload["name"], payload.get("status", "ACTIVE"))})
            if path == "/accounts":
                self._authorize(session, {"Admin"})
                payload = json.loads(raw or b"{}")
                return self._json(200, {"account_id": svc.create_account(self._institution_payload(session, payload), payload["name"], payload["currency"], payload.get("bucket_kind", "cash"))})
            if path == "/users":
                if session["user"]["role"] not in {Role.ADMIN.value}:
                    return self._json(403, {"error": "forbidden"})
                payload = json.loads(raw or b"{}")
                return self._json(200, {"user_id": svc.create_user(self._institution_payload(session, payload), payload["email"], payload["role"], payload["password"] )})
            if path == "/transfer-intents":
                self._authorize(session, {"Admin", "Operator"})
                payload = json.loads(raw or b"{}")
                idem = self.headers.get("Idempotency-Key", payload.get("idempotency_key", "")) or ""
                return self._json(200, svc.create_transfer_intent(self._institution_payload(session, payload), session["claims"].user_id, payload, idem, correlation_id=idem or payload.get("idempotency_key", "")))
            if path.startswith("/transfer-intents/") and path.endswith("/evaluate"):
                self._authorize(session, {"Admin", "Operator"})
                transfer_id = path.split("/")[2]
                return self._json(200, svc.evaluate_policy_and_compliance(session["claims"].institution_id, transfer_id, session["claims"].user_id, correlation_id=transfer_id))
            if path.startswith("/transfer-intents/") and path.endswith("/approval-envelope"):
                self._authorize(session, {"Admin", "Approver"})
                transfer_id = path.split("/")[2]
                payload = json.loads(raw or b"{}")
                with db.connect() as conn:
                    owner = conn.execute("SELECT transfer_intent_id FROM transfer_intents WHERE transfer_intent_id=? AND institution_id=?", (transfer_id, session["claims"].institution_id)).fetchone()
                if not owner:
                    raise LookupError("intent not found")
                return self._json(200, svc.build_approval_envelope(session["claims"].institution_id, transfer_id, payload["policy_snapshot_id"], session["claims"].user_id, ApprovalDecision(payload["decision"]).value, payload["reason"]))
            if path.startswith("/transfer-intents/") and path.endswith("/approve"):
                self._authorize(session, {"Admin", "Approver"})
                transfer_id = path.split("/")[2]
                payload = json.loads(raw or b"{}")
                return self._json(200, svc.approve(session["claims"].institution_id, transfer_id, session["claims"].user_id, ApprovalDecision(payload["decision"]), payload["reason"], payload["policy_snapshot_id"], correlation_id=transfer_id, approval_digest=payload.get("approval_digest"), approval_expires_at=payload.get("approval_expires_at")))
            if path.startswith("/transfer-intents/") and path.endswith("/route"):
                self._authorize(session, {"Admin", "Operator"})
                transfer_id = path.split("/")[2]
                return self._json(200, svc.route_transfer(session["claims"].institution_id, transfer_id, session["claims"].user_id, correlation_id=transfer_id))
            if path.startswith("/transfer-intents/") and path.endswith("/cancel"):
                self._authorize(session, {"Admin", "Operator"})
                transfer_id = path.split("/")[2]
                payload = json.loads(raw or b"{}")
                return self._json(200, svc.cancel_intent(session["claims"].institution_id, transfer_id, session["claims"].user_id, correlation_id=transfer_id, reason=payload.get("reason", "operator cancel")))
            if path.startswith("/transfer-intents/") and path.endswith("/reserve"):
                self._authorize(session, {"Admin", "Operator"})
                transfer_id = path.split("/")[2]
                return self._json(200, svc.reserve_funds(session["claims"].institution_id, transfer_id, session["claims"].user_id, correlation_id=transfer_id))
            if path.startswith("/transfer-intents/") and path.endswith("/execute"):
                self._authorize(session, {"Admin", "Operator"})
                transfer_id = path.split("/")[2]
                qs = parse_qs(urlparse(self.path).query)
                duplicate_mode = qs.get("duplicate_mode", ["false"])[0].lower() == "true"
                delay_mode = qs.get("delay_mode", ["false"])[0].lower() == "true"
                return self._json(200, svc.execute(session["claims"].institution_id, transfer_id, session["claims"].user_id, correlation_id=transfer_id, duplicate_mode=duplicate_mode, delay_mode=delay_mode))
            if path.startswith("/provider-executions/") and path.endswith("/receipts"):
                self._authorize(session, {"Admin"})
                if settings.environment not in {"dev", "test"}:
                    raise PermissionError("simulated receipt ingestion disabled")
                provider_execution_id = path.split("/")[2]
                payload = json.loads(raw or b"{}")
                return self._json(200, svc.ingest_receipt(session["claims"].institution_id, provider_execution_id, payload.get("event_type", "ack"), payload, session["claims"].user_id, correlation_id=provider_execution_id))
            if path == "/reconciliation/run":
                self._authorize(session, {"Admin", "Reconciler"})
                return self._json(200, svc.reconcile(session["claims"].institution_id, session["claims"].user_id, correlation_id=session["claims"].session_id))
            return self._json(404, {"error": "not found"})
        except Exception as exc:
            return self._error(exc)


def serve(host: str = "127.0.0.1", port: int = 8000):
    server = ThreadingHTTPServer((host, port), RequestHandler)
    server.serve_forever()
