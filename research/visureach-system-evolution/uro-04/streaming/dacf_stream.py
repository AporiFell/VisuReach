"""Exact DACF adjacent-pair producer: constant working raster state, append-only receipts.

No D1–D6 or relations are claimed here. Keep receipt/numeric metadata separate
from pixels. Stock planner can replay the edge spool (it still retains O(N)
metadata). No cross-task pixel reuse.
"""
from hashlib import file_digest,sha256
from itertools import zip_longest
import json
from pathlib import Path

import cv2
import numpy as np

def wire(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def digest(path):
    with Path(path).open('rb') as f: return file_digest(f,'sha256').hexdigest()

def signature(path):
    st=Path(path).stat()
    return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns

def threshold():
    from p1.core import Parameters
    return Parameters().pixel_change

def measure(a,b,prev,current,cut):
    # Match EW 323df669 exactly: expressions, split order and float32 rounding.
    diff=cv2.absdiff(a,b).astype(np.float32)/255.0
    tiles=[float(np.mean(tile)) for strip in np.array_split(diff,4) for tile in np.array_split(strip,6,axis=1)]
    raw=float(diff.mean())
    cues=[]
    if raw>=0.065: cues.append('global_raw_contrast')
    if max(tiles)>=cut: cues.append('local_tile_contrast')
    return dict(source_indices=[prev['frame'],current['frame']],pts=[prev['pts'],current['pts']],
                raw_mad=raw,tile_mad=tiles,cues=cues)

def scan(rows,rasters,shape,folder,*,clock_attestation=False):
    """Return bounded-pixel stage metrics and replayable receipt paths.

    If clock_attestation, each raster item is (decoded_pts,immutable BGR); else
    caller vouches for the native exact order stream (separate mode for Q6).
    The memory metric is live pixel payload owned by this loop, not RSS; OpenCV,
    Python, subprocess, pipe, and metadata can require additional resources.
    """
    folder=Path(folder)
    frames=folder/'frames.jsonl'; edges=folder/'edges.jsonl'
    count=0
    bytes_bgr=shape[0]*shape[1]*3
    gray_bytes=shape[0]*shape[1]
    peak=0
    sums=[sha256(),sha256()]
    historical=sha256()
    sentinel=object()
    previous=prev=None
    cut=threshold()
    with frames.open('xb') as fr,edges.open('xb') as ed:
        for row,item in zip_longest(rows,rasters,fillvalue=sentinel):
            if row is sentinel or item is sentinel:
                raise ValueError('source clock/raster length mismatch')
            if clock_attestation:
                pos,img=item
                if pos!=row['pts']: raise ValueError('decoder output PTS differs from source clock')
            else: img=item
            if img.shape!=(shape[1],shape[0],3) or img.dtype!=np.uint8:
                raise ValueError('pixel recipe changed')
            if row['frame']!=count or (prev is not None and row['pts']<=prev['pts']):
                raise ValueError('non-contiguous address or non-monotonic PTS')
            gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
            out=wire(row)+b'\n';sums[0].update(out);fr.write(out)
            if previous is not None:
                out=wire(measure(previous,gray,prev,row,cut))+b'\n'
                sums[1].update(out);historical.update(out[:-1]);ed.write(out)
            # A conservative payload bound during adjacent math: BGR, two
            # grayscale planes, absdiff uint8 and up to two float32 diff buffers.
            peak=max(peak,bytes_bgr+(11 if previous is not None else 1)*gray_bytes)
            previous,prev=gray,dict(row)
            count+=1
            # No previous view into an FFmpeg/raw BGR buffer remains live.
            del img,item
    if count<1: raise ValueError('empty source')
    return dict(raster_count=count,edges=count-1,analysis_size=list(shape),frame_sha256=sums[0].hexdigest(),
                edge_sha256=sums[1].hexdigest(),edges_canonical_concat_sha256=historical.hexdigest(),max_window_frames=2,owned_payload_bound_bytes=peak,
                retained_pixel_cache_bytes=0,retained_pixel_spool_bytes=0,
                receipt_spool_bytes=frames.stat().st_size+edges.stat().st_size,
                cue_thresholds={'global_raw_mad':0.065,'max_tile_mad':cut})

class Edges:
    """Replayable metadata iterator for the exact pinned stock gap planner."""
    def __init__(self,path): self.path=Path(path)
    def __iter__(self):
        with self.path.open('rb') as f:
            for line in f: yield json.loads(line)

def write_equivalent_scan(path,spool,metrics,seconds):
    """Write the complete stock shape without rebuilding both O(N) arrays."""
    with Path(path).open('x',encoding='utf-8') as out:
        head={k:metrics[k] for k in ('raster_count','analysis_size','cue_thresholds')}
        out.write(json.dumps(head,ensure_ascii=False,allow_nan=False)[:-1]+', "seconds": '+str(seconds))
        for key in ('frames','edges'):
            out.write(', "'+key+'": [')
            with (Path(spool)/(key+'.jsonl')).open(encoding='utf-8') as f:
                for i,line in enumerate(f): out.write((',' if i else '')+line.rstrip('\n'))
            out.write(']')
        out.write('}')
