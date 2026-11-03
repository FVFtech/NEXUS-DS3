# NEXUS

NEXUS is an institutional dual-rail financial operating system for AWS deployment.

This repository includes:
- a functioning financial backend with double-entry accounting
- policy, approval, compliance, and reconciliation workflows
- deterministic test provider execution with duplicate/delayed response handling
- a working institutional console
- AWS infrastructure as code
- automated tests and operational documentation
- a non-custodial default posture with explicit custody boundaries

## Quick start

```bash
python -m nexus.cli seed
python -m nexus.cli serve
```

## Test

```bash
python -m unittest discover -s tests
```

## Runtime notes

- Monetary amounts are stored as integer minor units.
- The first release is non-custodial by default.
- OIDC is designed as a pluggable boundary; local development can use the built-in session auth mode.
- Blockchain adapters are isolated and optional; the first slice works without blockchain dependencies.

## Infrastructure

See `infra/terraform/README.md` for the AWS deployment baseline.


## Terraform

See `infra/terraform/README.md` and `infra/terraform/examples/dev.tfvars.example`.
