"""Exercise real HTTP parsing/dispatch without opening network sockets."""
from contextlib import closing
from http.client import HTTPResponse
from io import BytesIO
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from nexus import api
from nexus.config import Settings
from nexus.db import Database
from nexus.security import parse_session_token
from nexus.workflow import WorkflowService


class MemoryConnection:
    def __init__(self, incoming):
        self.incoming = incoming
        self.outgoing = bytearray()

    def makefile(self, mode, *args):
        return BytesIO(self.incoming)

    def sendall(self, payload):
        self.outgoing.extend(payload)


class LoginHttpTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.settings = Settings(
            database_path=Path(temporary.name) / 'nexus.sqlite3',
            session_signing_key='test-key', bootstrap_email='test@nexus.local',
            bootstrap_password='test-password', environment='test',
        )
        self.db = Database(self.settings)
        self.service = WorkflowService(self.db, self.settings)
        self.service.seed_demo()
        patches = patch.multiple(api, settings=self.settings, db=self.db, svc=self.service)
        patches.start()
        self.addCleanup(patches.stop)

    def request(self, method, path, body=b'', content_type='application/json'):
        headers = f'{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: {content_type}\r\nContent-Length: {len(body)}\r\n\r\n'
        connection = MemoryConnection(headers.encode() + body)
        api.RequestHandler(connection, ('127.0.0.1', 0), SimpleNamespace())
        response = HTTPResponse(MemoryConnection(bytes(connection.outgoing)))
        response.begin()
        payload = response.read()
        response.close()
        return response.status, dict(response.getheaders()), payload

    def session_count(self):
        with closing(self.db.connect()) as connection:
            return connection.execute('SELECT count(*) FROM sessions').fetchone()[0]

    def test_disabling_local_login_blocks_form_and_both_login_endpoints(self):
        self.settings.allow_dev_session_login = False
        self.assertEqual(self.request('GET', '/login')[0], 503)
        credentials = {'email': self.settings.bootstrap_email, 'password': self.settings.bootstrap_password}
        requests = [('/auth/login', json.dumps(credentials).encode(), 'application/json'),
                    ('/auth/login-ui', urlencode(credentials).encode(), 'application/x-www-form-urlencoded')]
        for path, body, content_type in requests:
            with self.subTest(path=path):
                status, headers, _ = self.request('POST', path, body, content_type)
                self.assertEqual(status, 403)
                self.assertNotIn('Set-Cookie', headers)
        self.assertEqual(self.session_count(), 0)

    def test_enabled_api_login_issues_real_local_session(self):
        status, _, body = self.request('GET', '/login')
        self.assertEqual(status, 200)
        self.assertIn(b'Local development login', body)
        credentials = json.dumps({'email': self.settings.bootstrap_email, 'password': self.settings.bootstrap_password}).encode()
        status, _, body = self.request('POST', '/auth/login', credentials)
        self.assertEqual(status, 200)
        result = json.loads(body)
        claims = parse_session_token(result['token'], self.settings.session_signing_key)
        self.assertIsNotNone(claims)
        self.assertEqual(claims.user_id, result['user_id'])
        self.assertEqual(self.session_count(), 1)

    def test_enabled_browser_login_returns_session_cookie_and_redirect(self):
        form = urlencode({'email': self.settings.bootstrap_email, 'password': self.settings.bootstrap_password}).encode()
        status, headers, _ = self.request('POST', '/auth/login-ui', form, 'application/x-www-form-urlencoded')
        self.assertEqual(status, 303)
        self.assertEqual(headers['Location'], '/dashboard')
        self.assertIn('nexus_token=', headers['Set-Cookie'])
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        self.assertIn('SameSite=Strict', headers['Set-Cookie'])
        self.assertEqual(self.session_count(), 1)

    def test_invalid_credentials_create_no_session(self):
        credentials = json.dumps({'email': self.settings.bootstrap_email, 'password': 'wrong-password'}).encode()
        status, headers, body = self.request('POST', '/auth/login', credentials)
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)['error'], 'invalid credentials')
        self.assertNotIn('Set-Cookie', headers)
        self.assertEqual(self.session_count(), 0)


if __name__ == '__main__':
    unittest.main()
