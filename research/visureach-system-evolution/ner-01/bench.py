"""NER-01 complete E subgraph synthetic controls (not full video requests)."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import platform
import random
import resource
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

import backends as b

ARMS = ("stock", "dict", "sql_mem", "sql_file", "native")
HERE = Path(__file__).resolve().parent


def payload(points, families):
    # Contended equal start PTS, above float64 exact-integer range, no PTS rescale.
    # Geometric fields deliberately retain null versus zero and same-support candidate peers.
    rng=random.Random(801)
    binding=(f"synthetic-E-{points}-{families}", "1", "video/0", (1,90000), "R3")
    clock0=2**53+7
    gaps=list(itertools.accumulate([0]+[rng.choice((1,2,4,11,19)) for _ in range(points)]))
    clock=[clock0+x for x in gaps]
    rows=[]
    states=("approaching","separating","direction_changed")
    for t in range(points):
        for k in range(families):
            x=k*18
            paths=[[[x+j,g*24],[x+j,g*24]] for g in range(2) for j in (0,5)]
            rows.append(dict(binding=binding,pts=clock[t:t+2], indices=[t,t+1], witnessed=(k%7!=6),
                root=f"root-{t}",key=f"key-{t}-{k}",state=states[(t+k//3)%3],
                reference=None,geometry={"relative_vector_after_xy":[0,0],
                  "image_relative_vector_after_xy":[0,0]},paths=[paths[:2],paths[2:]]))
    return rows


def hand():
    result=payload(4,1)
    def row(t, suffix, valid):
        x=dict(result[t], key=suffix)
        if not valid:
            x["paths"]=[[[[200+i,j],[200+i,j]] for i in (0,5)] for j in (0,24)]
        return x
    # Two compatible successful thirds, preceded by a failed geometric continuation.
    return [row(0,"left",True),row(1,"right",True),row(2,"failed",False),
            row(2,"first",True),row(2,"second",True),dict(row(3,"unknown",True), witnessed=False)]


def snapshot():
    def fetch(filename):
        return Path(filename).read_text().splitlines()
    return {**{k+"_kib":int(next(x.split()[1] for x in fetch("/proc/self/smaps_rollup")
                  if x.startswith(k+":"))) for k in ("Rss","Pss")},
            "rss_hwm_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            **{a:int(v) for a,v in (z.split(": ") for z in fetch("/proc/self/io"))}}


def json_bytes(r):
    return json.dumps(r,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()


def digest(r):
    return hashlib.sha256(json_bytes(r)).hexdigest()


def run(arm, args):
    # A new worker each run; child process creation is separately visible to parent.
    stock=b.load_ew(args.ew)
    adapted=b.link_e(stock)
    rows=hand() if args.steps==0 else payload(args.steps,args.width)
    before=snapshot()
    m=b.Measure()
    lib=None
    if arm=="native":
        lib=b.load_native(args.so)
        m.mark("ffi_library_load")
    with TemporaryDirectory() as tmp:
        if arm=="stock":
            out=stock(rows)
        else:
            mode=("sql" if arm.startswith("sql") else arm)
            mapping,detail=b.endpoints(rows,mode,db_name=str(Path(tmp)/"state.db")
                if arm=="sql_file" else ":memory:",native=lib,profile=m)
            out=adapted(rows,mapping)
        m.mark("E_evaluate")
        data=json_bytes(out)
        m.mark("output_JSON")
        after=snapshot()
    if arm=="stock":
        detail={}
    assert rows
    report=dict(arm=arm,steps=args.steps,width=args.width,rows=len(rows),workload=digest(rows),
                output=hashlib.sha256(data).hexdigest(),output_bytes=len(data),
                output_counts={k:(len(v) if isinstance(v,list) else v) for k,v in out.items()},
                phases=m.parts,mem_before={k:v for k,v in before.items() if k.endswith("_kib")},
                mem_after={k:v for k,v in after.items() if k.endswith("_kib")},
                io={k:after[k]-v for k,v in before.items() if not k.endswith("_kib")},
                **detail)
    return report


def checks(args):
    stock=b.load_ew(args.ew)
    adapted=b.link_e(stock)
    lib=b.load_native(args.so)
    rows=hand()
    reference=stock(rows)
    assert reference["unwitnessed_relations"]==1
    assert any(r["keys"]==["left","right"] for r in reference["chains"])
    assert [r["keys"][-1] for r in reference["extended"] if r["keys"][:2]==["left","right"]]==["first"]
    assert not any("unknown" in r["keys"] for r in reference["chains"]+reference["extended"])
    assert stock([])["join_attempts"]==0
    for mode in ("dict","sql","native"):
        for listed in (rows, list(reversed(rows)), []):
            mapping,_=b.endpoints(listed,mode,native=lib)
            assert digest(adapted(listed,mapping))==digest(stock(listed))
        foreign=dict(rows[-1],binding=(rows[-1]["binding"][0], "2", "video/1", (1,90000), "R3"))
        try:
            b.endpoints(rows+[foreign],mode,native=lib)
        except ValueError:
            pass
        else:
            raise AssertionError("cross-revision/stream reuse accepted")
        for bad,error,cap in ((rows, MemoryError,0),([dict(rows[0],pts=[True,4])],ValueError,10),
          ([dict(rows[0],pts=[0,2**63])],ValueError,10),([dict(rows[0],pts=[5,0])],ValueError,10)):
            try:
                b.endpoints(bad,mode,native=lib,cap=cap)
            except error:
                pass
            else:
                raise AssertionError("wrong boundary policy")
    i,j=rows.index(next(r for r in rows if r["key"]=="first")),rows.index(next(r for r in rows if r["key"]=="second"))
    rows[i],rows[j]=rows[j],rows[i]
    reference=stock(rows)
    assert [r["keys"][-1] for r in reference["extended"] if r["keys"][:2]==["left","right"]]==["second"]
    # No float math is moved. Check indistinguishable float64 endpoints remain integer-distinct.
    assert float(2**53)==float(2**53+1)
    gap=rows[0]["pts"][1]
    separate=[rows[0], dict(rows[1],pts=[gap+1,gap+3])]
    for mode in ("dict","sql","native"):
        idx,_=b.endpoints(separate,mode,native=lib)
        assert idx[gap]==[]
    print("PASS: pinned EW, exact PTS, empty/one-tick gap, order/first success, missing, failure and cap controls")


def matrix(args):
    import time
    results=[]
    for steps,width in ((0,1),(32,6),(128,8)):
        for order in (ARMS, tuple(reversed(ARMS))):
            oracle=None
            for arm in order:
                t=time.perf_counter_ns()
                p=subprocess.run([sys.executable,"-B",__file__,str(args.ew),str(args.so),
                 "--arm",arm,"--steps",str(steps),"--width",str(width)],capture_output=True,check=True)
                outcome=json.loads(p.stdout)
                outcome["whole_subprocess_wall_ns"]=time.perf_counter_ns()-t
                if oracle is None:
                    oracle=outcome["output"]
                assert oracle==outcome["output"]
                results.append(outcome)
    def version(exe):
        return subprocess.check_output([exe,"--version"],text=True).splitlines()[0]
    return dict(rows=results,host=dict(python=sys.version.split()[0],sqlite=sqlite3.sqlite_version,
        gxx=version("g++"),arch=platform.machine(), affinity=sorted(os.sched_getaffinity(0)),
        prot="2 runs per arm/size in forward and reverse order; public procedural E graphs only",
        sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
                 (HERE/"bench.py", HERE/"backends.py", HERE/"batch.cc")}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("ew",type=Path)
    p.add_argument("so",type=Path)
    p.add_argument("--arm",choices=ARMS)
    p.add_argument("--steps",type=int,default=32)
    p.add_argument("--width",type=int,default=6)
    p.add_argument("--checks",action="store_true")
    args=p.parse_args()
    if not __debug__ or not (0<=args.steps<=4096 and 1<=args.width<=16 and args.steps*args.width<=b.MAX_ROWS):
        raise ValueError("assertions and bounded controls required")
    if args.checks:
        checks(args)
    else:
        print(json.dumps(run(args.arm,args) if args.arm else matrix(args), indent=2))
