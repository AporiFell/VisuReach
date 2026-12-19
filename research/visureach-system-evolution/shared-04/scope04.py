"""Check scoped exclusion at the decision boundary and across real plugin calls."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from controls04 import fixture, job
from validate04 import PLUGIN


def contracts():
    paths = {'aks-l-qcsf':['test_contract'], 'aks-l-qcsf4':['test_engine'],
             'aks-l-qcsf5':['test_sampling','test_host']}
    package = PLUGIN.parent/'research/visureach-system-evolution'
    sys.path[:0] = [str(package/d) for d in paths]
    passed = {}
    for folder,names in paths.items():
        for name in names:
            file = Path(__file__).resolve().parents[1]/folder/(name+'.py')
            spec = importlib.util.spec_from_file_location(name,file)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            suite = unittest.defaultTestLoader.loadTestsFromModule(module)
            result = unittest.TextTestRunner().run(suite)
            assert result.wasSuccessful() and not result.skipped and result.testsRun
            passed[name]=result.testsRun
    for name in ('engine','host','aks_l','sampling'):
        assert Path(sys.modules[name].__file__).resolve().is_relative_to(package)
    return passed


def portable_catalogue(root):
    """Native catalogue includes the caller's input path. Check the full wire data first."""
    a,b = root/'first.mp4',root/'second.mp4'
    fixture(a,'libx264')
    b.write_bytes(a.read_bytes())
    raw,normalized = [],[]
    for path,profile in [(a,'D1'),(a,'F'),(b,'F')]:
        with job(root,profile) as c:
            v=c.open(path)
            reply=c.text('observe',operation='full',lo=v['first'],hi=v['last'],limit=64)
            assert not reply['next_offset'] and reply['total']==len(reply['data'])
            # JS re-serializes e.g. 1.0 as 1. Recompute the worker digest before that conversion.
            catalogue, = c.root.glob('visureach-*/catalogue/catalog.json')
            doc=json.loads(catalogue.read_bytes())
            assert list(doc)==list(dict(reply['data'])) and doc==dict(reply['data'])
            assert doc['source']['path']==str(path) and doc['source']['sha256']==v['video_sha256']
            wire=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
            assert sha256(wire).hexdigest()==reply['whole_result_sha256']
            raw.append(wire)
            # Replace only complete JSON strings exactly equal to the authorized absolute path.
            literal=json.dumps(str(path),ensure_ascii=False).encode()
            assert wire.count(literal) >= 1+len(doc['frames'])
            normalized.append(wire.replace(literal,b'"<authorized-source>"'))
    assert raw[0]==raw[1] and raw[1]!=raw[2]
    assert normalized[0]==normalized[1]==normalized[2]
    return dict(same_path_exact=True,relocated_equal_except_path=True,
                normalized_sha256=sha256(normalized[0]).hexdigest(),nominations=len(doc['frames']))


def boundaries(root):
    media = root/'source.mp4'
    fixture(media,'libx264')
    bad = root/'repeated.mkv'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=24:d=1',
                    '-vf','setpts=trunc(N/2)*2','-fps_mode','passthrough','-c:v','ffv1',bad],check=True)
    ticks = subprocess.check_output(['ffprobe','-v','error','-show_entries','frame=pts',
                                    '-of','csv=p=0',bad]).splitlines()
    assert len(ticks)>1 and len(set(ticks)) < len(ticks)
    with job(root,'F') as c:
        c.tool('video_open',path=str(bad),bad=True)
        c.tool('frame_addresses',ordinals=[1],bad=True)
        c.tool('video_open',path=str(c.root/'config.json'),bad=True)
        assert not list(c.root.glob('visureach-*'))
        v=c.open(media)
        pts=c.text('frame_addresses',ordinals=[60,72])['pts']
        params=dict(operation='R0',lo=pts[0],hi=pts[1])
        before=c.text('observe',**params,limit=2)
        form=dict(questions=[],excluded=[])
        cap=c.text('retrieve',form=form)
        excluded=c.text('retrieve',form=dict(form,excluded=list(cap['predicates'])))
        assert cap['matches']!=excluded['matches'] and not excluded['candidates']
        assert c.text('retrieve',form=form)==cap
        after=c.text('observe',**params,limit=1)
        page=c.text('observe',**params,offset=after['next_offset'],limit=1)
        assert before['data']==after['data']+page['data']
        assert all(a['whole_result_sha256']==before['whole_result_sha256'] and
                   a['accounting']['new']==0 for a in (page,after))
        c.tool('observation_goal',goal='Check the exact source pair after a local exclusion.')
        proof,ids=c.proof(pts,v)
        c.text('retrieve',form=dict(form,excluded=list(cap['predicates'])))
        assert c.text('claim_verify',evidence_ids=ids)['source_integrity']=='verified'
        c.tool('observe',operation='dacf',lo=pts[0],hi=pts[1],bad=True)
        c.tool('frame_addresses',ordinals=[1],bad=True)
        return dict(duplicate_pts_rejected=True,ungranted_path_rejected=True,
                    exclusion_is_local=True,independent_originals=len(proof['originals']),
                    pagination=True,partial_dacf_rejected=True)


if __name__=='__main__':
    with TemporaryDirectory() as tmp:
        print(json.dumps(dict(contracts=contracts(),plugin=boundaries(Path(tmp)),catalogue=portable_catalogue(Path(tmp)))))
