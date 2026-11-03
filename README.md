# NEXUS

NEXUS is an institutional financial operating system for dual-rail transfer, control, and settlement workflows on AWS.
It is designed for regulated environments that need exact-money accounting, policy enforcement, auditability, and clear operational boundaries between internal records and external rails.

## Institutional scope

NEXUS is built to support:
- institutions with tenant-isolated operating domains
- authorized users with role-scoped access
- exact-value transfer intents and double-entry accounting
- policy, compliance, approval, execution, and reconciliation gates
- deterministic provider adapters with duplicate and delayed response handling
- an institutional console for operational review and audit trail inspection
- deployment planning for AWS with reproducible infrastructure definitions

## What is implemented

- Institutional bootstrap for institutions, users, tenants, and accounts
- Exact-money transfer workflow with double-entry accounting
- Policy, compliance, approval, reservation, execution, and reconciliation gates
- Duplicate-request and delayed-response handling for provider execution
- Deterministic test adapter for the first vertical slice
- Institutional console with server-side authorization
- Security controls for approval binding, tenant-aware access, and redaction
- Terraform baseline for AWS deployment planning
- Automated unit and workflow tests

## What is verified

The current test suite passes with:

```bash
python -m unittest discover -s tests -v
```

Current verified coverage includes:
- core workflow and accounting invariants
- console access control and provenance display
- approval binding and redaction controls
- phase 10 vertical slice end-to-end
- adapter contract checks for payment and blockchain stubs

## What is deferred

- live bank-provider sandbox integration
- live blockchain test-network integration
- OIDC provider hookup
- paid AWS provisioning and production deployment

## Quick start

```bash
python -m nexus.cli seed
python -m nexus.cli serve --reload
```

## Local verification

```bash
python -m unittest discover -s tests -v
```

## Runtime notes

- Monetary amounts are stored as integer minor units.
- The default posture is non-custodial.
- OIDC is designed as a pluggable boundary; local development can use the built-in session auth mode.
- Blockchain adapters are isolated and optional; the first slice works without blockchain dependencies.
- Use `python -m unittest discover -s tests -v` from the repository root; `discover` without `-s tests` will not find this repo's tests.
