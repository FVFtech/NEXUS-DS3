from __future__ import annotations

from decimal import Decimal
from threading import RLock
from typing import Any

from .config import Settings
from .compliance import ComplianceEngine
from .domain import Account, TransferIntent
from .ledger import CanonicalLedger
from .orchestrator import SettlementOrchestrator
from .policy import PolicyEngine
from .rails import BankRailAdapter, CantonRailAdapter, ChainRailAdapter, MockRailAdapter, StellarRailAdapter
from .serialization import to_jsonable
from .storage import NexusStore

class NexusService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self.store = NexusStore(self.settings)
        state = self.store.load_state()
        self._lock = RLock()
        self.accounts: dict[str, Account] = {
            account_id: Account(**payload) for account_id, payload in state.get("accounts", {}).items()
        }
        self.ledger = CanonicalLedger(snapshot=state, on_change=self._persist)
        self.compliance = ComplianceEngine()
        self.policy = PolicyEngine(self.compliance)
        self.rails = {
            "bank": BankRailAdapter(),
            "chain": ChainRailAdapter(),
            "canton": CantonRailAdapter(),
            "stellar": StellarRailAdapter(),
            "mock": MockRailAdapter(),
        }
        self.orchestrator = SettlementOrchestrator(self.ledger, self.policy, self.rails)
        if not self.accounts and self.settings.demo_seed:
            self.seed_demo()
        else:
            self._persist()

    def _persist(self) -> None:
        with self._lock:
            snapshot = self.snapshot()
            self.store.save_state(snapshot)

    def get_account(self, account_id: str) -> Account:
        return self.accounts[account_id]

    def create_account(self, account_id: str, owner: str, asset: str = "USD", jurisdiction: str = "US", can_send: bool = True, can_receive: bool = True) -> Account:
        account = Account(account_id=account_id, owner=owner, asset=asset, jurisdiction=jurisdiction, can_send=can_send, can_receive=can_receive)
        self.accounts[account.account_id] = account
        self.ledger.register_account(account.account_id, asset)
        self._persist()
        return account

    def seed_demo(self) -> dict[str, Account]:
        source = self.create_account("treasury-usd", "Nexus Treasury", asset="USD")
        destination = self.create_account("partner-usd", "Partner Institution", asset="USD")
        if self.ledger.balance_of(source.account_id, source.asset).available == Decimal("0"):
            self.ledger.deposit(source.account_id, source.asset, Decimal("1000000"), "bootstrap")
        self._persist()
        return {"source": source, "destination": destination}

    def submit_transfer(self, payload: dict[str, Any]):
        intent = TransferIntent(
            source_account_id=payload["source_account_id"],
            destination_account_id=payload["destination_account_id"],
            asset=payload["asset"],
            amount=Decimal(str(payload["amount"])),
            rail_preference=payload.get("rail_preference", "bank"),
            memo=payload.get("memo", ""),
            jurisdiction=payload.get("jurisdiction", "US"),
            metadata=payload.get("metadata", {}),
        )
        source = self.accounts[intent.source_account_id]
        destination = self.accounts[intent.destination_account_id]
        result = self.orchestrator.process_intent(intent, source, destination)
        self._persist()
        return result

    def snapshot(self) -> dict[str, Any]:
        return {
            "accounts": {account_id: to_jsonable(account) for account_id, account in self.accounts.items()},
            "balances": self.ledger.snapshot(),
            "ledger_entries": [to_jsonable(entry) for entry in self.ledger.entries()],
        }

    def close(self) -> None:
        self._persist()
