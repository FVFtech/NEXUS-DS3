# NEXUS
<img width="1536" height="1024" alt="file_0000000089348230b653fb4e98f28c73" src="https://github.com/user-attachments/assets/08c80fc5-f638-41fa-8d8c-fb16451b4971" />


![Fintech](https://img.shields.io/badge/Fintech-0A2540)
![Blockchain](https://img.shields.io/badge/Blockchain-635BFF)
![Cybersecurity](https://img.shields.io/badge/Cybersecurity-006B75)
![AWS](https://img.shields.io/badge/AWS-232F3E?logo=amazonwebservices)
![ISO 20022](https://img.shields.io/badge/ISO_20022-005A9C)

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

## Repository map

- `README.md` — operator-facing overview and setup
- `REQUIREMENTS.md` — condensed functional requirements
- `ARCHITECTURE.md` — system structure and boundaries
- `DECISIONS.md` — key design decisions and tradeoffs
- `THREAT_MODEL.md` — security assumptions and risks
- `VERIFICATION.md` — how the system is validated
- `RUNBOOKS.md` — recovery, deployment, and operator actions
- `STATUS.md` — implemented vs deferred scope
- `docs/` — mirrored documentation set for publishing and review
- [External dependency register](docs/EXTERNAL_DEPENDENCIES.md) — evidence, limitations and next external actions for all 11 dependencies
- [Readiness gates](docs/READINESS.md) and [Phase 7 report](docs/PHASE7_REPORT.md) — scoped qualification checks and current dependency statuses
- [Compliance requirement contracts](docs/COMPLIANCE_REQUIREMENTS.md) — 49 evidence requirements and unsigned agreement/review templates for EXT-01 through EXT-11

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
- Documentation pack for architecture, decisions, threat model, verification, runbooks, and status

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
- managed release artifacts for public distribution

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

- This build supports local simulation (`dev`, `development`, `local`, `test`, `ci`) only; other environment labels fail before database initialization. External qualification cannot replace missing integration/storage implementations.
- `NEXUS_ALLOW_DEV_SESSION_LOGIN=0` disables local password login; it does not enable an OIDC provider.

- Monetary amounts are stored as integer minor units.
- The default posture is non-custodial.
- OIDC is designed as a pluggable boundary; local development can use the built-in session auth mode.
- Blockchain adapters are isolated and optional; the first slice works without blockchain dependencies.
- Use `python -m unittest discover -s tests -v` from the repository root; `discover` without `-s tests` will not find this repo's tests.
- The repo keeps both root-level and `docs/` copies of the operational docs for convenience.
