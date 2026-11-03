"""Deterministic export of append-only audit and accounting evidence.

DirectorySink is a development transport, not a WORM archive or independent
signer. Production requires a separately governed durable sink, retention/legal
hold verification and reconciliation of exported record IDs and digests.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re

from .delivery import DeliveryReceipt, bounded_batch
from .utils import canonical_json


class DirectorySink:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def put_once(self, key, payload):
        if not isinstance(payload, bytes) or len(payload) > 16_777_216:
            raise ValueError("bounded bytes required")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", key) or any(part in {".", ".."} for part in key.split("/")):
            raise ValueError("invalid evidence key")
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not path.resolve().is_relative_to(self.root) or path.is_symlink():
            raise ValueError("evidence path escapes controlled directory")
        digest = hashlib.sha256(payload).hexdigest()
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            if path.read_bytes() != payload:
                raise ValueError("archived evidence conflict")
            return digest
        try:
            with os.fdopen(descriptor, "wb") as output:
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        except BaseException:
            # An incomplete object remains a detectable conflict; never overwrite it.
            raise
        return digest

    def publish(self, message_id, payload):
        digest = self.put_once("events/" + message_id + ".json", payload)
        return DeliveryReceipt(message_id, digest)


class EvidenceExporter:
    def __init__(self, db, sink):
        self.db, self.sink = db, sink

    def export_batch(self, institution_id, kind, *, after=("", ""), limit=100):
        if kind not in {"audit", "journal"}:
            raise ValueError("unsupported evidence kind")
        table, identity = ("audit_events", "audit_event_id") if kind == "audit" else ("journal_batches", "journal_id")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", institution_id):
            raise ValueError("invalid institution identifier")
        with self.db.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM {table} WHERE institution_id=? AND (created_at>? OR (created_at=? AND {identity}>?)) ORDER BY created_at,{identity} LIMIT ?",
                (institution_id, after[0], after[0], after[1], bounded_batch(limit)),
            ).fetchall()
            records = []
            for row in rows:
                record = {"schema_version": 1, "kind": kind, "record": dict(row)}
                if kind == "journal":
                    record["entries"] = [dict(entry) for entry in conn.execute(
                        "SELECT * FROM journal_entries WHERE journal_id=? AND institution_id=? ORDER BY journal_entry_id",
                        (row[identity], institution_id),
                    ).fetchall()]
                records.append(record)
        cursor = after
        for record in records:
            row = record["record"]
            payload = canonical_json(record).encode()
            digest = hashlib.sha256(payload).hexdigest()
            key = f"{institution_id}/{kind}/{hashlib.sha256(row[identity].encode()).hexdigest()}.json"
            if self.sink.put_once(key, payload) != digest:
                raise ValueError("archive did not acknowledge exact evidence")
            cursor = (row["created_at"], row[identity])
        return {"exported": len(records), "cursor": cursor}
