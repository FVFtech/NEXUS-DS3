from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Callable, Any
from uuid import uuid4

@dataclass(slots=True)
class BalanceRecord:
    available: Decimal = Decimal("0")
    held: Decimal = Decimal("0")
    settled: Decimal = Decimal("0")

@dataclass(slots=True)
class LedgerEntry:
    entry_id: str
    entry_type: str
    account_id: str
    counterparty_id: str | None
    asset: str
    amount: Decimal
    reference_id: str
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class CanonicalLedger:
    def __init__(self, snapshot: dict[str, Any] | None = None, on_change: Callable[[], None] | None = None) -> None:
        self._balances: dict[tuple[str, str], BalanceRecord] = {}
        self._entries: list[LedgerEntry] = []
        self._on_change = on_change
        if snapshot:
            self._load_snapshot(snapshot)

    def _load_snapshot(self, snapshot: dict[str, Any]) -> None:
        for key, balance in snapshot.get("balances", {}).items():
            account_id, asset = key.split(":", 1)
            self._balances[(account_id, asset)] = BalanceRecord(
                available=Decimal(str(balance.get("available", "0"))),
                held=Decimal(str(balance.get("held", "0"))),
                settled=Decimal(str(balance.get("settled", "0"))),
            )
        for entry in snapshot.get("ledger_entries", []):
            self._entries.append(
                LedgerEntry(
                    entry_id=entry["entry_id"],
                    entry_type=entry["entry_type"],
                    account_id=entry["account_id"],
                    counterparty_id=entry.get("counterparty_id"),
                    asset=entry["asset"],
                    amount=Decimal(str(entry["amount"])),
                    reference_id=entry["reference_id"],
                    created_at=entry["created_at"],
                )
            )

    def _key(self, account_id: str, asset: str) -> tuple[str, str]:
        return account_id, asset

    def _ensure(self, account_id: str, asset: str) -> BalanceRecord:
        key = self._key(account_id, asset)
        if key not in self._balances:
            self._balances[key] = BalanceRecord()
        return self._balances[key]

    def _notify(self) -> None:
        if self._on_change:
            self._on_change()

    def register_account(self, account_id: str, asset: str) -> None:
        self._ensure(account_id, asset)
        self._notify()

    def deposit(self, account_id: str, asset: str, amount: Decimal, reference_id: str) -> None:
        record = self._ensure(account_id, asset)
        record.available += amount
        record.settled += amount
        self._entries.append(LedgerEntry(str(uuid4()), "DEPOSIT", account_id, None, asset, amount, reference_id))
        self._notify()

    def reserve(self, account_id: str, asset: str, amount: Decimal, reference_id: str) -> None:
        record = self._ensure(account_id, asset)
        if record.available < amount:
            raise ValueError("insufficient available balance")
        record.available -= amount
        record.held += amount
        self._entries.append(LedgerEntry(str(uuid4()), "RESERVE", account_id, None, asset, amount, reference_id))
        self._notify()

    def release(self, account_id: str, asset: str, amount: Decimal, reference_id: str) -> None:
        record = self._ensure(account_id, asset)
        if record.held < amount:
            raise ValueError("insufficient held balance")
        record.held -= amount
        record.available += amount
        self._entries.append(LedgerEntry(str(uuid4()), "RELEASE", account_id, None, asset, amount, reference_id))
        self._notify()

    def settle(self, source_account_id: str, destination_account_id: str, asset: str, amount: Decimal, reference_id: str) -> None:
        source = self._ensure(source_account_id, asset)
        destination = self._ensure(destination_account_id, asset)
        if source.held < amount:
            raise ValueError("insufficient held balance to settle")
        source.held -= amount
        source.settled += amount
        destination.available += amount
        destination.settled += amount
        self._entries.append(LedgerEntry(str(uuid4()), "SETTLE_DEBIT", source_account_id, destination_account_id, asset, amount, reference_id))
        self._entries.append(LedgerEntry(str(uuid4()), "SETTLE_CREDIT", destination_account_id, source_account_id, asset, amount, reference_id))
        self._notify()

    def balance_of(self, account_id: str, asset: str) -> BalanceRecord:
        record = self._ensure(account_id, asset)
        return BalanceRecord(record.available, record.held, record.settled)

    def snapshot(self) -> dict[str, dict[str, str]]:
        return {
            f"{account_id}:{asset}": {
                "available": str(record.available),
                "held": str(record.held),
                "settled": str(record.settled),
            }
            for (account_id, asset), record in sorted(self._balances.items())
        }

    def entries(self) -> list[LedgerEntry]:
        return list(self._entries)
