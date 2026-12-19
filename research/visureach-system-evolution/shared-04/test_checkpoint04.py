"""No video or external packages required. Each negative control must be rejected."""
from copy import deepcopy
import unittest

from checkpoint04 import DATA, check, historical, read, validate


class Checkpoint(unittest.TestCase):
    def test_records(self):
        _,m,_ = check(DATA)
        self.assertEqual((m['natural_queries'],m['natural_verified_originals'],m['adjacent_edges']),
                         (84,14,242710))

    def test_drift(self):
        row=read(DATA/'joint.jsonl')[0]
        ref=historical()[0]['644']
        for path,wrong in [
                (('open','clock'),'0'*64),
                (('open','reused_index'),True),
                (('open','profile'),'D1'),
                (('proof','originals',0),'1'*64),
                (('proof','attachments',0),'1'*64),
                (('proof','semantic'),'verified'),
                (('steps',0,'answer',1),0),
                (('steps',6,'total'),1),
                (('steps',9,'answer',4,'new'),1),
                (('events',2,'bgr'),'2'*64),
                (('decode','total'),1),
                (('decode','clock'),1),
                (('cost','wall'),row['opened'])]:
            with self.subTest(path=path):
                sample=deepcopy(row)
                node=sample
                for k in path[:-1]:
                    node=node[k]
                node[path[-1]]=wrong
                with self.assertRaises(AssertionError):
                    validate(sample,ref)

    def test_seek_and_fallback_accounting(self):
        row=read(DATA/'joint.jsonl')[0]
        event=next(e for e in row['events'] if e['kind']=='bounded')
        event['windows']=9
        with self.assertRaises(AssertionError):
            validate(row)
        f=read(DATA/'fallback.jsonl')[2]
        f['decode']['analysis'].remove(f['open']['source_frames'])
        f['decode']['total']-=f['open']['source_frames']
        with self.assertRaises(AssertionError):
            validate(f)


if __name__=='__main__':
    unittest.main()
