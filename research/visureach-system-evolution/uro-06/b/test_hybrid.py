"""Run with URO-05 agent + URO-04 relations in PYTHONPATH; fresh isolated task."""
import json
import os
import tempfile
import unittest
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import hybrid as b
import lifecycle as u
import test_lifecycle as old


@contextmanager
def disk(cap=2 << 20, **cfg):
    with tempfile.TemporaryDirectory() as d:
        s = b.Hybrid(d, Counter(), cap, **cfg)
        try:
            yield s
        finally:
            s.close()


class Contract(unittest.TestCase):
    def test_inherited_ew_semantics(self):
        for hot in (0,512,2**20):
            def make(cap=2 << 20):
                return disk(cap, hot=hot, block=256, pages=2)
            with self.subTest(hot=hot), patch.object(old, 'disk', make):
                for method in ('first_success_even_on_eviction',
                               'history_across_artificial_storage_and_30s_cuts',
                               'no_candidate_not_a_negative_observation',
                               'unsorted_or_zero_width'):
                    getattr(old.Contract(), 'test_'+method)()

    def test_coalescing_and_read_amplification(self):
        with disk(hot=1, block=16, pages=2) as s:
            for n in (7,4,2,6,18,12,3,41):
                raw = b'x'*n
                s.insert('R3', n, raw)
                # Re-read after each append; previously cached partial block must grow.
                self.assertEqual(list(s.read('R3', n)),[(raw,None)])
            self.assertLessEqual(s.stats['read_cache_peak_blocks'],2)
            self.assertGreater(s.stats['direct_reads'],0)
            for n in s.keys('R3'):
                self.assertEqual(list(s.read('R3', n)),[(b'x'*n,None)])

    def test_alias_and_order(self):
        for pages in (0,1,16):
            with disk(pages=pages, block=256) as s:
                out = s.dbfile.parent
                s.begin(out,'fixed','1/90000',(320,180),[dict(pts=i) for i in (-2,8,9,13)], None)
                entries = {}
                onecopy = 0
                for i,(p,q) in enumerate([(-2,13),(-2,8),(8,9),(8,13)]):
                    raw = u.encode(dict(pts=[p,q],key=i,label='中文',nil=None,zero=0))
                    s.insert('proposal',p,raw,'R3')
                    s.insert('proposal',q,raw,None)
                    entries.setdefault(str(p),[]).append(json.loads(raw))
                    entries.setdefault(str(q),[]).append(json.loads(raw))
                    s.totals['R3'] += 1
                    onecopy += len(raw)
                self.assertEqual(s.written,onecopy)
                self.assertEqual(s.stats['proposal_stored_bytes'],2*onecopy)
                self.assertEqual(s.stats['proposal_aliases'],4)
                for i,p in enumerate([20,-9,20,90000,-9]):
                    s.domains.append(dict(k=i,measurement=dict(target_pts=p),identity=None))
                s.stop('join')
                s.publish(dict(schema=1),{})
                self.assertFalse(s.dbfile.exists())
                self.assertEqual(u.encode(json.loads(s.path.read_bytes())['per_pts']),u.encode(entries))
                self.assertEqual([r['key'] for r in b.Pages(s,'R3')[0:4]],[0,1,2,3])
                page = b.Pages(s,'spatial')
                self.assertEqual([r['k'] for r in page[0:5]],[0,2,1,4,3])
                self.assertEqual(page[100:101],[])
                raw = s.path.read_bytes()
                for bad in (b'X'*len(raw),raw[:-1]):
                    s.path.write_bytes(bad)
                    with self.assertRaises(OSError):
                        page[0:1]
                s.path.write_bytes(raw)
                s.index['spatial'].pop()
                with self.assertRaises(OSError):
                    page[0:1]

    def test_hot_and_cold_corruption(self):
        for hot in (0,1024):
            with disk(hot=hot) as s:
                s.insert('R4',1,b'xyz')
                s.flush()
                if hot:
                    s.hot[0] = 0
                else:
                    os.pwrite(s.log.fileno(),b'bad',0)
                with self.assertRaises(OSError):
                    list(s.read('R4',1))

    def test_index_guard_and_proposal_contract(self):
        with disk(metadata=b.REF.size) as s:
            s.insert('R4',1,b'xyz')
            with self.assertRaises(MemoryError):
                s.insert('R4',2,b'xyz')
        with disk() as s:
            s.insert('proposal',1,b'xyz','R3')
            with self.assertRaises(ValueError):
                s.insert('proposal',2,bytes(bytearray(b'xyz')))
            with self.assertRaises(ValueError):
                s.stop('pairs_and_spill')

    def test_cancellation_and_pin(self):
        import paged, measurements
        before = u.Disk, u.Pages, paged.Pages, paged.build, measurements.Measures._measure
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,URO4_SPILL_ROOT=d):
            with self.assertRaises(InterruptedError):
                with b.activate():
                    raise InterruptedError()
            self.assertFalse(list(Path(d).iterdir()))
        self.assertEqual(before,(u.Disk, u.Pages, paged.Pages, paged.build, measurements.Measures._measure))
        with patch.object(b,'PIN','wrong'):
            with self.assertRaises(ValueError):
                with b.activate():
                    self.fail()


if __name__ == '__main__':
    unittest.main()
