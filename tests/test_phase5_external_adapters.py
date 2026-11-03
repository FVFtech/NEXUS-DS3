
from __future__ import annotations

import unittest

from nexus.adapters import (
    BlockchainIntegrationClass,
    BlockchainTransaction,
    DeterministicEvmAdapter,
    DeterministicPaymentAdapter,
    PaymentIntegrationClass,
    PaymentRail,
    PaymentSubmission,
)


class Phase5ExternalAdapterTests(unittest.TestCase):
    def test_payment_adapter_supports_submission_lookup_cancel_and_statement(self):
        adapter = DeterministicPaymentAdapter(PaymentRail.ACH, sponsor_name="sponsor-bank")
        submission = PaymentSubmission(
            transfer_intent_id="intent-1",
            provider_hint="ach",
            source_reference="acct-src",
            destination_reference="acct-dst",
            amount_minor=12345,
            currency="USD",
            memo="payroll",
            idempotency_key="idem-1",
            correlation_id="corr-1",
        )
        result = adapter.submit_payment(submission)
        self.assertTrue(result.provider_reference.startswith("ACH-"))
        self.assertEqual(result.status, "SUBMITTED")
        lookup = adapter.lookup_payment(result.provider_reference)
        self.assertEqual(lookup.status, "SUBMITTED")
        cancel = adapter.cancel_payment(result.provider_reference, reason="operator cancel")
        self.assertEqual(cancel.status, "CANCELLED")
        statement = adapter.fetch_statement()
        self.assertGreaterEqual(len(statement.rows), 1)
        self.assertEqual(statement.rows[0].provider_reference, result.provider_reference)
        self.assertEqual(adapter.capabilities.integration_class, PaymentIntegrationClass.SIMULATED.value)
        self.assertTrue(adapter.capabilities.requires_sponsoring_institution)
        self.assertIn("finality", statement.rows[0].finality_evidence.lower())

    def test_payment_adapter_distinguishes_sponsoring_access_from_network_access(self):
        adapter = DeterministicPaymentAdapter(PaymentRail.SWIFT, sponsor_name="correspondent-bank", network_access=False)
        self.assertFalse(adapter.network_access)
        self.assertTrue(adapter.capabilities.requires_sponsoring_institution)
        self.assertEqual(adapter.capabilities.rail, PaymentRail.SWIFT.value)

    def test_blockchain_adapter_validates_chain_nonce_fee_and_permissions(self):
        adapter = DeterministicEvmAdapter(chain_id="eip155:1337", network_name="permissioned-evm", max_fee_per_gas=500)
        adapter.seed_balance("0xaaa", 10**18)
        adapter.authorize_contract("0xcontract", ["transfer"])
        tx = BlockchainTransaction(
            chain_id="eip155:1337",
            network_name="permissioned-evm",
            from_address="0xaaa",
            to_address="0xbbb",
            value_wei=1000,
            gas_limit=21000,
            max_fee_per_gas=100,
            nonce=0,
            contract_address="0xcontract",
            method="transfer",
            args_json='{"to":"0xbbb","amount":1000}',
        )
        sim = adapter.simulate_transaction(tx)
        self.assertTrue(sim.allowed)
        self.assertGreater(sim.gas_estimate, 0)
        sigreq = adapter.request_signature(tx)
        self.assertIn("digest", sigreq)
        broadcast = adapter.submit_signed_transaction(sigreq, signature="sig:demo")
        self.assertEqual(broadcast.status, "PENDING")
        adapter.mine_block()
        receipt = adapter.poll_receipt(broadcast.tx_hash)
        self.assertEqual(receipt.status, "CONFIRMED")
        self.assertGreaterEqual(receipt.confirmations, 1)
        evidence = adapter.reconcile_onchain(broadcast.tx_hash)
        self.assertEqual(evidence.provider_reference, broadcast.tx_hash)
        self.assertEqual(evidence.finality_evidence, "onchain-confirmed")

    def test_blockchain_adapter_rejects_bad_chain_fee_nonce_and_permissions(self):
        adapter = DeterministicEvmAdapter(chain_id="eip155:1337", network_name="permissioned-evm", max_fee_per_gas=10)
        adapter.seed_balance("0xaaa", 10**18)
        tx = BlockchainTransaction(
            chain_id="eip155:1",
            network_name="mainnet",
            from_address="0xaaa",
            to_address="0xbbb",
            value_wei=1000,
            gas_limit=21000,
            max_fee_per_gas=100,
            nonce=0,
            contract_address="0xcontract",
            method="transfer",
            args_json='{"to":"0xbbb","amount":1000}',
        )
        with self.assertRaises(ValueError):
            adapter.validate_network(tx.chain_id, tx.network_name)
        with self.assertRaises(PermissionError):
            adapter.simulate_transaction(tx)
        adapter.authorize_contract("0xcontract", ["transfer"])
        with self.assertRaises(ValueError):
            adapter.simulate_transaction(tx)
        tx_ok = BlockchainTransaction(
            chain_id="eip155:1337",
            network_name="permissioned-evm",
            from_address="0xaaa",
            to_address="0xbbb",
            value_wei=1000,
            gas_limit=21000,
            max_fee_per_gas=100,
            nonce=0,
            contract_address="0xcontract",
            method="transfer",
            args_json='{"to":"0xbbb","amount":1000}',
        )
        adapter.simulate_transaction(tx_ok)
        sigreq = adapter.request_signature(tx_ok)
        adapter.submit_signed_transaction(sigreq, signature="sig:demo")
        with self.assertRaises(ValueError):
            adapter.submit_signed_transaction(sigreq, signature="sig:demo")
        with self.assertRaises(ValueError):
            bad_fee = BlockchainTransaction(
                chain_id="eip155:1337",
                network_name="permissioned-evm",
                from_address="0xaaa",
                to_address="0xbbb",
                value_wei=1000,
                gas_limit=21000,
                max_fee_per_gas=999999,
                nonce=1,
                contract_address="0xcontract",
                method="transfer",
                args_json='{"to":"0xbbb","amount":1000}',
            )
            adapter.simulate_transaction(bad_fee)
        adapter.mine_block()
        adapter.reorg_last_block()
        receipt = adapter.poll_receipt(sigreq.request_id)
        self.assertEqual(receipt.status, "REORGED")

if __name__ == '__main__':
    unittest.main()
