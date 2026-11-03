"""At-least-once outbox delivery and transactional idempotent consumption.

Sinks must durably acknowledge the stable message ID and exact payload digest.
Concurrent dispatchers may redeliver; consumers must deduplicate. No database
transaction spans publishing. A caller must apply bounded scheduling/backoff
and a qualified broker's dead-letter policy in a deployed integration.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Protocol
from uuid import uuid4

from .utils import canonical_json, utc_now


@dataclass(frozen=True)
class DeliveryReceipt:
    message_id: str
    payload_sha256: str


class EventSink(Protocol):
    def publish(self, message_id: str, payload: bytes) -> DeliveryReceipt: ...


def bounded_batch(limit):
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("batch size must be 1 to 1000")
    return limit


def validate_event(event):
    if not isinstance(event, dict) or event.get("schema_version") != 1:
        raise ValueError("unsupported event schema")
    for field in ("message_id", "institution_id", "topic", "aggregate_type", "aggregate_id"):
        if not isinstance(event.get(field), str) or not 1 <= len(event[field]) <= 200:
            raise ValueError("bounded event identity required")
    if not isinstance(event.get("data"), dict):
        raise ValueError("event data must be an object")
    payload = canonical_json(event).encode()
    if len(payload) > 1_048_576:
        raise ValueError("event exceeds maximum payload size")
    return payload


class OutboxDispatcher:
    def __init__(self, db, sink: EventSink):
        self.db, self.sink = db, sink

    def run_once(self, limit=100):
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM outbox_messages WHERE published_at IS NULL AND available_at<=? ORDER BY available_at,message_id LIMIT ?",
                (utc_now(), bounded_batch(limit)),
            ).fetchall()
        published = 0
        for row in rows:
            stored = json.loads(row["payload_json"])
            event = {"schema_version": 1, "message_id": row["message_id"],
                     "institution_id": stored["institution_id"], "topic": row["topic"],
                     "aggregate_type": row["aggregate_type"], "aggregate_id": row["aggregate_id"],
                     "data": stored["data"]}
            payload = validate_event(event)
            digest = hashlib.sha256(payload).hexdigest()
            receipt = self.sink.publish(row["message_id"], payload)
            if receipt != DeliveryReceipt(row["message_id"], digest):
                raise ValueError("sink did not acknowledge the exact event")
            # A crash before this transaction safely redelivers the SAME event.
            with self.db.transaction() as conn:
                updated = conn.execute(
                    "UPDATE outbox_messages SET published_at=? WHERE message_id=? AND published_at IS NULL AND payload_json=?",
                    (utc_now(), row["message_id"], row["payload_json"]),
                )
                published += updated.rowcount
        return published


class InboxConsumer:
    def __init__(self, db, source, institution_id):
        if not isinstance(source, str) or not 1 <= len(source) <= 200:
            raise ValueError("trusted configured source required")
        self.db, self.source, self.institution_id = db, source, institution_id

    def consume(self, event, handler):
        payload = validate_event(event)
        if event["institution_id"] != self.institution_id:
            raise PermissionError("event institution mismatch")
        with self.db.transaction() as conn:
            previous = conn.execute(
                "SELECT * FROM inbox_messages WHERE source=? AND message_key=? AND message_type=?",
                (self.source, event["message_id"], event["topic"]),
            ).fetchone()
            if previous:
                if previous["payload_json"].encode() != payload:
                    raise ValueError("conflicting event replay")
                return False
            now = utc_now()
            conn.execute(
                "INSERT INTO inbox_messages (inbox_message_id,source,message_key,message_type,payload_json,received_at,processed_at,processing_state) VALUES (?,?,?,?,?,?,?,?)",
                (str(uuid4()), self.source, event["message_id"], event["topic"], payload.decode(), now, now, "PROCESSED"),
            )
            # The handler may write to THIS transaction; no external side effects.
            handler(conn, event)
        return True
