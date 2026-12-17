"""Negative controls and deliberately reversed completion of two real windows."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest

from series8 import media, NAMES
from worker import bind
import packet8


class Gates(unittest.TestCase):
    def test_missing_or_changed_input(self):
        with tempfile.TemporaryDirectory() as root:
            def invoke():
                run=subprocess.run([sys.executable,'-B','series8.py',root,'298','baseline'],
                                   capture_output=True,check=False)
                self.assertEqual(run.returncode,3)
                self.assertEqual(json.loads(run.stdout)['status'],'BLOCKED')
                self.assertFalse((Path(root)/'298-baseline').exists())
            invoke()
            (Path(root)/(NAMES['298']+'.mp4')).write_bytes(b'wrong')
            invoke()

    def test_ledger_and_slot_limit(self):
        with patch.object(packet8,'PIN','0'*64), self.assertRaisesRegex(ValueError,'ledger'):
            with packet8.compact(2):
                self.fail()
        with self.assertRaisesRegex(ValueError,'budget'):
            with packet8.compact(3):
                self.fail()

    def test_reversed_completion(self):
        bind()
        import d1_pairs,measurements,windows
        src,_=media(Path(os.environ['P']),'control')
        args=SimpleNamespace(media=src,runtime=measurements.tree(),arm='joint')
        def run(ctx):
            with patch.object(d1_pairs,'activate',lambda mode:ctx):
                return d1_pairs.run(args)
        reference=run(windows.ordered(1))
        original=windows.Results.run
        done=threading.Event()
        finish=[]
        def reversed_pair(queue,fn,records,raster):
            i=records[0]['source_frame']
            if i==0 and not done.wait(20):
                raise TimeoutError('second window did not finish')
            result=original(queue,fn,records,raster)
            finish.append(i)
            done.set()
            return result
        with patch.object(windows.Results,'run',reversed_pair):
            observed=run(packet8.compact(2))
        self.assertEqual(finish,[17,0,34])
        self.assertEqual(reference['checks'],observed['checks'])
        self.assertEqual(observed['d1']['results']['ready_peak'],2)


if __name__=='__main__':
    unittest.main()
