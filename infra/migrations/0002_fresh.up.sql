-- Fresh PostgreSQL database only. Legacy databases require reviewed migration.
BEGIN;



CREATE TABLE IF NOT EXISTS schema_version (version BIGINT PRIMARY KEY);
INSERT INTO schema_version (version) VALUES (2);

CREATE TABLE IF NOT EXISTS institutions (
  institution_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  default_currency TEXT NOT NULL,
  jurisdiction TEXT NOT NULL,
  status TEXT NOT NULL,
  custody_mode BIGINT NOT NULL,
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
  UNIQUE(institution_id, email),
  UNIQUE(user_id, institution_id)
);

CREATE TABLE IF NOT EXISTS oidc_identities (
  identity_id TEXT PRIMARY KEY,
  issuer TEXT NOT NULL,
  subject TEXT NOT NULL,
  user_id TEXT NOT NULL REFERENCES users(user_id),
  UNIQUE(issuer, subject)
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
  UNIQUE(institution_id, name),
  UNIQUE(account_id, institution_id, currency)
);

CREATE TABLE IF NOT EXISTS transfer_intents (
  transfer_intent_id TEXT PRIMARY KEY,
  institution_id TEXT NOT NULL REFERENCES institutions(institution_id) ON DELETE CASCADE,
  source_account_id TEXT NOT NULL REFERENCES accounts(account_id),
  destination_account_id TEXT NOT NULL REFERENCES accounts(account_id),
  amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
  currency TEXT NOT NULL,
  memo TEXT NOT NULL,
  provider_hint TEXT NOT NULL,
  idempotency_key TEXT NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 200),
  request_hash TEXT NOT NULL,
  requestor_user_id TEXT NOT NULL REFERENCES users(user_id),
  state TEXT NOT NULL,
  risk_flags_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(institution_id, idempotency_key),
  FOREIGN KEY(source_account_id, institution_id, currency) REFERENCES accounts(account_id, institution_id, currency),
  FOREIGN KEY(destination_account_id, institution_id, currency) REFERENCES accounts(account_id, institution_id, currency),
  FOREIGN KEY(requestor_user_id, institution_id) REFERENCES users(user_id, institution_id)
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
  quote_fresh BIGINT NOT NULL,
  fee_minor BIGINT NOT NULL,
  liquidity_available_minor BIGINT NOT NULL,
  risk_rating TEXT NOT NULL,
  selected BIGINT NOT NULL,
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
  signed_at TEXT NOT NULL,
  approval_digest TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  UNIQUE(transfer_intent_id, approver_user_id, policy_snapshot_id)
);

CREATE TABLE IF NOT EXISTS reservations (
  reservation_id TEXT PRIMARY KEY,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  source_account_id TEXT NOT NULL REFERENCES accounts(account_id),
  amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
  currency TEXT NOT NULL,
  status TEXT NOT NULL,
  hold_journal_id TEXT NOT NULL,
  release_journal_id TEXT NOT NULL,
  UNIQUE(transfer_intent_id)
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
  attempt_no BIGINT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(transfer_intent_id),
  UNIQUE(adapter_name, request_hash)
);

CREATE TABLE IF NOT EXISTS provider_executions (
  provider_execution_id TEXT PRIMARY KEY,
  provider_command_id TEXT NOT NULL REFERENCES provider_commands(provider_command_id) ON DELETE CASCADE,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  adapter_name TEXT NOT NULL,
  attempt_no BIGINT NOT NULL,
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

CREATE TABLE IF NOT EXISTS journal_batches (
  journal_id TEXT PRIMARY KEY,
  institution_id TEXT NOT NULL REFERENCES institutions(institution_id),
  request_hash TEXT NOT NULL,
  entry_count BIGINT NOT NULL CHECK (entry_count >= 2),
  source_type TEXT NOT NULL,
  source_id TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS journal_entries (
  journal_entry_id TEXT PRIMARY KEY,
  journal_id TEXT NOT NULL REFERENCES journal_batches(journal_id) DEFERRABLE INITIALLY DEFERRED,
  institution_id TEXT NOT NULL REFERENCES institutions(institution_id) ON DELETE CASCADE,
  account_id TEXT NOT NULL REFERENCES accounts(account_id),
  direction TEXT NOT NULL CHECK (direction IN ('debit', 'credit')),
  amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
  currency TEXT NOT NULL,
  source_type TEXT NOT NULL,
  source_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  FOREIGN KEY(account_id, institution_id, currency) REFERENCES accounts(account_id, institution_id, currency)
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

CREATE INDEX IF NOT EXISTS idx_transfer_institution_state ON transfer_intents(institution_id, state);
CREATE INDEX IF NOT EXISTS idx_provider_intent ON provider_executions(transfer_intent_id);
CREATE INDEX IF NOT EXISTS idx_journal_account ON journal_entries(account_id);
CREATE INDEX IF NOT EXISTS idx_audit_institution ON audit_events(institution_id, created_at);

CREATE FUNCTION nexus_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'append-only table'; END;
$$;
CREATE FUNCTION nexus_journal_open() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF EXISTS (SELECT 1 FROM journal_batches WHERE journal_id=NEW.journal_id) THEN
  RAISE EXCEPTION 'journal batch already posted';
 END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER journal_entries_closed BEFORE INSERT ON journal_entries
FOR EACH ROW EXECUTE FUNCTION nexus_journal_open();
CREATE FUNCTION nexus_journal_balanced() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (SELECT COUNT(*) FROM journal_entries WHERE journal_id=NEW.journal_id) != NEW.entry_count THEN
  RAISE EXCEPTION 'journal entry count mismatch';
 END IF;
 IF EXISTS (SELECT currency FROM journal_entries WHERE journal_id=NEW.journal_id GROUP BY currency
  HAVING SUM(CASE WHEN direction='credit' THEN amount_minor ELSE -amount_minor END) != 0) THEN
  RAISE EXCEPTION 'unbalanced journal';
 END IF;
 IF EXISTS (SELECT 1 FROM journal_entries WHERE journal_id=NEW.journal_id AND
  (institution_id != NEW.institution_id OR source_type != NEW.source_type OR source_id != NEW.source_id)) THEN
  RAISE EXCEPTION 'journal provenance mismatch';
 END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER journal_batches_balanced BEFORE INSERT ON journal_batches
FOR EACH ROW EXECUTE FUNCTION nexus_journal_balanced();
CREATE TRIGGER journal_entries_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON journal_entries FOR EACH STATEMENT EXECUTE FUNCTION nexus_append_only();
CREATE TRIGGER journal_batches_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON journal_batches FOR EACH STATEMENT EXECUTE FUNCTION nexus_append_only();
CREATE TRIGGER audit_events_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_events FOR EACH STATEMENT EXECUTE FUNCTION nexus_append_only();

COMMIT;
