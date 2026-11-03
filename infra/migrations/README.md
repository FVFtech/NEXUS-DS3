# Database migration and role separation

Schema version 2 is the authoritative complete SQLite/PostgreSQL contract.
`0001_init.*.sql` are legacy reference scripts and must not be used for a new
installation. Use `python -m nexus.cli migrate` with migration credentials, or
apply **only** `0002_fresh.up.sql` to a fresh dedicated PostgreSQL schema.
The generated SQL is tested against `nexus.db.postgres_schema()`.

Production applications check schema version at startup and never auto-migrate.
Use a separate PostgreSQL runtime LOGIN role with no superuser, CREATEDB,
CREATEROLE, schema ownership, or DDL rights; apply `0003_runtime_grants.sql` via
`psql -v runtime_role=nexus_runtime -f ...` with owner credentials. Runtime
credentials must not be the RDS master or migration credentials. Financial
writes use a transaction-scoped advisory lock across application tasks; this
conservative single-writer strategy limits throughput and must be load-tested.

Every journal entry references a deferred batch foreign key. The batch is
inserted last and a database trigger verifies entry count, provenance and
per-currency balance. Committed journal batches, entries and audit events
cannot be updated, deleted, extended, or (PostgreSQL) truncated. These guards
restrict runtime mistakes; database owners/superusers can remove them and must
remain separately governed. Off-host evidence retention is a separate control.

Legacy/unversioned databases are refused without mutation. Preserve a verified
backup; reconcile malformed/negative transfers, unbalanced reservations and
externally ambiguous submissions before writing a reviewed export/import
migration. There is no safe automatic interpretation of corrupted financial
history. Never delete/reset an existing database to resolve a version error.

Rollback: roll back application code only when it supports schema version 2.
Do not run legacy down migrations against populated financial records. Recover
from a tested backup into a separate isolated database, reconcile external
provider state, and obtain authorization before any cutover.

Integration tests use only `NEXUS_TEST_DATABASE_URL` database `nexus_test` or `nexus_atomic_test`, create
isolated per-case schemas/roles, and never access any other database. CI must
supply PostgreSQL plus migration test credentials. SQLite tests do not establish
PostgreSQL operational readiness.
