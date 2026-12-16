"""Disk and consumer tests, including an exact first-success counterexample."""
import gzip, io, itertools, json, os, sys, tempfile, unittest
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import request, paged, measurements
from lifecycle import Disk, Pages, Writer, activate, encode, join

sys.path.insert(0,os.environ['Q5_EW'])
from evidenweft_runtime import relations as r

@contextmanager
def disk(cap=2<<20):
    with tempfile.TemporaryDirectory() as folder:
        store=Disk(folder,Counter(),cap)
        try:
            yield store
        finally:
            store.close()

def witness(a,b,state,key,witnessed=True):
    # Disjoint groups. Only the unswapped order is eligible.
    paths=[[[[x,0],[x,0]] for x in [0,7]], [[[x,0],[x,0]] for x in [30,37]]]
    return dict(pts=[a,b],indices=[a,b],root=str((a,b,key)),key=key,state=state,geometry={},
                paths=paths,reference=None,witnessed=witnessed)

class Contract(unittest.TestCase):
    def test_first_success_even_on_eviction(self):
        rows=[witness(1,2,'approaching',0),witness(1,2,'comotion',1,False),
              witness(2,3,'separating',0),witness(3,4,'separating',0),
              witness(3,4,'approaching',8),witness(3,4,'direction_changed',2)]
        for trial in (rows,rows[:-2]+rows[-2:][::-1]):
            original=r.build_evolution(trial)
            self.assertEqual(original['extended'][0]['keys'][-1],trial[-2]['key'])
            for cap in (0,1,512,1<<20):
                with disk(cap) as s:
                    w=s.arm('R3')
                    w.extend(trial)
                    streamed=join(r.build_evolution,s)(w)
                    for k in ('chains','extended'):
                        streamed[k]=list(streamed[k])
                    self.assertEqual(encode(original),encode(streamed))
                    self.assertEqual(w.retired,5)
                    self.assertFalse(w.cache)
                    self.assertLessEqual(s.stats['endpoint_cache_peak_encoded'],cap)
                    with self.assertRaises(ValueError):
                        _=w[1]
                    with self.assertRaises(RuntimeError):
                        w.extend(trial)
                    with self.assertRaises(RuntimeError):
                        list(w)

    def test_history_across_artificial_storage_and_30s_cuts(self):
        # E-kernel input only. Deliberately NOT the current planner: a same-
        # clock chain spanning 30s must survive if admitted upstream in future.
        base=90000
        times=[29*base,30*base-1,30*base+1,31*base]
        rows=[]
        for i,state in enumerate(('approaching','comotion','separating')):
            row=witness(times[i],times[i+1],state,i)
            row['indices']=[i,i+1]
            rows.append(row)
        stock=r.build_evolution(rows)
        self.assertEqual(stock['extended'][0]['pts'],times)
        self.assertEqual(stock['extended'][0]['keys'],[0,1,2])
        self.assertEqual(stock['join_attempts'],2)
        for cap in (0,1<<20):
            with disk(cap) as s:
                w=s.arm('R4')
                for row in rows:
                    w.extend([row])
                out=join(r.build_evolution,s)(w)
                for k in ('chains','extended'):
                    out[k]=list(out[k])
                self.assertEqual(encode(stock),encode(out))
                self.assertEqual(w.retired,3)
        # A forced independent-per-window join loses the 3-span record.
        piecemeal=[r.build_evolution(g)['extended'] for _,g in
            ((k,list(v)) for k,v in itertools.groupby(rows,key=lambda r:r['pts'][0]//(30*base)))]
        self.assertFalse(any(piecemeal))

    def test_no_candidate_not_a_negative_observation(self):
        with disk() as s:
            w=s.arm('R4')
            w.extend([witness(11,19,'comotion',1,False)])
            out=join(r.build_evolution,s)(w)
            self.assertEqual((out['join_attempts'],out['unwitnessed_relations']),(0,1))
            self.assertEqual(list(out['chains']),[])
            self.assertEqual(list(out['extended']),[])

    def test_unsorted_or_zero_width(self):
        for x in ((1,2),(3,3),(4,2)):
            with disk() as s:
                with self.assertRaises(ValueError):
                    s.arm('R4').extend([witness(2,3,'comotion',0),witness(*x,'comotion',1)])

    def test_checksum_and_missing_block(self):
        for stmt,err in [('update blocks set b=zeroblob(length(b))',OSError),('delete from blocks',ValueError)]:
            with disk() as s:
                s.evo.append(dict(pts=[4,5]))
                s.db.execute(stmt)
                with self.assertRaises(err):
                    list(s.evo)

    def test_pending_result_not_published(self):
        with disk() as s:
            out=s.dbfile.parent
            s.begin(out,'fixed','1/90000',(320,180),[dict(pts=1),dict(pts=2)],None)
            s.domains.append(dict(measurement=dict(target_pts=10)))
            s.db.execute("update blocks set b=x'00'")
            with self.assertRaises(OSError):
                s.publish(dict(schema=1),{})
            self.assertFalse((out/'routes.json').exists())
            self.assertFalse((out/'measurements.json.gz').exists())

    def test_gzip_and_utf8(self):
        raw=encode(dict(names=['试验','alpha'],width=1.2),True)*5000
        for n in (1,172,65536):
            out=io.BytesIO()
            w=Writer(out,True)
            for i in range(0,len(raw),n):
                w(raw[i:i+n])
            w.finish()
            self.assertEqual(out.getvalue(),gzip.compress(raw,compresslevel=1,mtime=0))

    def test_ordered_lookup_and_corruption(self):
        with disk() as s:
            out=s.dbfile.parent
            s.begin(out,'fixed','1/90000',(320,180),[dict(pts=1),dict(pts=2)],None)
            for i,p in enumerate([20,-9,20,90000,-9]):
                s.domains.append(dict(k=i,measurement=dict(target_pts=p),identity=None))
            s.publish(dict(schema=1),{})
            page=Pages(s,'spatial')
            self.assertEqual([r['k'] for r in page[0:5]],[0,2,1,4,3])
            self.assertEqual(page[100:101],[])
            a=s.path.read_bytes()
            s.path.write_bytes(b'X'*len(a))
            with self.assertRaises(OSError):
                page[0:1]
            s.path.write_bytes(a[:-1])
            with self.assertRaises(OSError):
                page[1:2]
            s.path.write_bytes(a)
            s.db.execute("delete from ix where rn=0")
            with self.assertRaises(OSError):
                page[0:1]

    def test_cancel_resets_task(self):
        build,measure=paged.build,measurements.Measures._measure
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,URO4_SPILL_ROOT=folder):
            with self.assertRaises(InterruptedError):
                with activate():
                    raise InterruptedError
            self.assertEqual(list(Path(folder).iterdir()),[])
        self.assertIs(build,paged.build)
        self.assertIs(measure,measurements.Measures._measure)

    def test_no_version_drift(self):
        with patch('lifecycle.PAGED','not-pinned'):
            with self.assertRaises(ValueError):
                with activate():
                    self.fail()

if __name__=='__main__':
    unittest.main()
