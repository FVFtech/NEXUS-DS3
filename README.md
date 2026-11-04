# NEXUS
<img width="1536" height="1024" alt="file_0000000089348230b653fb4e98f28c73" src="https://github.com/user-attachments/assets/08c80fc5-f638-41fa-8d8c-fb16451b4971" />


[![CI](https://github.com/FVFtech/NEXUS-DS3/actions/workflows/ci.yml/badge.svg)](https://github.com/FVFtech/NEXUS-DS3/actions/workflows/ci.yml)
![Last commit](https://img.shields.io/github/last-commit/FVFtech/NEXUS-DS3/main?color=lightgrey)
![Version](https://img.shields.io/badge/version-0.2.0rc1-blue)
![Status](https://img.shields.io/badge/Status-Local%20Simulation%20%26%20Engineering%20Validation-orange)
![Production](https://img.shields.io/badge/Production%20Authorization-Not%20Granted-lightgrey)
![Production Qualification](https://img.shields.io/badge/Production%20Qualification-None-lightgrey)
![Live Connectivity](https://img.shields.io/badge/Live%20Connectivity-Blocked-lightgrey)
![Python](https://img.shields.io/badge/Python-3.13%2B-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17%20in%20CI-4169E1?logo=postgresql&logoColor=white)
![Terraform](https://img.shields.io/badge/IaC-Terraform-844FBA?logo=terraform&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.162.0-009688?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Container-Docker-2496ED?logo=docker&logoColor=white)
[![Release validation](https://github.com/FVFtech/NEXUS-DS3/actions/workflows/release.yml/badge.svg)](https://github.com/FVFtech/NEXUS-DS3/actions/workflows/release.yml)
![Fintech](https://img.shields.io/badge/Fintech-0A2540)
![Blockchain](https://img.shields.io/badge/Blockchain-635BFF)
![Cybersecurity](https://img.shields.io/badge/Cybersecurity-006B75)
![AWS](https://img.shields.io/badge/AWS-232F3E?logo=amazonwebservices)
![ISO 20022](https://img.shields.io/badge/ISO_20022-005A9C)

**Tags:** `nexus` · `digital-settlements` · `settlement-orchestration` · `institutional-finance` · `double-entry-accounting` · `transfer-controls` · `reconciliation` · `approval-workflows` · `tenant-isolation` · `iso-20022` · `blockchain` · `aws` · `terraform` · `postgresql` · `python` · `fastapi` · `docker` · `github-actions`

NEXUS is a software platform under development for institutional financial operations, transfer controls, and settlement orchestration. Its architecture addresses the coordination of internal accounting, policy decisions, approvals, provider execution, and reconciliation across banking and blockchain integration boundaries.

The platform is designed for organizations that require precise monetary records, tenant-scoped access, traceable decisions, and explicit separation between internal workflow state and externally confirmed outcomes. The repository includes a local implementation, deterministic provider adapters, an operations console, automated tests, and an AWS infrastructure planning baseline.
Current operating scope: local simulation and engineering validation. Live financial connectivity, production identity integration, cloud operational qualification, and external approvals remain subject to the documented readiness gates. Technology badges identify areas of scope; they do not represent certification, provider participation, or production authorization.

Institutional operating model
NEXUS organizes financial workflows around controlled transitions and accountable operational ownership:
Domain	Repository scope
Institutional administration	Bootstrap of institutions, users, tenants, and accounts
Accounting	Integer minor-unit monetary representations and double-entry accounting
Transfer orchestration	Policy, compliance, approval, reservation, execution, and reconciliation gates
Provider coordination	Deterministic adapters with duplicate-request and delayed-response handling
Operational oversight	Institutional console with server-side authorization and audit-trail inspection
Security controls	Approval binding, tenant-aware access, and redaction controls
Infrastructure	Terraform baseline for AWS deployment planning
Engineering assurance	Automated unit and workflow tests with supporting operational documentation


Architecture and trust boundaries
The architecture separates institutional records and authorization decisions from external execution. Internal accounting entries and workflow transitions must not be interpreted as confirmation of bank settlement, blockchain finality, or legal discharge.

Provider adapters form explicit integration boundaries. The current deterministic adapters and payment/blockchain stubs support repeatable local validation; they do not establish connectivity to a participating institution or live network. Blockchain adapters are optional, and the initial workflow can operate without blockchain dependencies.

The intended operating posture is non-custodial. Actual custody responsibilities, signing authority, administrative contract permissions, and recovery arrangements must be determined for each intended deployment and supported by the required governance evidence.

See [Architecture](ARCHITECTURE.md), [Design Decisions](DECISIONS.md), and [Threat Model](THREAT_MODEL.md) for the detailed structure, assumptions, and tradeoffs.
Implementation and readiness
The supplied repository documentation describes the following implemented scope:
- Institutional bootstrap and exact-money transfer workflows.
- Double-entry accounting and staged operational gates.
- Duplicate-request and delayed-provider-response handling.
- A deterministic adapter for the initial vertical slice.
- An institutional console with server-side access controls.
- Approval-binding, tenant-aware access, and redaction controls.
- An AWS Terraform planning baseline and automated tests.
- Architecture, verification, recovery, and operational documentation.
Implementation status is distinct from external qualification. The following capabilities remain deferred or gated:
Capability	Required qualification
Live bank rails and ISO 20022 connectivity	Applicable provider participation, agreements, credentials, integration, and certification
Live blockchain connectivity	Implemented network integrations, network-specific validation, and applicable contract and signer reviews
Production browser authentication	Intended identity-provider tenant configuration and complete OIDC qualification
AWS provisioning and operation	Separate deployment authorization, target-account validation, and applicable recovery, failover, and load testing
Production screening and regulated issuance	Applicable vendor arrangements, legal determinations, and required approvals
Independent security assurance	Relevant penetration testing and independent contract or proving-system reviews where those components are in scope
Public release distribution	Managed release artifacts and applicable release acceptance


The [External Dependency Register](docs/EXTERNAL_DEPENDENCIES.md) tracks all 11 external dependencies, their evidence gaps, and required next actions. The [Readiness Gates](docs/READINESS.md) and [Phase 7 Report](docs/PHASE7_REPORT.md) define scoped checks and dependency status. The [Compliance Requirement Contracts](docs/COMPLIANCE_REQUIREMENTS.md) document 49 evidence requirements and unsigned agreement or review templates; templates do not establish executed agreements or approvals.
Local operation
Run the following commands from the repository root in a prepared Python environment:
python -m nexus.cli seed
python -m nexus.cli serve --reload
Consult the repository configuration and [Runbooks](RUNBOOKS.md) for environment preparation and operational procedures.
Runtime constraints
- Supported environment labels are dev, development, local, test, and ci. Other labels fail before database initialization.
- Setting NEXUS_ALLOW_DEV_SESSION_LOGIN=0 disables local password login. It does not configure or enable an OIDC provider.
- Local session authentication is a development facility. Production identity integration remains a separate qualification requirement.
- External qualification evidence cannot substitute for missing integration or storage implementations.
- Monetary amounts are represented as integer minor units.
Verification
Execute the repository test suite with:
python -m unittest discover -s tests -v
Use the explicit -s tests argument; discovery without it does not locate this repository's tests.

The existing documentation identifies test coverage for core workflow and accounting invariants, console access control and provenance display, approval binding and redaction, the Phase 10 vertical slice, and payment/blockchain stub adapter contracts.

Coverage descriptions are not evidence of a successful run for a particular commit. Retain actual command output, results, and the tested revision when reporting verification. This README revision does not assert a newly executed test result. Local test success does not establish live-provider acceptance, independent security assurance, or production readiness.

See [Verification](VERIFICATION.md) for validation procedures and [Status](STATUS.md) for implemented and deferred scope.
Documentation index
Document	Purpose
[Requirements](REQUIREMENTS.md)	Condensed functional requirements
[Architecture](ARCHITECTURE.md)	System structure and trust boundaries
[Design Decisions](DECISIONS.md)	Material choices and tradeoffs
[Threat Model](THREAT_MODEL.md)	Security assumptions, threats, and risks
[Verification](VERIFICATION.md)	Validation procedures and evidence
[Runbooks](RUNBOOKS.md)	Recovery, deployment, and operator procedures
[Status](STATUS.md)	Implemented and deferred scope
[External Dependencies](docs/EXTERNAL_DEPENDENCIES.md)	External actions, limitations, and evidence gaps
[Readiness Gates](docs/READINESS.md)	Scoped qualification conditions
[Phase 7 Report](docs/PHASE7_REPORT.md)	Phase-specific qualification and dependency reporting
[Compliance Requirement Contracts](docs/COMPLIANCE_REQUIREMENTS.md)	Evidence requirements and unsigned review templates


The repository retains root-level and docs/ copies of operational documentation. Keep corresponding copies aligned when updating shared content.
