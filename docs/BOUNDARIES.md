# Trust Boundaries and Data Classifications

## Trust boundaries
- Tenant boundary: no read, write, search, export, or inference across tenants unless explicitly authorized, logged, and justified.
- User-to-system boundary: authenticate identity and authorize by tenant role before access.
- Phase 1 internal boundary: intents, reservations, approvals, journal entries, and compliance records remain within NEXUS-controlled systems.
- Phase 2 external provider boundary: provider commands leave NEXUS and enter third-party systems; all responses are untrusted until validated.
- Ingress boundary: uploads, webhooks, callbacks, reconciliation files, and API responses are untrusted on arrival.
- Reconciliation boundary: external references and provider statements are matched against internal records before closing or releasing state.
- Evidence boundary: evidence enters a restricted, append-only, access-logged store.
- Secrets boundary: credentials, tokens, keys, and session material never cross into logs, analytics, exports, support channels, or broad collaboration spaces.
- Reporting boundary: only de-identified or explicitly approved aggregates may leave the tenant boundary.

## Data classifications
- Public: approved external-facing information with no tenant, user, account, operational, or security sensitivity.
- Internal: operational metadata, non-sensitive workflow state, and implementation details.
- Confidential: tenant-specific business data, user identities, account identifiers, intents, reservations, approvals, and internal references.
- Restricted: PII, financial account details, credentials, secrets, privileged approvals, and data that could enable unauthorized access or loss.
- Regulated record: journal entries, reconciliation records, compliance cases, and evidence.
- Untrusted ingress: user uploads, external callbacks, provider responses, and API payloads prior to validation.
- Cross-boundary artifact: provider commands, external references, and reconciliation payloads.
- Derived data inherits source sensitivity.
