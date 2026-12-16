"""Fault and resource-contract tests, independent of stored request receipts."""
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
from tempfile import TemporaryFile
import os, sys, unittest
import numpy as np
import cv2

from paged import Pages, installed, build, REL

@contextmanager
def store(n=9, capacity=2):
    data = np.random.default_rng(123).integers(0,256,size=(n,19,17,3),dtype=np.uint8)
    with TemporaryFile(buffering=0) as f:
        p = Pages(f, capacity, {}, None)
        b,g,count = p.ingest(iter(data), (17,19), n)
        yield p,b,g,data

class Contract(unittest.TestCase):
    def test_reread(self):
        with store() as (p,b,g,data):
            self.assertEqual(len(g),len(data))
            for i in (8,1,4,6,3,0,2,5,7,1,8,0):
                np.testing.assert_array_equal(b[i],data[i])
                np.testing.assert_array_equal(g[i],cv2.cvtColor(data[i],cv2.COLOR_BGR2GRAY))
                self.assertLessEqual(len(p.cache),2)
            self.assertEqual(p.stats['raw_cache_peak_bytes'],2*17*19*4)
            self.assertEqual(p.stats['spool_bytes'],9*17*19*4)
            with self.assertRaises(ValueError):
                b[0][0,0,0]=0
            for k in (-1,9):
                with self.assertRaises(IndexError):
                    g[k]

    def test_reject_displacement(self):
        with store() as (p,b,g,data):
            fd=p.spool.fileno()
            os.pwrite(fd,os.pread(fd,p.stride,0),p.stride)
            with self.assertRaises(OSError):
                g[1]

    def test_reject_short_read(self):
        with store() as (p,b,g,data):
            os.ftruncate(p.spool.fileno(),p.stride*9-1)
            with self.assertRaises(OSError):
                b[8]

    def test_fail_closed_contract(self):
        with TemporaryFile(buffering=0) as f:
            for c in [True,0,-1,1.5]:
                with self.assertRaises(ValueError):
                    Pages(f,c,{},None)
            with self.assertRaises(ValueError):
                Pages(f,1,{},None).ingest([], (17,19),1)
            with self.assertRaises(ValueError):
                Pages(f,1,{},None).ingest([np.zeros((19,17,3))],(17,19),1)
            with self.assertRaises(ValueError):
                build(store,REL,None)

    def test_full_reservation_before_decode(self):
        consumed = []
        def supply():
            consumed.append(True)
            yield np.zeros((19,17,3), dtype=np.uint8)
        with TemporaryFile(buffering=0) as f, patch('os.fstatvfs', return_value=SimpleNamespace(f_frsize=4096,f_bavail=0)):
            with self.assertRaises(OSError):
                Pages(f,1,{},None).ingest(supply(),(17,19),1)
        self.assertEqual(consumed,[])

    def test_explicit_memory_filesystem_rejected(self):
        import request
        sys.path.insert(0,os.environ['Q5_EW'])
        import evidenweft_runtime as ew
        original = ew.compute_relations
        with patch('paged.subprocess.check_output',return_value='tmpfs'):
            with self.assertRaisesRegex(ValueError,'disk-backed'):
                with installed(ew,{},spool_root='.'):
                    self.fail('should not enter')
        self.assertIs(ew.compute_relations,original)

    def test_cancel_and_restore(self):
        import request
        sys.path.insert(0,os.environ['Q5_EW'])
        import evidenweft_runtime as ew
        original = ew.compute_relations
        stats = {}
        with self.assertRaises(InterruptedError):
            with installed(ew, stats):
                self.assertIsNot(ew.compute_relations,original)
                raise InterruptedError
        self.assertIs(ew.compute_relations,original)
        self.assertTrue(stats['closed'])

    def test_reject_incomplete_return(self):
        import request
        sys.path.insert(0,os.environ['Q5_EW'])
        import evidenweft_runtime as ew
        original = ew.compute_relations
        stats = {}
        with self.assertRaises(ValueError):
            with installed(ew,stats):
                pass
        self.assertIs(ew.compute_relations,original)
        self.assertTrue(stats['closed'])

if __name__=='__main__':
    unittest.main()
