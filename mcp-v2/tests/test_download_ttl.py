"""Isolated download regression tests; no production files or credentials."""
import hashlib
import hmac
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from executor import Identity, DownloadHandler, LocalHTTPServer, signed_download

class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home = Path(self.temp.name)
        self.user = Identity('test:owner', 'test-owner', os.getuid(), os.getgid(),
                             home, frozenset({'aishell:files'}), False)
        (home / 'output').mkdir(mode=0o700)
        self.file = home / 'output' / 'test.txt'
        self.file.write_bytes(b'test payload')
        self.server = LocalHTTPServer(('127.0.0.1', 0), DownloadHandler)
        self.addCleanup(self.server.server_close)
        self.origin = 'http://127.0.0.1:' + str(self.server.server_port)
        self.config = SimpleNamespace(identities={self.user.subject: self.user},
            signing_secret=b'synthetic-test-key', public_download_prefix=self.origin + '/mcp-v2/download')
        self.server.config = self.config
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def signed(self, expires, filename='test.txt', subject=None):
        subject = self.user.subject if subject is None else subject
        signature = hmac.new(self.config.signing_secret,
            f'{subject}\n{filename}\n{expires}'.encode(), hashlib.sha256).hexdigest()
        return (self.config.public_download_prefix + '/' + quote(subject, safe='') +
                '/' + quote(filename, safe='') + '?' +
                urlencode({'expires': expires, 'signature': signature}))

    def status(self, url):
        try:
            with urlopen(url, timeout=3) as response:
                return response.status
        except HTTPError as error:
            return error.code

    def test_issue_and_retrieve(self):
        now = int(time.time())
        with patch('executor.time.time', return_value=now):
            result = signed_download(self.config, self.user, 'test.txt')
        self.assertEqual(result['expires_in_seconds'], 86400)
        url = result['openaiFileResponse'][0]
        self.assertEqual(int(parse_qs(urlsplit(url).query)['expires'][0]), now + 86400)
        with urlopen(url, timeout=3) as response:
            self.assertEqual(response.read(), b'test payload')
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')

    def test_time_boundaries(self):
        now = int(time.time())
        with patch('executor.time.time', return_value=now):
            for remaining in (0, 300, 3600, 86399, 86400, 86410):
                self.assertEqual(self.status(self.signed(now + remaining)), 200)
            for remaining in (-1, 86411, 90000):
                self.assertEqual(self.status(self.signed(now + remaining)), 403)

    def test_signature_and_path_checks(self):
        url = self.signed(int(time.time()) + 86400)
        self.assertEqual(self.status(url.replace('signature=', 'signature=bad')), 403)
        self.assertEqual(self.status(url.replace('test.txt', 'other.txt')), 403)
        self.assertEqual(self.status(url.replace('test%3Aowner', 'test%3Aother')), 403)
        self.assertEqual(self.status(self.signed(int(time.time()) + 60, '../test.txt')), 403)
        self.assertEqual(self.status(self.signed(int(time.time()) + 60, subject='unknown')), 403)
        with self.assertRaises(ValueError):
            signed_download(self.config, self.user, '../test.txt')
        self.file.unlink()
        self.file.symlink_to(Path(self.temp.name) / 'outside.txt')
        (Path(self.temp.name) / 'outside.txt').write_text('private')
        with self.assertRaises(OSError):
            signed_download(self.config, self.user, 'test.txt')
        self.assertIn(self.status(url), (403, 404))

if __name__ == '__main__':
    unittest.main()
