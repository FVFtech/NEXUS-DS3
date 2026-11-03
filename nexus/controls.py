"""Institution controls persisted in the append-only audit journal.

Pausing stops new reservation/submission decisions. It cannot recall a command
already committed before the pause. Reconciliation and safe cancellation remain
available. Configuration changes never turn on a live adapter.
"""
from __future__ import annotations

import json
from uuid import uuid4

from .ledger import positive_minor


def latest(conn, institution_id, entity_type, entity_id, event_type):
    return conn.execute(
        "SELECT * FROM audit_events WHERE institution_id=? AND entity_type=? AND entity_id=? AND event_type=? ORDER BY created_at DESC,audit_event_id DESC LIMIT 1",
        (institution_id, entity_type, entity_id, event_type),
    ).fetchone()


def risk_policy(conn, institution_id, currency):
    event = latest(conn, institution_id, "risk_policy", currency, "LIMITS_APPROVED")
    return json.loads(event["after_json"]) if event else None


def assert_not_paused(conn, institution_id):
    event = latest(conn, institution_id, "execution_control", institution_id, "EXECUTION_CONTROL_CHANGED")
    if event and json.loads(event["after_json"])["paused"]:
        raise PermissionError("new financial instructions are paused")


def assert_limits(conn, intent, *, reserving=False):
    policy = risk_policy(conn, intent["institution_id"], intent["currency"])
    if policy is None:
        return
    if intent["amount_minor"] > policy["max_transfer_minor"]:
        raise ValueError("institution transfer limit exceeded")
    if reserving:
        # Every successful hold consumes today's budget, including later releases.
        # Keeping releases in the total prevents cancellation/rebooking bypasses.
        from .utils import utc_now
        since = utc_now()[:10] + "T00:00:00+00:00"
        rows = conn.execute(
            "SELECT r.amount_minor FROM reservations r JOIN transfer_intents ti ON ti.transfer_intent_id=r.transfer_intent_id JOIN journal_batches jb ON jb.journal_id=r.hold_journal_id WHERE ti.institution_id=? AND r.currency=? AND jb.created_at>=? AND ti.transfer_intent_id<>?",
            (intent["institution_id"], intent["currency"], since, intent["transfer_intent_id"]),
        ).fetchall()
        if sum(row["amount_minor"] for row in rows) + intent["amount_minor"] > policy["daily_limit_minor"]:
            raise ValueError("institution UTC daily reservation limit exceeded")


class InstitutionControls:
    def __init__(self, service):
        self.service = service

    def set_paused(self, institution_id, actor_id, paused, reason, correlation_id):
        if type(paused) is not bool or not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 2000:
            raise ValueError("boolean paused state and a nonempty bounded reason required")
        svc = self.service
        with svc.db.transaction() as conn:
            svc._actor(conn, institution_id, actor_id, {"Admin", "Operator"} if paused else {"Admin"})
            previous = latest(conn, institution_id, "execution_control", institution_id, "EXECUTION_CONTROL_CHANGED")
            if not paused and previous and json.loads(previous["after_json"])["paused"] and previous["actor_user_id"] == actor_id:
                raise PermissionError("an independent administrator must authorize resumption")
            state = {"paused": paused, "reason": reason}
            self._record(conn, institution_id, actor_id, "execution_control", institution_id,
                         "EXECUTION_CONTROL_CHANGED", correlation_id, state)
            return state

    def propose_limits(self, institution_id, actor_id, currency, max_transfer_minor, daily_limit_minor, reason, correlation_id):
        positive_minor(max_transfer_minor)
        positive_minor(daily_limit_minor)
        if daily_limit_minor < max_transfer_minor:
            raise ValueError("daily limit cannot be smaller than per-transfer limit")
        if not isinstance(currency, str) or len(currency) != 3 or not currency.isascii() or not currency.isalpha() or not currency.isupper():
            raise ValueError("uppercase three-letter currency required")
        if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 2000:
            raise ValueError("bounded reason required")
        proposal_id = str(uuid4())
        with self.service.db.transaction() as conn:
            self.service._actor(conn, institution_id, actor_id, {"Admin"})
            policy = {"proposal_id": proposal_id, "proposed_by": actor_id, "currency": currency,
                      "max_transfer_minor": max_transfer_minor, "daily_limit_minor": daily_limit_minor, "reason": reason}
            self._record(conn, institution_id, actor_id, "risk_proposal", proposal_id, "LIMITS_PROPOSED", correlation_id, policy)
        return policy

    def approve_limits(self, institution_id, actor_id, proposal_id, correlation_id):
        svc = self.service
        with svc.db.transaction() as conn:
            svc._actor(conn, institution_id, actor_id, {"Admin", "Approver"})
            event = latest(conn, institution_id, "risk_proposal", proposal_id, "LIMITS_PROPOSED")
            if not event:
                raise LookupError("risk proposal not found")
            policy = json.loads(event["after_json"])
            if actor_id == policy["proposed_by"]:
                raise PermissionError("independent policy approver required")
            svc._actor(conn, institution_id, policy["proposed_by"], {"Admin"})
            if latest(conn, institution_id, "risk_proposal", proposal_id, "LIMITS_ACTIVATED"):
                raise ValueError("proposal already activated; submit a new version")
            policy.update(version=proposal_id, approved_by=actor_id)
            self._record(conn, institution_id, actor_id, "risk_policy", policy["currency"], "LIMITS_APPROVED", correlation_id, policy)
            self._record(conn, institution_id, actor_id, "risk_proposal", proposal_id, "LIMITS_ACTIVATED", correlation_id, {"version": proposal_id})
            return policy

    def _record(self, conn, institution, actor, entity_type, entity_id, event, correlation, payload):
        from .utils import canonical_json
        self.service._store_audit(conn, institution, actor, entity_type, entity_id, event, correlation, None, None, canonical_json(payload))
