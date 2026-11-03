# Decisions

1. Use Python/FastAPI for the first release to ship a complete vertical slice faster.
2. Use SQLite locally with PostgreSQL-compatible schema and transactional patterns.
3. Implement role-based authorization and signed session tokens before adding external identity providers.
4. Keep blockchain and bank integrations behind adapter interfaces.
5. Make the first workflow non-custodial and deterministic.
