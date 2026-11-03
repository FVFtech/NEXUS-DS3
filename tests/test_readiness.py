from __future__ import annotations

import copy
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from nexus.readiness import GATES, evaluate_gate, load_register, sync_docs, validate_register


ROOT = Path(__file__).resolve().parents[1]


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.register = load_register(ROOT / 'docs/EXTERNAL_DEPENDENCIES.json')

    def test_current_evidence_leaves_every_capability_gated(self):
        validate_register(self.register, ROOT)
        for gate in GATES:
            with self.subTest(gate=gate):
                self.assertTrue(evaluate_gate(self.register, gate, 'production', 'v1', 'US'))

    def test_incomplete_statuses_never_open_gate(self):
        for status in ['NOT VERIFIED', 'NOT STARTED', 'IN PROGRESS', 'BLOCKED']:
            self.register['dependencies'][7]['status'] = status
            self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'dev', 'v1', 'US'))

    def qualify_cloud(self, status='SATISFIED'):
        row = self.register['dependencies'][7]
        row['status'] = status
        row['verification_date'] = '2026-11-03'
        row['qualification'] = {
            'environment': 'account-123/dev', 'version': 'v1', 'jurisdiction': 'US',
            'rationale': 'Synthetic test fixture only', 'reviewed_by': 'Test reviewer',
            'evidence_reference': 'evidence.md', 'all_requirements_met': True,
            'requirement_evidence': {r['id']: 'evidence.md' for r in row['requirements']},
            'evidence_sha256': {'evidence.md': hashlib.sha256(b'Synthetic fixture').hexdigest()},
        }
        row['evidence_references'].append('evidence.md')
        row['evidence_sections']['evidence.md'] = 'Synthetic qualification fixture'
        return row

    def test_qualification_is_exactly_scoped_for_satisfaction_and_exclusion(self):
        for status in ['SATISFIED', 'NOT APPLICABLE']:
            self.qualify_cloud(status)
            self.assertEqual(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'), [])
            for scope in [('production', 'v1', 'US'), ('account-123/dev', 'v2', 'US'), ('account-123/dev', 'v1', 'GB')]:
                self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', *scope))

    def test_missing_scope_or_partial_evidence_cannot_open_gate(self):
        row = self.qualify_cloud()
        for field in ['environment', 'version', 'jurisdiction', 'rationale', 'reviewed_by', 'evidence_reference', 'all_requirements_met', 'requirement_evidence', 'evidence_sha256']:
            original = row['qualification'].pop(field)
            self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'))
            row['qualification'][field] = original
        row['qualification']['all_requirements_met'] = False
        self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'))

    def test_satisfied_without_evidence_and_exclusion_without_rationale_fail(self):
        row = self.qualify_cloud()
        row['evidence_references'] = []
        self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'))
        with self.assertRaises(ValueError):
            validate_register(self.register, ROOT)

        row = self.qualify_cloud('NOT APPLICABLE')
        row['evidence_references'] = ['README.md']
        row['qualification']['evidence_reference'] = 'README.md'
        row['qualification']['rationale'] = ''
        self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'))
        with self.assertRaises(ValueError):
            validate_register(self.register, ROOT)

    def test_every_requirement_in_a_compound_dependency_needs_evidence(self):
        row = self.qualify_cloud()
        for requirement in row['requirements']:
            evidence = row['qualification']['requirement_evidence'].pop(requirement['id'])
            self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'))
            row['qualification']['requirement_evidence'][requirement['id']] = evidence
        row['qualification']['requirement_evidence'][row['requirements'][0]['id']] = 'unlisted-evidence.md'
        self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'))

    def test_future_or_nonstandard_verification_dates_cannot_qualify(self):
        row = self.qualify_cloud()
        for value in [(date.today() + timedelta(days=1)).isoformat(), '20261103', '2026-W45-2']:
            row['verification_date'] = value
            with self.subTest(date=value):
                self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'))

    def test_missing_or_invalid_evidence_hashes_cannot_qualify(self):
        row = self.qualify_cloud()
        for hashes in [{}, {'evidence.md': 'bad-hash'}, {'wrong.md': 'a' * 64}]:
            row['qualification']['evidence_sha256'] = hashes
            self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'))

    def test_unsigned_templates_cannot_qualify_a_dependency(self):
        row = self.qualify_cloud()
        reference = 'docs/templates/EXTERNAL_EVIDENCE_REVIEW.md'
        row['evidence_references'].append(reference)
        row['qualification']['evidence_sha256'][reference] = hashlib.sha256((ROOT / reference).read_bytes()).hexdigest()
        row['qualification']['evidence_reference'] = reference
        self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'))
        row['qualification']['evidence_reference'] = 'evidence.md'
        row['qualification']['requirement_evidence'][row['requirements'][0]['id']] = reference
        self.assertTrue(evaluate_gate(self.register, 'cloud-deployment', 'account-123/dev', 'v1', 'US'))

    def test_template_symlink_cannot_bypass_template_rejection(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            alias = Path(folder) / 'review.md'
            alias.symlink_to(ROOT / 'docs/templates/EXTERNAL_EVIDENCE_REVIEW.md')
            reference = str(alias.relative_to(ROOT))
            row = self.qualify_cloud()
            row['evidence_references'] = [reference]
            row['evidence_sections'] = {reference: 'Unsigned template alias'}
            row['qualification']['evidence_reference'] = reference
            row['qualification']['requirement_evidence'] = {r['id']: reference for r in row['requirements']}
            row['qualification']['evidence_sha256'] = {reference: hashlib.sha256(alias.read_bytes()).hexdigest()}
            with self.assertRaisesRegex(ValueError, 'unsigned templates'):
                validate_register(self.register, ROOT)

    def test_requirement_contracts_cannot_be_missing_or_duplicated(self):
        for mutation in ['missing', 'duplicate', 'acceptance']:
            data = copy.deepcopy(self.register)
            row = data['dependencies'][0]
            if mutation == 'missing':
                row.pop('requirements')
            elif mutation == 'duplicate':
                row['requirements'][1]['id'] = row['requirements'][0]['id']
            else:
                row['requirements'][0]['acceptance_evidence'] = ''
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate_register(data, ROOT)

    def test_excluding_phase7_does_not_authorize_phase7_reliance(self):
        fixture = self.qualify_cloud('NOT APPLICABLE')
        phase7 = self.register['dependencies'][4]
        phase7['status'] = 'NOT APPLICABLE'
        phase7['verification_date'] = fixture['verification_date']
        phase7['qualification'] = copy.deepcopy(fixture['qualification'])
        phase7['evidence_references'].append('evidence.md')
        self.assertEqual(evaluate_gate(self.register, 'phase7-reliance', 'account-123/dev', 'v1', 'US'), ['EXT-05'])
        phase7['status'] = 'SATISFIED'
        phase7['qualification']['requirement_evidence'] = {r['id']: 'evidence.md' for r in phase7['requirements']}
        self.assertEqual(evaluate_gate(self.register, 'phase7-reliance', 'account-123/dev', 'v1', 'US'), [])

    def test_register_rejects_missing_duplicate_unknown_and_invalid_rows(self):
        for mutation in ['missing', 'duplicate', 'identity', 'status', 'reference', 'section', 'qualified']:
            data = copy.deepcopy(self.register)
            if mutation == 'missing':
                data['dependencies'].pop()
            elif mutation == 'duplicate':
                data['dependencies'][-1]['id'] = 'EXT-01'
            elif mutation == 'status':
                data['dependencies'][0]['status'] = 'READY'
            elif mutation == 'identity':
                data['dependencies'][0]['item'] = 'A different dependency'
            elif mutation == 'reference':
                data['dependencies'][0]['evidence_references'] = ['absent.md']
                data['dependencies'][0]['evidence_sections']['absent.md'] = 'Unavailable artifact'
            elif mutation == 'section':
                data['dependencies'][0]['evidence_sections'] = {}
            else:
                data['dependencies'][0]['status'] = 'NOT APPLICABLE'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate_register(data, ROOT)

    def test_cli_distinguishes_validation_from_readiness_and_rejects_bad_input(self):
        for args, expected in [(['--validate'], 0), (['--gate', 'cloud-deployment', '--environment', 'dev', '--version', 'v1', '--jurisdiction', 'US'], 1), (['--gate', 'cloud-deployment'], 2), (['--gate', 'typo'], 2)]:
            result = subprocess.run([sys.executable, '-m', 'nexus.readiness', *args], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'invalid.json'
            path.write_text('{broken')
            result = subprocess.run([sys.executable, '-m', 'nexus.readiness', '--register', str(path), '--validate'], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)

    def test_cli_opens_only_evidenced_scope_and_rejects_missing_artifact(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            evidence = Path(folder) / 'review.md'
            evidence.write_text('Synthetic test fixture; not real qualification evidence.\n')
            reference = str(evidence.relative_to(ROOT))
            register = Path(folder) / 'register.json'
            args = [sys.executable, '-m', 'nexus.readiness', '--register', str(register), '--gate', 'cloud-deployment', '--environment', 'account-123/dev', '--version', 'v1', '--jurisdiction', 'US']
            for status in ['SATISFIED', 'NOT APPLICABLE']:
                row = self.qualify_cloud(status)
                row['evidence_references'] = [reference]
                row['evidence_sections'] = {reference: 'Synthetic test fixture'}
                row['qualification']['evidence_reference'] = reference
                row['qualification']['requirement_evidence'] = {r['id']: reference for r in row['requirements']}
                row['qualification']['evidence_sha256'] = {reference: hashlib.sha256(evidence.read_bytes()).hexdigest()}
                register.write_text(json.dumps(self.register))
                result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)['dependency_gate'], 'PASS')
            evidence.write_text('Modified after review\n')
            result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn('changed since review', result.stderr)
            evidence.write_bytes(b'')
            row['qualification']['evidence_sha256'] = {reference: hashlib.sha256(b'').hexdigest()}
            register.write_text(json.dumps(self.register))
            result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn('evidence is empty', result.stderr)
            evidence.unlink()
            result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)

    def test_report_and_register_documentation_drift_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            docs = root / 'docs'
            docs.mkdir()
            for name in ['EXTERNAL_DEPENDENCIES.md', 'PHASE7_REPORT.md', 'COMPLIANCE_REQUIREMENTS.md']:
                (docs / name).write_text((ROOT / 'docs' / name).read_text())
            with patch('nexus.readiness.ROOT', root):
                sync_docs(self.register, write=False)
                report = docs / 'PHASE7_REPORT.md'
                report.write_text(report.read_text().replace('| EXT-11 |', '| EXT-99 |'))
                with self.assertRaises(ValueError):
                    sync_docs(self.register, write=False)
                sync_docs(self.register, write=True)
                requirements_doc = docs / 'COMPLIANCE_REQUIREMENTS.md'
                requirements_doc.write_text(requirements_doc.read_text().replace('EXT-01-R01', 'EXT-01-R99'))
                with self.assertRaises(ValueError):
                    sync_docs(self.register, write=False)
                sync_docs(self.register, write=True)
                report.write_text('\n'.join(line for line in report.read_text().splitlines() if not line.startswith('| EXT-11 |')) + '\n')
                with self.assertRaises(ValueError):
                    sync_docs(self.register, write=False)
                sync_docs(self.register, write=True)
                register_doc = docs / 'EXTERNAL_DEPENDENCIES.md'
                register_doc.write_text(register_doc.read_text().replace('NOT VERIFIED', 'SATISFIED', 1))
                with self.assertRaises(ValueError):
                    sync_docs(self.register, write=False)


if __name__ == '__main__':
    unittest.main()
