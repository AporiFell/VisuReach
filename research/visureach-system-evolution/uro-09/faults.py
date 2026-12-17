"""Force front-window budget refusals and document bounded worker reclamation."""
import json,psutil,sys,tempfile,threading
from pathlib import Path
from run9 import bind,compact_slots

def verify(src):
    from measurements import tree
    import evidenweft_runtime as indexing
    for fault in (dict(rgb_limit=1,result_limit=128<<20),dict(rgb_limit=128<<20,result_limit=4*64)):
        with tempfile.TemporaryDirectory() as d,compact_slots(4,**fault) as stats:
            try:
                indexing.index_full_source(src,d,runtime_root=tree())
            except MemoryError as exc:
                q=stats['results']
                assert q['joined']==1 and not q['ready'] and not q['active'] and not q['bytes']
                assert not (Path(d)/'manifest.json').exists()
                assert not psutil.Process().children()
                assert not any(t.name.startswith('ThreadPoolExecutor')for t in threading.enumerate())
                yield dict(fault=fault,error=str(exc),queue=dict(q),published=False)
            else:raise ValueError('expected strict refusal')

if __name__=='__main__':
    bind()
    print(json.dumps(list(verify(Path(sys.argv[1]))),indent=2))
