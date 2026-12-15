import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from roles.xray.files.activity import sample
from scripts.activity import snapshot_table, summarize


class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.clients = {
            'phone': {'public': 'pub', 'address': '192.0.2.1', 'private': 'secret'},
            'tablet': {'transport': 'xray', 'id': 'uuid', 'backbone': 'xray'},
        }
        self.data = dict(awg='pub 1000\nother 2000', xray=['user>>>tablet>>>online'],
                         enabled=['awg', 'xray'], channels=['awg', 'xray'], legacy='awg', track_xray=True)

    def test_only_latest_per_credential(self):
        rows, cache = summarize(self.clients, self.data, {}, 2000)
        self.assertEqual(sorted(cache.values()), [1000, 2000])
        self.assertEqual([r[0] for r in rows], ['phone', 'tablet'])
        self.data.update(awg='pub 0', xray=[])
        self.assertEqual(summarize(self.clients, self.data, cache, 3000), (rows, cache))
        self.clients['tablet']['id'] = 'another-uuid'
        self.clients['phone']['revoked'] = True
        rows, cache = summarize(self.clients, self.data, cache, 4000)
        self.assertEqual(cache, {})
        self.assertEqual([r[-1] for r in rows], ['отозван', 'нет данных'])

    @patch('roles.xray.files.activity.time.time', return_value=2000)
    @patch('roles.xray.files.activity.subprocess.run')
    def test_jump_retains_one_observation_after_disconnect(self, run, clock):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            run.return_value.stdout = b'{"users":["user>>>tablet>>>online"]}'
            sample('xray', directory)
            clock.return_value = 2060
            run.return_value.stdout = b'{}'
            sample('xray', directory)
            recent = json.loads((directory / 'last-seen.json').read_text())
            self.assertEqual(recent, {hashlib.sha256(b'tablet').hexdigest(): 2000})
            self.data.update(xray=[], recent=recent)
            _, cache = summarize(self.clients, self.data, {}, 3000)
            self.assertEqual(sorted(cache.values()), [1000, 2000])

    def test_disabled_missing_and_untrusted_clock(self):
        self.data.update(awg=None, track_xray=False)
        rows, cache = summarize(self.clients, self.data, {}, 2000)
        self.assertEqual(cache, {})
        self.assertEqual([r[-1] for r in rows], ['нет связи со службой', 'учёт выключен'])
        self.data.update(awg='pub 9999999999', channels=['awg'])
        rows, cache = summarize(self.clients, self.data, {}, 2000)
        self.assertEqual(cache, {})
        self.assertEqual([r[-1] for r in rows], ['нет данных', 'отключён'])

    @patch('scripts.activity.subprocess.run')
    def test_local_cache_and_table(self, run):
        def answer(args, **kwargs):
            path = Path(json.loads(args[-1])['users_activity_output'])
            path.write_text(json.dumps(self.data))
            return type('Result', (), {'returncode': 0})()
        run.side_effect = answer
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp)
            state = json.dumps({'clients': self.clients})
            (local / 'state.json').write_text(state)
            output = snapshot_table('python', [], local)
            self.assertIn('tablet', output)
            path = local / 'last-seen.json'
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual((local / 'state.json').read_text(), state)
            self.assertNotIn('phone', path.read_text())
            self.assertNotIn('tablet', path.read_text())
            for value in ('192.0.2.1', 'secret', 'uuid', 'pub'):
                self.assertNotIn(value, output + path.read_text())
