"""Opt-in, pinned native all-real-PTS D1–D6 handoff; never applies to MCP proof."""
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import inspect
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

EW_INDEX="d88ea3eab37c8a7c419eba559ed52accb59304cdb46bdea9db765405ae796fac"
SCAN="1864928d85a6a666bea638fcbc3d8d6afcf566f5935d6e1f810fec32ca6318c8"
NOM="febebfe01d6082a27ddd79210088635372a093fa81117fad0add328af1c4c78d"

def verify(fn,pin):
    if sha256(Path(inspect.getfile(fn)).read_bytes()).hexdigest()!=pin:
        raise ValueError("unreviewed D1 implementation")

def change(src,old,new):
    if src.count(old)!=1: raise ValueError("ambiguous native D1 anchor")
    return src.replace(old,new)

def construct(fn,s,env):
    ns=dict(fn.__globals__,**env)
    exec(compile(s,inspect.getfile(fn),"exec"),ns)
    return ns[fn.__name__]

def scan_factory(original,statistics):
    verify(original,SCAN)
    src=inspect.getsource(original)
    src=change(src,'                    local = []','                    local = []\n                    raster = {}')
    start=src.index('                        temporary = root / f"{i}.pending.png"')
    end=src.index('                    rows = {name:',start)
    src=src[:start]+"""                        raster[i] = pixels
                        local.append(original | {"image": str(path)})
                    stat["window_rgb_bytes_peak"] = max(stat["window_rgb_bytes_peak"],len(raster)*size)
                    stat["png_roundtrip_reads_elided"] += len(raster)
                    channels, _, _ = nominate(prepare(local,raster,width,height), source, disabled=disabled)
"""+src[end:]
    src=change(src,'                    for row in window:\n',
        '''                    for i in sorted(wanted):
                        temporary = root / f"{i}.pending.png"
                        Image.frombytes("RGB", (width, height), raster[i]).save(temporary)
                        os.replace(temporary, root / f"{i}.png")
                    stat["checkpoint_pngs_written"] += len(wanted)
                    stat["checkpoint_png_writes_elided"] += len(raster)-len(wanted)
                    raster.clear()
                    for row in window:
''')
    def prepare(rows,raster,w,h):
        import cv2
        import numpy as np
        from p1.core import quality
        result=[]
        for row in rows:
            rgb=np.frombuffer(raster[row["source_frame"]],np.uint8).reshape(h,w,3)
            # cv2.imread of original lossless 8-bit RGB PNG yields identical BGR.
            bgr=cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR)
            gray=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)
            result.append(row|{"rgb":bgr,"gray":gray}|quality(gray))
        return result
    # Do not capture stale describe/nominate: EW installs measured functions
    # inside index_full_source before scan() enters.
    def scan(*a,**kw):
        return construct(original,src,dict(stat=statistics,prepare=prepare))(*a,**kw)
    return scan

def foreground_factory(original,stats):
    verify(original,NOM)
    src=change(inspect.getsource(original),
        'bg=np.median(np.stack([im for im,_ in warps]),axis=0)',
        'bg=median_private([im for im,_ in warps])')
    def median_private(images):
        import numpy as np
        sample=np.stack(images)
        stats["median_private_workspace_calls"]+=1
        stats["median_private_workspace_peak"]=max(stats["median_private_workspace_peak"],sample.nbytes)
        # It is a new private allocation. NumPy's same axis/dtype median may
        # partition it in place; no producer, sibling algorithm or proof sees it.
        return np.median(sample,axis=0,overwrite_input=True)
    return construct(original,src,dict(median_private=median_private))

@contextmanager
def activate(mode):
    stat=Counter()
    if mode=="off":
        yield stat;return
    if mode not in ("rgb","median","joint"):
        raise ValueError("unknown D1 lane")
    ew_root=Path(os.environ["Q5_EW"]).resolve()
    sys.path.insert(0,str(ew_root))
    import evidenweft_runtime as ew
    from evidenweft_runtime import indexing as ix
    old=ew.index_full_source
    verify(old,EW_INDEX)
    if old is not ix.index_full_source:raise ValueError("unexpected EW binding")
    def fast(*a,**kw):
        if kw.get("fps_mode","all_real_pts")!="all_real_pts":
            raise ValueError("unreviewed sampling")
        rt=ix.resolve_visureach_runtime(kw.get("runtime_root"))
        ix._attach_runtime_paths(rt)
        import resumable
        from if16_research import nominate as nom
        verify(resumable.scan,SCAN)
        verify(nom.foreground,NOM)
        scan=scan_factory(resumable.scan,stat) if mode in ("rgb","joint") else resumable.scan
        fg=foreground_factory(nom.foreground,stat) if mode in ("median","joint") else nom.foreground
        t, c = time.monotonic(),time.process_time()
        with patch.object(resumable,"scan",scan),patch.object(nom,"foreground",fg):
            result=old(*a,**kw)
        stat["wall"]=time.monotonic()-t;stat["self_cpu"]=time.process_time()-c
        return result
    with patch.object(ew,"index_full_source",fast):
        yield stat
