# Technology Research Notes

## Recommended baseline stack
- Go 1.26.x or 1.27.x.
- PostgreSQL 17 or 18 on Amazon RDS.
- Temporal Server for durable workflow orchestration, with AWS Step Functions Standard as an AWS-native alternative.
- OpenAPI 3.1.x or 3.2.x.
- OpenTelemetry for traces and metrics.
- ECS/Fargate for application workloads.
- SQS and EventBridge for async routing.
- KMS, Secrets Manager, and S3 for encryption and evidence.
- Sepolia testnet for blockchain testing.

## Supported versions
- Go: currently supported 1.26.x and 1.27.x.
- PostgreSQL: current upstream 18.x; RDS supports 18.x through 11.x with some versions in extended or no-create status.
- Temporal: server support begins at v1.7.0; compatible with all SDK versions in the official support model.
- OpenAPI: 3.2.1 published; 3.1.1 remains normative in many toolchains.
- OpenTelemetry: current spec family 1.62.0.
- ECS/Fargate: documented Linux platform family 1.4.0.
- Sepolia: recommended default Ethereum testnet.

## Caveats
- Always pin versions in CI/CD.
- Treat cloud service limits and platform revisions as implementation constraints.
- Testnet usage is operationally useful but not a production guarantee.
