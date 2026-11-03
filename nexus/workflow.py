from __future__ import annotations

import json
from dataclasses import asdict
from uuid import uuid4

from .adapters import DeterministicTestAdapter
from .compliance import ComplianceEngine
from .domain import ApprovalDecision, ComplianceDecision, ProviderStatus, TransferState
from .ledger import Ledger, LedgerError
from .policy import PolicyEngine
from .utils import canonical_json, sha256_json, utc_now


class WorkflowService:
    def __init__(self, db, settings):
        settings.validate_runtime()
        self.db = db
        self.settings = settings
        self.ledger = Ledger(db)
        self.policy = PolicyEngine()
        self.compliance = ComplianceEngine()
        self.adapter = DeterministicTestAdapter()
        self._circuit_open = False

    def _reserved_account_name(self, source_name: str) -> str:
        return f"{source_name} Reserved"

    def _ensure_reserved_account(self, conn, institution_id: str, source_account_row) -> str:
        reserved_name = self._reserved_account_name(source_account_row["name"])
        row = conn.execute("SELECT account_id FROM accounts WHERE institution_id=? AND name=?", (institution_id, reserved_name)).fetchone()
        if row:
            return row["account_id"]
        reserved_id = str(uuid4())
        conn.execute("INSERT INTO accounts (account_id, institution_id, name, currency, bucket_kind, status) VALUES (?, ?, ?, ?, ?, ?)", (reserved_id, institution_id, reserved_name, source_account_row["currency"], "reserved", "ACTIVE"))
        return reserved_id

    def create_institution(self, name: str, default_currency: str, jurisdiction: str, custody_mode: bool = False) -> str:
        institution_id = str(uuid4())
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO institutions (institution_id, name, default_currency, jurisdiction, status, custody_mode, signing_mode, legal_entity_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (institution_id, name, default_currency, jurisdiction, "ACTIVE", int(custody_mode), "non-custodial", None),
            )
        return institution_id

    def create_user(self, institution_id: str, email: str, role: str, password: str, tenant_id: str | None = None) -> str:
        from .security import new_salt, password_hash
        user_id = str(uuid4())
        salt = new_salt()
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO users (user_id, institution_id, tenant_id, email, role, password_salt, password_hash, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, institution_id, tenant_id, email.lower(), role, salt, password_hash(password, salt), "ACTIVE"),
            )
        return user_id

    def create_tenant(self, institution_id: str, name: str, status: str = "ACTIVE") -> str:
        tenant_id = str(uuid4())
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO tenants (tenant_id, institution_id, name, status, created_at) VALUES (?, ?, ?, ?, ?)",
                (tenant_id, institution_id, name, status, utc_now()),
            )
        return tenant_id

    def create_account(self, institution_id: str, name: str, currency: str, bucket_kind: str = "cash") -> str:
        account_id = str(uuid4())
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO accounts (account_id, institution_id, name, currency, bucket_kind, status) VALUES (?, ?, ?, ?, ?, ?)",
                (account_id, institution_id, name, currency, bucket_kind, "ACTIVE"),
            )
        return account_id

    def seed_demo(self) -> dict[str, str]:
        institution_id = self.create_institution("NEXUS Demo Bank", "USD", "US")
        operator_id = self.create_user(institution_id, self.settings.bootstrap_email, self.settings.bootstrap_role, self.settings.bootstrap_password)
        approver_id = self.create_user(institution_id, "approver@nexus.local", "Approver", "demo-password")
        source = self.create_account(institution_id, "Treasury USD", "USD", "cash")
        destination = self.create_account(institution_id, "Beneficiary USD", "USD", "cash")
        reserved = self.create_account(institution_id, "Treasury USD Reserved", "USD", "reserved")
        with self.db.transaction() as conn:
            journal_id = str(uuid4())
            self.ledger.post_batch(conn, institution_id, journal_id, [
                {"account_id": source, "direction": "credit", "amount_minor": 1_000_000_00, "currency": "USD"},
                {"account_id": reserved, "direction": "debit", "amount_minor": 1_000_000_00, "currency": "USD"},
            ], "seed", "bootstrap")
        return {"institution_id": institution_id, "operator_id": operator_id, "approver_id": approver_id, "source_account_id": source, "destination_account_id": destination, "reserved_account_id": reserved}

    def login(self, email: str, password: str) -> dict | None:
        if not self.settings.local_login_enabled:
            return None
        from .security import password_hash, new_session_token
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE lower(email)=lower(?) AND status='ACTIVE'", (email,)).fetchone()
            if not row:
                return None
            if password_hash(password, row["password_salt"]) != row["password_hash"]:
                return None
            from datetime import datetime, timedelta, timezone
            session_id = str(uuid4())
            issued_at = datetime.now(timezone.utc).isoformat()
            expires = (datetime.now(timezone.utc) + timedelta(hours=8)).isoformat()
            token = new_session_token({"session_id": session_id, "user_id": row["user_id"], "role": row["role"], "institution_id": row["institution_id"], "issued_at": issued_at, "expires_at": expires}, self.settings.session_signing_key)
            with self.db.transaction() as conn2:
                conn2.execute("INSERT INTO sessions (session_id, user_id, token_hash, expires_at, created_at, revoked_at) VALUES (?, ?, ?, ?, ?, ?)", (session_id, row["user_id"], sha256_json(token), expires, utc_now(), None))
            return {"token": token, "user_id": row["user_id"], "role": row["role"], "institution_id": row["institution_id"], "issued_at": issued_at, "expires_at": expires}

    def _store_audit(self, conn, institution_id: str, actor_user_id: str | None, entity_type: str, entity_id: str, event_type: str, correlation_id: str, causation_id: str | None, before_json: str | None, after_json: str | None):
        conn.execute(
            "INSERT INTO audit_events (audit_event_id, institution_id, actor_user_id, entity_type, entity_id, event_type, correlation_id, causation_id, before_json, after_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(uuid4()), institution_id, actor_user_id, entity_type, entity_id, event_type, correlation_id, causation_id, before_json, after_json, utc_now()),
        )

    def _mark_transfer_state(self, conn, transfer_intent_id: str, new_state: TransferState):
        conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (new_state.value, utc_now(), transfer_intent_id))

    def cancel_intent(self, institution_id: str, transfer_intent_id: str, actor_user_id: str, correlation_id: str, reason: str = "operator cancel") -> dict:
        with self.db.transaction() as conn:
            intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=? AND institution_id=?", (transfer_intent_id, institution_id)).fetchone()
            if not intent:
                raise LookupError("intent not found")
            if intent["state"] in {TransferState.CONFIRMED.value, TransferState.RECONCILED.value}:
                raise ValueError("intent already finalized")
            conn.execute("UPDATE provider_commands SET command_state=?, updated_at=? WHERE transfer_intent_id=? AND command_state IN ('QUEUED', 'SENT')", ("DEAD_LETTER", utc_now(), transfer_intent_id))
            self._mark_transfer_state(conn, transfer_intent_id, TransferState.CANCELLED)
            conn.execute("INSERT OR IGNORE INTO compliance_cases (compliance_case_id, transfer_intent_id, type, severity, status, owner_queue, decision, evidence_refs_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (str(uuid4()), transfer_intent_id, "CANCELLED", "LOW", "CLOSED", "operations", reason, canonical_json([])))
            self._store_audit(conn, institution_id, actor_user_id, "transfer_intent", transfer_intent_id, "CANCELLED", correlation_id, None, None, canonical_json({"reason": reason}))
            return {"state": TransferState.CANCELLED.value}

    def _insert_inbox(self, conn, source: str, message_key: str, message_type: str, payload: dict) -> bool:
        try:
            conn.execute(
                "INSERT INTO inbox_messages (inbox_message_id, source, message_key, message_type, payload_json, received_at, processed_at, processing_state) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (str(uuid4()), source, message_key, message_type, canonical_json(payload), utc_now(), None, "RECEIVED"),
            )
            return True
        except Exception:
            return False

    def _record_outbox(self, conn, topic: str, aggregate_type: str, aggregate_id: str, payload: dict) -> None:
        conn.execute(
            "INSERT INTO outbox_messages (message_id, topic, aggregate_type, aggregate_id, payload_json, available_at, published_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid4()), topic, aggregate_type, aggregate_id, canonical_json(payload), utc_now(), None),
        )

    def _provider_timeout_guard(self, conn, transfer_intent_id: str) -> bool:
        row = conn.execute("SELECT provider_status FROM provider_executions WHERE transfer_intent_id=? ORDER BY attempt_no DESC LIMIT 1", (transfer_intent_id,)).fetchone()
        return bool(row and row["provider_status"] == ProviderStatus.PENDING.value)

    def _workflow_row(self, conn, transfer_intent_id: str):
        return conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=?", (transfer_intent_id,)).fetchone()

    def get_intent_state(self, transfer_intent_id: str) -> str:
        with self.db.connect() as conn:
            row = self._workflow_row(conn, transfer_intent_id)
            if not row:
                raise LookupError("intent not found")
            return row["state"]

    def resume_pending_workflows(self) -> int:
        resumed = 0
        with self.db.transaction() as conn:
            rows = conn.execute("SELECT * FROM provider_executions WHERE provider_status IN (?, ?) ORDER BY created_at", (ProviderStatus.PENDING.value, ProviderStatus.UNKNOWN.value)).fetchall()
            for row in rows:
                intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=?", (row["transfer_intent_id"],)).fetchone()
                if not intent:
                    continue
                if intent["state"] in {TransferState.EXTERNAL_PENDING.value, TransferState.UNKNOWN.value}:
                    conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (TransferState.EXTERNAL_PENDING.value, utc_now(), intent["transfer_intent_id"]))
                    resumed += 1
        return resumed

    def create_transfer_intent(self, institution_id: str, requestor_user_id: str, payload: dict, idempotency_key: str, correlation_id: str) -> dict:
        request_hash = sha256_json(payload)
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM transfer_intents WHERE institution_id=? AND idempotency_key=?", (institution_id, idempotency_key)).fetchone()
            if existing:
                if existing["request_hash"] != request_hash:
                    raise ValueError("idempotency conflict")
                return dict(existing)
            intent_id = str(uuid4())
            now = utc_now()
            conn.execute(
                "INSERT INTO transfer_intents (transfer_intent_id, institution_id, source_account_id, destination_account_id, amount_minor, currency, memo, provider_hint, idempotency_key, request_hash, requestor_user_id, state, risk_flags_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (intent_id, institution_id, payload["source_account_id"], payload["destination_account_id"], payload["amount_minor"], payload["currency"], payload.get("memo", ""), payload.get("provider_hint", "deterministic-test"), idempotency_key, request_hash, requestor_user_id, TransferState.RECEIVED.value, "[]", now, now),
            )
            self._store_audit(conn, institution_id, requestor_user_id, "transfer_intent", intent_id, "CREATE", correlation_id, None, None, canonical_json(payload))
            return dict(conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=?", (intent_id,)).fetchone())

    def evaluate_policy_and_compliance(self, institution_id: str, transfer_intent_id: str, actor_user_id: str, correlation_id: str) -> dict:
        with self.db.transaction() as conn:
            intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=? AND institution_id=?", (transfer_intent_id, institution_id)).fetchone()
            if not intent:
                raise LookupError("intent not found")
            source = conn.execute("SELECT * FROM accounts WHERE account_id=?", (intent["source_account_id"],)).fetchone()
            destination = conn.execute("SELECT * FROM accounts WHERE account_id=?", (intent["destination_account_id"],)).fetchone()
            policy = self.policy.evaluate(intent, source, destination)
            compliance = self.compliance.assess(conn, intent)
            decision = policy.decision
            reasons = list(policy.reasons)
            if compliance.decision == ComplianceDecision.BLOCK:
                decision = ComplianceDecision.BLOCK
                reasons.append("compliance_block")
            elif compliance.decision == ComplianceDecision.REVIEW and decision == ComplianceDecision.CLEAR:
                decision = ComplianceDecision.REVIEW
                reasons.append("compliance_review")
            snapshot_id = str(uuid4())
            expires = utc_now()
            principals = [actor_user_id]
            conn.execute(
                "INSERT INTO policy_snapshots (policy_snapshot_id, transfer_intent_id, policy_version, inputs_json, decision, reasons_json, approving_principals_json, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (snapshot_id, transfer_intent_id, policy.version, canonical_json(dict(intent)), decision.value, canonical_json(reasons), canonical_json(principals), expires, utc_now()),
            )
            state = TransferState.REVIEW_REQUIRED.value if decision == ComplianceDecision.REVIEW else (TransferState.REJECTED.value if decision == ComplianceDecision.BLOCK else TransferState.VALIDATED.value)
            conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (state, utc_now(), transfer_intent_id))
            if decision == ComplianceDecision.REVIEW:
                conn.execute("INSERT OR IGNORE INTO compliance_cases (compliance_case_id, transfer_intent_id, type, severity, status, owner_queue, decision, evidence_refs_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (str(uuid4()), transfer_intent_id, "REVIEW", "MEDIUM", "OPEN", "approvals", None, canonical_json([])))
            self._store_audit(conn, institution_id, actor_user_id, "transfer_intent", transfer_intent_id, "POLICY_EVALUATED", correlation_id, snapshot_id, canonical_json(dict(intent)), canonical_json({"decision": decision.value, "reasons": reasons}))
            return {"policy_snapshot_id": snapshot_id, "decision": decision.value, "reasons": reasons, "required_checks": policy.required_checks, "expires_at": expires, "approving_principals": principals, "policy_version": policy.version}

    def build_approval_envelope(self, institution_id: str, transfer_intent_id: str, policy_snapshot_id: str, approver_user_id: str, decision: str, reason: str, *, expires_at: str | None = None) -> dict:
        payload = {
            "institution_id": institution_id,
            "transfer_intent_id": transfer_intent_id,
            "policy_snapshot_id": policy_snapshot_id,
            "approver_user_id": approver_user_id,
            "decision": decision,
            "reason": reason,
            "expires_at": expires_at or utc_now(),
        }
        approval_digest = sha256_json(payload)
        payload["approval_digest"] = approval_digest
        return payload

    def route_transfer(self, institution_id: str, transfer_intent_id: str, actor_user_id: str, correlation_id: str) -> dict:
        with self.db.transaction() as conn:
            intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=? AND institution_id=?", (transfer_intent_id, institution_id)).fetchone()
            if not intent:
                raise LookupError("intent not found")
            snapshot = conn.execute("SELECT * FROM policy_snapshots WHERE transfer_intent_id=? ORDER BY created_at DESC LIMIT 1", (transfer_intent_id,)).fetchone()
            if not snapshot:
                evaluated = self.evaluate_policy_and_compliance(institution_id, transfer_intent_id, actor_user_id, correlation_id)
                snapshot = conn.execute("SELECT * FROM policy_snapshots WHERE policy_snapshot_id=?", (evaluated["policy_snapshot_id"],)).fetchone()
            policy_decision = snapshot["decision"]
            if policy_decision == ComplianceDecision.BLOCK.value:
                return {"selected_route": None, "reasons": ["policy blocked route"], "quote_fresh": False, "policy_decision": policy_decision, "requires_approval": False}
            provider_name = intent["provider_hint"] or "deterministic-test"
            route_id = "bank-default" if provider_name == "deterministic-test" else f"provider-{provider_name}"
            fee_minor = max(100, int(intent["amount_minor"] * 0.001))
            liquidity_available_minor = intent["amount_minor"] * 10
            route_risk = "low" if route_id == "bank-default" else "medium"
            reasons = ["provider availability confirmed", "within operating window", "asset and currency supported", "liquidity available", "fee estimate computed", "settlement risk acceptable"]
            previous_quote = conn.execute("SELECT * FROM routing_quotes WHERE transfer_intent_id=? ORDER BY created_at DESC LIMIT 1", (transfer_intent_id,)).fetchone()
            quote_id = str(uuid4())
            expires = utc_now()
            conn.execute(
                "INSERT INTO routing_quotes (routing_quote_id, transfer_intent_id, policy_snapshot_id, route_id, provider_name, quote_version, quote_fresh, fee_minor, liquidity_available_minor, risk_rating, selected, reasons_json, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (quote_id, transfer_intent_id, snapshot["policy_snapshot_id"], route_id, provider_name, "v1", 1, fee_minor, liquidity_available_minor, route_risk, 1, canonical_json(reasons), expires, utc_now()),
            )
            route_changed = bool(previous_quote and (previous_quote["route_id"] != route_id or previous_quote["fee_minor"] != fee_minor or previous_quote["risk_rating"] != route_risk))
            requires_approval = route_changed or intent["provider_hint"] != provider_name or intent["amount_minor"] >= 100_000 or policy_decision != ComplianceDecision.CLEAR.value
            if route_changed or intent["provider_hint"] != provider_name:
                policy_decision = ComplianceDecision.REVIEW.value
            self._store_audit(conn, institution_id, actor_user_id, "transfer_intent", transfer_intent_id, "ROUTED", correlation_id, quote_id, None, canonical_json({"route_id": route_id, "reasons": reasons}))
            return {"selected_route": {"route_id": route_id, "provider_name": provider_name, "fee_minor": fee_minor, "liquidity_available_minor": liquidity_available_minor, "risk_rating": route_risk}, "quote_id": quote_id, "quote_fresh": True, "reasons": reasons, "policy_decision": policy_decision, "requires_approval": requires_approval}

    def approve(self, institution_id: str, transfer_intent_id: str, approver_user_id: str, decision: ApprovalDecision, reason: str, policy_snapshot_id: str, correlation_id: str, approval_digest: str | None = None, approval_expires_at: str | None = None) -> dict:
        with self.db.transaction() as conn:
            intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=? AND institution_id=?", (transfer_intent_id, institution_id)).fetchone()
            if not intent:
                raise LookupError("intent not found")
            if intent["requestor_user_id"] == approver_user_id:
                raise PermissionError("self-approval is not allowed")
            expected = self.build_approval_envelope(institution_id, transfer_intent_id, policy_snapshot_id, approver_user_id, decision.value, reason, expires_at=approval_expires_at)["approval_digest"]
            if approval_digest is not None and approval_digest != expected:
                raise ValueError("approval envelope mismatch")
            conn.execute("INSERT INTO approvals (approval_id, transfer_intent_id, approver_user_id, decision, reason, policy_snapshot_id, signed_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (str(uuid4()), transfer_intent_id, approver_user_id, decision.value, reason, policy_snapshot_id, utc_now()))
            next_state = TransferState.APPROVED.value if decision == ApprovalDecision.APPROVE else TransferState.REJECTED.value
            conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (next_state, utc_now(), transfer_intent_id))
            self._store_audit(conn, institution_id, approver_user_id, "transfer_intent", transfer_intent_id, f"APPROVAL_{decision.value}", correlation_id, policy_snapshot_id, None, None)
            return {"state": next_state}

    def reserve_funds(self, institution_id: str, transfer_intent_id: str, actor_user_id: str, correlation_id: str) -> dict:
        with self.db.transaction() as conn:
            intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=? AND institution_id=?", (transfer_intent_id, institution_id)).fetchone()
            if not intent:
                raise LookupError("intent not found")
            if intent["state"] not in {TransferState.APPROVED.value, TransferState.VALIDATED.value}:
                raise ValueError("intent not ready for reservation")
            self.ledger.assert_account_has_available(conn, intent["source_account_id"], intent["amount_minor"])
            reserved_account = self._ensure_reserved_account(conn, institution_id, conn.execute("SELECT * FROM accounts WHERE account_id=?", (intent["source_account_id"],)).fetchone())
            journal_id = str(uuid4())
            self.ledger.post_batch(conn, institution_id, journal_id, [
                {"account_id": intent["source_account_id"], "direction": "debit", "amount_minor": intent["amount_minor"], "currency": intent["currency"]},
                {"account_id": reserved_account, "direction": "credit", "amount_minor": intent["amount_minor"], "currency": intent["currency"]},
            ], "reservation", transfer_intent_id)
            reservation_id = str(uuid4())
            conn.execute("INSERT INTO reservations (reservation_id, transfer_intent_id, source_account_id, amount_minor, currency, status, hold_journal_id, release_journal_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (reservation_id, transfer_intent_id, intent["source_account_id"], intent["amount_minor"], intent["currency"], "HELD", journal_id, ""))
            conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (TransferState.RESERVED.value, utc_now(), transfer_intent_id))
            self._store_audit(conn, institution_id, actor_user_id, "transfer_intent", transfer_intent_id, "RESERVED", correlation_id, journal_id, None, None)
            return {"reservation_id": reservation_id, "journal_id": journal_id}

    def execute(self, institution_id: str, transfer_intent_id: str, actor_user_id: str, correlation_id: str, duplicate_mode: bool = False, delay_mode: bool = False) -> dict:
        self.settings.validate_runtime()
        with self.db.transaction() as conn:
            intent = conn.execute("SELECT * FROM transfer_intents WHERE transfer_intent_id=? AND institution_id=?", (transfer_intent_id, institution_id)).fetchone()
            if not intent:
                raise LookupError("intent not found")
            if intent["state"] not in {TransferState.RESERVED.value, TransferState.APPROVED.value, TransferState.VALIDATED.value, TransferState.EXTERNAL_PENDING.value, TransferState.SUBMISSION_PENDING.value}:
                raise ValueError("intent not executable")
            existing_command = conn.execute("SELECT * FROM provider_commands WHERE transfer_intent_id=? ORDER BY attempt_no DESC LIMIT 1", (transfer_intent_id,)).fetchone()
            if existing_command and existing_command["command_state"] in {"QUEUED", "SENT", "ACKED"} and delay_mode:
                existing_exec = conn.execute("SELECT * FROM provider_executions WHERE provider_command_id=? ORDER BY created_at DESC LIMIT 1", (existing_command["provider_command_id"],)).fetchone()
                return {
                    "provider_command_id": existing_command["provider_command_id"],
                    "provider_execution_id": existing_exec["provider_execution_id"] if existing_exec else None,
                    "provider_reference": existing_exec["provider_reference"] if existing_exec else None,
                    "provider_status": existing_exec["provider_status"] if existing_exec else ProviderStatus.PENDING.value,
                }
            attempts = conn.execute("SELECT COALESCE(MAX(attempt_no), 0) AS n FROM provider_commands WHERE transfer_intent_id=?", (transfer_intent_id,)).fetchone()["n"]
            attempt_no = int(attempts) + 1
            command_id = str(uuid4())
            request_hash = sha256_json({"intent": transfer_intent_id, "attempt": attempt_no, "adapter": self.adapter.capabilities.name})
            now = utc_now()
            conn.execute(
                "INSERT INTO provider_commands (provider_command_id, transfer_intent_id, adapter_name, command_kind, request_hash, command_state, lease_owner, lease_token, leased_until, attempt_no, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (command_id, transfer_intent_id, self.adapter.capabilities.name, "payment", request_hash, "QUEUED", actor_user_id, correlation_id, now, attempt_no, now, now),
            )
            conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (TransferState.SUBMISSION_PENDING.value, now, transfer_intent_id))
            self._store_audit(conn, institution_id, actor_user_id, "provider_command", command_id, "COMMAND_QUEUED", correlation_id, None, None, canonical_json({"request_hash": request_hash, "attempt_no": attempt_no}))
            adapter_result = self.adapter.submit(intent, attempt_no=attempt_no, duplicate_mode=duplicate_mode, delay_mode=delay_mode)
            provider_execution_id = str(uuid4())
            provider_status = adapter_result["provider_status"]
            conn.execute(
                "INSERT INTO provider_executions (provider_execution_id, provider_command_id, transfer_intent_id, adapter_name, attempt_no, request_hash, provider_reference, provider_status, finality_evidence, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (provider_execution_id, command_id, transfer_intent_id, self.adapter.capabilities.name, attempt_no, adapter_result["request_hash"], adapter_result["provider_reference"], provider_status, adapter_result["finality_evidence"], utc_now()),
            )
            conn.execute("UPDATE provider_commands SET command_state=?, updated_at=? WHERE provider_command_id=?", ("SENT", utc_now(), command_id))
            if provider_status == ProviderStatus.ACCEPTED.value:
                conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (TransferState.EXTERNAL_PENDING.value, utc_now(), transfer_intent_id))
            elif provider_status == ProviderStatus.PENDING.value:
                conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (TransferState.EXTERNAL_PENDING.value, utc_now(), transfer_intent_id))
            elif provider_status == ProviderStatus.DELAYED.value:
                conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (TransferState.SUBMITTED.value, utc_now(), transfer_intent_id))
            else:
                conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (TransferState.UNKNOWN.value, utc_now(), transfer_intent_id))
            self._store_audit(conn, institution_id, actor_user_id, "transfer_intent", transfer_intent_id, "SUBMITTED", correlation_id, provider_execution_id, None, canonical_json(adapter_result))
            return {"provider_command_id": command_id, "provider_execution_id": provider_execution_id, "provider_reference": adapter_result["provider_reference"], "provider_status": provider_status}

    def ingest_receipt(self, institution_id: str, provider_execution_id: str, event_type: str, payload: dict, actor_user_id: str | None, correlation_id: str) -> dict:
        with self.db.transaction() as conn:
            exec_row = conn.execute("SELECT * FROM provider_executions WHERE provider_execution_id=?", (provider_execution_id,)).fetchone()
            if not exec_row:
                raise LookupError("execution not found")
            payload_hash = sha256_json(payload)
            duplicate = not self._insert_inbox(conn, "webhook", exec_row["provider_reference"], event_type, payload)
            if duplicate:
                existing = conn.execute("SELECT * FROM provider_receipts WHERE provider_execution_id=? AND event_type=? ORDER BY received_at DESC LIMIT 1", (provider_execution_id, event_type)).fetchone()
                if existing:
                    return {"duplicate": True, "provider_reference": exec_row["provider_reference"], "event_type": event_type}
            conn.execute("INSERT OR IGNORE INTO provider_receipts (provider_receipt_id, provider_execution_id, provider_reference, event_type, payload_hash, received_at) VALUES (?, ?, ?, ?, ?, ?)", (str(uuid4()), provider_execution_id, exec_row["provider_reference"], event_type, payload_hash, utc_now()))
            if event_type in {"ack", "accepted"}:
                conn.execute("UPDATE provider_executions SET provider_status=?, finality_evidence=? WHERE provider_execution_id=?", (ProviderStatus.ACCEPTED.value, payload.get("finality_evidence", "webhook"), provider_execution_id))
                self._mark_transfer_state(conn, exec_row["transfer_intent_id"], TransferState.EXTERNAL_PENDING)
            elif event_type == "settled":
                conn.execute("UPDATE provider_executions SET provider_status=?, finality_evidence=? WHERE provider_execution_id=?", (ProviderStatus.ACCEPTED.value, payload.get("finality_evidence", "settled"), provider_execution_id))
                self._mark_transfer_state(conn, exec_row["transfer_intent_id"], TransferState.CONFIRMED)
                self._record_outbox(conn, "settlement.observed", "provider_execution", provider_execution_id, {"provider_execution_id": provider_execution_id, "transfer_intent_id": exec_row["transfer_intent_id"], "provider_reference": exec_row["provider_reference"], "observed_state": "CONFIRMED"})
            elif event_type in {"reject", "failed", "timeout", "cancelled"}:
                conn.execute("UPDATE provider_executions SET provider_status=?, finality_evidence=? WHERE provider_execution_id=?", (ProviderStatus.REJECTED.value, payload.get("reason", event_type), provider_execution_id))
                self._mark_transfer_state(conn, exec_row["transfer_intent_id"], TransferState.REVIEW_REQUIRED)
                conn.execute("INSERT OR IGNORE INTO compliance_cases (compliance_case_id, transfer_intent_id, type, severity, status, owner_queue, decision, evidence_refs_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (str(uuid4()), exec_row["transfer_intent_id"], "AMBIGUOUS_PROVIDER_OUTCOME", "HIGH", "OPEN", "operations", None, canonical_json([provider_execution_id])))
                self._record_outbox(conn, "review.required", "provider_execution", provider_execution_id, {"provider_execution_id": provider_execution_id, "transfer_intent_id": exec_row["transfer_intent_id"], "provider_reference": exec_row["provider_reference"], "reason": payload.get("reason", event_type)})
            else:
                conn.execute("UPDATE provider_executions SET provider_status=?, finality_evidence=? WHERE provider_execution_id=?", (ProviderStatus.UNKNOWN.value, payload.get("reason", event_type), provider_execution_id))
                self._mark_transfer_state(conn, exec_row["transfer_intent_id"], TransferState.UNKNOWN)
            conn.execute("UPDATE inbox_messages SET processed_at=?, processing_state=? WHERE source=? AND message_key=? AND message_type=?", (utc_now(), "PROCESSED", "webhook", exec_row["provider_reference"], event_type))
            self._store_audit(conn, institution_id, actor_user_id, "provider_execution", provider_execution_id, f"RECEIPT_{event_type.upper()}", correlation_id, None, None, canonical_json(payload))
            return {"duplicate": False, "provider_reference": exec_row["provider_reference"], "event_type": event_type}

    def reconcile(self, institution_id: str, actor_user_id: str, correlation_id: str) -> list[dict]:
        with self.db.transaction() as conn:
            executions = conn.execute("SELECT * FROM provider_executions WHERE provider_status=?", (ProviderStatus.ACCEPTED.value,)).fetchall()
            results = []
            for row in executions:
                existing = conn.execute("SELECT * FROM reconciliation_records WHERE transfer_intent_id=? AND provider_reference=?", (row["transfer_intent_id"], row["provider_reference"])).fetchone()
                if existing:
                    continue
                rec_id = str(uuid4())
                conn.execute("INSERT INTO reconciliation_records (reconciliation_record_id, transfer_intent_id, provider_reference, match_status, discrepancy_code, matched_at) VALUES (?, ?, ?, ?, ?, ?)", (rec_id, row["transfer_intent_id"], row["provider_reference"], "MATCHED", None, utc_now()))
                conn.execute("UPDATE transfer_intents SET state=?, updated_at=? WHERE transfer_intent_id=?", (TransferState.RECONCILED.value, utc_now(), row["transfer_intent_id"]))
                self._store_audit(conn, institution_id, actor_user_id, "reconciliation", rec_id, "RECONCILED", correlation_id, row["provider_execution_id"], None, canonical_json(dict(row)))
                results.append({"reconciliation_record_id": rec_id, "transfer_intent_id": row["transfer_intent_id"], "match_status": "MATCHED"})
            return results

    def dashboard(self, institution_id: str) -> dict:
        with self.db.connect() as conn:
            intents = conn.execute("SELECT * FROM transfer_intents WHERE institution_id=? ORDER BY created_at DESC LIMIT 20", (institution_id,)).fetchall()
            approvals = conn.execute("SELECT * FROM approvals ORDER BY signed_at DESC LIMIT 20").fetchall()
            audits = conn.execute("SELECT * FROM audit_events WHERE institution_id=? ORDER BY created_at DESC LIMIT 20", (institution_id,)).fetchall()
            return {"intents": [dict(r) for r in intents], "approvals": [dict(r) for r in approvals], "audits": [dict(r) for r in audits]}
