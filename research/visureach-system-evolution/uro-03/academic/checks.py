"""Manifest and parser controls; never substitutes mock receipts for benchmarks."""
import json
from pathlib import Path
import tempfile
import unittest

from cohort import freeze, verified_relative
from videomme_sample import COUNTS, MEDIA_CAP, REV

ROOT=Path(__file__).resolve().parent
class Controls(unittest.TestCase):
    def test_frozen_sample(self):
        row=json.loads((ROOT/'videomme_sample.json').read_text())
        self.assertEqual(row['revision'],REV)
        self.assertEqual((row['full_videos'],row['full_questions']), (900,2700))
        ids=[s['video_id'] for s in row['selection']]
        questions=[q for s in row['selection'] for q in s['questions']]
        self.assertEqual((len(ids),len(set(ids)),len(questions),len(set(questions))),(20,20,60,60))
        for name,n in COUNTS.items():
            self.assertEqual(sum(s['duration']==name for s in row['selection']),n)
        self.assertTrue(all(s['bytes']<=MEDIA_CAP for s in row['selection']))

    def test_freeze_by_video_not_row(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'lvb_val.json'
            rows=[dict(video_id=f'video{i}',id=f'id{i}-{j}', question='private', answer=4)
                  for i in range(24) for j in (1,2)]
            p.write_text(json.dumps(rows)); a=freeze('LongVideoBench',p,{'video1','video2'})
            p.write_text(json.dumps(list(reversed(rows)))); b=freeze('LongVideoBench',p,{'video1','video2'})
            self.assertEqual(a['selection'],b['selection'])
            self.assertEqual((a['sample_videos'],a['sample_questions']),(20,40))
            self.assertNotIn('private',json.dumps(a))

    def test_media_path_trust(self):
        self.assertEqual(verified_relative('4_count/controlled.mp4'),'4_count/controlled.mp4')
        for bad in ('/a','../a','a/../../b','a\\b'):
            with self.assertRaises(ValueError): verified_relative(bad)

if __name__=='__main__':
    unittest.main()
