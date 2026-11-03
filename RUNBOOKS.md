# Runbooks

## Start local environment
1. Copy `.env.example` to `.env`.
2. Run `python -m nexus.cli seed`.
3. Start server: `python -m nexus.cli serve`.
4. Open the console at `http://127.0.0.1:8000/dashboard` after logging in.

## Transfer failure
- Check intent state.
- Inspect policy snapshot and approval.
- Verify reservation and journal entries.
- Check provider execution and receipts.
- Re-run reconciliation.

## Recovery
- Restore the SQLite file from backup.
- Re-run reconciliation.
- Compare audit trail to expected transaction lifecycle.
