# Security

- HSM/MPC-ready signing boundaries are represented in the service and rail adapter interfaces.
- Privileged operations should be threshold controlled in production.
- All transfer decisions emit auditable state transitions.
- Account and balance state is separated from policy evaluation.
- The API server is intentionally minimal and should sit behind authn/authz, rate limiting, and mTLS in production.
