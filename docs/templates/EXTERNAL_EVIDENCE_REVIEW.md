# External evidence review record template

Status: UNFILLED TEMPLATE — NOT VERIFICATION EVIDENCE. Copy to a reviewed record only when real accessible evidence is available. Remove this label only through the normal review process after completing the record; do not manufacture signatures, dates or conclusions. Record restricted material by approved identifiers, not by copying its contents.

## Identification and exact scope

- Dependency ID: [EXT-xx]
- Requirement IDs reviewed: [EXT-xx-Rxx]
- Environment/account/tenant/network: [not established]
- Version and relevant application/contract/circuit/infrastructure/brief hashes: [not established]
- Jurisdiction, products and audience: [not established]
- Documented responsible owner and source of responsibility: [not documented]
- Reviewer identity and authority: [not established]
- Actual review/verification date: [not established]

## Evidence provenance and accessibility

- Approved source artifact identifier, issuer and checksum: [not supplied]
- Evidence type: [executed agreement / independent audit or test / counsel determination / organizational approval / authorized target-environment results / sourced facts]
- Original evidence date, validity and exclusions: [not established]
- Reviewer access and source authenticity checks performed: [not performed]
- Source independence and any relationship/conflict: [not established]
- Repository assertions or test fixtures distinguished from external evidence: [describe]

## Requirement-by-requirement findings

| Stable requirement ID | Source identifier and relevant section/result | Evidence scope and limitations | Satisfied, unresolved, or reasoned exclusion | Review rationale |
|---|---|---|---|---|
| [required ID] | [approved identifier] | [exact scope] | [no determination] | [not established] |

Document partial completion, inaccessible sources, stale/out-of-scope evidence, conflicting results, findings, remediation and retest. A signed contract does not itself establish implemented controls or environment qualification. A sandbox run does not establish production; a testnet run does not establish mainnet. If evidence is inaccessible or insufficient, retain NOT VERIFIED.

## Decision and remaining work

- Proposed dependency status and supported rationale: [no decision]
- Every applicable requirement covered, including reviewed exclusions: [not established]
- Remaining external action, unresolved findings and blocked capabilities: [describe]
- Applicable acceptance/authorization identifier and scope: [not supplied]
- Changes that invalidate this review and require reassessment: [describe]

For SATISFIED, update the canonical qualification only after independent/human review of adequate source evidence. Map every requirement ID to its reviewed repository record using `qualification.requirement_evidence`. For NOT APPLICABLE, record the authorized scope decision and rationale. Phase 7 reliance still requires EXT-05 SATISFIED through its independent audit. An unfilled or self-authored checklist cannot substitute for that audit or any other external requirement.

After the review record is finalized, calculate its SHA-256 digest and store it in the canonical qualification's `evidence_sha256` mapping. Do not embed a self-referential hash in this record. Every qualified review record needs a matching digest; a later change requires reassessment before updating the recorded digest. Matching local bytes do not establish the authenticity or validity of the underlying external artifacts.
