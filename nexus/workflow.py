"""Financial orchestration with durable command identity and explicit settlement evidence.

Only the simulated adapter is shipped. A network acknowledgement is never settlement.
External calls execute outside DB transactions; ambiguous commands are never resubmitted.
"""

from __future__ import annotations

import hmac
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .adapters import DeterministicTestAdapter
from .compliance import ComplianceEngine
from .domain import ApprovalDecision, ComplianceDecision, TransferState
from .ledger import Ledger
from .policy import PolicyEngine
from .controls import assert_not_paused, assert_limits, risk_policy
from .utils import canonical_json, sha256_json, sign_payload, utc_now, redact_sensitive

OPERATE = {"Admin", "Operator"}
APPROVE = {"Admin", "Approver"}
RECONCILE = {"Admin", "Reconciler"}
PRE_APPROVAL = {"RECEIVED", "VALIDATED", "REVIEW_REQUIRED"}
MATERIAL_FIELDS = (
    "institution_id",
    "source_account_id",
    "destination_account_id",
    "amount_minor",
    "currency",
    "memo",
    "provider_hint",
    "request_hash",
)


def future(minutes=15):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def unexpired(value):
    try:
        dt = datetime.fromisoformat(value)
        return dt.tzinfo is not None and dt > datetime.now(timezone.utc)
    except (TypeError, ValueError):
        return False


class WorkflowService:
    def __init__(self, db, settings):
        settings.validate_runtime()
        self.db, self.settings = db, settings
        self.ledger = Ledger(db)
        self.policy, self.compliance = PolicyEngine(), ComplianceEngine()
        self.adapter = DeterministicTestAdapter()

    def _actor(self, conn, institution_id, user_id, roles):
        user = conn.execute(
            "SELECT * FROM users WHERE user_id=? AND institution_id=? AND status='ACTIVE'",
            (user_id, institution_id),
        ).fetchone()
        institution = conn.execute(
            "SELECT status FROM institutions WHERE institution_id=?", (institution_id,)
        ).fetchone()
        if (
            not user
            or not institution
            or institution["status"] != "ACTIVE"
            or user["role"] not in roles
            or user["tenant_id"]
        ):
            raise PermissionError(
                "principal is not authorized for this institution and action"
            )
        return user

    def _intent(self, conn, institution_id, transfer_id):
        row = conn.execute(
            "SELECT * FROM transfer_intents WHERE transfer_intent_id=? AND institution_id=?",
            (transfer_id, institution_id),
        ).fetchone()
        if not row:
            raise LookupError("intent not found")
        return row

    @staticmethod
    def _material(intent):
        return {key: intent[key] for key in MATERIAL_FIELDS}

    def _accounts(self, conn, intent):
        rows = []
        for field in ("source_account_id", "destination_account_id"):
            row = conn.execute(
                "SELECT * FROM accounts WHERE account_id=? AND institution_id=? AND currency=? AND status='ACTIVE' AND bucket_kind='cash'",
                (intent[field], intent["institution_id"], intent["currency"]),
            ).fetchone()
            if not row:
                raise ValueError("account ownership, currency, status or kind mismatch")
            rows.append(row)
        if intent["source_account_id"] == intent["destination_account_id"]:
            raise ValueError("source and destination must differ")
        return rows

    def _snapshot(self, conn, intent, snapshot_id=None):
        latest = conn.execute(
            "SELECT * FROM policy_snapshots WHERE transfer_intent_id=? ORDER BY created_at DESC LIMIT 1",
            (intent["transfer_intent_id"],),
        ).fetchone()
        if not latest or (
            snapshot_id is not None and snapshot_id != latest["policy_snapshot_id"]
        ):
            raise ValueError("current policy snapshot required")
        if latest["policy_version"] != self.policy.version:
            raise ValueError("policy version changed; re-evaluation required")
        if latest["decision"] == "BLOCK" or not unexpired(latest["expires_at"]):
            raise ValueError("policy is blocked or expired")
        old = json.loads(latest["inputs_json"])
        limits = risk_policy(conn, intent["institution_id"], intent["currency"])
        if old.get("_limits_version") != (limits["version"] if limits else None):
            raise ValueError("institution limits changed; re-evaluation required")
        assert_limits(conn, intent)
        if self._material(old) != self._material(intent):
            raise ValueError("material inputs changed; re-evaluation required")
        return latest

    def _authorized_payment(self, conn, intent):
        self._accounts(conn, intent)
        snapshot = self._snapshot(conn, intent)
        approval = conn.execute(
            "SELECT * FROM approvals WHERE transfer_intent_id=? AND policy_snapshot_id=? AND decision='APPROVE' ORDER BY signed_at DESC LIMIT 1",
            (intent["transfer_intent_id"], snapshot["policy_snapshot_id"]),
        ).fetchone()
        if not approval or not unexpired(approval["expires_at"]):
            raise ValueError("unexpired independent approval required")
        self._actor(
            conn, intent["institution_id"], approval["approver_user_id"], APPROVE
        )
        if approval["approver_user_id"] == intent["requestor_user_id"]:
            raise PermissionError("self approval forbidden")
        return snapshot

    def create_institution(
        self, name, default_currency, jurisdiction, custody_mode=False
    ):
        if (
            not name
            or not isinstance(default_currency, str)
            or len(default_currency) != 3
            or not default_currency.isupper()
        ):
            raise ValueError("institution name and uppercase currency required")
        if custody_mode:
            raise ValueError("custody is not implemented")
        institution_id = str(uuid4())
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO institutions (institution_id,name,default_currency,jurisdiction,status,custody_mode,signing_mode,legal_entity_id) VALUES (?,?,?,?,?,?,?,?)",
                (
                    institution_id,
                    name,
                    default_currency,
                    jurisdiction,
                    "ACTIVE",
                    0,
                    "non-custodial",
                    None,
                ),
            )
        return institution_id

    def create_user(self, institution_id, email, role, password, tenant_id=None):
        from .security import new_salt, password_hash

        if (
            role not in {"Admin", "Operator", "Approver", "Viewer", "Reconciler"}
            or not email
            or "@" not in email
            or len(password) < 8
        ):
            raise ValueError(
                "valid role, email and password of at least 8 characters required"
            )
        user_id, salt = str(uuid4()), new_salt()
        with self.db.transaction() as conn:
            if (
                tenant_id
                and not conn.execute(
                    "SELECT tenant_id FROM tenants WHERE tenant_id=? AND institution_id=?",
                    (tenant_id, institution_id),
                ).fetchone()
            ):
                raise ValueError("tenant does not belong to institution")
            conn.execute(
                "INSERT INTO users (user_id,institution_id,tenant_id,email,role,password_salt,password_hash,status) VALUES (?,?,?,?,?,?,?,?)",
                (
                    user_id,
                    institution_id,
                    tenant_id,
                    email.lower(),
                    role,
                    salt,
                    password_hash(password, salt),
                    "ACTIVE",
                ),
            )
        return user_id

    def create_tenant(self, institution_id, name, status="ACTIVE"):
        if not name or status not in {"ACTIVE", "SUSPENDED"}:
            raise ValueError("invalid tenant")
        tenant_id = str(uuid4())
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO tenants (tenant_id,institution_id,name,status,created_at) VALUES (?,?,?,?,?)",
                (tenant_id, institution_id, name, status, utc_now()),
            )
        return tenant_id

    def create_account(self, institution_id, name, currency, bucket_kind="cash"):
        if (
            not name
            or bucket_kind not in {"cash", "reserved", "equity"}
            or not isinstance(currency, str)
            or len(currency) != 3
            or not currency.isupper()
        ):
            raise ValueError("invalid account")
        account_id = str(uuid4())
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO accounts (account_id,institution_id,name,currency,bucket_kind,status) VALUES (?,?,?,?,?,?)",
                (account_id, institution_id, name, currency, bucket_kind, "ACTIVE"),
            )
        return account_id

    def seed_demo(self):
        if self.settings.environment not in {"dev", "test"}:
            raise PermissionError(
                "synthetic bootstrap is restricted to development/test"
            )
        with self.db.connect() as conn:
            if conn.execute(
                "SELECT user_id FROM users WHERE lower(email)=lower(?)",
                (self.settings.bootstrap_email,),
            ).fetchone():
                raise ValueError("bootstrap already completed")
        inst = self.create_institution("NEXUS Demo Bank", "USD", "US")
        operator = self.create_user(
            inst,
            self.settings.bootstrap_email,
            self.settings.bootstrap_role,
            self.settings.bootstrap_password,
        )
        approver = self.create_user(
            inst, "approver@nexus.local", "Approver", "demo-password"
        )
        source = self.create_account(inst, "Treasury USD", "USD")
        destination = self.create_account(inst, "Beneficiary USD", "USD")
        reserved = self.create_account(inst, "Treasury USD Reserved", "USD", "reserved")
        equity = self.create_account(inst, "Synthetic opening equity", "USD", "equity")
        with self.db.transaction() as conn:
            self.ledger.post_batch(
                conn,
                inst,
                str(uuid4()),
                [
                    dict(
                        account_id=source,
                        direction="credit",
                        amount_minor=100000000,
                        currency="USD",
                    ),
                    dict(
                        account_id=equity,
                        direction="debit",
                        amount_minor=100000000,
                        currency="USD",
                    ),
                ],
                "seed",
                "bootstrap",
            )
        return dict(
            institution_id=inst,
            operator_id=operator,
            approver_id=approver,
            source_account_id=source,
            destination_account_id=destination,
            reserved_account_id=reserved,
        )

    def login(self, email, password):
        from .security import password_hash, new_session_token

        if (
            not self.settings.allow_dev_session_login
            or self.settings.environment not in {"dev", "test"}
        ):
            return None
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT u.* FROM users u JOIN institutions i ON i.institution_id=u.institution_id WHERE lower(u.email)=lower(?) AND u.status='ACTIVE' AND i.status='ACTIVE'",
                (email,),
            ).fetchall()
        # Email alone cannot disambiguate institution-local accounts. Never choose first.
        if len(rows) != 1 or rows[0]["tenant_id"]:
            return None
        row = rows[0]
        if not hmac.compare_digest(
            password_hash(password, row["password_salt"]), row["password_hash"]
        ):
            return None
        claims = dict(
            session_id=str(uuid4()),
            user_id=row["user_id"],
            role=row["role"],
            institution_id=row["institution_id"],
            issued_at=utc_now(),
            expires_at=future(480),
        )
        token = new_session_token(claims, self.settings.session_signing_key)
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO sessions (session_id,user_id,token_hash,expires_at,created_at,revoked_at) VALUES (?,?,?,?,?,?)",
                (
                    claims["session_id"],
                    row["user_id"],
                    sha256_json(token),
                    claims["expires_at"],
                    utc_now(),
                    None,
                ),
            )
        return dict(
            token=token, **{k: v for k, v in claims.items() if k != "session_id"}
        )

    def _store_audit(
        self,
        conn,
        institution_id,
        actor_user_id,
        entity_type,
        entity_id,
        event_type,
        correlation_id,
        causation_id,
        before_json,
        after_json,
    ):
        # Redact structured values before they enter durable evidence.
        def clean(value):
            return (
                canonical_json(redact_sensitive(json.loads(value))) if value else None
            )

        conn.execute(
            "INSERT INTO audit_events (audit_event_id,institution_id,actor_user_id,entity_type,entity_id,event_type,correlation_id,causation_id,before_json,after_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                str(uuid4()),
                institution_id,
                actor_user_id,
                entity_type,
                entity_id,
                event_type,
                correlation_id,
                causation_id,
                clean(before_json),
                clean(after_json),
                utc_now(),
            ),
        )

    def _mark_transfer_state(self, conn, transfer_id, state):
        conn.execute(
            "UPDATE transfer_intents SET state=?,updated_at=? WHERE transfer_intent_id=?",
            (
                state.value if isinstance(state, TransferState) else state,
                utc_now(),
                transfer_id,
            ),
        )

    def _record_outbox(self, conn, topic, aggregate_type, aggregate_id, payload):
        transfer_id = payload.get("transfer_intent_id")
        intent = conn.execute("SELECT institution_id FROM transfer_intents WHERE transfer_intent_id=?", (transfer_id,)).fetchone()
        if not intent:
            raise ValueError("institution-owned transfer required for event")
        conn.execute(
            "INSERT INTO outbox_messages (message_id,topic,aggregate_type,aggregate_id,payload_json,available_at,published_at) VALUES (?,?,?,?,?,?,?)",
            (
                str(uuid4()),
                topic,
                aggregate_type,
                aggregate_id,
                canonical_json({"schema_version": 1, "institution_id": intent["institution_id"], "data": redact_sensitive(payload)}),
                utc_now(),
                None,
            ),
        )

    def get_intent_state(self, transfer_intent_id):
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT state FROM transfer_intents WHERE transfer_intent_id=?",
                (transfer_intent_id,),
            ).fetchone()
            if not row:
                raise LookupError("intent not found")
            return row["state"]

    def create_transfer_intent(
        self,
        institution_id,
        requestor_user_id,
        payload,
        idempotency_key,
        correlation_id,
    ):
        allowed_fields = {
            "institution_id",
            "source_account_id",
            "destination_account_id",
            "amount_minor",
            "currency",
            "memo",
            "provider_hint",
            "idempotency_key",
        }
        if set(payload) - allowed_fields:
            raise ValueError("unsupported transfer fields")
        currency = payload.get("currency")
        if (
            not isinstance(currency, str)
            or len(currency) != 3
            or not currency.isascii()
            or not currency.isalpha()
            or not currency.isupper()
        ):
            raise ValueError("uppercase three-letter currency required")
        amount = payload.get("amount_minor")
        if type(amount) is not int or not 0 < amount <= 2**63 - 1:
            raise ValueError("amount_minor must be a positive signed-64-bit integer")
        if (
            not isinstance(idempotency_key, str)
            or not idempotency_key.strip()
            or len(idempotency_key) > 200
        ):
            raise ValueError("nonempty idempotency key required (max 200 characters)")
        if payload.get("institution_id", institution_id) != institution_id:
            raise PermissionError("institution mismatch")
        normalized = dict(
            institution_id=institution_id,
            source_account_id=payload["source_account_id"],
            destination_account_id=payload["destination_account_id"],
            amount_minor=amount,
            currency=payload["currency"],
            memo=payload.get("memo", ""),
            provider_hint=payload.get("provider_hint", "deterministic-test"),
        )
        if not isinstance(normalized["memo"], str) or len(normalized["memo"]) > 2000:
            raise ValueError("memo must be text, at most 2000 characters")
        if normalized["provider_hint"] != self.adapter.capabilities.name:
            raise ValueError("provider is not configured and verified")
        digest = sha256_json(normalized)
        with self.db.transaction() as conn:
            self._actor(conn, institution_id, requestor_user_id, OPERATE)
            existing = conn.execute(
                "SELECT * FROM transfer_intents WHERE institution_id=? AND idempotency_key=?",
                (institution_id, idempotency_key),
            ).fetchone()
            if existing:
                if (
                    existing["request_hash"] != digest
                    or existing["requestor_user_id"] != requestor_user_id
                ):
                    raise ValueError("idempotency conflict")
                return dict(existing)
            self._accounts(conn, normalized)
            transfer_id = str(uuid4())
            now = utc_now()
            conn.execute(
                "INSERT INTO transfer_intents (transfer_intent_id,institution_id,source_account_id,destination_account_id,amount_minor,currency,memo,provider_hint,idempotency_key,request_hash,requestor_user_id,state,risk_flags_json,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    transfer_id,
                    institution_id,
                    normalized["source_account_id"],
                    normalized["destination_account_id"],
                    amount,
                    normalized["currency"],
                    normalized["memo"],
                    normalized["provider_hint"],
                    idempotency_key,
                    digest,
                    requestor_user_id,
                    "RECEIVED",
                    "[]",
                    now,
                    now,
                ),
            )
            self._store_audit(
                conn,
                institution_id,
                requestor_user_id,
                "transfer_intent",
                transfer_id,
                "CREATE",
                correlation_id,
                None,
                None,
                canonical_json(normalized),
            )
            return dict(self._intent(conn, institution_id, transfer_id))

    def evaluate_policy_and_compliance(
        self, institution_id, transfer_intent_id, actor_user_id, correlation_id
    ):
        with self.db.transaction() as conn:
            self._actor(conn, institution_id, actor_user_id, OPERATE)
            intent = self._intent(conn, institution_id, transfer_intent_id)
            if intent["state"] not in PRE_APPROVAL | {"APPROVED"}:
                raise ValueError(
                    "cannot re-evaluate submitted, reserved or final intent"
                )
            source, destination = self._accounts(conn, intent)
            policy = self.policy.evaluate(intent, source, destination)
            limits = risk_policy(conn, institution_id, intent["currency"])
            snapshot_inputs = {**dict(intent), "_limits_version": limits["version"] if limits else None}
            compliance = self.compliance.assess(conn, intent)
            decision = policy.decision
            reasons = list(policy.reasons)
            if limits and intent["amount_minor"] > limits["max_transfer_minor"]:
                decision = ComplianceDecision.BLOCK
                reasons.append("institution transfer limit exceeded")
            if compliance.decision == ComplianceDecision.BLOCK:
                decision = ComplianceDecision.BLOCK
                reasons.append("compliance_block")
            elif (
                compliance.decision == ComplianceDecision.REVIEW
                and decision == ComplianceDecision.CLEAR
            ):
                decision = ComplianceDecision.REVIEW
                reasons.append("compliance_review")
            if self.settings.environment not in {"dev", "test"}:
                decision = ComplianceDecision.BLOCK
                reasons.append("verified compliance provider not configured")
            snapshot_id = str(uuid4())
            expires = future()
            conn.execute(
                "INSERT INTO policy_snapshots (policy_snapshot_id,transfer_intent_id,policy_version,inputs_json,decision,reasons_json,approving_principals_json,expires_at,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    snapshot_id,
                    transfer_intent_id,
                    policy.version,
                    canonical_json(snapshot_inputs),
                    decision.value,
                    canonical_json(reasons),
                    canonical_json([actor_user_id]),
                    expires,
                    utc_now(),
                ),
            )
            state = (
                "REVIEW_REQUIRED"
                if decision == ComplianceDecision.REVIEW
                else (
                    "REJECTED" if decision == ComplianceDecision.BLOCK else "VALIDATED"
                )
            )
            self._mark_transfer_state(conn, transfer_intent_id, state)
            if decision == ComplianceDecision.REVIEW:
                conn.execute(
                    "INSERT INTO compliance_cases (compliance_case_id,transfer_intent_id,type,severity,status,owner_queue,decision,evidence_refs_json) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        str(uuid4()),
                        transfer_intent_id,
                        "REVIEW",
                        "MEDIUM",
                        "OPEN",
                        "approvals",
                        None,
                        "[]",
                    ),
                )
            self._store_audit(
                conn,
                institution_id,
                actor_user_id,
                "transfer_intent",
                transfer_intent_id,
                "POLICY_EVALUATED",
                correlation_id,
                snapshot_id,
                None,
                canonical_json({"decision": decision.value, "reasons": reasons}),
            )
            return dict(
                policy_snapshot_id=snapshot_id,
                decision=decision.value,
                reasons=reasons,
                required_checks=policy.required_checks,
                expires_at=expires,
                approving_principals=[actor_user_id],
                policy_version=policy.version,
            )

    def build_approval_envelope(
        self,
        institution_id,
        transfer_intent_id,
        policy_snapshot_id,
        approver_user_id,
        decision,
        reason,
        *,
        expires_at=None,
    ):
        with self.db.connect() as conn:
            self._actor(conn, institution_id, approver_user_id, APPROVE)
            intent = self._intent(conn, institution_id, transfer_intent_id)
            self._snapshot(conn, intent, policy_snapshot_id)
            if intent["requestor_user_id"] == approver_user_id:
                raise PermissionError("self approval forbidden")
            return self._envelope(
                intent,
                policy_snapshot_id,
                approver_user_id,
                decision,
                reason,
                expires_at or future(5),
            )

    def _envelope(self, intent, snapshot_id, approver, decision, reason, expires):
        payload = dict(
            institution_id=intent["institution_id"],
            transfer_intent_id=intent["transfer_intent_id"],
            policy_snapshot_id=snapshot_id,
            approver_user_id=approver,
            decision=decision,
            reason=reason,
            expires_at=expires,
            intent_digest=sha256_json(self._material(intent)),
        )
        payload["approval_digest"] = sign_payload(
            canonical_json(payload), self.settings.session_signing_key
        )
        return payload

    def approve(
        self,
        institution_id,
        transfer_intent_id,
        approver_user_id,
        decision,
        reason,
        policy_snapshot_id,
        correlation_id,
        approval_digest=None,
        approval_expires_at=None,
    ):
        with self.db.transaction() as conn:
            self._actor(conn, institution_id, approver_user_id, APPROVE)
            intent = self._intent(conn, institution_id, transfer_intent_id)
            if intent["requestor_user_id"] == approver_user_id:
                raise PermissionError("self approval forbidden")
            if intent["state"] not in {"VALIDATED", "REVIEW_REQUIRED"}:
                raise ValueError("intent not awaiting approval")
            snapshot = self._snapshot(conn, intent, policy_snapshot_id)
            if not approval_digest or not unexpired(approval_expires_at):
                raise ValueError("unexpired signed approval envelope required")
            if datetime.fromisoformat(approval_expires_at) > min(
                datetime.fromisoformat(snapshot["expires_at"]),
                datetime.now(timezone.utc) + timedelta(minutes=5, seconds=2),
            ):
                raise ValueError("approval validity exceeds policy or maximum lifetime")
            expected = self._envelope(
                intent,
                policy_snapshot_id,
                approver_user_id,
                decision.value,
                reason,
                approval_expires_at,
            )["approval_digest"]
            if not hmac.compare_digest(str(approval_digest), expected):
                raise ValueError("approval envelope mismatch")
            if not reason or len(reason) > 2000:
                raise ValueError("approval reason required (max 2000 characters)")
            conn.execute(
                "INSERT INTO approvals (approval_id,transfer_intent_id,approver_user_id,decision,reason,policy_snapshot_id,signed_at,approval_digest,expires_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    str(uuid4()),
                    transfer_intent_id,
                    approver_user_id,
                    decision.value,
                    reason,
                    policy_snapshot_id,
                    utc_now(),
                    approval_digest,
                    approval_expires_at,
                ),
            )
            state = (
                "APPROVED"
                if decision == ApprovalDecision.APPROVE
                else (
                    "REJECTED"
                    if decision == ApprovalDecision.REJECT
                    else "REVIEW_REQUIRED"
                )
            )
            self._mark_transfer_state(conn, transfer_intent_id, state)
            self._store_audit(
                conn,
                institution_id,
                approver_user_id,
                "transfer_intent",
                transfer_intent_id,
                "APPROVAL_" + decision.value,
                correlation_id,
                policy_snapshot_id,
                None,
                None,
            )
            return {"state": state}

    def route_transfer(
        self, institution_id, transfer_intent_id, actor_user_id, correlation_id
    ):
        # Evaluate outside the write transaction to avoid nested transactions/locks.
        with self.db.connect() as conn:
            self._actor(conn, institution_id, actor_user_id, OPERATE)
            intent = self._intent(conn, institution_id, transfer_intent_id)
            exists = conn.execute(
                "SELECT policy_snapshot_id FROM policy_snapshots WHERE transfer_intent_id=?",
                (transfer_intent_id,),
            ).fetchone()
        if not exists:
            self.evaluate_policy_and_compliance(
                institution_id, transfer_intent_id, actor_user_id, correlation_id
            )
        with self.db.transaction() as conn:
            intent = self._intent(conn, institution_id, transfer_intent_id)
            if intent["state"] not in PRE_APPROVAL | {"APPROVED"}:
                raise ValueError("cannot reroute reserved or submitted transfer")
            try:
                snapshot = self._snapshot(conn, intent)
            except ValueError:
                self._mark_transfer_state(conn, transfer_intent_id, "REVIEW_REQUIRED")
                return dict(
                    selected_route=None,
                    quote_fresh=False,
                    policy_decision="REVIEW",
                    requires_approval=True,
                    reasons=["policy inputs changed or expired; re-evaluate"],
                )
            if intent["provider_hint"] != self.adapter.capabilities.name:
                self._mark_transfer_state(conn, transfer_intent_id, "REVIEW_REQUIRED")
                return dict(
                    selected_route=None,
                    quote_fresh=False,
                    policy_decision="REVIEW",
                    requires_approval=True,
                    reasons=["provider not configured"],
                )
            liquidity = self.ledger.balance_for_account(
                conn, intent["source_account_id"]
            ).available_minor
            if liquidity < intent["amount_minor"]:
                return dict(
                    selected_route=None,
                    quote_fresh=False,
                    policy_decision="BLOCK",
                    requires_approval=False,
                    reasons=["insufficient recorded source funds"],
                )
            reasons = [
                "simulated provider availability only; no bank connectivity",
                "source ledger funds observed; not external liquidity",
                "zero-fee synthetic route; no provider quote",
            ]
            quote_id = str(uuid4())
            expires = future(2)
            conn.execute(
                "INSERT INTO routing_quotes (routing_quote_id,transfer_intent_id,policy_snapshot_id,route_id,provider_name,quote_version,quote_fresh,fee_minor,liquidity_available_minor,risk_rating,selected,reasons_json,expires_at,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    quote_id,
                    transfer_intent_id,
                    snapshot["policy_snapshot_id"],
                    "bank-default",
                    self.adapter.capabilities.name,
                    quote_id,
                    1,
                    0,
                    liquidity,
                    "simulated",
                    1,
                    canonical_json(reasons),
                    expires,
                    utc_now(),
                ),
            )
            self._store_audit(
                conn,
                institution_id,
                actor_user_id,
                "transfer_intent",
                transfer_intent_id,
                "ROUTED",
                correlation_id,
                quote_id,
                None,
                canonical_json({"reasons": reasons}),
            )
            return dict(
                selected_route=dict(
                    route_id="bank-default",
                    provider_name=self.adapter.capabilities.name,
                    fee_minor=0,
                    liquidity_available_minor=liquidity,
                    risk_rating="simulated",
                ),
                quote_id=quote_id,
                quote_fresh=True,
                reasons=reasons,
                policy_decision=snapshot["decision"],
                requires_approval=intent["state"] != "APPROVED",
                integration_class="simulated",
                expires_at=expires,
            )

    def _ensure_reserved_account(self, conn, institution_id, source):
        name = source["name"] + " Reserved"
        row = conn.execute(
            "SELECT * FROM accounts WHERE institution_id=? AND name=?",
            (institution_id, name),
        ).fetchone()
        if row:
            if (
                row["currency"] != source["currency"]
                or row["bucket_kind"] != "reserved"
                or row["status"] != "ACTIVE"
            ):
                raise ValueError("invalid reservation account")
            return row["account_id"]
        rid = str(uuid4())
        conn.execute(
            "INSERT INTO accounts (account_id,institution_id,name,currency,bucket_kind,status) VALUES (?,?,?,?,?,?)",
            (rid, institution_id, name, source["currency"], "reserved", "ACTIVE"),
        )
        return rid

    def reserve_funds(
        self, institution_id, transfer_intent_id, actor_user_id, correlation_id
    ):
        with self.db.transaction() as conn:
            self._actor(conn, institution_id, actor_user_id, OPERATE)
            intent = self._intent(conn, institution_id, transfer_intent_id)
            if intent["state"] == "RESERVED":
                row = conn.execute(
                    "SELECT * FROM reservations WHERE transfer_intent_id=? AND status='HELD'",
                    (transfer_intent_id,),
                ).fetchone()
                return dict(
                    reservation_id=row["reservation_id"],
                    journal_id=row["hold_journal_id"],
                )
            if intent["state"] != "APPROVED":
                raise ValueError("approved intent required")
            assert_not_paused(conn, institution_id)
            assert_limits(conn, intent, reserving=True)
            self._authorized_payment(conn, intent)
            self.ledger.assert_account_has_available(
                conn, intent["source_account_id"], intent["amount_minor"]
            )
            source = conn.execute(
                "SELECT * FROM accounts WHERE account_id=?",
                (intent["source_account_id"],),
            ).fetchone()
            reserved = self._ensure_reserved_account(conn, institution_id, source)
            journal_id = "hold:" + transfer_intent_id
            self.ledger.post_batch(
                conn,
                institution_id,
                journal_id,
                [
                    dict(
                        account_id=intent["source_account_id"],
                        direction="debit",
                        amount_minor=intent["amount_minor"],
                        currency=intent["currency"],
                    ),
                    dict(
                        account_id=reserved,
                        direction="credit",
                        amount_minor=intent["amount_minor"],
                        currency=intent["currency"],
                    ),
                ],
                "reservation",
                transfer_intent_id,
            )
            reservation_id = str(uuid4())
            conn.execute(
                "INSERT INTO reservations (reservation_id,transfer_intent_id,source_account_id,amount_minor,currency,status,hold_journal_id,release_journal_id) VALUES (?,?,?,?,?,?,?,?)",
                (
                    reservation_id,
                    transfer_intent_id,
                    intent["source_account_id"],
                    intent["amount_minor"],
                    intent["currency"],
                    "HELD",
                    journal_id,
                    "",
                ),
            )
            self._mark_transfer_state(conn, transfer_intent_id, "RESERVED")
            self._store_audit(
                conn,
                institution_id,
                actor_user_id,
                "transfer_intent",
                transfer_intent_id,
                "RESERVED",
                correlation_id,
                journal_id,
                None,
                None,
            )
            return dict(reservation_id=reservation_id, journal_id=journal_id)

    def _command_result(self, conn, command):
        execution = conn.execute(
            "SELECT * FROM provider_executions WHERE provider_command_id=?",
            (command["provider_command_id"],),
        ).fetchone()
        return dict(
            provider_command_id=command["provider_command_id"],
            provider_execution_id=execution["provider_execution_id"]
            if execution
            else None,
            provider_reference=execution["provider_reference"] if execution else None,
            provider_status=execution["provider_status"]
            if execution
            else ("UNKNOWN" if command["command_state"] == "UNKNOWN" else "PENDING"),
        )

    def execute(
        self,
        institution_id,
        transfer_intent_id,
        actor_user_id,
        correlation_id,
        duplicate_mode=False,
        delay_mode=False,
    ):
        self.settings.validate_runtime()
        if self.settings.environment not in {"dev", "test"}:
            raise PermissionError(
                "no qualified live payment/compliance adapter; execution disabled"
            )
        with self.db.transaction() as conn:
            self._actor(conn, institution_id, actor_user_id, OPERATE)
            intent = self._intent(conn, institution_id, transfer_intent_id)
            existing = conn.execute(
                "SELECT * FROM provider_commands WHERE transfer_intent_id=?",
                (transfer_intent_id,),
            ).fetchone()
            if existing:
                return self._command_result(conn, existing)
            assert_not_paused(conn, institution_id)
            if intent["state"] != "RESERVED":
                raise ValueError("approved held reservation required before execution")
            self._authorized_payment(conn, intent)
            reservation = conn.execute(
                "SELECT * FROM reservations WHERE transfer_intent_id=? AND status='HELD'",
                (transfer_intent_id,),
            ).fetchone()
            if not reservation or reservation["amount_minor"] != intent["amount_minor"]:
                raise ValueError("matching reservation required")
            if intent["provider_hint"] != self.adapter.capabilities.name:
                raise ValueError("adapter mismatch")
            command_id, token = str(uuid4()), str(uuid4())
            now = utc_now()
            command_hash = sha256_json(self._material(intent))
            conn.execute(
                "INSERT INTO provider_commands (provider_command_id,transfer_intent_id,adapter_name,command_kind,request_hash,command_state,lease_owner,lease_token,leased_until,attempt_no,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    command_id,
                    transfer_intent_id,
                    self.adapter.capabilities.name,
                    "payment",
                    command_hash,
                    "SENDING",
                    actor_user_id,
                    token,
                    future(1),
                    1,
                    now,
                    now,
                ),
            )
            self._mark_transfer_state(conn, transfer_intent_id, "SUBMISSION_PENDING")
            self._record_outbox(
                conn,
                "payment.submission_started",
                "provider_command",
                command_id,
                {"transfer_intent_id": transfer_intent_id},
            )
            self._store_audit(
                conn,
                institution_id,
                actor_user_id,
                "provider_command",
                command_id,
                "COMMAND_COMMITTED",
                correlation_id,
                None,
                None,
                canonical_json({"request_hash": command_hash}),
            )
            immutable_intent = dict(intent)
        # No DB transaction spans the external boundary. A crash leaves SENDING,
        # which recovery treats as UNKNOWN; it must be looked up, never resubmitted.
        try:
            result = self.adapter.submit(
                immutable_intent,
                attempt_no=1,
                duplicate_mode=duplicate_mode,
                delay_mode=delay_mode,
            )
            if result.get("provider_status") not in {
                "ACCEPTED",
                "PENDING",
                "DELAYED",
                "REJECTED",
            } or not result.get("provider_reference"):
                raise ValueError("malformed provider response")
        except Exception:
            with self.db.transaction() as conn:
                conn.execute(
                    "UPDATE provider_commands SET command_state='UNKNOWN',updated_at=? WHERE provider_command_id=? AND lease_token=?",
                    (utc_now(), command_id, token),
                )
                self._mark_transfer_state(conn, transfer_intent_id, "UNKNOWN")
                self._store_audit(
                    conn,
                    institution_id,
                    actor_user_id,
                    "transfer_intent",
                    transfer_intent_id,
                    "PROVIDER_OUTCOME_UNKNOWN",
                    correlation_id,
                    command_id,
                    None,
                    None,
                )
            return dict(
                provider_command_id=command_id,
                provider_execution_id=None,
                provider_reference=None,
                provider_status="UNKNOWN",
            )
        with self.db.transaction() as conn:
            command = conn.execute(
                "SELECT * FROM provider_commands WHERE provider_command_id=?",
                (command_id,),
            ).fetchone()
            if command["lease_token"] != token or command["command_state"] != "SENDING":
                return self._command_result(conn, command)
            execution_id = str(uuid4())
            conn.execute(
                "INSERT INTO provider_executions (provider_execution_id,provider_command_id,transfer_intent_id,adapter_name,attempt_no,request_hash,provider_reference,provider_status,finality_evidence,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    execution_id,
                    command_id,
                    transfer_intent_id,
                    self.adapter.capabilities.name,
                    1,
                    command_hash,
                    result["provider_reference"],
                    result["provider_status"],
                    result.get("finality_evidence"),
                    utc_now(),
                ),
            )
            conn.execute(
                "UPDATE provider_commands SET command_state='SENT',updated_at=? WHERE provider_command_id=?",
                (utc_now(), command_id),
            )
            self._mark_transfer_state(
                conn,
                transfer_intent_id,
                "REVIEW_REQUIRED"
                if result["provider_status"] == "REJECTED"
                else "EXTERNAL_PENDING",
            )
            self._store_audit(
                conn,
                institution_id,
                actor_user_id,
                "transfer_intent",
                transfer_intent_id,
                "SUBMITTED",
                correlation_id,
                execution_id,
                None,
                canonical_json(result),
            )
            return dict(
                provider_command_id=command_id,
                provider_execution_id=execution_id,
                provider_reference=result["provider_reference"],
                provider_status=result["provider_status"],
            )

    def resume_pending_workflows(self):
        with self.db.transaction() as conn:
            commands = conn.execute(
                "SELECT * FROM provider_commands WHERE command_state='SENDING'"
            ).fetchall()
            n = 0
            for command in commands:
                if unexpired(command["leased_until"]):
                    continue
                conn.execute(
                    "UPDATE provider_commands SET command_state='UNKNOWN',lease_token=?,updated_at=? WHERE provider_command_id=?",
                    (str(uuid4()), utc_now(), command["provider_command_id"]),
                )
                self._mark_transfer_state(
                    conn, command["transfer_intent_id"], "UNKNOWN"
                )
                n += 1
            return n

    def ingest_receipt(
        self,
        institution_id,
        provider_execution_id,
        event_type,
        payload,
        actor_user_id,
        correlation_id,
    ):
        # This is ONLY a development simulator ingestion seam. Real webhooks require
        # an independently authenticated provider adapter and full evidence matching.
        if self.settings.environment not in {"dev", "test"}:
            raise PermissionError("simulated receipts disabled")
        if event_type not in {
            "ack",
            "accepted",
            "settled",
            "reject",
            "failed",
            "timeout",
            "cancelled",
        }:
            raise ValueError("unsupported receipt event")
        with self.db.transaction() as conn:
            self._actor(conn, institution_id, actor_user_id, {"Admin"})
            execution = conn.execute(
                "SELECT pe.* FROM provider_executions pe JOIN transfer_intents ti ON ti.transfer_intent_id=pe.transfer_intent_id WHERE pe.provider_execution_id=? AND ti.institution_id=?",
                (provider_execution_id, institution_id),
            ).fetchone()
            if not execution:
                raise LookupError("execution not found")
            intent = self._intent(conn, institution_id, execution["transfer_intent_id"])
            for key, expected in [
                ("provider_reference", execution["provider_reference"]),
                ("amount_minor", intent["amount_minor"]),
                ("currency", intent["currency"]),
            ]:
                if key in payload and (
                    type(payload[key]) is not type(expected) or payload[key] != expected
                ):
                    raise ValueError("receipt does not match instruction")
            payload_hash = sha256_json(payload)
            existing = conn.execute(
                "SELECT * FROM inbox_messages WHERE source=? AND message_key=? AND message_type=?",
                (
                    execution["adapter_name"],
                    execution["provider_reference"],
                    event_type,
                ),
            ).fetchone()
            if existing:
                if sha256_json(json.loads(existing["payload_json"])) != payload_hash:
                    raise ValueError(
                        "conflicting duplicate receipt requires investigation"
                    )
                return dict(
                    duplicate=True,
                    provider_reference=execution["provider_reference"],
                    event_type=event_type,
                )
            conn.execute(
                "INSERT INTO inbox_messages (inbox_message_id,source,message_key,message_type,payload_json,received_at,processed_at,processing_state) VALUES (?,?,?,?,?,?,?,?)",
                (
                    str(uuid4()),
                    execution["adapter_name"],
                    execution["provider_reference"],
                    event_type,
                    canonical_json(payload),
                    utc_now(),
                    utc_now(),
                    "PROCESSED",
                ),
            )
            conn.execute(
                "INSERT INTO provider_receipts (provider_receipt_id,provider_execution_id,provider_reference,event_type,payload_hash,received_at) VALUES (?,?,?,?,?,?)",
                (
                    str(uuid4()),
                    provider_execution_id,
                    execution["provider_reference"],
                    event_type,
                    payload_hash,
                    utc_now(),
                ),
            )
            terminal = intent["state"] in {"CONFIRMED", "RECONCILED"}
            if event_type == "settled" and not terminal:
                if intent["state"] not in {
                    "EXTERNAL_PENDING",
                    "SUBMITTED",
                    "SUBMISSION_PENDING",
                }:
                    raise ValueError(
                        "conflicting settlement requires independent review"
                    )
                self._mark_transfer_state(
                    conn, intent["transfer_intent_id"], "CONFIRMED"
                )
                conn.execute(
                    "UPDATE provider_executions SET provider_status='ACCEPTED',finality_evidence=? WHERE provider_execution_id=?",
                    (
                        payload.get("finality_evidence", "synthetic-settlement"),
                        provider_execution_id,
                    ),
                )
                self._record_outbox(
                    conn,
                    "settlement.observed",
                    "provider_execution",
                    provider_execution_id,
                    {
                        "transfer_intent_id": intent["transfer_intent_id"],
                        "integration_class": "simulated",
                    },
                )
            elif event_type not in {"ack", "accepted", "settled"}:
                # A late rejection never rewinds a finalized payment or releases funds.
                if not terminal:
                    self._mark_transfer_state(
                        conn, intent["transfer_intent_id"], "REVIEW_REQUIRED"
                    )
                conn.execute(
                    "INSERT INTO compliance_cases (compliance_case_id,transfer_intent_id,type,severity,status,owner_queue,decision,evidence_refs_json) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        str(uuid4()),
                        intent["transfer_intent_id"],
                        "CONFLICTING_PROVIDER_EVIDENCE",
                        "HIGH",
                        "OPEN",
                        "operations",
                        None,
                        canonical_json([provider_execution_id]),
                    ),
                )
            self._store_audit(
                conn,
                institution_id,
                actor_user_id,
                "provider_execution",
                provider_execution_id,
                "RECEIPT_" + event_type.upper(),
                correlation_id,
                None,
                None,
                canonical_json(payload),
            )
            return dict(
                duplicate=False,
                provider_reference=execution["provider_reference"],
                event_type=event_type,
            )

    def reconcile(self, institution_id, actor_user_id, correlation_id):
        with self.db.transaction() as conn:
            self._actor(conn, institution_id, actor_user_id, RECONCILE)
            executions = conn.execute(
                "SELECT pe.* FROM provider_executions pe JOIN transfer_intents ti ON ti.transfer_intent_id=pe.transfer_intent_id WHERE ti.institution_id=? AND ti.state='CONFIRMED'",
                (institution_id,),
            ).fetchall()
            results = []
            for row in executions:
                if conn.execute(
                    "SELECT compliance_case_id FROM compliance_cases WHERE transfer_intent_id=? AND type='CONFLICTING_PROVIDER_EVIDENCE' AND status='OPEN'",
                    (row["transfer_intent_id"],),
                ).fetchone():
                    # Finality observations are monotonic, but disputed evidence
                    # must not automatically release reserved funds.
                    continue
                if not conn.execute(
                    "SELECT provider_receipt_id FROM provider_receipts WHERE provider_execution_id=? AND event_type='settled'",
                    (row["provider_execution_id"],),
                ).fetchone():
                    continue
                intent = self._intent(conn, institution_id, row["transfer_intent_id"])
                # Simulated settlement only. No claim of external bank finality.
                if row[
                    "adapter_name"
                ] != "deterministic-test" or self.settings.environment not in {
                    "dev",
                    "test",
                }:
                    raise PermissionError("unqualified reconciliation evidence")
                reservation = conn.execute(
                    "SELECT * FROM reservations WHERE transfer_intent_id=? AND status='HELD'",
                    (intent["transfer_intent_id"],),
                ).fetchone()
                if not reservation:
                    raise ValueError("missing held reservation")
                source = conn.execute(
                    "SELECT * FROM accounts WHERE account_id=?",
                    (intent["source_account_id"],),
                ).fetchone()
                reserved = self._ensure_reserved_account(conn, institution_id, source)
                journal_id = "settle:" + intent["transfer_intent_id"]
                self.ledger.post_batch(
                    conn,
                    institution_id,
                    journal_id,
                    [
                        dict(
                            account_id=reserved,
                            direction="debit",
                            amount_minor=reservation["amount_minor"],
                            currency=reservation["currency"],
                        ),
                        dict(
                            account_id=intent["destination_account_id"],
                            direction="credit",
                            amount_minor=reservation["amount_minor"],
                            currency=reservation["currency"],
                        ),
                    ],
                    "settlement",
                    intent["transfer_intent_id"],
                )
                conn.execute(
                    "UPDATE reservations SET status='CONSUMED',release_journal_id=? WHERE reservation_id=?",
                    (journal_id, reservation["reservation_id"]),
                )
                rid = str(uuid4())
                conn.execute(
                    "INSERT INTO reconciliation_records (reconciliation_record_id,transfer_intent_id,provider_reference,match_status,discrepancy_code,matched_at) VALUES (?,?,?,?,?,?)",
                    (
                        rid,
                        intent["transfer_intent_id"],
                        row["provider_reference"],
                        "MATCHED",
                        None,
                        utc_now(),
                    ),
                )
                self._mark_transfer_state(
                    conn, intent["transfer_intent_id"], "RECONCILED"
                )
                self._store_audit(
                    conn,
                    institution_id,
                    actor_user_id,
                    "transfer_intent",
                    intent["transfer_intent_id"],
                    "RECONCILED",
                    correlation_id,
                    journal_id,
                    None,
                    canonical_json(
                        {
                            "reconciliation_record_id": rid,
                            "integration_class": "simulated",
                        }
                    ),
                )
                results.append(
                    dict(
                        reconciliation_record_id=rid,
                        transfer_intent_id=intent["transfer_intent_id"],
                        match_status="MATCHED",
                    )
                )
            return results

    def cancel_intent(
        self,
        institution_id,
        transfer_intent_id,
        actor_user_id,
        correlation_id,
        reason="operator cancel",
    ):
        with self.db.transaction() as conn:
            self._actor(conn, institution_id, actor_user_id, OPERATE)
            intent = self._intent(conn, institution_id, transfer_intent_id)
            if intent["state"] == "CANCELLED":
                return {"state": "CANCELLED"}
            if conn.execute(
                "SELECT provider_command_id FROM provider_commands WHERE transfer_intent_id=?",
                (transfer_intent_id,),
            ).fetchone():
                raise ValueError(
                    "external submission exists; cancellation requires verified provider outcome"
                )
            if intent["state"] not in PRE_APPROVAL | {
                "APPROVED",
                "RESERVED",
                "REJECTED",
            }:
                raise ValueError("intent not cancellable")
            reservation = conn.execute(
                "SELECT * FROM reservations WHERE transfer_intent_id=? AND status='HELD'",
                (transfer_intent_id,),
            ).fetchone()
            if reservation:
                source = conn.execute(
                    "SELECT * FROM accounts WHERE account_id=?",
                    (intent["source_account_id"],),
                ).fetchone()
                reserved = self._ensure_reserved_account(conn, institution_id, source)
                journal_id = "release:" + transfer_intent_id
                self.ledger.post_batch(
                    conn,
                    institution_id,
                    journal_id,
                    [
                        dict(
                            account_id=reserved,
                            direction="debit",
                            amount_minor=reservation["amount_minor"],
                            currency=reservation["currency"],
                        ),
                        dict(
                            account_id=intent["source_account_id"],
                            direction="credit",
                            amount_minor=reservation["amount_minor"],
                            currency=reservation["currency"],
                        ),
                    ],
                    "cancellation",
                    transfer_intent_id,
                )
                conn.execute(
                    "UPDATE reservations SET status='RELEASED',release_journal_id=? WHERE reservation_id=?",
                    (journal_id, reservation["reservation_id"]),
                )
            self._mark_transfer_state(conn, transfer_intent_id, "CANCELLED")
            self._store_audit(
                conn,
                institution_id,
                actor_user_id,
                "transfer_intent",
                transfer_intent_id,
                "CANCELLED",
                correlation_id,
                None,
                None,
                canonical_json({"reason": reason}),
            )
            return {"state": "CANCELLED"}

    def dashboard(self, institution_id):
        with self.db.connect() as conn:
            intents = conn.execute(
                "SELECT * FROM transfer_intents WHERE institution_id=? ORDER BY created_at DESC LIMIT 20",
                (institution_id,),
            ).fetchall()
            approvals = conn.execute(
                "SELECT ap.* FROM approvals ap JOIN transfer_intents ti ON ti.transfer_intent_id=ap.transfer_intent_id WHERE ti.institution_id=? ORDER BY ap.signed_at DESC LIMIT 20",
                (institution_id,),
            ).fetchall()
            audits = conn.execute(
                "SELECT * FROM audit_events WHERE institution_id=? ORDER BY created_at DESC LIMIT 20",
                (institution_id,),
            ).fetchall()
            return dict(
                intents=[dict(r) for r in intents],
                approvals=[dict(r) for r in approvals],
                audits=[dict(r) for r in audits],
            )
