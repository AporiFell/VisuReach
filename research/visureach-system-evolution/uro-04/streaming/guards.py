"""Small failure controls: strict clocks, coverage, storage corruption and teardown."""
import unittest
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory,TemporaryFile

import numpy as np
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(Path(os.environ['Q5_EW']).resolve()),str(HERE.parent/'relations')]
from dacf_stream import scan
from paged import Pages

def row(i,p):
    return dict(frame=i,pts=p,seconds=p/10,duration=.1)

class Guards(unittest.TestCase):
    @staticmethod
    def shape(): return np.zeros((12,24,3),np.uint8)

    def test_complete(self):
        p=self.shape()
        with TemporaryDirectory() as t:
            r=scan([row(0,10),row(1,11)],[(10,p),(11,p)],(24,12),t,clock_attestation=True)
            self.assertEqual((r['raster_count'],r['edges'],r['max_window_frames']),(2,1,2))
            self.assertEqual(r['retained_pixel_cache_bytes'],0)
            self.assertGreater(r['receipt_spool_bytes'],0)

    def test_missing_extra_and_shifted(self):
        p=self.shape()
        for seq in ([(10,p)],[(10,p),(11,p),(12,p)],[(10,p),(12,p)]):
            with self.subTest(size=len(seq)),TemporaryDirectory() as t,self.assertRaises(ValueError):
                scan([row(0,10),row(1,11)],seq,(24,12),t,clock_attestation=True)

    def test_duplicate_pts_noncontiguous(self):
        p=self.shape()
        for data in ([row(0,10),row(1,10)],[row(0,10),row(2,11)]):
            with TemporaryDirectory() as t,self.assertRaises(ValueError):
                scan(data,[(10,p),(data[1]['pts'],p)],(24,12),t,clock_attestation=True)

    def test_pixel_type(self):
        with TemporaryDirectory() as t,self.assertRaises(ValueError):
            scan([row(0,10)],[(10,self.shape().astype(np.float32))],(24,12),t,clock_attestation=True)

    def test_page_integrity_at_eviction(self):
        p=self.shape(); stats={}
        with TemporaryFile(buffering=0) as f:
            pages=Pages(f,1,stats,None)
            a,b,n=pages.ingest([p+1,p+2,p+3],(24,12),3)
            self.assertEqual(n,3)
            self.assertEqual(int(a[0][0,0,0]),1)
            self.assertEqual(int(b[1][0,0]),2) # evicts ordinal 0
            os.pwrite(f.fileno(),b'\xff',0)
            with self.assertRaises(OSError): _=a[0]
            self.assertEqual(stats['raw_cache_peak_bytes'],24*12*4)
        self.assertTrue(f.closed)

if __name__=='__main__':
    unittest.main()
