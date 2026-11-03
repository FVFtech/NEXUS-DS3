# External dependency readiness gates

[EXTERNAL_DEPENDENCIES.json](EXTERNAL_DEPENDENCIES.json) is the canonical dependency record. The generated [register](EXTERNAL_DEPENDENCIES.md) preserves the original Item, Why it is external and Blocks columns. The [Phase 7 report](PHASE7_REPORT.md) records discovery, limitations and all 11 current statuses. The register concerns external qualifications; internal workflow approval and reconciliation gates remain separate.

The [compliance requirement contracts](COMPLIANCE_REQUIREMENTS.md) define 49 acceptance requirements across all 11 dependencies. Use the [unsigned agreement requirements schedule](templates/COMPLIANCE_AGREEMENT_REQUIREMENTS.md) and [evidence review template](templates/EXTERNAL_EVIDENCE_REVIEW.md) for preparation; neither is an executed contract or completion evidence.

## Status and evidence rules

| Status | Evidence required | Capability readiness |
|---|---|---|
| NOT VERIFIED | Evidence absent, inaccessible or insufficient; default when missing | Gated |
| NOT STARTED | Evidence explicitly confirms work has not begun | Gated |
| IN PROGRESS | Evidence confirms incomplete work underway | Gated |
| BLOCKED | Evidence identifies an impediment to completion | Gated |
| SATISFIED | Adequate completion evidence for every applicable requirement in the exact scope | Eligible only in that scope |
| NOT APPLICABLE | Documented scope decision, rationale and review supporting exclusion | Excluded only in that scope |

Code, configuration placeholders, simulated transactions, internal tests, plans, branch names and documentation claims cannot establish external qualification. A deferred feature does not prove an external contract is NOT STARTED or BLOCKED. Absence from this checkout is not proof that work or evidence does not exist elsewhere. Record partial completion and unresolved requirements in `evidence_scope_and_limitations`; a compound dependency stays gated until every applicable part is evidenced. The AWS row includes account access, IAM, network, restore, failover and load testing. The sanctions row includes both sanctions data and identity verification.

Owners must come from documented responsibility for the dependency; repository CODEOWNERS and review queues are not external dependency owners. Leave `responsible_owner` and `verification_date` null when unsupported. An inspection or test date is not the verification date of an external dependency.

## Updating the record

1. Retain evidence with source identity, scope, artifact/version hashes, target account/tenant/network, jurisdiction, dates, limitations, reviewer decision and any remediation/retest results. Use a repository-relative reference to a redacted review record and identify the relevant sections/artifacts in `evidence_sections`. Restricted source documents may remain in the evidence store described in [BOUNDARIES.md](BOUNDARIES.md); reference them only by approved identifiers and checksums in the review record. Never commit credentials, private keys, contracts containing confidential terms, or customer PII.
2. Review the original evidence. If the source is inaccessible or insufficient, retain NOT VERIFIED. For SATISFIED, cover every applicable subrequirement. For NOT APPLICABLE, retain the authorized scope decision and explicit rationale; an absent component or non-custodial default alone is insufficient.
3. Update the JSON evidence references, notes, next action and status. For SATISFIED or NOT APPLICABLE supply a `qualification` object with exact `environment`, `version`, `jurisdiction`, `rationale`, `reviewed_by` and `evidence_reference` (also present in `evidence_references`), plus a supported `verification_date` in YYYY-MM-DD format. SATISFIED additionally requires `all_requirements_met: true`. This is a reviewed assertion backed by evidence, never an automatic inference from tests. For an exclusion, explain which requirements are excluded and why. Use a new reviewed record when the scope changes; qualifications are not portable across scopes. The current schema records one qualification scope per dependency.
4. Run `python -m nexus.readiness --write-docs`, inspect the generated register and report snapshot, then run `python -m nexus.readiness --validate` and the relevant gate. The Phase 7 narrative must also be updated if findings change. Normal repository review applies; the checker cannot authenticate a reviewer, assess a legal opinion or establish the truth of an attestation.

For SATISFIED, `qualification.requirement_evidence` must map every stable requirement ID for the dependency to an accessible record already in its `evidence_references`. Every applicable subrequirement needs actual supporting evidence; a reviewed record must explain any exclusions. The validator rejects missing/unlisted requirement evidence and direct use of files under `docs/templates/` as qualification evidence. Renaming or completing a template is not itself independent verification; reviewers must inspect the actual source artifacts. Regeneration also updates and checks the compliance requirement document.

Both SATISFIED and NOT APPLICABLE require `qualification.evidence_sha256`: a mapping from each qualified review record path to the lowercase SHA-256 digest of its finalized contents. Include the main `evidence_reference` and, for SATISFIED, every record referenced by `requirement_evidence`. Evidence references must be repository-relative without parent traversal. Validation rejects missing/malformed digests, changed or empty records, and symlinks resolving into the unsigned template directory. Verification dates must be YYYY-MM-DD and cannot be in the future.

Finalize and review the record before calculating its digest; store that digest in the canonical JSON, not inside the file being hashed. If a review record changes, its qualification must be reassessed before updating the digest. `--write-docs` does not refresh hashes or approve evidence. A matching digest proves that local bytes match the reviewed version; it cannot authenticate the reviewer or establish the truth, continuing validity or accessibility of the original external source. Restricted source identifiers and checksums still need actual reviewer access and assessment.

## Executable gates

Run from the repository root; this uses only the Python standard library and does not initialize the application or contact providers:

```bash
python -m nexus.readiness --validate
python -m nexus.readiness --gate cloud-deployment --environment account-id/staging --version COMMIT_OR_ARTIFACT_HASH --jurisdiction US
python -m nexus.readiness --gate production-launch --environment account-id/production --version COMMIT_OR_ARTIFACT_HASH --jurisdiction US
```

`--validate` checks all 11 IDs, allowed statuses, required fields, local evidence references, qualification metadata and generated documentation consistency. Success means the register is well formed and the Phase 7 status snapshot agrees; it does not mean any capability is ready. `--gate` requires exact scope labels, validates the register and returns 0 only when every dependency for that gate is SATISFIED or NOT APPLICABLE in that scope. It returns 1 for unmet dependencies and 2 for invalid input/evidence. No wildcard or implied environment promotion is supported. Include the account, tenant, provider and network identity in the environment label where relevant, and use version labels that bind the relevant application, contracts, circuits, infrastructure or brief. A changed artifact requires a fresh evidence review.

| Gate | Required dependency IDs |
|---|---|
| live-bank-rails | EXT-01 |
| production-screening | EXT-02 |
| customer-value-issuance | EXT-03 |
| mainnet-deployment | EXT-03, EXT-04, EXT-09 |
| phase7-reliance | EXT-05 |
| production-launch | EXT-01 through EXT-09 |
| production-browser-login | EXT-07 |
| cloud-deployment | EXT-08 |
| contract-admin-roles | EXT-09 |
| brief-distribution | EXT-10, EXT-11 |
| market-claims | EXT-11 |

These are minimum external dependency gates for the named capabilities. Production-launch conservatively includes operational dependencies EXT-01 through EXT-09; excluded rails/features require documented NOT APPLICABLE decisions. Brief-distribution includes claim substantiation; a brief without the affected claims needs a scoped exclusion. Run every applicable gate for a combined action: cloud deployment involving Phase 7 also requires phase7-reliance; mainnet or customer-value launch also requires the applicable production, screening, identity and governance checks. Passing one gate cannot override another. Resolve the Phase 7/ZK scope mismatch before relying on Phase 7.

The `phase7-reliance` gate specifically requires EXT-05 to be SATISFIED by the independent ZK circuit and proving-system audit in the exact scope. A NOT APPLICABLE decision excluding Phase 7 may support an action that does not use it; it cannot open the Phase 7 reliance gate. Internal testing cannot substitute for this audit.

CI checks record integrity and documentation drift; it deliberately succeeds for a truthful record of unmet dependencies. A green CI run, application `/healthz`, local login or synthetic adapter success is not production readiness. No automated cloud/mainnet deployment workflow exists in the inspected baseline. Operators must run and retain applicable gate output before separately authorized deployment, issuance, production browser enablement or distribution. The checker does not deploy or authorize publication. Internal build/acceptance criteria, independent review and target-system authorization remain necessary even when a dependency gate passes.

## Runtime safeguards in this build

This build implements local simulation only. `Database` and `WorkflowService` now reject runtime environment labels outside `dev`, `development`, `local`, `test` and `ci`, before database initialization or simulated execution. Sandbox, testnet, staging, production and mainnet need actual integrations and durable storage implementation as well as external qualification; changing evidence metadata cannot implement those components or bypass this guard. This guard does not claim the local build is otherwise fully assessed or production-ready.

Local password login honors `NEXUS_ALLOW_DEV_SESSION_LOGIN`; only `1`, `true`, `yes` or `on` enable it (case-insensitive). Disabling it does not enable OIDC: the external OIDC flow remains unimplemented. The login form is unavailable when local login is disabled. Deterministic payment adapters reject sandbox/production labels and network-access claims. Terraform now passes its declared environment into `NEXUS_ENVIRONMENT`, so a nonlocal target cannot silently inherit the local default. No Terraform resources were applied, and no cloud/storage/identity integration was added by these safeguards.
