from decimal import Decimal
import unittest

from nexus.ledger import CanonicalLedger

class LedgerTests(unittest.TestCase):
    def test_reserve_and_settle(self):
        ledger = CanonicalLedger()
        ledger.register_account("source", "USD")
        ledger.register_account("destination", "USD")
        ledger.deposit("source", "USD", Decimal("100.00"), "bootstrap")
        ledger.reserve("source", "USD", Decimal("30.00"), "intent-1")
        ledger.settle("source", "destination", "USD", Decimal("30.00"), "intent-1")

        source = ledger.balance_of("source", "USD")
        destination = ledger.balance_of("destination", "USD")

        self.assertEqual(source.available, Decimal("70.00"))
        self.assertEqual(source.held, Decimal("0"))
        self.assertEqual(destination.available, Decimal("30.00"))

if __name__ == "__main__":
    unittest.main()
