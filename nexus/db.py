from __future__ import annotations

from contextlib import contextmanager
import sqlite3
from pathlib import Path
from typing import Iterable

from .config import Settings
from .utils import utc_now


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS institutions (
  institution_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  default_currency TEXT NOT NULL,
  jurisdiction TEXT NOT NULL,
  status TEXT NOT NULL,
  custody_mode INTEGER NOT NULL,
  signing_mode TEXT NOT NULL,
  legal_entity_id TEXT
);

CREATE TABLE IF NOT EXISTS users (
  user_id TEXT PRIMARY KEY,
  institution_id TEXT NOT NULL REFERENCES institutions(institution_id) ON DELETE CASCADE,
  tenant_id TEXT,
  email TEXT NOT NULL,
  role TEXT NOT NULL,
  password_salt TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  status TEXT NOT NULL,
  UNIQUE(institution_id, email)
);

CREATE TABLE IF NOT EXISTS tenants (
  tenant_id TEXT PRIMARY KEY,
  institution_id TEXT NOT NULL REFERENCES institutions(institution_id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE(institution_id, name)
);

CREATE TABLE IF NOT EXISTS accounts (
  account_id TEXT PRIMARY KEY,
  institution_id TEXT NOT NULL REFERENCES institutions(institution_id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  currency TEXT NOT NULL,
  bucket_kind TEXT NOT NULL,
  status TEXT NOT NULL,
  UNIQUE(institution_id, name)
);

CREATE TABLE IF NOT EXISTS transfer_intents (
  transfer_intent_id TEXT PRIMARY KEY,
  institution_id TEXT NOT NULL REFERENCES institutions(institution_id) ON DELETE CASCADE,
  source_account_id TEXT NOT NULL REFERENCES accounts(account_id),
  destination_account_id TEXT NOT NULL REFERENCES accounts(account_id),
  amount_minor INTEGER NOT NULL,
  currency TEXT NOT NULL,
  memo TEXT NOT NULL,
  provider_hint TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  requestor_user_id TEXT NOT NULL REFERENCES users(user_id),
  state TEXT NOT NULL,
  risk_flags_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(institution_id, idempotency_key)
);

CREATE TABLE IF NOT EXISTS policy_snapshots (
  policy_snapshot_id TEXT PRIMARY KEY,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  policy_version TEXT NOT NULL,
  inputs_json TEXT NOT NULL,
  decision TEXT NOT NULL,
  reasons_json TEXT NOT NULL,
  approving_principals_json TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS routing_quotes (
  routing_quote_id TEXT PRIMARY KEY,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  policy_snapshot_id TEXT NOT NULL REFERENCES policy_snapshots(policy_snapshot_id),
  route_id TEXT NOT NULL,
  provider_name TEXT NOT NULL,
  quote_version TEXT NOT NULL,
  quote_fresh INTEGER NOT NULL,
  fee_minor INTEGER NOT NULL,
  liquidity_available_minor INTEGER NOT NULL,
  risk_rating TEXT NOT NULL,
  selected INTEGER NOT NULL,
  reasons_json TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE(transfer_intent_id, route_id, quote_version)
);

CREATE TABLE IF NOT EXISTS approvals (
  approval_id TEXT PRIMARY KEY,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  approver_user_id TEXT NOT NULL REFERENCES users(user_id),
  decision TEXT NOT NULL,
  reason TEXT NOT NULL,
  policy_snapshot_id TEXT NOT NULL REFERENCES policy_snapshots(policy_snapshot_id),
  signed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reservations (
  reservation_id TEXT PRIMARY KEY,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  source_account_id TEXT NOT NULL REFERENCES accounts(account_id),
  amount_minor INTEGER NOT NULL,
  currency TEXT NOT NULL,
  status TEXT NOT NULL,
  hold_journal_id TEXT NOT NULL,
  release_journal_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_commands (
  provider_command_id TEXT PRIMARY KEY,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  adapter_name TEXT NOT NULL,
  command_kind TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  command_state TEXT NOT NULL,
  lease_owner TEXT,
  lease_token TEXT,
  leased_until TEXT,
  attempt_no INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(transfer_intent_id, attempt_no),
  UNIQUE(adapter_name, request_hash)
);

CREATE TABLE IF NOT EXISTS provider_executions (
  provider_execution_id TEXT PRIMARY KEY,
  provider_command_id TEXT NOT NULL REFERENCES provider_commands(provider_command_id) ON DELETE CASCADE,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  adapter_name TEXT NOT NULL,
  attempt_no INTEGER NOT NULL,
  request_hash TEXT NOT NULL,
  provider_reference TEXT NOT NULL,
  provider_status TEXT NOT NULL,
  finality_evidence TEXT,
  created_at TEXT NOT NULL,
  UNIQUE(adapter_name, provider_reference),
  UNIQUE(transfer_intent_id, attempt_no)
);

CREATE TABLE IF NOT EXISTS provider_receipts (
  provider_receipt_id TEXT PRIMARY KEY,
  provider_execution_id TEXT NOT NULL REFERENCES provider_executions(provider_execution_id) ON DELETE CASCADE,
  provider_reference TEXT NOT NULL,
  event_type TEXT NOT NULL,
  payload_hash TEXT NOT NULL,
  received_at TEXT NOT NULL,
  UNIQUE(provider_reference, event_type, payload_hash)
);

CREATE TABLE IF NOT EXISTS reconciliation_records (
  reconciliation_record_id TEXT PRIMARY KEY,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  provider_reference TEXT NOT NULL,
  match_status TEXT NOT NULL,
  discrepancy_code TEXT,
  matched_at TEXT,
  UNIQUE(transfer_intent_id, provider_reference)
);

CREATE TABLE IF NOT EXISTS compliance_cases (
  compliance_case_id TEXT PRIMARY KEY,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  type TEXT NOT NULL,
  severity TEXT NOT NULL,
  status TEXT NOT NULL,
  owner_queue TEXT NOT NULL,
  decision TEXT,
  evidence_refs_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS journal_entries (
  journal_entry_id TEXT PRIMARY KEY,
  journal_id TEXT NOT NULL,
  institution_id TEXT NOT NULL REFERENCES institutions(institution_id) ON DELETE CASCADE,
  account_id TEXT NOT NULL REFERENCES accounts(account_id),
  direction TEXT NOT NULL,
  amount_minor INTEGER NOT NULL,
  currency TEXT NOT NULL,
  source_type TEXT NOT NULL,
  source_id TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
  audit_event_id TEXT PRIMARY KEY,
  institution_id TEXT NOT NULL REFERENCES institutions(institution_id) ON DELETE CASCADE,
  actor_user_id TEXT,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  correlation_id TEXT NOT NULL,
  causation_id TEXT,
  before_json TEXT,
  after_json TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  session_id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL,
  revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS inbox_messages (
  inbox_message_id TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  message_key TEXT NOT NULL,
  message_type TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  received_at TEXT NOT NULL,
  processed_at TEXT,
  processing_state TEXT NOT NULL,
  UNIQUE(source, message_key, message_type)
);

CREATE TABLE IF NOT EXISTS outbox_messages (
  message_id TEXT PRIMARY KEY,
  topic TEXT NOT NULL,
  aggregate_type TEXT NOT NULL,
  aggregate_id TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  available_at TEXT NOT NULL,
  published_at TEXT
);
"""

class Database:
    def __init__(self, settings: Settings):
        settings.validate_runtime()
        self.settings = settings
        self.path = settings.database_path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def transaction(self):
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _ensure_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)
