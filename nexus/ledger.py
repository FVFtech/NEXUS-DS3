from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from .utils import sha256_json, utc_now

MAX_MINOR = 9_223_372_036_854_775_807


@dataclass(slots=True)
class BalanceView:
    available_minor: int = 0
    reserved_minor: int = 0

    @property
    def total_minor(self) -> int:
        return self.available_minor + self.reserved_minor


class LedgerError(RuntimeError):
    pass


def positive_minor(value) -> int:
    if type(value) is not int or not 0 < value <= MAX_MINOR:
        raise LedgerError('amount must be positive integer minor units within signed 64-bit range')
    return value


class Ledger:
    def __init__(self, db):
        self.db = db

    def post_batch(self, conn, institution_id: str, journal_id: str, lines: list[dict], source_type: str, source_id: str) -> None:
        """Post atomically inside Database.transaction(); exact replay is a no-op.

        Entries refer to the batch through a deferred FK. The batch is inserted
        last, after a database trigger verifies balance, count and provenance.
        A committed batch cannot acquire more lines or be changed/deleted.
        """
        if not journal_id or not source_type or not source_id or len(lines) < 2:
            raise LedgerError('journal identity, provenance and at least two lines required')
        normalized = []
        totals: dict[str, int] = {}
        for line in lines:
            amount = positive_minor(line['amount_minor'])
            if line['direction'] not in {'credit', 'debit'}:
                raise LedgerError('invalid journal direction')
            account = conn.execute('SELECT * FROM accounts WHERE account_id=? AND institution_id=?', (line['account_id'], institution_id)).fetchone()
            if not account or account['status'] != 'ACTIVE' or account['currency'] != line['currency']:
                raise LedgerError('account institution, currency or status mismatch')
            normalized.append({k: line[k] for k in ('account_id', 'direction', 'amount_minor', 'currency')})
            totals[line['currency']] = totals.get(line['currency'], 0) + (amount if line['direction'] == 'credit' else -amount)
        if any(totals.values()):
            raise LedgerError(f'unbalanced batch: {totals}')
        digest = sha256_json({'institution_id': institution_id, 'lines': normalized, 'source_type': source_type, 'source_id': source_id})
        prior = conn.execute('SELECT * FROM journal_batches WHERE journal_id=?', (journal_id,)).fetchone()
        if prior:
            if prior['request_hash'] != digest:
                raise LedgerError('journal idempotency conflict')
            return
        now = utc_now()
        for line in normalized:
            conn.execute(
                'INSERT INTO journal_entries (journal_entry_id, journal_id, institution_id, account_id, direction, amount_minor, currency, source_type, source_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (str(uuid4()), journal_id, institution_id, line['account_id'], line['direction'], line['amount_minor'], line['currency'], source_type, source_id, now),
            )
        conn.execute('INSERT INTO journal_batches (journal_id, institution_id, request_hash, entry_count, source_type, source_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)', (journal_id, institution_id, digest, len(normalized), source_type, source_id, now))

    def balance_for_account(self, conn, account_id: str) -> BalanceView:
        # Sum Python integers to avoid SQLite SUM's signed-64-bit intermediate
        # overflow. The individual persisted amounts remain bounded integers.
        rows = conn.execute('SELECT a.bucket_kind, je.direction, je.amount_minor FROM journal_entries je JOIN accounts a ON a.account_id=je.account_id WHERE je.account_id=?', (account_id,)).fetchall()
        view = BalanceView()
        for row in rows:
            signed = row['amount_minor'] if row['direction'] == 'credit' else -row['amount_minor']
            if row['bucket_kind'] == 'cash':
                view.available_minor += signed
            elif row['bucket_kind'] == 'reserved':
                view.reserved_minor += signed
        return view

    def assert_account_has_available(self, conn, account_id: str, amount_minor: int) -> None:
        positive_minor(amount_minor)
        if self.balance_for_account(conn, account_id).available_minor < amount_minor:
            raise LedgerError('insufficient funds')
