"""Repository evidence checks; no network access or application startup side effects."""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / 'docs/EXTERNAL_DEPENDENCIES.json'
STATUSES = {'NOT VERIFIED', 'NOT STARTED', 'IN PROGRESS', 'BLOCKED', 'SATISFIED', 'NOT APPLICABLE'}
IDS = tuple(f'EXT-{i:02}' for i in range(1, 12))
# Fixed dependency identities from the task; mutable evidence/status lives in JSON.
CANONICAL_ITEMS = [
    "Bank, payment-scheme or sponsor-bank access (ACH, FedNow, SWIFT or others)",
    "Sanctions-data and identity-verification vendor contracts",
    "Legal structure and licensing for tokenized deposits, stablecoins and RWAs",
    "Independent smart-contract audit",
    "Independent ZK circuit and proving-system audit",
    "Penetration test and security assessment",
    "Identity provider tenant and end-to-end OIDC qualification",
    "AWS account, IAM, network, restore, failover and load testing",
    "Custody, key-ceremony and signer governance for contract roles",
    "Regulatory determination and counsel review of investor materials",
    "Sourced market data, customer evidence and pilot results"
]
# Minimum dependency gates, not a complete release authorization or deployment mechanism.
GATES = {
    'live-bank-rails': ('EXT-01',),
    'production-screening': ('EXT-02',),
    'customer-value-issuance': ('EXT-03',),
    'mainnet-deployment': ('EXT-03', 'EXT-04', 'EXT-09'),
    'phase7-reliance': ('EXT-05',),
    'production-launch': IDS[:9],
    'production-browser-login': ('EXT-07',),
    'cloud-deployment': ('EXT-08',),
    'contract-admin-roles': ('EXT-09',),
    'brief-distribution': ('EXT-10', 'EXT-11'),
    'market-claims': ('EXT-11',),
}
START = '<!-- dependency-statuses:start -->'
END = '<!-- dependency-statuses:end -->'


def load_register(path: Path = REGISTER) -> dict:
    return json.loads(path.read_text())


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def verification_date_valid(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return False
    return parsed.isoformat() == value and parsed <= date.today()


def qualified_references(row: dict) -> set[str]:
    q = row['qualification']
    refs = {q['evidence_reference']}
    if row['status'] == 'SATISFIED':
        refs.update(q['requirement_evidence'].values())
    return refs


def qualification_valid(row: dict) -> bool:
    q = row.get('qualification')
    if not isinstance(q, dict):
        return False
    if not all(text(q.get(k)) for k in ('environment', 'version', 'jurisdiction', 'rationale', 'reviewed_by', 'evidence_reference')):
        return False
    if any(q[k] == '*' for k in ('environment', 'version', 'jurisdiction')):
        return False
    if q['evidence_reference'] not in row.get('evidence_references', []):
        return False
    if Path(q['evidence_reference']).as_posix().startswith('docs/templates/'):
        return False
    if row['status'] == 'SATISFIED' and q.get('all_requirements_met') is not True:
        return False
    if row['status'] == 'SATISFIED':
        requirements = row.get('requirements', [])
        evidence = q.get('requirement_evidence')
        if not requirements or not isinstance(evidence, dict):
            return False
        if set(evidence) != {r['id'] for r in requirements}:
            return False
        if any(not text(ref) or ref not in row['evidence_references'] or Path(ref).as_posix().startswith('docs/templates/') for ref in evidence.values()):
            return False
    hashes = q.get('evidence_sha256')
    if not isinstance(hashes, dict) or set(hashes) != qualified_references(row):
        return False
    if any(not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value) for value in hashes.values()):
        return False
    return verification_date_valid(row.get('verification_date'))


def validate_register(data: dict, root: Path = ROOT) -> None:
    require(isinstance(data, dict) and data.get('schema_version') == 1, 'Unsupported register schema')
    baseline = data.get('inspected_commit')
    require(isinstance(baseline, str) and len(baseline) == 40 and all(c in '0123456789abcdef' for c in baseline), 'Inspected commit must be a full Git SHA')
    rows = data.get('dependencies')
    require(isinstance(rows, list) and len(rows) == 11, 'Exactly 11 dependencies are required')
    require(all(isinstance(r, dict) for r in rows), 'Dependencies must be objects')
    require([r.get('id') for r in rows] == list(IDS), 'Dependency IDs must be unique EXT-01 through EXT-11 in order')
    for r in rows:
        label = r['id']
        require(r.get('item') == CANONICAL_ITEMS[IDS.index(label)], f'{label}: canonical dependency item changed')
        for key in ('item', 'why_external', 'blocks', 'status', 'evidence_scope_and_limitations', 'required_next_external_action'):
            require(text(r.get(key)), f'{label}: missing {key}')
        require(r['status'] in STATUSES, f'{label}: invalid status')
        require('responsible_owner' in r and (r['responsible_owner'] is None or text(r['responsible_owner'])), f'{label}: invalid owner')
        require('verification_date' in r and 'qualification' in r, f'{label}: missing qualification metadata')
        requirements = r.get('requirements')
        require(isinstance(requirements, list) and bool(requirements), f'{label}: compliance requirement contracts required')
        for index, requirement in enumerate(requirements, 1):
            require(isinstance(requirement, dict), f'{label}: invalid requirement contract')
            require(requirement.get('id') == f'{label}-R{index:02}', f'{label}: requirement IDs must be unique and sequential')
            require(text(requirement.get('requirement')) and text(requirement.get('acceptance_evidence')), f'{label}: requirement and acceptance evidence required')
        refs = r.get('evidence_references')
        require(isinstance(refs, list) and bool(refs), f'{label}: evidence references required')
        sections = r.get('evidence_sections')
        require(isinstance(sections, dict), f'{label}: evidence sections required')
        for ref in refs:
            require(text(ref), f'{label}: invalid evidence reference')
            require(not Path(ref).is_absolute() and '..' not in Path(ref).parts, f'{label}: evidence reference must be repository-relative without parent traversal')
            require(text(sections.get(ref)), f'{label}: section or artifact identifier required for {ref}')
            path = (root / ref).resolve()
            require(path.is_relative_to(root.resolve()) and path.is_file(), f'{label}: inaccessible repository evidence: {ref}')
        if r['verification_date'] is not None:
            require(verification_date_valid(r['verification_date']), f'{label}: verification date must be a supported YYYY-MM-DD date, not in the future')
        if r['status'] in {'SATISFIED', 'NOT APPLICABLE'}:
            require(qualification_valid(r), f'{label}: documented, reviewed, fully scoped qualification required')
            for ref in qualified_references(r):
                path = (root / ref).resolve()
                require(not path.is_relative_to((root / 'docs/templates').resolve()), f'{label}: unsigned templates cannot qualify a dependency')
                require(path.stat().st_size > 0, f'{label}: qualification evidence is empty: {ref}')
                with path.open('rb') as evidence:
                    digest = hashlib.file_digest(evidence, 'sha256').hexdigest()
                require(digest == r['qualification']['evidence_sha256'][ref], f'{label}: evidence changed since review: {ref}')


def evaluate_gate(data: dict, gate: str, environment: str, version: str, jurisdiction: str) -> list[str]:
    """Return unmet dependencies. CLI validates evidence paths before evaluation."""
    rows = {r['id']: r for r in data['dependencies']}
    unmet = []
    scope = (environment, version, jurisdiction)
    for dependency in GATES[gate]:
        row = rows.get(dependency)
        # Excluding Phase 7 from an action cannot authorize reliance on Phase 7.
        if gate == 'phase7-reliance' and row and row.get('status') != 'SATISFIED':
            unmet.append(dependency)
            continue
        if not row or row.get('status') not in {'SATISFIED', 'NOT APPLICABLE'} or not qualification_valid(row):
            unmet.append(dependency)
            continue
        q = row['qualification']
        if scope != (q['environment'], q['version'], q['jurisdiction']):
            unmet.append(dependency)
    return unmet


def cell(value: str) -> str:
    return value.replace('|', '\\|').replace('\n', ' ')


def status_table(data: dict) -> str:
    lines = ['| ID | Item | Why it is external | Blocks | Current status | Evidence or evidence gap | Required next external action |', '|---|---|---|---|---|---|---|']
    for r in data['dependencies']:
        evidence = '; '.join(f'[{p}](../{p}) ({r["evidence_sections"][p]})' for p in r['evidence_references'])
        evidence += '. ' + r['evidence_scope_and_limitations']
        values = [r[k] for k in ('id', 'item', 'why_external', 'blocks', 'status')]
        values.extend([evidence, r['required_next_external_action']])
        lines.append('| ' + ' | '.join(cell(v) for v in values) + ' |')
    return '\n'.join(lines)


def render_register(data: dict) -> str:
    lines = ['# External dependency register', '',
             'Generated from [EXTERNAL_DEPENDENCIES.json](EXTERNAL_DEPENDENCIES.json), the authoritative record. Edit the JSON, then run `python -m nexus.readiness --write-docs`.', '',
             'Read [READINESS.md](READINESS.md) for status definitions, evidence rules and gate commands. `Blocks` is the blocked capability. Owners and verification dates are recorded only when supported; the initial inspection found no responsible external owners or completion verification dates.', '',
             f'Initial inspection baseline: `{data["inspected_commit"]}`. Repository inspection is not external verification.', '',
             '| ID | Item | Why it is external | Blocks | Current status |', '|---|---|---|---|---|']
    for r in data['dependencies']:
        lines.append('| ' + ' | '.join(cell(r[k]) for k in ('id', 'item', 'why_external', 'blocks', 'status')) + ' |')
    for r in data['dependencies']:
        lines.extend(['', f'## {r["id"]}', '',
                      'Evidence references: ' + '; '.join(f'[{p}](../{p}) — {r["evidence_sections"][p]}' for p in r['evidence_references']) + '.', '',
                      'Evidence scope and limitations: ' + r['evidence_scope_and_limitations'], '',
                      f'Compliance requirement contracts: [COMPLIANCE_REQUIREMENTS.md](COMPLIANCE_REQUIREMENTS.md), {r["requirements"][0]["id"]} through {r["requirements"][-1]["id"]}.', '',
                      'Responsible owner: ' + (r['responsible_owner'] or 'Not documented') + '.', '',
                      'Required next external action: ' + r['required_next_external_action'], '',
                      'Verification date: ' + (r['verification_date'] or 'Not established') + '.', '',
                      'Qualification: ' + (json.dumps(r['qualification'], sort_keys=True) if r['qualification'] else 'None; capability remains gated') + '.'])
    return '\n'.join(lines) + '\n'


def render_requirements(data: dict) -> str:
    lines = ['# Compliance requirement contracts', '',
             'Generated from [EXTERNAL_DEPENDENCIES.json](EXTERNAL_DEPENDENCIES.json). These are acceptance requirements, not executed legal agreements or evidence of compliance. All external statuses remain in the canonical register.', '',
             'Use the [agreement requirements schedule](templates/COMPLIANCE_AGREEMENT_REQUIREMENTS.md) to prepare scopes for authorized counterparties and counsel, and the [evidence review template](templates/EXTERNAL_EVIDENCE_REVIEW.md) to record accessible evidence without disclosing confidential material.', '',
             'SATISFIED requires a scoped reviewed qualification plus `requirement_evidence`: a mapping from every requirement ID below to an accessible review record in that dependency’s `evidence_references`. A review record must state how each requirement is met; any partial exclusion needs a documented scope rationale. An unfilled template, a checkbox, a contract draft or internal tests do not establish external completion. The validator checks references and coverage, not the truth or legal adequacy of an attestation.', '',
             'SATISFIED and NOT APPLICABLE also require `evidence_sha256` digests for all qualified review records. Changed/empty evidence, unsigned templates and future verification dates are rejected. Digests bind the local reviewed bytes; they do not establish external authenticity or approval. See [READINESS.md](READINESS.md) for the review procedure.', '',
             'No owner, signature, date, jurisdiction, service level, certification or approval is assigned by these templates. Phase 7 scope remains unresolved and reliance still requires the independent ZK audit.', '']
    for row in data['dependencies']:
        lines.extend([f'## {row["id"]}: {row["item"]}', '',
                      f'Current external status: **{row["status"]}**. Blocks: {row["blocks"]}.', '',
                      '| Requirement ID | Requirement | Required acceptance evidence |', '|---|---|---|'])
        for requirement in row['requirements']:
            lines.append('| ' + ' | '.join(cell(requirement[k]) for k in ('id', 'requirement', 'acceptance_evidence')) + ' |')
        lines.extend(['', 'Next external action: ' + row['required_next_external_action'], ''])
    return '\n'.join(lines)


def sync_docs(data: dict, write: bool) -> None:
    register_doc = ROOT / 'docs/EXTERNAL_DEPENDENCIES.md'
    requirements_doc = ROOT / 'docs/COMPLIANCE_REQUIREMENTS.md'
    report = ROOT / 'docs/PHASE7_REPORT.md'
    content = report.read_text()
    require(content.count(START) == 1 and content.count(END) == 1, 'Phase 7 report status markers missing or duplicated')
    before, rest = content.split(START)
    _, after = rest.split(END)
    expected_report = before + START + '\n' + status_table(data) + '\n' + END + after
    if write:
        register_doc.write_text(render_register(data))
        requirements_doc.write_text(render_requirements(data))
        report.write_text(expected_report)
    else:
        require(register_doc.read_text() == render_register(data), 'Register documentation is stale; run --write-docs')
        require(requirements_doc.read_text() == render_requirements(data), 'Compliance requirement contracts are stale; run --write-docs')
        require(content == expected_report, 'Phase 7 dependency statuses are stale; run --write-docs')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--register', type=Path, default=REGISTER)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--validate', action='store_true')
    action.add_argument('--write-docs', action='store_true')
    action.add_argument('--gate', choices=GATES)
    parser.add_argument('--environment', help='Exact account/tenant/network and environment identity')
    parser.add_argument('--version', help='Exact release/artifact identity covered by evidence')
    parser.add_argument('--jurisdiction', help='Exact jurisdiction or documented scope label')
    args = parser.parse_args(argv)
    try:
        data = load_register(args.register)
        validate_register(data)
        if args.validate or args.write_docs:
            require(args.register.resolve() == REGISTER.resolve(), 'Documentation checks use the canonical register only')
            sync_docs(data, args.write_docs)
            print('Register and Phase 7 status snapshot valid; this does not establish readiness.')
            return 0
        if not all(text(v) and v != '*' for v in (args.environment, args.version, args.jurisdiction)):
            parser.error('--gate requires exact --environment, --version and --jurisdiction')
        unmet = evaluate_gate(data, args.gate, args.environment, args.version, args.jurisdiction)
        print(json.dumps({'gate': args.gate, 'environment': args.environment, 'version': args.version, 'jurisdiction': args.jurisdiction, 'dependency_gate': 'GATED' if unmet else 'PASS', 'unmet_dependencies': unmet}, indent=2))
        return 1 if unmet else 0
    except (OSError, ValueError, TypeError) as error:
        print(f'Readiness check invalid: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
