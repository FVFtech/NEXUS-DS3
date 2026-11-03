from decimal import Decimal
import tempfile
import unittest
from pathlib import Path

from nexus.config import Settings
from nexus.service import NexusService

class OrchestratorTests(unittest.TestCase):
    def _service(self):
        self._tmp = tempfile.TemporaryDirectory()
        db = Path(self._tmp.name) / "nexus.db"
        return NexusService(Settings(database_url=f"sqlite:///{db}", demo_seed=True))

    def tearDown(self):
        if hasattr(self, "_tmp"):
            self._tmp.cleanup()

    def test_finalizes_demo_transfer(self):
        service = self._service()
        source = service.get_account("treasury-usd")
        destination = service.get_account("partner-usd")
        result = service.submit_transfer({
            "source_account_id": source.account_id,
            "destination_account_id": destination.account_id,
            "asset": "USD",
            "amount": "10000.00",
            "rail_preference": "bank",
            "metadata": {"travel_rule_complete": True},
        })
        self.assertEqual(result.state, "FINALIZED")
        self.assertEqual(service.ledger.balance_of(destination.account_id, "USD").available, Decimal("10000.00"))
        service.close()

    def test_holds_without_travel_rule(self):
        service = self._service()
        source = service.get_account("treasury-usd")
        destination = service.get_account("partner-usd")
        result = service.submit_transfer({
            "source_account_id": source.account_id,
            "destination_account_id": destination.account_id,
            "asset": "USD",
            "amount": "5000.00",
            "rail_preference": "bank",
            "metadata": {},
        })
        self.assertEqual(result.state, "EXCEPTION_REVIEW")
        service.close()

if __name__ == "__main__":
    unittest.main()
