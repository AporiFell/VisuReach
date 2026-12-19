"""Offline adversarial replay of the published records. No multimedia packages required."""
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

from summarize03 import RESULTS, load, read


class ReplayChecks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for src in RESULTS.glob('*.jsonl'):
            copyfile(src, self.root / src.name)
        self.path = self.root/'644-gfe.jsonl'
        self.rows = list(read(self.path))

    def reject(self, rows, reason):
        self.path.write_text(''.join(json.dumps(v)+'\n' for v in rows))
        with self.assertRaisesRegex(ValueError, reason):
            load(self.root)

    def test_incomplete_or_truncated(self):
        self.reject(self.rows[:-1], 'incomplete reverse')
        self.path.write_bytes(self.path.read_bytes() + b'{"case":')
        with self.assertRaises(json.JSONDecodeError):
            load(self.root)

    def test_original_and_decoded_work(self):
        proof = self.rows[0]['events'][2]['proof']
        proof['decoded_total'] += 1
        self.reject(self.rows, 'original decoder accounting')
        proof['decoded_total'] -= 1
        proof['seals'][0] = '0'*64
        self.reject(self.rows, 'ordered outputs or proof')

    def test_result_drift_and_edge_loss(self):
        dacf, = [e for e in self.rows[1]['events'] if e.get('k') == 7]
        dacf['data_rows'] -= 1
        self.reject(self.rows, 'incomplete all-frame')
        dacf['data_rows'] += 1
        dacf['result'] = '0'*64
        self.reject(self.rows, 'ordered outputs or proof')

    def test_access_counter_and_pixel_drift(self):
        events = self.rows[0]['events'][-1]['index']
        visit = next(x for x in events if x['kind'] == 'bounded')
        visit['packets'] = visit['cap']['packets']+1
        self.reject(self.rows, 'unexpected fallback')
        next(x for x in events if x['kind'] == 'fused')['bgr'] = '0'*64
        self.reject(self.rows, 'pixel digest')

    def test_missing_support(self):
        self.rows[0]['events'][1]['receipt']['accounting']['support'] -= 1
        self.reject(self.rows, 'changed support accounting')

    def test_primary_and_reverse_are_separate(self):
        both = load(self.root)
        primary = load(self.root, include_reverse=False)
        self.assertEqual(primary['644']['sequence'], 'ACDBEFG')
        for k, runs in both['644']['lanes'].items():
            self.assertEqual(len(runs), 2)
            self.assertEqual(runs[:1], primary['644']['lanes'][k])


if __name__ == '__main__':
    unittest.main()
