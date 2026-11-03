# API

## GET /healthz
Returns service health.

## GET /v1/accounts
Returns accounts and balances.

## GET /v1/snapshot
Returns the full service snapshot.

## POST /v1/transfer-intents
Submits a transfer request.

### Example
```json
{
  "source_account_id": "treasury-usd",
  "destination_account_id": "partner-usd",
  "asset": "USD",
  "amount": "25000.00",
  "rail_preference": "bank",
  "memo": "Invoice 1042",
  "jurisdiction": "US",
  "metadata": {"travel_rule_complete": true}
}
```
