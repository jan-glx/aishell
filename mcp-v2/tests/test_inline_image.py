"""Isolated tests for native image responses; no production credentials."""
import base64
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from executor import signed_download, MAX_INLINE_IMAGE_BYTES

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aL5sAAAAASUVORK5CYII=')

class InlineImageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.out = home / 'output'
        self.out.mkdir(mode=0o700)
        self.user = SimpleNamespace(home=home, uid=os.getuid(), subject='test', username='test')
        self.config = SimpleNamespace(signing_secret=b'test-only', public_download_prefix='https://example.test/download')

    def get(self, name, data):
        (self.out / name).write_bytes(data)
        return signed_download(self.config, self.user, name)

    def test_native_image_and_url(self):
        result = self.get('test.PNG', PNG)
        self.assertIn('openaiFileResponse', result)
        self.assertEqual(result['expires_in_seconds'], 86400)
        self.assertEqual(result['_inline_image'], {'type':'image', 'mimeType':'image/png', 'data':base64.b64encode(PNG).decode()})

    def test_size_boundary(self):
        data = PNG.ljust(MAX_INLINE_IMAGE_BYTES, b'\0')
        self.assertEqual(len(base64.b64decode(self.get('limit.png', data)['_inline_image']['data'])), MAX_INLINE_IMAGE_BYTES)
        self.assertNotIn('_inline_image', self.get('large.png', data+b'\0'))

    def test_url_only(self):
        for name, data in [('test.txt', PNG), ('fake.png', b'not an image'), ('empty.png', b'')]:
            self.assertNotIn('_inline_image', self.get(name, data))

    def test_reject_unsafe_paths(self):
        (self.out / 'linked.png').symlink_to('/etc/passwd')
        with self.assertRaises(OSError):
            signed_download(self.config, self.user, 'linked.png')
        with self.assertRaises(ValueError):
            signed_download(self.config, self.user, '../secret.png')
        os.mkfifo(self.out / 'pipe.png')
        with self.assertRaises(ValueError):
            signed_download(self.config, self.user, 'pipe.png')

if __name__ == '__main__': unittest.main()
