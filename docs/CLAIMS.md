# Claim Validation and Assumptions Register

The mission-era assumptions and unknowns below are retained as historical context. Current repository findings are recorded in the [interim Phase 7 evidence record](PHASE7_REPORT.md); they do not establish production or investor-material readiness.

## Assumptions
- The mission text is the authoritative starting context.
- No repository-specific facts are available from the mission text alone.
- Production deployment requires evidence, sign-off, and operational readiness.

## Claims to validate
- NEXUS-specific assertions remain unverified until backed by evidence.
- Functional correctness must be proven against agreed requirements.
- Security and privacy controls must be implemented and reviewed before production.
- Operational readiness requires monitoring, alerting, backups, rollback, and incident response.
- Performance and capacity must be proven under expected load.
- Ownership, support, and approval/sign-off must be assigned before production.

## Unknowns
- What NEXUS does and who its users are.
- What requirements define correctness.
- What systems, data, and third-party dependencies exist.
- What compliance, retention, and security constraints apply.
- What deployment target, timeline, and release criteria apply.

## Unverified items
- Any feature, architecture, performance, security, compliance, or operational claim not stated in the mission text.
- Any claim that NEXUS is production-ready.
- Any owner, date, milestone, or scope boundary not stated in the mission text.

## Investor-material evidence review

No investor brief, numerical market-size model, customer/traction dataset, external pilot report, investment projection or literal market “first” claim was found in the inspected baseline. The internal comparison assertions in `docs/COMPETITORS.md`, “Honest market gaps”, could nevertheless imply unsupported differentiation if reused in investor materials. All claims below remain NOT VERIFIED. Listing an official product name is a repository assertion about research, not independently retrievable evidence of a product's capabilities or omissions.

| Source and assertion/category | Evidence gap and substantiation needed | Current treatment |
|---|---|---|
| `docs/COMPETITORS.md`, Honest market gaps: “No single reviewed competitor clearly combines” ledger, policy/compliance and multi-rail orchestration | Dated source URLs/extracts, comparison definitions and feature matrix, covered products/versions and a reproducible search. A negative statement must be bounded to the actual reviewed sample. | Unverified internal hypothesis; cannot substantiate uniqueness or “first”. |
| Same section: reviewed products do not clearly span bank rails plus permissioned/public chains in one state machine | Attributable product documentation and end-to-end capability evidence by rail/network/version, including limitations and date reviewed. | Unverified internal hypothesis. |
| Same section: reviewed pages do not strongly emphasize non-custodial defaults and explicit custody/approval boundaries | Dated positioning extracts and documented custody/control comparisons; distinguish marketing emphasis from actual capabilities. | Unverified internal hypothesis. |
| Same section: products are split across custody/trading, treasury/payments and ledger infrastructure rather than one console | Documented product boundaries, available suites/integrations and a consistently applied comparison rubric. | Unverified internal hypothesis. |
| Same section: AWS/customer-controlled deployment is not central official positioning | Dated source captures for each reviewed product and explicit deployment offerings/limitations; qualify statements to those sources. | Unverified internal hypothesis. |
| Market-size claims: no quantified claim/model found | Attributable dated market data, category/geography/time scope, calculation methodology and assumptions with uncertainty. | No market number may be invented or inferred from this review. |
| Traction, customer counts, revenue and market share: `docs/COMPETITORS.md`, Unverified items explicitly disclaims verification; no NEXUS customer evidence found | Permissioned customer records, dated signed engagements or attributable usage/revenue evidence, clear paid/unpaid and active/trial distinctions, and an independent review trail. | No customer, revenue or traction claim substantiated. |
| Pilot claims: `docs/VERIFICATION.md`, Acceptance criteria; `tests/test_phase10_vertical_slice.py`, setUp/test_first_vertical_slice_end_to_end | Actual authorized pilot protocol, participant scope, run dates/environment/build, measured results, limitations and retained review/permission to cite. | Acceptance criteria are requirements; the local fixture and its “sandbox-settled” receipt string are synthetic test inputs, not an executed provider sandbox or customer pilot. |
| Market “first”/uniqueness implications from comparison notes | A dated, appropriately scoped landscape search with clear novelty criteria, primary sources and independent review; qualify or remove unsupported priority wording. | No literal market “first” claim found or established. Test names referring to a “first vertical slice” describe implementation sequence, not market priority. |
| Hypothetical examples/projections: none found in investor materials because no brief exists | Any future example must say “hypothetical” or “synthetic”; any projection must identify forecast period, assumptions, methodology, uncertainty and its difference from measured historical results. | Do not relabel test fixtures as customers, pilots, revenue or measured performance. |

External distribution of any future brief remains gated by EXT-10 (regulatory determination and counsel review of the exact version, audience and jurisdictions) and EXT-11 (substantiation or a documented scope exclusion for affected claims). No regulatory conclusion or distribution approval is inferred. Reference confidential customer/legal evidence only by approved identifiers in redacted review records. No materials were distributed and no third parties were contacted during this task.
