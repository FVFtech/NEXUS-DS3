from __future__ import annotations

from contextlib import contextmanager
import re
import sqlite3

from .config import Settings

SCHEMA_VERSION = 2
# A single writer lock deliberately favors correctness over write throughput.
# It covers all NEXUS financial transactions across ECS tasks, not external calls.
POSTGRES_WRITE_LOCK = 0x4E45585553

COMMON_SCHEMA = r"""


CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY);
INSERT INTO schema_version (version) VALUES (2);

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
  amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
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
  signed_at TEXT NOT NULL,
  approval_digest TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  UNIQUE(transfer_intent_id, approver_user_id, policy_snapshot_id)
);

CREATE TABLE IF NOT EXISTS reservations (
  reservation_id TEXT PRIMARY KEY,
  transfer_intent_id TEXT NOT NULL REFERENCES transfer_intents(transfer_intent_id) ON DELETE CASCADE,
  source_account_id TEXT NOT NULL REFERENCES accounts(account_id),
  amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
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
  attempt_no INTEGER NOT NULL,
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

CREATE TABLE IF NOT EXISTS journal_batches (
  journal_id TEXT PRIMARY KEY,
  institution_id TEXT NOT NULL REFERENCES institutions(institution_id),
  request_hash TEXT NOT NULL,
  entry_count INTEGER NOT NULL CHECK (entry_count >= 2),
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
  amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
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
"""

SQLITE_GUARDS = r"""
CREATE TRIGGER journal_entries_closed BEFORE INSERT ON journal_entries
WHEN EXISTS (SELECT 1 FROM journal_batches WHERE journal_id=NEW.journal_id)
BEGIN SELECT RAISE(ABORT, 'journal batch already posted'); END;
CREATE TRIGGER journal_batches_balanced BEFORE INSERT ON journal_batches
BEGIN
 SELECT CASE WHEN (SELECT COUNT(*) FROM journal_entries WHERE journal_id=NEW.journal_id) != NEW.entry_count
  THEN RAISE(ABORT, 'journal entry count mismatch') END;
 SELECT CASE WHEN EXISTS (
  SELECT currency FROM journal_entries WHERE journal_id=NEW.journal_id GROUP BY currency
  HAVING SUM(CASE WHEN direction='credit' THEN amount_minor ELSE -amount_minor END) != 0
 ) THEN RAISE(ABORT, 'unbalanced journal') END;
 SELECT CASE WHEN EXISTS (
  SELECT 1 FROM journal_entries WHERE journal_id=NEW.journal_id AND
   (institution_id != NEW.institution_id OR source_type != NEW.source_type OR source_id != NEW.source_id)
 ) THEN RAISE(ABORT, 'journal provenance mismatch') END;
END;
CREATE TRIGGER journal_entries_integer BEFORE INSERT ON journal_entries
WHEN typeof(NEW.amount_minor) != 'integer'
BEGIN SELECT RAISE(ABORT, 'amount must be integer minor units'); END;
CREATE TRIGGER transfers_integer BEFORE INSERT ON transfer_intents
WHEN typeof(NEW.amount_minor) != 'integer'
BEGIN SELECT RAISE(ABORT, 'amount must be integer minor units'); END;
"""
for _table in ('journal_entries', 'journal_batches', 'audit_events'):
    for _operation in ('UPDATE', 'DELETE'):
        SQLITE_GUARDS += f"CREATE TRIGGER {_table}_no_{_operation.lower()} BEFORE {_operation} ON {_table} BEGIN SELECT RAISE(ABORT, 'append-only table'); END;\n"

POSTGRES_GUARDS = r"""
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
"""
for _table in ('journal_entries', 'journal_batches', 'audit_events'):
    POSTGRES_GUARDS += f"CREATE TRIGGER {_table}_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON {_table} FOR EACH STATEMENT EXECUTE FUNCTION nexus_append_only();\n"


def postgres_schema() -> str:
    # Keep timestamps as canonical UTC ISO-8601 text on both backends so signatures
    # and JSON hashes have identical representations across local and AWS runtime.
    return COMMON_SCHEMA.replace(' INTEGER', ' BIGINT') + POSTGRES_GUARDS


class SchemaError(RuntimeError):
    pass


class PostgresConnection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, parameters=()):
        # Application queries contain no literal question marks. Parameters always
        # travel through the driver; this is placeholder translation, not quoting.
        sql = sql.replace('?', '%s')
        if re.match(r'\s*INSERT OR IGNORE', sql, re.I):
            sql = re.sub(r'INSERT OR IGNORE', 'INSERT', sql, count=1, flags=re.I)
            sql = sql.rstrip().rstrip(';') + ' ON CONFLICT DO NOTHING'
        return self.raw.execute(sql, parameters)

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


class ClosingSQLiteConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()


class Database:
    def __init__(self, settings: Settings, migrate: bool | None = None):
        settings.validate_runtime()
        self.settings = settings
        self.path = settings.database_path
        self.database_url = getattr(settings, 'database_url', None)
        self.is_postgres = bool(self.database_url)
        if self.database_url and not self.database_url.startswith(('postgresql://', 'postgres://')):
            raise ValueError('NEXUS_DATABASE_URL must be a PostgreSQL connection URL')
        if not self.is_postgres:
            if settings.environment not in {'dev', 'test'}:
                raise SchemaError('SQLite is restricted to dev/test; configure NEXUS_DATABASE_URL')
            self.path.parent.mkdir(parents=True, exist_ok=True)
        if migrate is True or (migrate is None and not self.is_postgres):
            self.migrate()
        self.check_schema()

    def connect(self):
        if self.is_postgres:
            import psycopg
            from psycopg.rows import dict_row
            return PostgresConnection(psycopg.connect(self.database_url, autocommit=True, row_factory=dict_row, connect_timeout=5))
        conn = sqlite3.connect(self.path, timeout=30, factory=ClosingSQLiteConnection)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA busy_timeout=30000')
        return conn

    @contextmanager
    def transaction(self):
        conn = self.connect()
        try:
            if self.is_postgres:
                conn.execute('BEGIN')
                conn.execute('SELECT pg_advisory_xact_lock(?)', (POSTGRES_WRITE_LOCK,))
            else:
                conn.execute('BEGIN IMMEDIATE')
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _tables(self, conn):
        if self.is_postgres:
            return {r['table_name'] for r in conn.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=current_schema()").fetchall()}
        return {r['name'] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

    def check_schema(self):
        with self.connect() as conn:
            if 'schema_version' not in self._tables(conn):
                raise SchemaError('Database schema missing or legacy; run explicit migration with migration credentials. Legacy data requires reviewed export/reconciliation; never auto-reset.')
            versions = [r['version'] for r in conn.execute('SELECT version FROM schema_version').fetchall()]
            if versions != [SCHEMA_VERSION]:
                raise SchemaError(f'Database schema version mismatch; expected {SCHEMA_VERSION}, found {versions}')
            required_tables = set(re.findall(r'CREATE TABLE IF NOT EXISTS (\w+)', COMMON_SCHEMA))
            missing = required_tables - self._tables(conn)
            if missing:
                raise SchemaError(f'Database schema incomplete: missing {sorted(missing)}')
            required_columns = {
                'approvals': {'approval_digest', 'expires_at'},
                'provider_executions': {'provider_command_id'},
                'users': {'tenant_id'},
                'journal_batches': {'request_hash', 'entry_count'},
            }
            for table, expected in required_columns.items():
                if self.is_postgres:
                    found = {r['column_name'] for r in conn.execute('SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=?', (table,)).fetchall()}
                else:
                    found = {r['name'] for r in conn.execute(f'PRAGMA table_info({table})').fetchall()}
                if not expected <= found:
                    raise SchemaError(f'Database schema drift in {table}: missing {sorted(expected-found)}')

    def migrate(self):
        with self.transaction() as conn:
            tables = self._tables(conn)
            if 'schema_version' in tables:
                versions = [r['version'] for r in conn.execute('SELECT version FROM schema_version').fetchall()]
                if versions != [SCHEMA_VERSION]:
                    raise SchemaError(f'Unsupported schema version {versions}; no automatic destructive migration permitted')
                return
            if tables:
                raise SchemaError('Legacy/unversioned database detected; refusing schema mutation. Back up and reconcile before a separately reviewed migration.')
            if self.is_postgres:
                conn.raw.execute(postgres_schema(), prepare=False)
            else:
                # executescript commits an open transaction. Execute complete SQL
                # statements individually to preserve atomic schema creation.
                pending = ''
                for line in (COMMON_SCHEMA + SQLITE_GUARDS).splitlines(True):
                    pending += line
                    if sqlite3.complete_statement(pending):
                        conn.execute(pending)
                        pending = ''
                if pending.strip():
                    raise SchemaError('Incomplete migration statement')
