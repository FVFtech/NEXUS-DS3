# Technology Research Notes

## Recommended baseline stack
- Go 1.26.x for backend financial and integration services.
- TypeScript 5.9.x with React 19.x for the institutional console.
- PostgreSQL 17.x on Amazon RDS as the authoritative accounting store.
- Temporal 1.25.x or later for durable workflow orchestration; AWS Step Functions Standard remains the AWS-native fallback when vendor lock-in or ops scope warrants it.
- REST with OpenAPI 3.1.x for external APIs.
- SQS and EventBridge for managed asynchronous delivery where isolation, buffering, or retry semantics justify them.
- OpenTelemetry 1.35+ SDKs and collectors for traces, metrics, and structured logs.
- Rust only for bounded components with explicit security or performance requirements, such as isolated signing, high-throughput parsers, or hardened evidence tooling.

## Versioning and support posture
- Pin application dependencies and infrastructure providers in lockfiles and Terraform/OpenTofu version constraints.
- Prefer supported, current-major releases over long-tail versions unless an integration requires a narrower range.
- Use exact image tags or digest pins in production deployment manifests.

## Operational tradeoffs
- Temporal adds a separate durable workflow dependency but simplifies retries, compensation, timeouts, and long-lived state transitions.
- Step Functions reduces operational footprint but is less flexible for complex, code-heavy orchestration.
- PostgreSQL keeps local-authoritative transactional state simple and auditable; distributed SQL is unnecessary unless sharding or region scale is proven.
- SQS/EventBridge are preferred over ad hoc queues when delivery isolation or replayability matters.
- Rust should not be introduced as a general service-language choice; it should remain a targeted exception.

## AWS baseline notes
- ECS/Fargate runs the API, worker, and console-facing services.
- Separate execution, migration, and signing identities are required.
- S3 evidence storage must use versioning, server-side encryption, and retention controls.
- KMS keys are isolated by purpose; application data and signing are separated.
- Explicit egress allowlists are the default.
- Kubernetes is not part of the baseline.

