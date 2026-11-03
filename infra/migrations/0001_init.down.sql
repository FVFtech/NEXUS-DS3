-- 0001_init.down.sql
BEGIN;
DROP TABLE IF EXISTS outbox_messages;
DROP TABLE IF EXISTS sessions;
DROP TABLE IF EXISTS audit_events;
DROP TABLE IF EXISTS journal_entries;
DROP TABLE IF EXISTS compliance_cases;
DROP TABLE IF EXISTS reconciliation_records;
DROP TABLE IF EXISTS provider_receipts;
DROP TABLE IF EXISTS provider_executions;
DROP TABLE IF EXISTS reservations;
DROP TABLE IF EXISTS approvals;
DROP TABLE IF EXISTS policy_snapshots;
DROP TABLE IF EXISTS transfer_intents;
DROP TABLE IF EXISTS accounts;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS institutions;
COMMIT;
