import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from nexus.config import Settings
from nexus.service import NexusService

class ConnectorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        db = Path(self._tmp.name) / 'nexus.db'
        self.service = NexusService(Settings(database_url=f'sqlite:///{db}', demo_seed=True))
        self.source = self.service.get_account('treasury-usd')
        self.destination = self.service.get_account('partner-usd')

    def tearDown(self):
        self.service.close()
        self._tmp.cleanup()

    def test_canton_receipt_contains_canton_fields(self):
        result = self.service.submit_transfer({
            'source_account_id': self.source.account_id,
            'destination_account_id': self.destination.account_id,
            'asset': 'USD',
            'amount': '75.00',
            'rail_preference': 'canton',
            'metadata': {'travel_rule_complete': True},
        })
        self.assertEqual(result.rail, 'canton')
        self.assertEqual(result.state, 'FINALIZED')
        self.assertIn('policy', result.details)
        self.assertIn('receipt', result.details)
        self.assertEqual(self.service.ledger.balance_of(self.destination.account_id, 'USD').available, Decimal('75.00'))

    def test_stellar_receipt_contains_stellar_fields(self):
        result = self.service.submit_transfer({
            'source_account_id': self.source.account_id,
            'destination_account_id': self.destination.account_id,
            'asset': 'USD',
            'amount': '125.00',
            'rail_preference': 'stellar',
            'metadata': {'travel_rule_complete': True},
        })
        self.assertEqual(result.rail, 'stellar')
        self.assertEqual(result.state, 'FINALIZED')
        self.assertIn('policy', result.details)
        self.assertIn('receipt', result.details)
        self.assertEqual(self.service.ledger.balance_of(self.destination.account_id, 'USD').available, Decimal('125.00'))

if __name__ == '__main__':
    unittest.main()
