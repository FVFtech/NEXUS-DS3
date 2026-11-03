# Architecture

NEXUS uses a modular monolith with clear boundaries:
- API/UI layer: FastAPI + Jinja2 console
- Workflow layer: policy, approval, compliance, reservation, execution, reconciliation
- Persistence layer: SQLite for local development; PostgreSQL-ready SQL patterns and Terraform for RDS deployment
- Adapter layer: deterministic test provider plus pluggable external payment and blockchain adapters
- Security layer: session auth, role checks, audit trail, and explicit action binding

The first release is non-custodial and uses deterministic internal provider simulation before live integrations.
