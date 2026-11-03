-- Run with migration/owner credentials using psql -v runtime_role=nexus_runtime.
-- The role must already exist with LOGIN and independently managed credentials.
-- This script deliberately grants no migration, deletion or evidence mutation.
BEGIN;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM :"runtime_role";
GRANT USAGE ON SCHEMA public TO :"runtime_role";
GRANT SELECT ON ALL TABLES IN SCHEMA public TO :"runtime_role";
GRANT INSERT ON journal_batches, journal_entries, audit_events TO :"runtime_role";
GRANT INSERT, UPDATE ON institutions, users, tenants, accounts, transfer_intents,
 policy_snapshots, routing_quotes, approvals, reservations, provider_commands,
 provider_executions, provider_receipts, reconciliation_records, compliance_cases,
 sessions, inbox_messages, outbox_messages TO :"runtime_role";
COMMIT;
