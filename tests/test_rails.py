import unittest

from nexus.service import NexusService

class RailTests(unittest.TestCase):
    def test_stellar_route_finalizes(self):
        service = NexusService()
        source = service.get_account('treasury-usd')
        destination = service.get_account('partner-usd')
        result = service.submit_transfer({
            'source_account_id': source.account_id,
            'destination_account_id': destination.account_id,
            'asset': 'USD',
            'amount': '25.00',
            'rail_preference': 'stellar',
            'metadata': {'travel_rule_complete': True},
        })
        self.assertEqual(result.rail, 'stellar')
        self.assertEqual(result.state, 'FINALIZED')
        service.close()

    def test_canton_route_finalizes(self):
        service = NexusService()
        source = service.get_account('treasury-usd')
        destination = service.get_account('partner-usd')
        result = service.submit_transfer({
            'source_account_id': source.account_id,
            'destination_account_id': destination.account_id,
            'asset': 'USD',
            'amount': '25.00',
            'rail_preference': 'canton',
            'metadata': {'travel_rule_complete': True},
        })
        self.assertEqual(result.rail, 'canton')
        self.assertEqual(result.state, 'FINALIZED')
        service.close()

if __name__ == '__main__':
    unittest.main()
