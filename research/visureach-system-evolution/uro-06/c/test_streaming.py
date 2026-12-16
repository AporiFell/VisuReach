"""Fast contract tests, plus optional --live full generated regression."""
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import lifecycle as life
from streaming import Stream, activate

CLOCK = [dict(pts=p) for p in (2,17,31,99)]
PAIRS = [(0,2),(0,3),(1,2),(2,3)]
HEADER = {'enabled':['R0','R3','E','spatial'],'source_sha256':'control','time_base':'1/90000'}


def link(row,pane,root,k,ids):
    return dict(row=row,channel=pane,root=root,k=k,ids=ids)


@contextmanager
def create(cap):
    with TemporaryDirectory() as folder:
        s = (life.Disk if cap is None else Stream)(folder,Counter(),1024)
        try:
            s.begin(Path(folder),'control','1/90000',(16,16),CLOCK,link)
            if cap is not None:
                s.pending_cap = cap
                s.open_routes(HEADER,CLOCK)
            yield s
        finally:
            s.close()


def item(i,j):
    return dict(frame_indices=[i,j],pts=[CLOCK[i]['pts'],CLOCK[j]['pts']],
                root='r',source_frame_ids=[str(i),str(j)],
                arms={'R3':[{'name':'中文','unknown':None},0]},R0=dict(root='o',measurements=[True]))


def written(cap):
    with create(cap) as s:
        rem = Counter(k for pair in PAIRS for k in pair)
        for i,j in PAIRS:
            s.item(item(i,j))
            rem.subtract((i,j))
            if cap is not None:
                s.complete_pair(i,j,rem)
        if cap is not None:
            s.start_spatial(rem)
        for start in (0,2):
            if cap is not None:
                s.window([dict(**CLOCK[k],source_frame=k) for k in [start,start+1]])
            for k in (start+1,start,start+1,start):
                s.domains.append({'measurement':{'target_pts':CLOCK[k]['pts']},'id':len(s.domains)})
            if cap is not None:
                s.end_window()
        if cap is not None:
            s.start_evolution()
        for label in ('x','y'):
            s.evo.append(dict(k=label,pts=[2,17,31]))
        s.publish(HEADER,{})
        raw = s.path.read_bytes()
        doc = json.loads(raw)
        assert list(doc['per_pts']) == ['2','31','99','17']
        assert list(doc['domains_by_pts']) == ['17','2','99','31']
        return ((raw,(s.path.parent/'measurements.json.gz').read_bytes(),
                [life.Pages(s,k)[:] for k in HEADER['enabled']]),s.stats)


class Contract(unittest.TestCase):
    def test_equivalence_across_inverted_finalization_and_overflow(self):
        baseline,_ = written(None)
        for cap in (0,250,1<<20):
            out,stats = written(cap)
            self.assertEqual(out,baseline)
            self.assertLessEqual(max(stats['proposal_peak_encoded'],stats['spatial_peak_encoded']),cap)
            self.assertEqual(stats['proposal_rows'],24)
            if cap==250:
                self.assertGreater(stats['proposal_direct_bytes'],0)
                self.assertGreater(stats['proposal_spill_rows'],0)
            if cap==1<<20:
                self.assertEqual(stats['proposal_stored_bytes']+stats['spatial_stored_bytes'],0)

    def test_corrupt_spill(self):
        with create(0) as s:
            s.item(item(0,2))
            s.db.execute("UPDATE blocks SET b=x'00'")
            with self.assertRaises(OSError):
                s.complete_pair(0,2,Counter())
            self.assertFalse(s.path.exists())

    def test_unfinished_support(self):
        with create(100) as s:
            s.item(item(0,2))
            s.complete_pair(0,2,Counter({2:1}))
            with self.assertRaises(ValueError):
                s.start_spatial(Counter())
            self.assertFalse(s.path.exists())

    def test_spatial_order_and_target(self):
        with create(1000) as s:
            s.start_spatial(Counter())
            s.window([dict(pts=2,source_frame=0)])
            with self.assertRaises(ValueError):
                s.domains.append({'measurement':{'target_pts':17}})
            s.end_window()
            with self.assertRaises(ValueError):
                s.window([dict(pts=2,source_frame=0)])

    def test_bad_pair(self):
        with create(0) as s:
            with self.assertRaises(ValueError):
                s.item(item(2,0))
            with self.assertRaises(ValueError):
                s.item(dict(item(0,2),pts=[2,30]))


def live(cap):
    # URO-05 check_live independently decodes all page rows in this test only.
    import check_live
    def run(mode,cap):
        return activate(pending_cap=cap)
    with patch.object(check_live,'Disk',Stream),patch.object(check_live,'activate',run):
        return check_live.check('C',cap)


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    if sys.argv[1:2]==['--live']:
        print(json.dumps(live(int(sys.argv[2])),sort_keys=True))
    else:
        unittest.main()
