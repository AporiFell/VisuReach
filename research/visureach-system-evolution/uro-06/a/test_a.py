"""A contract checks. PYTHONPATH as for U5 + uro-06/a, Q5_EW set."""
import json
import tempfile
import unittest
from collections import Counter
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

import request, measurements, paged
import optimized_a as a
import test_lifecycle as t
import numpy as np


class Unit(unittest.TestCase):
    def test_u5_first_success_and_history(self):
        with patch.object(t,'Disk',a.Memory):
            for name in ('test_first_success_even_on_eviction',
                         'test_history_across_artificial_storage_and_30s_cuts',
                         'test_no_candidate_not_a_negative_observation',
                         'test_unsorted_or_zero_width'):
                getattr(t.Contract(),name)()

    def test_immutable_rasters_and_limits(self):
        with tempfile.TemporaryFile() as f, patch.object(a,'RASTER_LIMIT',24):
            source = np.arange(18,dtype=np.uint8).reshape(2,3,3)
            page = a.Resident(f,8,{},None)
            with self.assertRaises(MemoryError):
                page.ingest(iter(()),(3,2),2)
            rgb,gray,n = page.ingest([source],(3,2),1)
            self.assertEqual(n,1)
            self.assertFalse(gray[0].flags.writeable)
            source[0,0,0] = 33
            self.assertEqual(rgb[0][0,0,0],0)
            with self.assertRaises(ValueError):
                rgb[0][0,0,0] = 1
            page.save('routes')
            self.assertFalse(page.cache)
            self.assertEqual(f.tell(),0)
        with patch.object(a,'STATE_LIMIT',5):
            s = a.Memory(None,Counter(),0)
            s.insert('R3',0,b'12345')
            with self.assertRaises(MemoryError):
                s.insert('R3',0,b'6')

    def test_order_and_wrong_page(self):
        with tempfile.TemporaryDirectory() as d,a.activate():
            s = a.Memory(d,Counter(),0)
            try:
                s.begin(Path(d),'fixed','1/90000',(320,180),[dict(pts=1),dict(pts=2)],None)
                for i,p in enumerate([20,-9,20,90000,-9]):
                    s.domains.append(dict(k=i,measurement=dict(target_pts=p),identity=None))
                s.publish(dict(schema=1),{})
                reader = a.QuickPages(s,'spatial')
                self.assertEqual([r['k'] for r in reader[0:5]],[0,2,1,4,3])
                self.assertEqual(reader[100:101],[])
                self.assertFalse(s.blocks['spatial'])
                raw = s.path.read_bytes()
                for corrupt in (b'X'*len(raw),raw[:-1]):
                    s.path.write_bytes(corrupt)
                    with self.assertRaises(OSError):
                        reader[0:1]
            finally:
                s.close()

    def test_switches(self):
        import common_a
        from itertools import product
        from evidenweft_runtime import relations as r
        # Transform pinned, live source but do not run a video: check all
        # independent switch combinations retain the proper native tail.
        with self.assertRaises(ValueError), common_a.compute():
            self.fail()
        for prefix,spatial,tracks in product((True,False), repeat=3):
            with a.activate() as stats, common_a.compute(prefix=prefix,spatial=spatial,tracks=tracks):
                builder = paged.build
                def check():
                    pages = a.Resident(None,8,{},None)
                    paired = builder(r.paired_endpoints,paged.SPA,pages)
                    fn = builder(r.compute_relations,paged.REL,pages,dict(paired_endpoints=paired))
                    self.assertEqual('tail' in fn.__code__.co_names,prefix)
                    self.assertEqual('_encode_tracks' in fn.__code__.co_names,not tracks)
                    self.assertEqual('max3' in paired.__code__.co_varnames,spatial)
                check()

    def test_scope_exit_and_pin(self):
        old = (paged.Pages,paged.build,measurements.Measures._measure,a.u5.Disk)
        with self.assertRaises(InterruptedError):
            with a.activate():
                raise InterruptedError()
        self.assertEqual(old,(paged.Pages,paged.build,measurements.Measures._measure,a.u5.Disk))
        with patch.object(a,'U5','wrong'),self.assertRaises(ValueError):
            with a.activate():
                self.fail()


class Live(unittest.TestCase):
    def test_all_route_pages(self):
        # The reference parser and capture are confined to this *non-timing*
        # generated control. No native data or historical pages feed the worker.
        held = []
        expected = json.loads((request.HERE/'hash_check.json').read_bytes())
        read = request.LazyCheckpoint.artifact
        def checked(cp,cid,name):
            raw = read(cp,cid,name)
            if name not in ('routes.json','measurements.json.gz'):
                return raw
            from hashlib import sha256
            self.assertEqual(sha256(raw).hexdigest(),expected['checked']['c4/'+name]['raw'])
            if name=='routes.json':
                s, = held
                doc=json.loads(raw)
                for channel in doc['enabled']+['R1']:
                    if channel=='E':
                        rows=doc['evolution']
                    elif channel=='spatial':
                        rows=[v for g in doc['domains_by_pts'].values() for v in g]
                    else:
                        rows=[v for p,g in doc['per_pts'].items() for v in g
                              if v['channel']==channel and int(p)==v['pts'][0]]
                    reader=a.QuickPages(s,channel)
                    self.assertEqual(len(reader),len(rows))
                    got=[v for i in range(0,len(rows)+11,11) for v in reader[i:i+11]]
                    self.assertEqual(a.u5.encode(got),a.u5.encode(rows))
            return raw
        with tempfile.TemporaryDirectory() as d,chdir(d),a.activate() as stats:
            original=a.Memory.publish
            def capture(s,*args):
                original(s,*args)
                held.append(s)
            with patch.object(a.Memory,'publish',capture),patch.object(request.LazyCheckpoint,'artifact',checked):
                packet=request.render(Path(d)/'bursts180.mkv',180)
                out=request.integrated(mode='window-native-hash',**packet)
                self.assertEqual(out['normalized'],expected['native_hash_mode'])
                self.assertEqual(out['pages']['pairs_planned'],out['pages']['pairs_done'])
                self.assertEqual(out['pages']['spool_bytes'],0)
                self.assertGreater(stats['group_prefix_hits'],0)
        self.assertEqual(stats['db_bytes'],0)


if __name__=='__main__':
    unittest.main()
