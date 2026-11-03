# Migrations

The SQL files in this directory are PostgreSQL-oriented migration scripts for the NEXUS data model.

- `0001_init.up.sql` creates the initial schema.
- `0001_init.down.sql` drops the schema in reverse order.

These files are designed for review, change control, and deployment into managed PostgreSQL environments.
