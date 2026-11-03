# External dependency register

Generated from [EXTERNAL_DEPENDENCIES.json](EXTERNAL_DEPENDENCIES.json), the authoritative record. Edit the JSON, then run `python -m nexus.readiness --write-docs`.

Read [READINESS.md](READINESS.md) for status definitions, evidence rules and gate commands. `Blocks` is the blocked capability. Owners and verification dates are recorded only when supported; the initial inspection found no responsible external owners or completion verification dates.

Initial inspection baseline: `c4efb8240ca89b30e5baa6507c59dfacfff1efc9`. Repository inspection is not external verification.

| ID | Item | Why it is external | Blocks | Current status |
|---|---|---|---|---|
| EXT-01 | Bank, payment-scheme or sponsor-bank access (ACH, FedNow, SWIFT or others) | Participation, contracts, credentials and scheme certification belong to the institution and its providers | Live bank rails, ISO 20022 connectivity | NOT VERIFIED |
| EXT-02 | Sanctions-data and identity-verification vendor contracts | Commercial agreements and vendor onboarding | Production screening beyond list-based matching | NOT VERIFIED |
| EXT-03 | Legal structure and licensing for tokenized deposits, stablecoins and RWAs | Counsel must determine which licenses, registrations and securities, banking or digital-asset regimes apply, by jurisdiction | Any mainnet or customer-value issuance | NOT VERIFIED |
| EXT-04 | Independent smart-contract audit | Third-party review | Mainnet deployment | NOT VERIFIED |
| EXT-05 | Independent ZK circuit and proving-system audit | Third-party review | Any reliance on Phase 7 | NOT VERIFIED |
| EXT-06 | Penetration test and security assessment | Independent testers | Production launch | NOT VERIFIED |
| EXT-07 | Identity provider tenant and end-to-end OIDC qualification | Customer-side configuration | Browser login in production | NOT VERIFIED |
| EXT-08 | AWS account, IAM, network, restore, failover and load testing | Needs the target account and separate authorization | Cloud deployment | NOT VERIFIED |
| EXT-09 | Custody, key-ceremony and signer governance for contract roles | Organizational policy and people | Clawback and admin roles | NOT VERIFIED |
| EXT-10 | Regulatory determination and counsel review of investor materials | Legal judgments | Any external distribution of the brief | NOT VERIFIED |
| EXT-11 | Sourced market data, customer evidence and pilot results | Facts that do not exist in the repo | Market-size, traction and "first" claims | NOT VERIFIED |

## EXT-01

Evidence references: [README.md](../README.md) — What is implemented; What is verified; What is deferred; Runtime notes; [docs/INTEGRATIONS.md](../docs/INTEGRATIONS.md) — External integrations; Notes and limitations; [nexus/adapters.py](../nexus/adapters.py) — PaymentRail; DeterministicPaymentAdapter; DeterministicTestAdapter; DeterministicEvmAdapter.authorize_contract/request_signature; [tests/test_phase5_external_adapters.py](../tests/test_phase5_external_adapters.py) — Phase5ExternalAdapterTests (deterministic payment/EVM adapter tests).

Evidence scope and limitations: PaymentRail labels and DeterministicPaymentAdapter exercise simulated requests only; sponsor_name/network_access fields are not institution participation, contracts, credentials, certification or live ISO 20022 evidence. README defers live sandbox integration.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-01-R01 through EXT-01-R05.

Responsible owner: Not documented.

Required next external action: Obtain institution/provider participation and sponsorship agreements, authorized credentials and scheme certification; qualify each intended rail and ISO 20022 exchange with provider-confirmed results.

Verification date: Not established.

Qualification: None; capability remains gated.

## EXT-02

Evidence references: [nexus/compliance.py](../nexus/compliance.py) — ComplianceEngine.assess; [tests/test_phase4_policy_compliance_routing.py](../tests/test_phase4_policy_compliance_routing.py) — Phase4PolicyComplianceRoutingTests.test_compliance_fails_closed_on_sensitive_input; [docs/RISK.md](../docs/RISK.md) — Risks; Mitigations (requirements, not executed assessments).

Evidence scope and limitations: ComplianceEngine checks whether a memo contains 'sanctions' and creates a review case. No sanctions feed, list-matching implementation, identity-verification integration, vendor contract or onboarding evidence was found.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-02-R01 through EXT-02-R05.

Responsible owner: Not documented.

Required next external action: Execute sanctions-data and identity-verification agreements and vendor onboarding; qualify production screening coverage, freshness, escalation and identity checks.

Verification date: Not established.

Qualification: None; capability remains gated.

## EXT-03

Evidence references: [docs/PRD.md](../docs/PRD.md) — Scope; Workflows; Non-goals; Acceptance criteria; [docs/BOUNDARIES.md](../docs/BOUNDARIES.md) — Trust boundaries; Data classifications; [docs/RISK.md](../docs/RISK.md) — Risks; Mitigations (requirements, not executed assessments).

Evidence scope and limitations: Non-custodial design and legal-exposure requirements are internal scope statements; no jurisdiction-specific counsel determination, licensing/registration or issuance structure evidence was found. No token issuance implementation was found.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-03-R01 through EXT-03-R04.

Responsible owner: Not documented.

Required next external action: Have counsel determine the entity/product structure and applicable regimes for each jurisdiction and asset; obtain required licenses, registrations and issuance approvals, or a documented exclusion.

Verification date: Not established.

Qualification: None; capability remains gated.

## EXT-04

Evidence references: [nexus/adapters.py](../nexus/adapters.py) — PaymentRail; DeterministicPaymentAdapter; DeterministicTestAdapter; DeterministicEvmAdapter.authorize_contract/request_signature; [tests/test_phase5_external_adapters.py](../tests/test_phase5_external_adapters.py) — Phase5ExternalAdapterTests (deterministic payment/EVM adapter tests); [README.md](../README.md) — What is implemented; What is verified; What is deferred; Runtime notes.

Evidence scope and limitations: The EVM adapter and contract method allowlist are deterministic Python simulation. No deployable smart-contract source, contract deployment script, deployed address/version record or independent audit report was found. Commit/branch titles do not establish implementation.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-04-R01 through EXT-04-R04.

Responsible owner: Not documented.

Required next external action: Identify the intended contract source/version and chain; commission an independent audit, resolve findings and obtain a final report covering the deployed artifacts.

Verification date: Not established.

Qualification: None; capability remains gated.

## EXT-05

Evidence references: [infra/terraform/README.md](../infra/terraform/README.md) — Phase 7 baseline introduction; Validation; Plan/apply flow; Rollback; [docs/VERIFICATION.md](../docs/VERIFICATION.md) — Acceptance criteria; Verification rubric (criteria, not run evidence).

Evidence scope and limitations: The only explicit Phase 7 implementation reference found describes an AWS Terraform baseline. No ZK circuits, prover/verifier, proving keys, setup ceremony, Phase 7 ZK acceptance criteria or independent ZK audit was found. This mismatch does not establish an exclusion.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-05-R01 through EXT-05-R04.

Responsible owner: Not documented.

Required next external action: Resolve the intended Phase 7 scope; obtain an independent circuit and proving-system audit with remediation for exact artifacts before any reliance on Phase 7. A documented decision excluding Phase 7 from an action cannot qualify Phase 7 reliance.

Verification date: Not established.

Qualification: None; capability remains gated.

## EXT-06

Evidence references: [THREAT_MODEL.md](../THREAT_MODEL.md) — Trust boundaries; Key threats; Controls; [docs/RISK.md](../docs/RISK.md) — Risks; Mitigations (requirements, not executed assessments); [tests/test_phase8_console_security.py](../tests/test_phase8_console_security.py) — Phase8ConsoleSecurityTests (HTTP provenance/authorization checks); [tests/test_phase9_security_controls.py](../tests/test_phase9_security_controls.py) — Phase9SecurityControlsTests.test_approval_is_bound_to_exact_request_and_expires; test_redacts_secrets_and_pii.

Evidence scope and limitations: Threat models and internal authorization, approval and redaction tests are implementation evidence; no independent penetration-test or security-assessment report, engagement or remediation sign-off was found.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-06-R01 through EXT-06-R04.

Responsible owner: Not documented.

Required next external action: Commission independent penetration testing and security assessment of the target build/environment; remediate findings and retain retest and acceptance evidence.

Verification date: Not established.

Qualification: None; capability remains gated.

## EXT-07

Evidence references: [nexus/config.py](../nexus/config.py) — Settings.openid_issuer/openid_client_id/openid_client_secret; Settings.from_env; [nexus/security.py](../nexus/security.py) — SessionClaims; new_session_token; parse_session_token; [nexus/api.py](../nexus/api.py) — RequestHandler.do_GET (/login, /healthz); RequestHandler.do_POST (/auth/login, /auth/login-ui); [README.md](../README.md) — What is implemented; What is verified; What is deferred; Runtime notes.

Evidence scope and limitations: Settings expose NEXUS_OIDC_ISSUER/CLIENT_ID/CLIENT_SECRET, but observed browser login uses local sessions. No authorization-code callback/token validation flow, configured customer tenant or end-to-end OIDC qualification evidence was found. README defers provider hookup.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-07-R01 through EXT-07-R04.

Responsible owner: Not documented.

Required next external action: Configure the customer IdP tenant and registered client; implement and qualify browser redirects, callback, token/issuer/audience validation, tenant/role mapping, logout and negative cases in the intended environment.

Verification date: Not established.

Qualification: None; capability remains gated.

## EXT-08

Evidence references: [infra/terraform/README.md](../infra/terraform/README.md) — Phase 7 baseline introduction; Validation; Plan/apply flow; Rollback; [infra/terraform/main.tf](../infra/terraform/main.tf) — aws_ecs_task_definition.app; aws_db_instance.postgres; aws_iam_role/role_policy; aws_kms_key.signing; aws_security_group resources; [infra/terraform/variables.tf](../infra/terraform/variables.tf) — environment; allowed_egress_cidrs; desired_count; enable_https; [docs/AWS.md](../docs/AWS.md) — Region and network assumptions; Security and signing; Recovery targets; Capacity and scaling; Validation; [RUNBOOKS.md](../RUNBOOKS.md) — Recovery; Transfer failure.

Evidence scope and limitations: Terraform and operational plans exist, but no target-account authorization, applied-state evidence, IAM/network qualification or executed restore/failover/load results were found. The ECS task uses /tmp/nexus.sqlite3; RDS is provisioned in code but not the application's configured store. RDS multi_az is false and production recovery targets remain to be set. Infrastructure code proves no deployment.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-08-R01 through EXT-08-R06.

Responsible owner: Not documented.

Required next external action: Obtain target-account authorization; qualify IAM/network/secrets and durable application storage; agree production RTO/RPO and execute restore, failover and representative load tests with retained results.

Verification date: Not established.

Qualification: None; capability remains gated.

## EXT-09

Evidence references: [docs/PRD.md](../docs/PRD.md) — Scope; Workflows; Non-goals; Acceptance criteria; [docs/TECH.md](../docs/TECH.md) — Recommended baseline stack; AWS baseline notes; [infra/terraform/main.tf](../infra/terraform/main.tf) — aws_ecs_task_definition.app; aws_db_instance.postgres; aws_iam_role/role_policy; aws_kms_key.signing; aws_security_group resources; [nexus/adapters.py](../nexus/adapters.py) — PaymentRail; DeterministicPaymentAdapter; DeterministicTestAdapter; DeterministicEvmAdapter.authorize_contract/request_signature.

Evidence scope and limitations: Non-custodial defaults, a Terraform signing-key resource and simulated signature requests do not establish organizational signer policy, a key ceremony or contract role assignments. No clawback contract or approved governance evidence was found.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-09-R01 through EXT-09-R04.

Responsible owner: Not documented.

Required next external action: Approve custody and signer governance, segregation of duties, role/quorum assignments, key ceremony, recovery, rotation and revocation; retain ceremony and role-assignment evidence for the intended contracts.

Verification date: Not established.

Qualification: None; capability remains gated.

## EXT-10

Evidence references: [docs/CLAIMS.md](../docs/CLAIMS.md) — Claims to validate; Unknowns; Unverified items; Investor-material evidence review; [docs/PRD.md](../docs/PRD.md) — Scope; Workflows; Non-goals; Acceptance criteria.

Evidence scope and limitations: No investor brief, applicable regulatory determination or counsel review/distribution approval was found. General legal-exposure requirements do not qualify investor materials.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-10-R01 through EXT-10-R04.

Responsible owner: Not documented.

Required next external action: Identify the exact brief/version and audience/jurisdictions; obtain counsel's regulatory determination, review of claims/disclosures and documented external-distribution approval.

Verification date: Not established.

Qualification: None; capability remains gated.

## EXT-11

Evidence references: [docs/COMPETITORS.md](../docs/COMPETITORS.md) — Attributable sources reviewed; Honest market gaps; Unverified items; [docs/CLAIMS.md](../docs/CLAIMS.md) — Claims to validate; Unknowns; Unverified items; Investor-material evidence review; [docs/VERIFICATION.md](../docs/VERIFICATION.md) — Acceptance criteria; Verification rubric (criteria, not run evidence); [tests/test_phase10_vertical_slice.py](../tests/test_phase10_vertical_slice.py) — Phase10VerticalSliceTests.setUp; test_first_vertical_slice_end_to_end (local synthetic fixture).

Evidence scope and limitations: Competitor notes name official pages without source URLs, dated extracts or an exhaustive comparison; they explicitly leave customer counts, revenue and market share unverified. Pilot-path acceptance criteria and synthetic vertical-slice tests are not customer or pilot results. No sourced market dataset, customer evidence or executed external pilot report was found. The comparison notes are now explicitly labeled internal unverified hypotheses; claim-specific evidence requirements are recorded in docs/CLAIMS.md. No investor brief or supported numerical market, traction or priority claim was found.

Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), EXT-11-R01 through EXT-11-R05.

Responsible owner: Not documented.

Required next external action: Collect attributable dated market sources with methodology, permissioned customer/traction records and independently reviewable pilot results; substantiate each market-size, traction and priority claim or remove it.

Verification date: Not established.

Qualification: None; capability remains gated.
