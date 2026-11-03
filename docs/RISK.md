# Financial and Operational Risk Register

## Risks
- Accounting misstatement from incorrect chart-of-accounts mapping, accrual logic, or valuation inputs.
- Settlement failures, duplicates, or delays creating counterparty exposure and breaks.
- Custody mis-tagging, segregation failure, or key failure creating ownership/access risk.
- Compliance screening gaps, sanctions misses, or licensing errors creating regulatory breach.
- Liquidity shortfall causing failed settlements or forced asset sales.
- Reconciliation mismatches hiding breaks or duplicate balances.
- Technology defects, release errors, or queue backlogs affecting integrity and availability.
- AWS misconfiguration, drift, key failure, or regional outage causing downtime or exposure.
- Backup/recovery gaps preventing restoration after incident or corruption.
- Excess privilege or weak segregation of duties enabling fraud or unauthorized change.
- Incomplete logs or retention blocking investigation and audit.
- Third-party outage stalling operations.

## Mitigations
- Controlled chart of accounts, automated posting rules, close calendar, and dual-review.
- Idempotency keys, state machines, maker-checker approval, cut-off controls, settlement simulation.
- Segregated client assets, qualified custodian where applicable, position and ownership attestations.
- Onboarding and transaction-time screening, hard-block lists, preserved review evidence.
- Cash/collateral minimums, daily forecasts, prefunding rules, stop-trade thresholds.
- Automated T+0/T+1 reconciliation and aging controls.
- Canary releases, automated tests, checksums, retry-safe jobs, rollback plans.
- Least privilege IAM, SCPs, config drift detection, public-access blocks, multi-AZ design.
- Backup coverage targets, restore drills, RTO/RPO documentation.
- JIT privileged access, access recertification, break-glass monitoring, complete audit logging.
- Immutable logs and correlated event capture.
- Tested fallback procedures and dependency health monitoring.
