import tempfile
import unittest
from pathlib import Path

from nexus.config import Settings
from nexus.service import NexusService

class StorageTests(unittest.TestCase):
    def test_persists_transfers_across_restart(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "nexus.db"
            settings = Settings(database_url=f"sqlite:///{db}", demo_seed=True)
            service = NexusService(settings)
            source = service.get_account("treasury-usd")
            destination = service.get_account("partner-usd")
            result = service.submit_transfer({
                "source_account_id": source.account_id,
                "destination_account_id": destination.account_id,
                "asset": "USD",
                "amount": "250.00",
                "rail_preference": "bank",
                "metadata": {"travel_rule_complete": True},
            })
            self.assertEqual(result.state, "FINALIZED")
            service.close()

            restarted = NexusService(Settings(database_url=f"sqlite:///{db}", demo_seed=False))
            snapshot = restarted.snapshot()
            self.assertEqual(snapshot["balances"]["partner-usd:USD"]["available"], "250.00")
            self.assertGreaterEqual(len(snapshot["ledger_entries"]), 1)
            restarted.close()

if __name__ == "__main__":
    unittest.main()
