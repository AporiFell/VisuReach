import gzip
import hashlib
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import sys

from audit_stream import digest_path, scoped_digest

class Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path=Path(t.name)
        self.payload=b'{"\xe9\x9b\xaa":0} '*(1<<19)
        (self.path/"routes.json").write_bytes(self.payload)
        (self.path/"measurements.json.gz").write_bytes(gzip.compress(self.payload,mtime=0))

    def test_parity(self):
        for file in self.path.iterdir():
            raw,content,n=digest_path(file,file.suffix==".gz")
            self.assertEqual((raw["sha256"],raw["length"]), (hashlib.sha256(file.read_bytes()).hexdigest(),file.stat().st_size))
            self.assertEqual((content,n),(hashlib.sha256(self.payload).hexdigest(),len(self.payload)))

    def test_integrity_and_symlink(self):
        p=self.path/"measurements.json.gz"
        p.write_bytes(p.read_bytes()[:-5])
        with self.assertRaises(EOFError):digest_path(p,True)
        link=self.path/"link.json"
        link.symlink_to("routes.json")
        with self.assertRaises(OSError):digest_path(link,False)

    def test_operator_checks(self):
        def require(flag,label):
            if not flag:raise ValueError(label)
        grant=dict(source="still here")
        req=dict(algorithm="relations")
        answers=[True,True,True,True]
        cp=SimpleNamespace(active=True,grant=grant,path=self.path/"media",
                           measures=SimpleNamespace(artifacts={"c":(self.path,req)}),
                           _valid=lambda x:answers.pop(0))
        fake=SimpleNamespace(require=require,source_digest=lambda p:"still here")
        with patch.dict(sys.modules,checkpoint=fake):
            self.assertTrue(scoped_digest(cp,"c","routes.json")[0]["length"])
            answers[:]=[True,True,False]
            with self.assertRaisesRegex(ValueError,"revoked"):
                scoped_digest(cp,"c","routes.json")
            answers[:]=[True]
            with self.assertRaisesRegex(ValueError,"denied"):
                scoped_digest(cp,"c","../routes.json")
            cp.active=False
            with self.assertRaisesRegex(ValueError,"authorized"):
                scoped_digest(cp,"c","routes.json")

if __name__=="__main__":unittest.main()
