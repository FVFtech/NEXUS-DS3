from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .config import Settings

class NexusStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.path = settings.sqlite_path()
        if self.path != Path(":memory:"):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        db_path = ":memory:" if self.path == Path(":memory:") else str(self.path)
        conn = sqlite3.connect(db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    @contextmanager
    def connection(self):
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _ensure_schema(self) -> None:
        schema = """
        CREATE TABLE IF NOT EXISTS accounts (
            account_id TEXT PRIMARY KEY,
            owner TEXT NOT NULL,
            asset TEXT NOT NULL,
            jurisdiction TEXT NOT NULL,
            can_send INTEGER NOT NULL,
            can_receive INTEGER NOT NULL,
            status TEXT NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS balances (
            account_id TEXT NOT NULL,
            asset TEXT NOT NULL,
            available TEXT NOT NULL,
            held TEXT NOT NULL,
            settled TEXT NOT NULL,
            PRIMARY KEY (account_id, asset)
        );

        CREATE TABLE IF NOT EXISTS ledger_entries (
            entry_id TEXT PRIMARY KEY,
            entry_type TEXT NOT NULL,
            account_id TEXT NOT NULL,
            counterparty_id TEXT,
            asset TEXT NOT NULL,
            amount TEXT NOT NULL,
            reference_id TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
        with self.connection() as conn:
            conn.executescript(schema)

    def load_state(self) -> dict[str, Any]:
        with self.connection() as conn:
            accounts = {
                row["account_id"]: {
                    "account_id": row["account_id"],
                    "owner": row["owner"],
                    "asset": row["asset"],
                    "jurisdiction": row["jurisdiction"],
                    "can_send": bool(row["can_send"]),
                    "can_receive": bool(row["can_receive"]),
                    "status": row["status"],
                    "metadata": json.loads(row["metadata_json"] or "{}"),
                }
                for row in conn.execute("SELECT * FROM accounts ORDER BY account_id")
            }
            balances = {
                f"{row['account_id']}:{row['asset']}": {
                    "available": row["available"],
                    "held": row["held"],
                    "settled": row["settled"],
                }
                for row in conn.execute("SELECT * FROM balances ORDER BY account_id, asset")
            }
            entries = [
                {
                    "entry_id": row["entry_id"],
                    "entry_type": row["entry_type"],
                    "account_id": row["account_id"],
                    "counterparty_id": row["counterparty_id"],
                    "asset": row["asset"],
                    "amount": row["amount"],
                    "reference_id": row["reference_id"],
                    "created_at": row["created_at"],
                }
                for row in conn.execute("SELECT * FROM ledger_entries ORDER BY created_at, entry_id")
            ]
        return {"accounts": accounts, "balances": balances, "ledger_entries": entries}

    def save_state(self, snapshot: dict[str, Any]) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM accounts")
            conn.execute("DELETE FROM balances")
            conn.execute("DELETE FROM ledger_entries")

            for account in snapshot.get("accounts", {}).values():
                conn.execute(
                    "INSERT INTO accounts VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        account["account_id"],
                        account["owner"],
                        account["asset"],
                        account.get("jurisdiction", "US"),
                        int(bool(account.get("can_send", True))),
                        int(bool(account.get("can_receive", True))),
                        account.get("status", "ACTIVE"),
                        json.dumps(account.get("metadata", {}), sort_keys=True),
                    ),
                )

            for key, balance in snapshot.get("balances", {}).items():
                account_id, asset = key.split(":", 1)
                conn.execute(
                    "INSERT INTO balances VALUES (?, ?, ?, ?, ?)",
                    (account_id, asset, str(balance["available"]), str(balance["held"]), str(balance["settled"])),
                )

            for entry in snapshot.get("ledger_entries", []):
                conn.execute(
                    "INSERT INTO ledger_entries VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        entry["entry_id"],
                        entry["entry_type"],
                        entry["account_id"],
                        entry.get("counterparty_id"),
                        entry["asset"],
                        str(entry["amount"]),
                        entry["reference_id"],
                        entry["created_at"],
                    ),
                )
