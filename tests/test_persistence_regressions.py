"""Storage contract on SQLite plus disposable PostgreSQL in CI.

PG tests require NEXUS_TEST_DATABASE_URL whose database is nexus_test or nexus_atomic_test.
The URL must carry migration credentials with CREATE ROLE permission. Every
case creates its own schema/NOLOGIN runtime role and drops only those objects.
"""
from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from nexus.config import Settings
from nexus.db import Database, SchemaError, postgres_schema
from nexus.ledger import Ledger, LedgerError


class StorageContract:
    def fixture(self):
        self.ledger = Ledger(self.db)
        with self.db.transaction() as c:
            for inst in ('i1', 'i2'):
                c.execute('INSERT INTO institutions (institution_id,name,default_currency,jurisdiction,status,custody_mode,signing_mode) VALUES (?,?,?,?,?,?,?)', (inst, inst, 'USD', 'US', 'ACTIVE', 0, 'non-custodial'))
            for aid, inst, currency, bucket in [('cash','i1','USD','cash'), ('equity','i1','USD','equity'), ('foreign','i2','USD','cash'), ('eur','i1','EUR','cash')]:
                c.execute('INSERT INTO accounts (account_id,institution_id,name,currency,bucket_kind,status) VALUES (?,?,?,?,?,?)', (aid, inst, aid, currency, bucket, 'ACTIVE'))

    def lines(self, amount=10):
        return [{'account_id':'cash','currency':'USD','direction':'credit','amount_minor':amount}, {'account_id':'equity','currency':'USD','direction':'debit','amount_minor':amount}]

    def test_exact_journal_replay_noop_conflict_denied(self):
        with self.db.transaction() as c:
            self.ledger.post_batch(c,'i1','j1',self.lines(),'seed','seed1')
        with self.db.transaction() as c:
            self.ledger.post_batch(c,'i1','j1',self.lines(),'seed','seed1')
            self.assertEqual(self.ledger.balance_for_account(c,'cash').available_minor,10)
            self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM journal_entries').fetchone()['n'],2)
        with self.assertRaises(LedgerError):
            with self.db.transaction() as c:
                self.ledger.post_batch(c,'i1','j1',self.lines(20),'seed','seed1')

    def test_invalid_money_and_direction_rejected(self):
        for amount in (-1,0,1.25,True,2**63):
            with self.subTest(amount=amount), self.assertRaises(LedgerError):
                with self.db.transaction() as c:
                    self.ledger.post_batch(c,'i1',uuid4().hex,self.lines(amount),'seed','seed1')
        bad=self.lines();bad[0]['direction']='anything'
        with self.assertRaises(LedgerError):
            with self.db.transaction() as c:self.ledger.post_batch(c,'i1','bad',bad,'seed','seed1')

    def test_foreign_accounts_and_currency_rejected(self):
        for account in ('foreign','eur'):
            lines=self.lines();lines[0]['account_id']=account
            with self.assertRaises(LedgerError):
                with self.db.transaction() as c:self.ledger.post_batch(c,'i1','wrong',lines,'seed','seed1')

    def test_journals_and_evidence_cannot_be_mutated(self):
        with self.db.transaction() as c:
            self.ledger.post_batch(c,'i1','immutable',self.lines(),'seed','seed1')
            c.execute("INSERT INTO audit_events (audit_event_id,institution_id,entity_type,entity_id,event_type,correlation_id,created_at) VALUES ('audit','i1','test','test','TEST','test','2026-01-01T00:00:00+00:00')")
        for table in ('journal_entries','journal_batches','audit_events'):
            for sql in (f'DELETE FROM {table}',f'UPDATE {table} SET institution_id=institution_id'):
                with self.subTest(sql=sql), self.assertRaises(Exception):
                    with self.db.transaction() as c:c.execute(sql)
        with self.assertRaises(Exception):
            with self.db.transaction() as c:
                c.execute("INSERT INTO journal_entries (journal_entry_id,journal_id,institution_id,account_id,direction,amount_minor,currency,source_type,source_id,created_at) VALUES ('extra','immutable','i1','cash','credit',10,'USD','seed','seed1','now')")

    def test_database_rejects_unbalanced_or_incomplete_direct_posting(self):
        with self.assertRaises(Exception):
            with self.db.transaction() as c:
                c.execute("INSERT INTO journal_entries (journal_entry_id,journal_id,institution_id,account_id,direction,amount_minor,currency,source_type,source_id,created_at) VALUES ('bad','bad','i1','cash','credit',10,'USD','seed','seed1','now')")
                c.execute("INSERT INTO journal_batches (journal_id,institution_id,request_hash,entry_count,source_type,source_id,created_at) VALUES ('bad','i1','digest',2,'seed','seed1','now')")
        with self.assertRaises(Exception):
            with self.db.transaction() as c:
                c.execute("INSERT INTO journal_entries (journal_entry_id,journal_id,institution_id,account_id,direction,amount_minor,currency,source_type,source_id,created_at) VALUES ('orphan','orphan','i1','cash','credit',10,'USD','seed','seed1','now')")
        with self.db.connect() as c:self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM journal_entries').fetchone()['n'],0)


class SQLitePersistenceTests(StorageContract,unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.settings=Settings(Path(self.tmp.name)/'db.sqlite','test-key','op','pw')
        self.db=Database(self.settings)
        self.fixture()

    def tearDown(self):self.tmp.cleanup()

    def test_legacy_schema_refused_without_mutating_it(self):
        path=Path(self.tmp.name)/'legacy.sqlite'
        with sqlite3.connect(path) as c:c.execute('CREATE TABLE old_data (id TEXT)')
        settings=Settings(path,'test-key','op','pw')
        with self.assertRaises(SchemaError):Database(settings)
        with sqlite3.connect(path) as c:
            self.assertEqual(c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[('old_data',)])

    def test_postgresql_schema_artifact_matches_runtime(self):
        artifact=Path(__file__).resolve().parents[1]/'infra/migrations/0002_fresh.up.sql'
        self.assertIn(postgres_schema(),artifact.read_text())


PG_URL=os.getenv('NEXUS_TEST_DATABASE_URL')


@unittest.skipUnless(PG_URL,'NEXUS_TEST_DATABASE_URL not configured; real PostgreSQL checks run in CI')
class PostgreSQLPersistenceTests(StorageContract,unittest.TestCase):
    def setUp(self):
        import psycopg
        from psycopg import sql
        if urlsplit(PG_URL).path not in {'/nexus_test','/nexus_atomic_test'}:
            self.fail('Refusing PostgreSQL test connection: database must be nexus_test or nexus_atomic_test')
        self.admin=psycopg.connect(PG_URL,autocommit=True)
        self.schema='nexus_case_'+uuid4().hex
        self.role='nexus_runtime_'+uuid4().hex
        self.admin.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(self.schema)))
        self.admin.execute(sql.SQL('CREATE ROLE {} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT').format(sql.Identifier(self.role)))
        u=urlsplit(PG_URL)
        def url(options):
            from urllib.parse import quote
            return urlunsplit((u.scheme,u.netloc,u.path,urlencode([*parse_qsl(u.query),('options',options)], quote_via=quote),u.fragment))
        migration_url=url('-c search_path='+self.schema)
        settings=Settings(Path('/unused'),'test-key','op','pw',database_url=migration_url)
        self.migration_db=Database(settings,migrate=True)
        self.admin.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(self.schema),sql.Identifier(self.role)))
        with self.migration_db.connect() as conn:
            tables = self.migration_db._tables(conn)
        for table in tables:
            perms='SELECT' if table in {'schema_version','oidc_identities'} else 'SELECT, INSERT, UPDATE'
            if table in {'journal_entries','journal_batches','audit_events'}:perms='SELECT, INSERT'
            self.admin.execute(sql.SQL('GRANT '+perms+' ON {}.{} TO {}').format(sql.Identifier(self.schema),sql.Identifier(table),sql.Identifier(self.role)))
        runtime_url=url('-c search_path='+self.schema+' -c role='+self.role)
        self.settings=Settings(Path('/unused'),'test-key','op','pw',database_url=runtime_url)
        self.db=Database(self.settings)
        self.fixture()

    def tearDown(self):
        from psycopg import sql
        self.admin.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))
        self.admin.execute(sql.SQL('DROP ROLE {}').format(sql.Identifier(self.role)))
        self.admin.close()

    def test_runtime_cannot_ddl_or_truncate(self):
        for query in ('CREATE TABLE unauthorized(id INTEGER)','TRUNCATE journal_entries','DELETE FROM journal_batches','UPDATE audit_events SET event_type=event_type'):
            with self.subTest(query=query),self.assertRaises(Exception):
                with self.db.transaction() as c:c.execute(query)

    def test_multiple_connections_share_committed_records(self):
        from concurrent.futures import ThreadPoolExecutor
        def write(i):
            with self.db.transaction() as c:self.ledger.post_batch(c,'i1','parallel'+str(i),self.lines(),'seed','seed1')
        with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(write,range(8)))
        other=Database(self.settings)
        with other.connect() as c:
            self.assertEqual(self.ledger.balance_for_account(c,'cash').available_minor,80)
            self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM journal_batches').fetchone()['n'],8)

    def test_concurrent_reservations_cannot_overspend(self):
        from concurrent.futures import ThreadPoolExecutor
        from nexus.domain import ApprovalDecision
        from nexus.workflow import WorkflowService
        self.settings.bootstrap_email = 'postgres-operator@nexus.local'
        self.settings.bootstrap_password = 'isolated-test-password'
        service=WorkflowService(self.db,self.settings)
        ids=service.seed_demo()
        inst=ids['institution_id'];actor=ids['operator_id'];approver=ids['approver_id']
        intents=[]
        for index in range(2):
            payload={'source_account_id':ids['source_account_id'],'destination_account_id':ids['destination_account_id'],'amount_minor':60_000_000,'currency':'USD','memo':'invoice'}
            intent=service.create_transfer_intent(inst,actor,payload,'overspend'+str(index),'create')['transfer_intent_id']
            policy=service.evaluate_policy_and_compliance(inst,intent,actor,'policy')
            envelope=service.build_approval_envelope(inst,intent,policy['policy_snapshot_id'],approver,'APPROVE','ok')
            service.approve(inst,intent,approver,ApprovalDecision.APPROVE,'ok',policy['policy_snapshot_id'],'approve',approval_digest=envelope['approval_digest'],approval_expires_at=envelope['expires_at'])
            intents.append(intent)
        def reserve(intent):
            try:
                service.reserve_funds(inst,intent,actor,'reserve')
                return True
            except LedgerError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(reserve,intents))
        self.assertEqual(sorted(outcomes),[False,True])
        with self.db.connect() as c:
            self.assertEqual(self.ledger.balance_for_account(c,ids['source_account_id']).available_minor,40_000_000)
            self.assertEqual(self.ledger.balance_for_account(c,ids['reserved_account_id']).reserved_minor,60_000_000)
