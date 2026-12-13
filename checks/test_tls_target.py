import json
import subprocess
import sys
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import patch

from scripts import tls_target


class TargetTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.settings = Path(directory.name) / 'local/transports.yml'
        self.saved = self.settings.with_name('tls.json')
        self.dns = self.mock('socket.getaddrinfo')
        self.dns.return_value = [(None, None, None, None, ('1.1.1.1', 443))]
        self.connect = self.mock('socket.create_connection')
        self.context = self.mock('ssl.create_default_context').return_value
        self.alpn = self.context.wrap_socket.return_value.__enter__.return_value.selected_alpn_protocol
        self.alpn.return_value = 'h2'

    def mock(self, name):
        mock = patch('scripts.tls_target.' + name)
        self.addCleanup(mock.stop)
        return mock.start()

    def test_repeat(self):
        self.assertTrue(tls_target.configure('TLS.example.org.', self.settings))
        self.assertFalse(tls_target.configure('tls.example.org', self.settings))
        self.assertEqual(json.loads(self.saved.read_text()), {
            'xray_server_name': 'tls.example.org', 'xray_target_ip': '1.1.1.1'})
        self.assertEqual(self.context.minimum_version, ssl.TLSVersion.TLSv1_3)
        self.assertEqual(self.context.wrap_socket.call_args.kwargs['server_hostname'], 'tls.example.org')
        self.assertEqual(self.saved.stat().st_mode & 0o777, 0o600)

    def test_bad_tls_keeps_previous_file(self):
        tls_target.configure('tls.example.org', self.settings)
        before = self.saved.read_bytes()
        self.alpn.return_value = None
        with self.assertRaises(ValueError):
            tls_target.configure('new.example.org', self.settings)
        self.context.wrap_socket.side_effect = ssl.SSLCertVerificationError()
        with self.assertRaises(ssl.SSLCertVerificationError):
            tls_target.configure('new.example.org', self.settings)
        self.assertEqual(self.saved.read_bytes(), before)

    def test_invalid_or_private(self):
        for name in ['https://tls.example.org', 'localhost', '127.0.0.1', 'a..org']:
            with self.assertRaises(ValueError):
                tls_target.configure(name, self.settings)
        self.dns.assert_not_called()
        for ip in ['127.0.0.1', '10.0.0.1', '169.254.169.254', '224.0.0.1']:
            self.dns.return_value = [(None, None, None, None, (ip, 443))]
            with self.assertRaises(ValueError):
                tls_target.configure('tls.example.org', self.settings)
        self.connect.assert_not_called()
        self.assertFalse(self.saved.exists())

    def test_jump_runs_from_stdin_without_controller_packages(self):
        source = Path(tls_target.__file__).read_text()
        result = subprocess.run(
            [sys.executable, '-I', '-S', '-', 'invalid/hostname'],
            input=source, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Укажите DNS-имя', result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_manual_settings(self):
        self.settings.parent.mkdir()
        self.settings.write_text('xray_target_ip: 192.0.2.1\n')
        with self.assertRaises(ValueError):
            tls_target.configure('tls.example.org', self.settings)
        self.dns.assert_not_called()
