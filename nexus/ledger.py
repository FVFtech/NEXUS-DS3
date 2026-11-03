from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import uuid4

from .utils import utc_now


@dataclass(slots=True)
class BalanceView:
    available_minor: int = 0
    reserved_minor: int = 0

    @property
    def total_minor(self) -> int:
        return self.available_minor + self.reserved_minor


class LedgerError(RuntimeError):
    pass


class Ledger:
    def __init__(self, db):
        self.db = db

    def post_batch(self, conn, institution_id: str, journal_id: str, lines: list[dict], source_type: str, source_id: str) -> None:
        if not lines:
            raise LedgerError("empty journal batch")
        totals: dict[str, int] = {}
        for line in lines:
            amt = int(line["amount_minor"])
            totals[line["currency"]] = totals.get(line["currency"], 0) + (amt if line["direction"] == "credit" else -amt)
        if any(v != 0 for v in totals.values()):
            raise LedgerError(f"unbalanced batch: {totals}")
        for line in lines:
            conn.execute(
                """
                INSERT INTO journal_entries (
                  journal_entry_id, journal_id, institution_id, account_id, direction,
                  amount_minor, currency, source_type, source_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid4()),
                    journal_id,
                    institution_id,
                    line["account_id"],
                    line["direction"],
                    int(line["amount_minor"]),
                    line["currency"],
                    source_type,
                    source_id,
                    utc_now(),
                ),
            )

    def balance_for_account(self, conn, account_id: str) -> BalanceView:
        rows = conn.execute(
            """
            SELECT bucket_kind, SUM(CASE WHEN direction='credit' THEN amount_minor ELSE -amount_minor END) AS total
            FROM journal_entries je
            JOIN accounts a ON a.account_id = je.account_id
            WHERE je.account_id = ?
            GROUP BY bucket_kind
            """,
            (account_id,),
        ).fetchall()
        view = BalanceView()
        for row in rows:
            if row["bucket_kind"] == "cash":
                view.available_minor = int(row["total"] or 0)
            elif row["bucket_kind"] == "reserved":
                view.reserved_minor = int(row["total"] or 0)
        return view

    def assert_account_has_available(self, conn, account_id: str, amount_minor: int) -> None:
        bal = self.balance_for_account(conn, account_id)
        if bal.available_minor < amount_minor:
            raise LedgerError("insufficient funds")
