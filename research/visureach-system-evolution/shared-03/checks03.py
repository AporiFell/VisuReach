"""Small offline regressions for malformed clocks, failed preparation and lease isolation."""
from io import BytesIO
from hashlib import sha256
from pathlib import Path
from queue import SimpleQueue
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from adaptive import seal
from closure import Grant, digest, wire
from fused03 import Incoming, messages
from joint03 import joint
from media02 import bind_analysis
from cold03 import load_reference
from controls02 import unit


class Invariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private = TemporaryDirectory()
        cls.src = Path(cls.private.name) / 'control.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
            'testsrc2=size=640x360:rate=24:duration=3', '-vf', "select='not(eq(mod(n,7),3))'",
            '-fps_mode', 'passthrough', '-c:v', 'libx264', '-g', '16', '-bf', '3',
            '-colorspace', 'bt709', '-color_range', 'tv', str(cls.src)], check=True)
        cls.g = Grant('s03-guard', seal(cls.src), 3)
        with bind_analysis(cls.src, cls.g, lambda x: x == cls.g, 'D') as (t, m):
            cls.raw = m.raw
            cls.key = m.key
            cls.out = digest(t.observe('dacf', t.pts[0], t.pts[-1])['data'])
            hashes = [sha256(b).digest() for b in
                      t.index.raster_stream(t.path, t.shared.size, len(t.pts))]
            cls.hashes = b"".join(hashes)
            cls.cert = dict(source=cls.g.source, frames=len(t.pts), binding=t.binding,
                            keys=digest(m.key), analysis=list(t.shared.size),
                            bgr=sha256(b''.join(hashes)).hexdigest(),
                            case='fixture')

    @classmethod
    def tearDownClass(cls):
        cls.private.cleanup()

    def test_timestamp_faults(self):
        stream = dict(time_base='1/24000', width=640, height=360)
        for pts in (0, -1, 2**53):
            owner = SimpleNamespace(guard=lambda: None, hashes=[])
            q = SimpleQueue()
            for item in ('1/24000', (0, 0, 1001, 640, 360, 1),
                         (1, pts, 1001, 640, 360, 0), None):
                q.put(item)
            with self.assertRaisesRegex(ValueError, 'unstable timestamp'):
                list(Incoming(owner, stream, 2, (320, 180), BytesIO(bytes(345600)), q))
        q = SimpleQueue()
        messages(BytesIO(b'[Parsed_showinfo_0 @ x] n: 1 pts: NOPTS\n'), q, 1)
        self.assertEqual(q.get_nowait(), 'invalid')

    def test_fused_vfr_and_bad_calibration(self):
        path = Path(self.private.name) / 'test.jsonl'
        with patch('fused03.REFERENCE', path):
            for altered in (None, 'keys', 'binding', 'bgr'):
                row = self.cert.copy()
                if altered:
                    row[altered] = '0'*64
                path.write_bytes(wire(row))
                with joint(self.src, self.g, lambda x: x == self.g, 'G', retain_mib=1) as (t, m):
                    self.assertEqual(m.key, self.key)
                    self.assertEqual(m.scan is None, altered is not None)
                    self.assertEqual(any(e['kind'] == 'fusion_fallback' for e in m.events),
                                     altered is not None)
                    if altered:
                        self.assertEqual(m.gray.n, 0)
                    else:
                        self.assertLessEqual(m.gray.n, 1<<20)
                        self.assertGreater(m.gray.evictions, 0)
                    doc = t.observe('dacf', t.pts[0], t.pts[-1])
                    self.assertEqual(digest(doc['data']), self.out)
                self.assertTrue(m.closed and not m.hashes and m.gray.n == 0 and m.scan is None)

    def test_unusable_calibration(self):
        root = Path(self.private.name)
        path = root / 'missing.jsonl'
        (root/'fixture.hashes').write_bytes(self.hashes)
        good = wire(self.cert)
        with patch('fused03.REFERENCE', path), patch('cold03.REFERENCE', path):
            for bad in (None, b'{', b'null', b'{}', good+b'\n'+good,
                        wire(dict(self.cert, case='../fixture'))):
                with self.subTest(data=bad):
                    if bad is not None:
                        path.write_bytes(bad)
                    with joint(self.src, self.g, lambda x: x == self.g, 'G') as (t, m):
                        self.assertTrue(any(e['kind'] == 'fusion_fallback' for e in m.events))
                        self.assertIsNone(m.scan)
                        self.assertEqual(m.key, self.key)
                        self.assertEqual(load_reference(t, m, root), [])
                        self.assertEqual(m.events[-1]['kind'], 'reference_rejected')
                        doc = t.observe('dacf', t.pts[0], t.pts[-1])
                        self.assertEqual(digest(doc['data']), self.out)
            path.write_bytes(good)
            with joint(self.src, self.g, lambda x: x == self.g, 'B', reference_dir=root) as (t, m):
                self.assertEqual(m.events[-1]['kind'], 'reference')
                self.assertEqual(b''.join(load_reference(t, m, root)), self.hashes)

    def test_sidecar_and_revocation(self):
        root = Path(self.private.name)
        p = root / 'test.jsonl'
        p.write_bytes(wire(self.cert))
        (root/'fixture.hashes').write_bytes(bytes(32*self.cert['frames']))
        active = [True]
        with patch('cold03.REFERENCE', p), joint(self.src, self.g, lambda x: active[0],
                                                 reference_dir=root) as (t, m):
            self.assertEqual(m.events[-1]['kind'], 'reference_rejected')
            self.assertEqual(load_reference(t, m, root), [])
            t.observe('R0', t.pts[20], t.pts[25])
            self.assertEqual(m.events[-1]['reason'], 'unsealed')
            saved = t.shared
            active[0] = False
            with self.assertRaises(ValueError):
                t.observe('R0', t.pts[20], t.pts[25])
            self.assertTrue(t.closed and saved.gray.n == 0 and saved.features.n == 0)
        self.assertTrue(m.closed)

    def test_frozen_guards(self):
        self.assertTrue(all(unit().values()))


if __name__ == '__main__':
    unittest.main()
