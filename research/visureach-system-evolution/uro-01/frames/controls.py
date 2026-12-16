"""Direct index + relations without DACF. Includes fail-closed Q6 gates."""
import json
from pathlib import Path
import tempfile
from bench import Checkpoint, ask, STOP, Traversal, moving, source_digest, require, Limits, os
from process_meter import wire
from hashlib import sha256

def case(path, mode, grant=None, budget=None, authorize=None):
    grant = grant or dict(task_id='pair',scope='whole:stream0:v1',source=source_digest(path))
    with Checkpoint(path,grant,allowed_root=path.parent,enable=('full','relations'),
                    observer=False,ew_root=os.environ['Q5_EW'],authorize=authorize) as cp:
        t = Traversal(cp,mode)
        result = t.run([dict(calls=ask('full',2)['calls'] + ask('relations',2)['calls']), STOP],
                       limits=budget or Limits())
        if budget is not None:
            require(result['reason']=='invalid_discovery_reservation' and not t.counts, 'budget')
            return
        if authorize is not None:
            require(result['status']=='BLOCKED' and result['view'] is None, 'authorization')
            return
        history = result['view']['history']
        require(not any(h['error'] for h in history)
                and cp.metrics['evolution_records']==28 and cp.metrics['full_frames']==17
                and cp.metrics['relation_frames']==17 and not cp.metrics['dacf_frames'], 'pair')
        require(t.counts['analysis_decoders']==(1 if mode=='split' else 2), 'passes')
        return [sha256(wire([h['result'] for h in history])).hexdigest(),
                sha256(cp.artifact('c2','routes.json')).hexdigest(),
                {k:v.hexdigest() for k,v in t.hashes.items()}]

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        path = moving(Path(tmp)/'motion.mkv')
        expected = case(path, 'stock')
        for mode in ('share','split'):
            require(case(path,mode)==expected, 'direct pair drift')
        case(path,'split',budget=Limits(samples=1))
        case(path,'split',authorize=lambda req: req.get('algorithm')!='relations')
        try:
            case(path,'split',grant=dict(task_id='pair',scope='whole:stream0:v1',source='0'*64))
        except ValueError as e:
            require('source pin' in str(e),'wrong check')
        else:
            raise AssertionError('invalid source accepted')
        print(json.dumps(dict(direct_pair='PASS',digest=expected,finite_budget='refused',
                              denied_relation='blocked',wrong_revision='refused'),indent=2))
