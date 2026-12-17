"""Cheap, untimed guards; native integration smoke is performed separately."""
import json
from pathlib import Path
import unittest
import numpy as np
from run10 import immutable_owner, profile

class GuardTests(unittest.TestCase):
    def test_immutable_exact_plane_only(self):
        raw=bytes(range(72))
        good=np.frombuffer(raw,np.uint8).reshape(4,6,3)
        self.assertIs(immutable_owner(good,np),raw)
        for bad in (good[:,1:],good[...,::-1],good.copy(),
                    np.frombuffer(b'X'+raw,np.uint8)[1:].reshape(good.shape)):
            self.assertIsNone(immutable_owner(bad,np))
    def test_payload_envelopes_not_hard_rss(self):
        for gib in (1,2,4):
            z=profile(gib)
            self.assertLessEqual(sum(z.values()),gib<<30)
        self.assertEqual(profile(1)['lease'],0)
        self.assertLess(1156*320*180*3,profile(2)['lease'])
        self.assertGreater(8112*320*180*3,profile(4)['lease'])
        with self.assertRaises(ValueError):profile(8)
    def test_source_access_records(self):
        d=Path(__file__).resolve().parent/'results'
        r=[json.loads(x)for x in (d/'availability.jsonl').read_text().splitlines()]
        self.assertEqual([z['case']for z in r],['298','381','644'])
        self.assertTrue(all(z['status']=='MATCHED' and len(z['sha256'])==64 for z in r))

if __name__=='__main__':unittest.main()
