"""Exercise the real relation page store above RAM, without claiming relation work."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory,TemporaryFile
import hashlib,json,os,shutil,subprocess,sys,time,resource
from threading import Thread,Event
import psutil

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'relations'))
from paged import Pages
from scale import clip,pipes,metadata
from dacf_stream import signature,digest

def counters():
    return {k:int(v) for k,v in (line.split(':') for line in Path('/proc/self/io').read_text().splitlines())}

def cpu():
    a,b=[resource.getrusage(x) for x in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN)]
    return a.ru_utime+a.ru_stime+b.ru_utime+b.ru_stime

def tracked(directory,minutes):
    end=Event()
    own=psutil.Process()
    meter={'sampled_tree_peak_rss_bytes':0,'samples':0}
    def track():
        while not end.is_set():
            rss=0
            for p in [own,*own.children(recursive=True)]:
                try: rss+=p.memory_info().rss
                except (psutil.NoSuchProcess,psutil.AccessDenied): pass
            meter['sampled_tree_peak_rss_bytes']=max(meter['sampled_tree_peak_rss_bytes'],rss)
            meter['samples']+=1
            end.wait(.025)
    job=Thread(target=track,daemon=True);job.start()
    try:
        result=run(directory,minutes)
    finally:
        end.set();job.join()
    return result|meter

def run(directory,minutes):
    n=25*60*minutes
    expect=320*180*4*n
    if shutil.disk_usage(directory).free<expect+(2<<30):
        raise RuntimeError('insufficient private storage for full exact spool')
    fs=subprocess.check_output(['stat','-fc','%T',directory],text=True).strip()
    if fs in {'tmpfs','ramfs'}:
        raise RuntimeError('capacity control requires non-RAM storage')
    t=time.monotonic()
    with TemporaryDirectory(dir=directory) as scratch:
        src=Path(scratch)/'full-timeline-generated.mp4'
        clip(src,minutes*60); s=metadata(src)
        prep=time.monotonic()-t;t=time.monotonic()
        start_io=counters();start_cpu=cpu(); src_bound=signature(src); media_sha=digest(src)
        stats={}
        with TemporaryFile(dir=scratch,buffering=0) as backing, pipes(src,s,(320,180)) as (clock,rasters,decoded_stats):
            pages=Pages(backing,8,stats,None)
            def original():
                for row,(pts,bgr) in zip(clock,rasters,strict=True):
                    if row['pts']!=pts: raise ValueError('decoder PTS differs')
                    yield bgr
            p1,p2,seen=pages.ingest(original(),(320,180),n)
            assert seen==decoded_stats['decoded']==n and stats['spool_bytes']==expect
            decode_wall=time.monotonic()-t;t=time.monotonic()
            # Exercise exact reads and all eight resident slots plus eviction.
            # Every original was spooled; sparse follow-up reads here are a store
            # validation, NOT a way to satisfy full relation supports by sampling.
            indices=list(range(17))+[i for i in range(500,n,499)]+list(range(n-16,n))
            h=hashlib.sha256()
            for i in indices:
                h.update(p1[i].tobytes());h.update(p2[i].tobytes())
            for i in indices[-4:]: h.update(p1[i].tobytes())
            pages.save('point_checks_complete')
            assert len(pages.cache)==8 and stats['raw_cache_peak_bytes']==8*320*180*4
            assert stats['allocated_bytes']>=expect
            assert signature(src)==src_bound and digest(src)==media_sha
            pages.cache.clear()
            result=dict(status='complete',generated_minutes=minutes,store_only_not_relations=True,source_sha256=media_sha,
                        cache_stats=stats,point_reads=len(indices)*2+4,point_reads_sha=h.hexdigest(),accessed_ordinals=indices,
                        decode_store_wall_s=decode_wall,point_validation_wall_s=time.monotonic()-t,
                        generation_wall_s=prep,decode=decoded_stats,filesystem=fs)
        result['spool_closed']=backing.closed
        stats['closed']=backing.closed
        result['request_cpu_s']=cpu()-start_cpu
        result['io']={k:v-start_io[k] for k,v in counters().items()}
    result['temporary_directory_removed']=not Path(scratch).exists()
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--disk',type=Path,required=True);p.add_argument('--minutes',type=int,default=60)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    a.out.write_text(json.dumps(tracked(a.disk,a.minutes),indent=2)+'\n')
