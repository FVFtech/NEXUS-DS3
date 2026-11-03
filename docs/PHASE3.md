# Phase 3 Design: Provider Evidence and Reconciliation

## Scope
Phase 3 covers authenticated webhook ingestion, provider polling, statement-based reconciliation, ambiguous outcome handling, and evidence capture for external settlement workflows. It does not change the internal source of truth: NEXUS still records the authoritative workflow, journal, and compliance state.

## Core distinction
- Internal completion means NEXUS has durably recorded the workflow result and all required internal side effects.
- External settlement means the provider has reported a completed transfer, chain inclusion, clearing result, or equivalent external terminal state.
- Legal finality means the transaction is no longer reversible under the applicable rail, scheme, contract, or law.
- These are distinct states and must never be collapsed into one label.

## Authenticated webhook ingestion
- Accept webhooks only with transport and message authentication that binds the payload to a known provider identity.
- Verify signature, timestamp/nonce, and replay window before the event can affect state.
- Reject unsigned, expired, malformed, or duplicated events as untrusted ingress.
- Persist the raw inbound payload, verification result, correlation keys, and processing decision in an append-only evidence log.
- Treat webhook content as advisory until matched to an existing provider command or external reference.
- A webhook may advance internal state only when it is consistent with the current workflow state machine and does not violate idempotency or ordering rules.

## Polling
- Polling is a fallback or backstop for providers that do not guarantee webhooks or when webhook delivery is delayed or incomplete.
- Poll responses are untrusted on arrival and must be validated against known identifiers, expected status transitions, and recent webhook history.
- Polling must be idempotent and may repeat until the provider state becomes stable enough for reconciliation.
- Polling should never overwrite a more specific authenticated event with a weaker or older observation.
- Poll results are evidence, not proof, unless the provider explicitly defines the queried endpoint as authoritative for a terminal status.

## Statement-based reconciliation
- Reconciliation compares internal records to provider statements, extracts, settlement files, or other durable external reports.
- Each reconciliation run records the source statement, provider identity, statement period, checksum/hash, and ingestion timestamp.
- Match rules must use stable keys in priority order: provider reference, external transaction id, amount, currency/asset, counterparty, timestamps, and rail-specific identifiers.
- A match may be exact, partial, conflicting, missing, duplicate, or ambiguous.
- Statement-based reconciliation is the highest-confidence external evidence when it is signed, versioned, or otherwise durable and independently retrievable.
- When statement data conflicts with webhook or polling data, the contradiction must be recorded and escalated rather than silently resolved.

## Reconciliation rules
- Every external provider event must map to exactly one internal command or one explicitly recorded exception.
- A terminal internal state requires at least one corroborating external evidence source when the workflow depends on external execution.
- Do not mark a transfer settled solely because an adapter returned success for an outbound command.
- Do not mark a transfer final solely because it is internally complete; finality requires external settlement evidence and, where relevant, legal or scheme finality.
- A later, higher-authority statement supersedes earlier weaker evidence if the chain of custody for the later statement is intact.
- If evidence sources disagree, preserve the conflicting records, halt automatic closure, and route the case for review or exception handling.
- Reconciliation records must capture the comparison result, the evidence set used, the rule that matched, and the reason for any unresolved difference.
- Reconciliation must be repeatable: the same inputs should produce the same decision unless a new provider statement or correction arrives.

## Ambiguous outcomes
- Use an ambiguous outcome state when the provider reports uncertainty, delayed confirmation, timeout, duplicate reference, partial settlement, or contradictory evidence.
- Ambiguous outcomes must not be collapsed into success or failure without an explicit follow-up observation or human review.
- Ambiguous cases must preserve all candidate interpretations, timestamps, and provider references in the evidence trail.
- The system may continue polling, request a fresh statement, or open a compliance/review case, but it must not fabricate certainty.
- If the provider cannot distinguish pending from failed, keep the internal workflow in a non-final pending/exception state until a stronger source resolves the ambiguity.

## Adapter evidence and limitations

### Evidence each adapter must record
- Adapter identity: adapter name, version, environment, supported rail, and whether the run is live, sandbox, replay, or synthetic.
- Command context: transfer or statement identifier, idempotency key, correlation id, causation id, attempt number, and request hash.
- Request evidence: exact outbound payload, normalized payload digest, timestamp sent, and any retry/backoff metadata.
- Transport evidence: channel used, authentication/signature verification result, nonce/timestamp checks, and whether replay protection passed.
- Provider response evidence: exact response body or webhook payload, provider reference, provider status, timestamps received, and raw payload checksum.
- Settlement evidence: only the provider or statement fields that explicitly indicate a completed external transfer, posting, clearing, chain inclusion, or equivalent terminal rail event.
- Finality evidence: the specific provider or statement field that indicates the rail considers the transfer non-pending or operationally final, plus the rule used to interpret it.
- Legal finality evidence: the external source, jurisdiction, and rule basis that show the transfer is no longer reversible under the applicable rail, scheme, contract, or law.
- Reconciliation evidence: source statement name, period, checksum/hash, match key, match result, contradiction notes, and operator review decision when applicable.
- Evidence provenance: whether the evidence was observed directly, inferred from provider semantics, or supplied by later reconciliation.

### What an adapter cannot prove
- A successful adapter call does not by itself prove external settlement; it only proves the adapter delivered a request and received a response.
- A provider status of accepted, pending, acknowledged, or similar does not by itself prove final settlement.
- Internal completion, reservation release, or workflow closure does not prove external settlement or legal finality.
- Advisory, inferred, delayed, or eventually consistent provider fields do not prove that funds are irrevocably settled.
- A webhook, poll response, or receipt cannot prove legal finality unless the rail or authoritative statement explicitly defines that field as legally final.
- Simulated, sandbox, replayed, or deterministic test evidence cannot be claimed as live settlement evidence.
- Adapter evidence cannot override a contradictory statement, a later higher-authority report, or an unresolved reconciliation exception.
- Adapter evidence cannot prove unsupported rails, hidden provider processing, counterparty receipt, or the absence of later reversal, recall, clawback, chargeback, or correction.

### Documentation requirements
- Each adapter must state which claims it can verify directly, which it can only infer, and which require external reconciliation or statement proof.
- Each adapter must list unsupported rails, delayed posting windows, eventual-consistency gaps, reversal windows, and any provider fields that are advisory only.
- Evidence retention must be sufficient to reconstruct the decision path without exposing secrets or implying certainty that the adapter cannot establish.
- Documentation must keep internal completion separate from external settlement, and external settlement separate from legal finality.
