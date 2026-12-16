"""Optional expanded C path. Not one of the four short comparison arms."""
from contextlib import contextmanager
from pathlib import Path
import sys,os
P=Path(__file__).resolve().parent
base=(P/"profile06.py").read_text()
old='''    import d1_fast
    return d1_fast.activate(os.environ.get("URO6_D1","off"))'''
if base.count(old)!=1:raise ValueError("runner anchor")
new='''    return expanded()'''
base=base.replace(old,new)

@contextmanager
def expanded():
    sys.path.insert(0,str(P.parent/"a"))
    from common_a import compute
    from d1_ordered import activate
    from unittest.mock import patch
    with compute(), activate("joint") as stats:
        import cv2
        import evidenweft_runtime as ew
        native=ew.index_full_source
        def serial_cv_in_each_worker(*args,**kwargs):
            previous=cv2.getNumThreads()
            cv2.setNumThreads(1)
            try:
                return native(*args,**kwargs)
            finally:
                cv2.setNumThreads(previous)
        with patch.object(ew,"index_full_source",serial_cv_in_each_worker):
            yield stats

if __name__=="__main__":
    os.environ["URO6_D1"]="ordered-2-plus-common"
    exec(compile(base,str(P/"profile06.py"),"exec"),globals())
