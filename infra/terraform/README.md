# NEXUS AWS deployment preparation

These definitions prepare a private ECS/Fargate application, encrypted RDS PostgreSQL, HTTPS ALB, WAF, CloudWatch logging and an S3 evidence bucket. They are not a production qualification or authorization to deploy. No resources have been provisioned by this change.

## Required inputs and activation boundary

* A reviewed container image pinned by digest and a validated ACM certificate in the deployment region. The former fake `example.invalid` certificate/zone were removed.
* Explicit approved institutional client CIDRs and outbound HTTPS endpoint/proxy CIDRs. PostgreSQL egress is scoped to the database security group; unrestricted Internet egress is rejected. DNS resolution uses the VPC resolver.
* An existing SNS topic with confirmed operational responders. Application target health, task availability and database storage alarms must be exercised end-to-end before activation.
* Explicit trusted OIDC issuer, audience and HTTPS JWKS endpoint. Map issuer/subject to approved application users; JWT bearer verification is distinct from browser sign-in. The approval console browser authorization-code/PKCE flow is not implied by bearer-token support.
* Two populated Secrets Manager secret ARNs: a runtime PostgreSQL DSN and an independent random session signing key. Values must not be put in Terraform variables, plans, logs or source control. Secret values remain outside Terraform state. Exact KMS ARNs authorize the ECS **execution role** to decrypt these secrets through Secrets Manager. The application role has no permission to retrieve the owner secret or administer IAM/KMS.
* The runtime DSN must use a dedicated nonsuperuser, non-owner role and TLS verification (`sslmode=verify-full` and an approved RDS CA bundle). It must connect to this stack's RDS endpoint. The reviewed image includes `/app/infra/certs/rds-global-bundle.pem`, downloaded from the official AWS RDS truststore; its SHA-256 is checked during the image build. Review certificate rotation and rebuild before expiry. Do not use the RDS-managed `nexus_owner` credential as the runtime user.
* Keep `desired_count = 0` until schema migration, role grants, identity integration, runtime secret population and restore testing have been verified. OIDC configuration, user mapping and institution-specific qualification are release prerequisites; disabling local login must never be circumvented to activate a nondevelopment service.

RDS manages the owner password in Secrets Manager. The owner secret ARN is output for the separately authorized migration operator; it is not supplied to the application. An authorized operator uses an isolated private administration path to run `python -m nexus.cli migrate` with the migration DSN, provision the runtime role/grants, and populate the runtime DSN secret through a secure secret-management workflow. Do not run migrations from the ordinary ECS task. See `infra/migrations/README.md` for actual migration commands and role grants.

## Validate and plan

```bash
terraform init -backend=false -lockfile=readonly
terraform fmt -check -recursive
terraform validate
# Substitute actual reviewed identifiers; the .example deliberately contains invalid placeholders.
terraform plan -var-file=sandbox.tfvars -out=sandbox.tfplan
```

Review region-specific RDS engine availability, AZ capacity, CIDRs, service quotas and costs before planning against an account. The stack defaults to engine major 17 so AWS selects its available supported minor. Provider versions and checksums remain locked. Store remote state in an encrypted, access-controlled backend with locking and a distinct state per account/environment.

## Integrity and operations

* HTTPS is mandatory. Only port 443 accepts client traffic; no HTTP forward listener exists. TLS terminates at ALB, with private HTTP to the task. End-to-end internal TLS is a remaining qualification choice where mandated.
* RDS storage encryption, forced TLS, seven-to-35-day backups, deletion protection, final snapshots and Terraform prevent-destroy protect data. Production enables Multi-AZ. PITR and restore exercises must be demonstrated in the target account.
* S3 evidence has versioning, default COMPLIANCE Object Lock and TLS-only access; encryption overrides using another algorithm/key are denied. Retention is a legal/operational decision that must be approved before first apply. Existing buckets require a separately reviewed migration; do not assume an in-place replacement is safe.
* The evidence bucket is an infrastructure destination. End-to-end independent audit export, legal hold operations, write verification and retention qualification are not implemented merely by creating it. The app role deliberately lacks S3 delete and signing permissions.
* The unused symmetric “signing key” and disconnected workflow queue were removed. No signing authority or external message consumer is implied.
* Tasks run nonroot with a read-only root filesystem, no Linux capabilities, bounded concurrency and `/readyz` health checks. Task replacement must not erase business data; all nondevelopment authoritative state is PostgreSQL.
* Sandbox uses one NAT as an explicit cost choice and AZ outage dependency. Production creates one NAT per subnet/AZ; validate failover behavior and use appropriate endpoints where possible. CIDR rules alone do not filter hostnames; approve a proxy/endpoint strategy and verify ECR, logs and secret retrieval connectivity.
* `enable_execute_command` is disabled. Use an explicitly authorized diagnostic path instead of assigning interactive production access by default.

## Rotation, release and rollback

Rotating an injected runtime secret requires task replacement after the new secret and database credential are coordinated. Review overlap and revoke the old credential only after verification. Do not print secret values in commands.

For a release, back up and verify compatibility, run migrations with the migration identity, deploy the reviewed image, and validate health, permissions, reconciliation and restore evidence. Roll back to the prior task definition only when its schema remains compatible. Never automatically run a destructive down migration on financial data; use forward repair or restore into a separate verified instance. Cleanup or deletion requires explicit approval and separate changes to protection controls.

References verified while preparing this change:
* https://docs.aws.amazon.com/AmazonECS/latest/developerguide/secrets-envvar-secrets-manager.html
* https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_execution_IAM_role.html
* https://registry.terraform.io/providers/hashicorp/aws/5.100.0/docs/resources/db_instance
* https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html
