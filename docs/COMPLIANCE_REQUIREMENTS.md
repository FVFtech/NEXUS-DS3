# Compliance requirement contracts

Generated from [EXTERNAL_DEPENDENCIES.json](EXTERNAL_DEPENDENCIES.json). These are acceptance requirements, not executed legal agreements or evidence of compliance. All external statuses remain in the canonical register.

Use the [agreement requirements schedule](templates/COMPLIANCE_AGREEMENT_REQUIREMENTS.md) to prepare scopes for authorized counterparties and counsel, and the [evidence review template](templates/EXTERNAL_EVIDENCE_REVIEW.md) to record accessible evidence without disclosing confidential material.

SATISFIED requires a scoped reviewed qualification plus `requirement_evidence`: a mapping from every requirement ID below to an accessible review record in that dependency’s `evidence_references`. A review record must state how each requirement is met; any partial exclusion needs a documented scope rationale. An unfilled template, a checkbox, a contract draft or internal tests do not establish external completion. The validator checks references and coverage, not the truth or legal adequacy of an attestation.

SATISFIED and NOT APPLICABLE also require `evidence_sha256` digests for all qualified review records. Changed/empty evidence, unsigned templates and future verification dates are rejected. Digests bind the local reviewed bytes; they do not establish external authenticity or approval. See [READINESS.md](READINESS.md) for the review procedure.

No owner, signature, date, jurisdiction, service level, certification or approval is assigned by these templates. Phase 7 scope remains unresolved and reliance still requires the independent ZK audit.

## EXT-01: Bank, payment-scheme or sponsor-bank access (ACH, FedNow, SWIFT or others)

Current external status: **NOT VERIFIED**. Blocks: Live bank rails, ISO 20022 connectivity.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-01-R01 | Institution and provider participation | Executed participation/sponsorship agreement identifiers, named legal entities and authorized rails, geographies and environments. |
| EXT-01-R02 | Commercial and operational terms | Reviewed service scope, settlement/finality rules, reconciliation, returns/recalls, liability, incident contacts and termination/access-revocation obligations. |
| EXT-01-R03 | Credential and access qualification | Provider-approved access and credential provisioning/rotation records by environment; reference secret identifiers only, never credential values. |
| EXT-01-R04 | Scheme and message certification | Provider/scheme acceptance for each applicable ACH, FedNow, SWIFT or other rail and ISO 20022 message profile/version; document authorized exclusions. |
| EXT-01-R05 | Provider-confirmed end-to-end results | Executed intended-environment submit, reject, duplicate, delayed response and reconciliation results with provider references; distinguish sandbox from live settlement. |

Next external action: Obtain institution/provider participation and sponsorship agreements, authorized credentials and scheme certification; qualify each intended rail and ISO 20022 exchange with provider-confirmed results.

## EXT-02: Sanctions-data and identity-verification vendor contracts

Current external status: **NOT VERIFIED**. Blocks: Production screening beyond list-based matching.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-02-R01 | Sanctions-data commercial rights | Executed sanctions-data agreement identifier covering permitted production use, list/geography coverage, update delivery, availability, retention and redistribution rights. |
| EXT-02-R02 | Identity-verification commercial rights | Executed identity-verification agreement and completed vendor onboarding for the intended entities, populations, jurisdictions and environment. |
| EXT-02-R03 | Data protection and vendor risk | Approved security/privacy due diligence, data-processing and transfer terms, subprocessor disclosures, retention/deletion and breach notification obligations. |
| EXT-02-R04 | Production screening qualification | Executed coverage/freshness, outage/stale-feed, positive/negative matching, false-positive review, escalation and case-evidence tests; a memo keyword or list matcher is insufficient. |
| EXT-02-R05 | Identity-verification qualification | Intended-tenant end-to-end identity decision, failure/manual review and replay/error tests, permitted use and monitored service-level evidence. |

Next external action: Execute sanctions-data and identity-verification agreements and vendor onboarding; qualify production screening coverage, freshness, escalation and identity checks.

## EXT-03: Legal structure and licensing for tokenized deposits, stablecoins and RWAs

Current external status: **NOT VERIFIED**. Blocks: Any mainnet or customer-value issuance.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-03-R01 | Entity, product and asset structure | Counsel-reviewed legal entities, deposit/stablecoin/RWA rights, redemption, ownership, custody and issuance structure for the exact product. |
| EXT-03-R02 | Jurisdiction and regulatory determination | Counsel determination identifying applicable securities, banking and digital-asset regimes for each intended jurisdiction, audience and activity. |
| EXT-03-R03 | Licenses and registrations | Applicable issued licenses/registrations/permissions with scope and validity, or a counsel-supported determination that a specific requirement does not apply. |
| EXT-03-R04 | Issuance and customer restrictions | Reviewed controls for issuance/redemption, eligibility, disclosures, transfer restrictions and ongoing regulatory obligations before any customer-value or mainnet issuance. |

Next external action: Have counsel determine the entity/product structure and applicable regimes for each jurisdiction and asset; obtain required licenses, registrations and issuance approvals, or a documented exclusion.

## EXT-04: Independent smart-contract audit

Current external status: **NOT VERIFIED**. Blocks: Mainnet deployment.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-04-R01 | Auditable contract artifact inventory | Exact source commit, dependency/build/compiler versions, reproducible bytecode hashes, intended networks and role/upgrade configuration; no invented contract source. |
| EXT-04-R02 | Independent audit engagement and scope | Executed independent reviewer engagement identifier and scope covering the actual contracts, privileged paths and dependencies, including exclusions. |
| EXT-04-R03 | Findings and remediation | Independent final report with findings, severity, remediation commits, retest and explicit disposition of remaining risks. |
| EXT-04-R04 | Release-to-audit correspondence | Reviewed mapping from proposed release source/bytecode and deployment/role configuration to the audited artifacts and environment. |

Next external action: Identify the intended contract source/version and chain; commission an independent audit, resolve findings and obtain a final report covering the deployed artifacts.

## EXT-05: Independent ZK circuit and proving-system audit

Current external status: **NOT VERIFIED**. Blocks: Any reliance on Phase 7.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-05-R01 | Defined Phase 7 audit scope | Documented actual Phase 7 scope and inventory of circuit, prover/verifier, constraints, dependencies and security assumptions; resolve the existing AWS/ZK scope mismatch. |
| EXT-05-R02 | Proving parameters and setup | Proving-system versions, parameters/key hashes and any required setup/ceremony records with approved identifiers and documented trust assumptions. |
| EXT-05-R03 | Independent cryptographic review | Independent final audit covering circuit soundness, constraints, prover/verifier integration, public inputs, setup and applicable failure modes for exact artifacts. |
| EXT-05-R04 | Remediation and release correspondence | Independent retest, finding disposition and correspondence to the exact relying build/environment. Excluding Phase 7 cannot authorize reliance on it. |

Next external action: Resolve the intended Phase 7 scope; obtain an independent circuit and proving-system audit with remediation for exact artifacts before any reliance on Phase 7. A documented decision excluding Phase 7 from an action cannot qualify Phase 7 reliance.

## EXT-06: Penetration test and security assessment

Current external status: **NOT VERIFIED**. Blocks: Production launch.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-06-R01 | Authorized assessment engagement | Independent tester engagement and rules of engagement, target systems/environments, permitted methods, data handling and explicit test authorization. |
| EXT-06-R02 | Assessment coverage | Independent report covering applicable API/browser authorization, tenancy, OIDC, dependencies, infrastructure, secrets and financial workflow abuse paths, with limitations. |
| EXT-06-R03 | Remediation and independent retest | Finding register tied to fixes, independent retest of material findings and reviewed residual-risk acceptance for the target build/environment. |
| EXT-06-R04 | Production security acceptance | Recorded security acceptance identifying accountable approvers, dates, exact release scope and unresolved findings; internal test success is not independent approval. |

Next external action: Commission independent penetration testing and security assessment of the target build/environment; remediate findings and retain retest and acceptance evidence.

## EXT-07: Identity provider tenant and end-to-end OIDC qualification

Current external status: **NOT VERIFIED**. Blocks: Browser login in production.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-07-R01 | Customer-owned tenant and client | Customer authorization and intended issuer/tenant/client registration, approved redirect/logout URIs, environments and secret/certificate references without secret values. |
| EXT-07-R02 | Protocol and identity controls | Implemented and reviewed authorization-code flow, PKCE/state/nonce, issuer/audience/signature/time validation, role/tenant binding and session/logout handling. |
| EXT-07-R03 | Intended-tenant end-to-end qualification | Executed intended-browser/tenant login/logout and negative tests for replay, wrong issuer/audience/tenant, expired tokens, access denial and role changes. |
| EXT-07-R04 | Identity operational approval | Customer acceptance of MFA/access policy, provisioning/deprovisioning, client credential rotation, outage/recovery and incident ownership. |

Next external action: Configure the customer IdP tenant and registered client; implement and qualify browser redirects, callback, token/issuer/audience validation, tenant/role mapping, logout and negative cases in the intended environment.

## EXT-08: AWS account, IAM, network, restore, failover and load testing

Current external status: **NOT VERIFIED**. Blocks: Cloud deployment.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-08-R01 | Target-account authorization | Explicit authorization identifying AWS account, region, environment, scope, change/cost constraints and intended build; no provisioning is implied by templates. |
| EXT-08-R02 | IAM, network and secret validation | Authorized target-account results for least privilege, execution/runtime identities, private networking/egress, TLS, secrets and key access with no exposed credentials. |
| EXT-08-R03 | Durable application storage and backups | Evidence the actual application uses approved durable storage, encryption and backup/retention controls; provisioning an unused RDS instance does not satisfy this. |
| EXT-08-R04 | Restore and recovery objectives | Approved RTO/RPO and executed restore/PITR drill with measured recovery and integrity/reconciliation results for the target environment. |
| EXT-08-R05 | Failover qualification | Executed failure/restart/failover and queue/reconciliation tests demonstrating preserved data and no unintended duplicate financial side effects. |
| EXT-08-R06 | Representative load and operations | Executed representative load/capacity results with limits, alerting, rollback, incident response and operational acceptance evidence. |

Next external action: Obtain target-account authorization; qualify IAM/network/secrets and durable application storage; agree production RTO/RPO and execute restore, failover and representative load tests with retained results.

## EXT-09: Custody, key-ceremony and signer governance for contract roles

Current external status: **NOT VERIFIED**. Blocks: Clawback and admin roles.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-09-R01 | Custody and signer policy | Organizational approval of custody model, asset/key control, separation of duties and accountable governance roles for the intended contracts. |
| EXT-09-R02 | Role and quorum design | Approved signer identities/role matrix, thresholds, privileged/clawback/upgrade powers, transaction approval and emergency-access policy; simulated allowlists are insufficient. |
| EXT-09-R03 | Key ceremony | Authorized ceremony procedure and completion record with approved custody/key identifiers, participant attestations and resulting public role assignments; no private keys in the repository. |
| EXT-09-R04 | Signer lifecycle and recovery | Approved and rehearsed backup/recovery, rotation, revocation, compromise response, signer departure and periodic role/access review. |

Next external action: Approve custody and signer governance, segregation of duties, role/quorum assignments, key ceremony, recovery, rotation and revocation; retain ceremony and role-assignment evidence for the intended contracts.

## EXT-10: Regulatory determination and counsel review of investor materials

Current external status: **NOT VERIFIED**. Blocks: Any external distribution of the brief.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-10-R01 | Exact materials and distribution scope | Version/hash of the actual brief and supplements, intended audience, jurisdictions and proposed channels; no absent brief may be approved by inference. |
| EXT-10-R02 | Regulatory determination | Counsel determination of the applicable offering/marketing/distribution regimes, restrictions and required filings or permissions for that scope. |
| EXT-10-R03 | Counsel review and disclosures | Counsel review of claims, risks, disclosures, projections and required legends, tied to the exact materials and substantiation record. |
| EXT-10-R04 | Distribution approval and change control | Documented authorized approval for the exact version/audience/jurisdictions, permitted changes and re-review conditions. This record does not itself distribute anything. |

Next external action: Identify the exact brief/version and audience/jurisdictions; obtain counsel's regulatory determination, review of claims/disclosures and documented external-distribution approval.

## EXT-11: Sourced market data, customer evidence and pilot results

Current external status: **NOT VERIFIED**. Blocks: Market-size, traction and "first" claims.

| Requirement ID | Requirement | Required acceptance evidence |
|---|---|---|
| EXT-11-R01 | Market-data provenance and methodology | Attributable dated primary sources, geography/category/time definitions, calculations, assumptions and uncertainty for each market-size figure. |
| EXT-11-R02 | Customer and traction substantiation | Permissioned dated customer/usage/revenue records with paid/trial and active/inactive distinctions, definitions, review and permission to cite; no synthetic records. |
| EXT-11-R03 | Executed pilot results | Authorized real pilot protocol, participant scope, environment/build, run dates, measured outcomes, limitations and independently reviewable evidence with permission to cite. |
| EXT-11-R04 | Priority and comparison substantiation | Dated scoped landscape search, novelty criteria, primary product sources and independently reviewed comparison supporting any first/unique claim; qualify or remove unsupported wording. |
| EXT-11-R05 | Examples, forecasts and publication review | Hypothetical/synthetic labels for examples; forecast periods, assumptions and uncertainty for projections; claim-to-source mapping and approved version/distribution review. |

Next external action: Collect attributable dated market sources with methodology, permissioned customer/traction records and independently reviewable pilot results; substantiate each market-size, traction and priority claim or remove it.
