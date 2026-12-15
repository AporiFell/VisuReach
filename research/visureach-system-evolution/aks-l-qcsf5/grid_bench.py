"""Physical codec/sampling control on the pinned Q3 photo timeline only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import subprocess
import time

from sampling import equal, gaps, plan

HERE = Path(__file__).resolve().parent
Q3 = HERE.parent / "aks-l-qcsf3" / "raw" / "controlled256.json"
Q2 = HERE.parent / "aks-l-qcsf2" / "bench" / "overlap.json"
LEVELS = (16,17,32)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def child_cpu():
    p = resource.getrusage(resource.RUSAGE_CHILDREN)
    return p.ru_utime + p.ru_stime


def clock(video):
    raw = json.loads(subprocess.check_output(
        ["ffprobe", "-v","error","-protocol_whitelist","file","-select_streams","v:0",
         "-show_streams","-show_frames","-show_entries",
         "stream=index,time_base,width,height:frame=best_effort_timestamp",
         "-of","json",video]))
    stream, = raw["streams"]
    tb = tuple(map(int,stream["time_base"].split("/")))
    return stream["index"],tb,tuple((i,int(x["best_effort_timestamp"])) for i,x in enumerate(raw["frames"]))


def decode(video, support):
    """One actual FFmpeg invocation, batched selection, then fixed RGB thumbnail.

    showinfo counts presentation frames seen before selection including read-ahead,
    not internal codec work. Fixed thumbnails do not replace original evidence.
    """
    if not support:
        return {}, {"worker_starts":0,"presented_to_filter":0,"returned_rgb_bytes":0,
                    "cpu_s":0,"wall_s":0,"visual_model_encodings":None}
    ids = sorted(dict(support))
    size = 32*18*3
    expr = "+".join(f"eq(n\\,{i})" for i in ids)
    begin = time.perf_counter()
    cpu0 = child_cpu()
    ps = subprocess.run(["ffmpeg","-nostdin","-v","info","-threads","1","-filter_threads","1",
                         "-protocol_whitelist","file","-i",video,"-map","0:v:0",
                         "-an","-sn","-dn","-vf",f"showinfo,select={expr},scale=32:18:flags=area",
                         "-frames:v",str(len(ids)),"-fps_mode","passthrough","-pix_fmt","rgb24",
                         "-f","rawvideo","-"],capture_output=True,check=True)
    elapsed = time.perf_counter()-begin
    dr = child_cpu()-cpu0
    frames = len(re.findall(rb"Parsed_showinfo.*?\bn:\s*\d+\s+pts:", ps.stderr))
    require(frames>=max(ids)+1 and len(ps.stdout)==size*len(ids),"unexpected decoder accounting")
    out = {i:ps.stdout[j*size:(j+1)*size] for j,i in enumerate(ids)}
    return out, dict(worker_starts=1,presented_to_filter=frames,returned_rgb_bytes=len(ps.stdout),
                     cpu_s=round(dr,6),wall_s=round(elapsed,6),visual_model_encodings=None)


def positive_focus(frames, coarse, span):
    # Actual RGB changes on the shared coarse support. Labels are NOT inputs.
    transitions = [(sum(abs(x-y) for x,y in zip(frames[i],frames[j])),p,q)
                   for (i,p),(j,q) in zip(coarse,coarse[1:])]
    return tuple((p,min(q+1,span[1])) for _,p,q in sorted(transitions,key=lambda x:(-x[0],x[1]))[:2])


def score(support, labels, pts, tb):
    short = [(i,a,b) for i,(_,a,b,*_) in enumerate(labels)
             if (pts[b-1]-pts[a])*tb[0] <= 2*tb[1]]
    hit = [i for i,a,b in short if any(a<=j<b for j,_ in support)]
    return dict(short_brackets=len(short),hit=hit,
                all_hits=sum(any(a<=j<b for j,_ in support) for _,a,b,*_ in labels))


def archived():
    rec=json.loads(Q2.read_bytes())
    a,b,c=[set(map(tuple,x["support"])) for x in rec["calls"][:3]]
    span=rec["span"]; tb=rec["time_base"]
    expect=[float(max(gaps(tuple(sorted(x)),span,tb))) for x in (a,b,c)]
    nested_options=[max(gaps(tuple(sorted(a|{p})),span,tb)) for p in c-a]
    return dict(intersection_16_17=len(a&b),strict_unique=len(a|b|c),nested_unique=len(a|c),
                strict_gap_seconds=expect,nested_middle_gap_seconds=sorted({float(x) for x in nested_options}))


def run(video, repeats):
    frozen = json.loads(Q3.read_bytes())
    req = frozen["request"]
    require(sha(video)==req["sha256"],"only the exact pinned synthetic source is allowed")
    idx,tb,points = clock(video)
    require((idx,list(tb))==(req["stream"],req["time_base"]),"different stream or clock")
    require(all(points[i]==(i,p) for i,p,*_ in frozen["measured"]),
            "live decoder clock differs from pinned support")
    span=tuple(req["span"])
    coarse=equal(points,span,LEVELS[0])
    coarse_rgb,focus_run=decode(video,coarse)
    focus=positive_focus(coarse_rgb,coarse,span)
    metrics={}
    for method in ("equal","nested","incremental","focused"):
        rounds=plan(method,points,span,LEVELS,focus=focus)
        sequences={}
        digests={}
        for rep in range(repeats):
            for reuse in ([False,True] if rep%2==0 else [True,False]):
                cache={}
                used=set()
                rec=[]
                for support in rounds:
                    new=tuple(x for x in support if not (reuse and x[0] in cache))
                    observed,stats=decode(video,new)
                    if reuse:
                        cache.update(observed)
                        observed = {i:cache[i] for i,_ in support}
                    diag=hashlib.sha256(b"".join(observed[i] for i,_ in support)).hexdigest()
                    rec.append(stats|dict(slots=len(support),cache_hits=len(support)-len(new),
                        prior_overlap=len(set(support)&used), digest=diag))
                    used.update(support)
                digests[reuse]=tuple(x["digest"] for x in rec)
                sequences[f"rep{rep}/"+("keep" if reuse else "discard")]=rec
            require(digests[True]==digests[False],"cold and reused pixels differ")
        arr=dict(rounds=[dict(gap_seconds=float(max(gaps(x,span,tb))),addresses=x,
                               **score(x,frozen["labels"],dict(points),tb)) for x in rounds],
                 unique_addresses=len(set().union(*map(set,rounds))),trials=sequences)
        metrics[method]=arr
    require(sha(video)==req["sha256"],"source changed during benchmark")
    return dict(source=req["sha256"],stream=idx,time_base=tb,span=span,focus=focus,
                focus_setup=focus_run,limits="positive thumbnail-change proxy, not EvidenWeft AMR or semantic inference; model counters absent",
                archived_16_17_32=archived(),methods=metrics)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("video",type=Path)
    cli.add_argument("--repeats",type=int,default=2)
    args=cli.parse_args()
    require(1<=args.repeats<=8 and args.video.is_file(),"invalid arguments")
    print(json.dumps(run(args.video.resolve(),args.repeats),indent=2))
