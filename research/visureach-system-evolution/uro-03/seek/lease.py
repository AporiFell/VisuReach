"""Trusted, explicit address planner; same FFprobe clock fields as the MCP consumer."""
from pathlib import Path
from hashlib import sha256
import json
import shutil
import subprocess
import sys
import time
from fractions import Fraction

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artifacts.contract import Identity, Scope, CacheKey, Store
from checkpoint import require, source_digest, stamp

FIELDS = ("stream=index,width,height,time_base:stream_side_data=rotation:"
          "frame=key_frame,pts,pts_time,duration_time,pkt_duration_time,width,height")
ARGS = ("-v","error","-protocol_whitelist","file","-select_streams","v","-show_frames",
        "-show_entries",FIELDS,"-of","json")


class Plan:
    """A predeclared address list in a single task, not a model-provided file."""
    def __init__(self, cp, addresses, cap):
        self.cp, self.addresses, self.cap = cp, tuple(addresses), cap
        self.store = None
        self.metrics = dict(probes=0)

    def active(self):
        cp = self.cp
        return cp.active and cp._valid(cp.grant) and stamp(self.probe)==self.version

    def __call__(self, req):
        cp = self.cp
        require(req["limit"] == len(self.addresses) and
                json.loads(req["query"]) == {"method":"predeclared"} and cp._valid(req)
                and source_digest(cp.path)==cp.grant["source"], "plan not authorized")
        if self.store is not None:
            require(self.active(), "expired task")
            self.metrics["repeated_plans"]=self.metrics.get("repeated_plans",0)+1
            return json.loads(self.snapshot)
        self.probe = Path(shutil.which("ffprobe")).resolve()
        self.version = stamp(self.probe)
        t = time.monotonic_ns()
        raw = subprocess.check_output([self.probe,*ARGS,cp.path], timeout=600)
        self.metrics.update(probes=1,probe_ns=time.monotonic_ns()-t,raw_bytes=len(raw))
        require(self.active() and source_digest(cp.path)==cp.grant["source"], "changed input")
        d = json.loads(raw)
        s, = d["streams"]
        frames = d["frames"]
        support = tuple((i,f["pts"]) for i,f in enumerate(frames))
        require(s["index"]==0 and not any(x.get("rotation") for x in s.get("side_data_list",[]))
                and Fraction(s["time_base"]) > 0 and frames and
                all(type(p) is int and abs(p) < 2**53 and (not i or p>frames[i-1]["pts"])
                    and (f["width"],f["height"])==(s["width"],s["height"])
                    for (i,p),f in zip(support,frames)), "unsupported clock or stream")
        require(len(set(self.addresses))==len(self.addresses) and
                all(type(i) is int and 0<=i<len(frames) for i in self.addresses), "invalid address")
        self.metrics.update(frames=len(frames),keys=sum(f["key_frame"] for f in frames),
                            raw_sha=sha256(raw).hexdigest())
        source=(cp.grant["source"],cp.identity,0,s["time_base"],s["width"],s["height"])
        self.scope=Scope(cp.grant["task_id"],cp.grant["scope"],source)
        self.key=CacheKey(Identity("complete-source-clock",source,support,
                                   (str(self.probe),self.version,ARGS)), "ffprobe-json-uro3-v1")
        self.store=Store(self.scope,self.cap,valid=self.active)
        cp.stack.callback(self.close)
        if cp.share:
            self.store.put(self.scope,self.key,(raw,),producer="declared-grid")
        result=dict(status="UNKNOWN",stream=0,time_base=s["time_base"],planned_only=True,
                    candidates=[dict(id=str(i),ordinal=i,pts=frames[i]["pts"],selected=True)
                                for i in self.addresses])
        self.snapshot=json.dumps(result)
        return result

    def close(self):
        self.store.close()
        self.key=self.scope=self.snapshot=None

    def transfer(self, folder, req):
        if self.store is None or not self.cp.share:
            return None
        with self.store.borrow(self.scope,self.key,consumer="native-clock-binding") as planes:
            if planes is None:
                return None
            raw, = planes
            require(self.cp._valid(req) and self.active() and
                    Path(shutil.which("ffmpeg")).resolve().with_name("ffprobe").resolve()==self.probe
                    and source_digest(self.cp.path)==self.cp.grant["source"], "stale handoff")
            out=folder/"exact-clock.json"
            with out.open("xb") as f:
                f.write(raw)
            require(self.cp._valid(req) and self.active(), "revoked handoff")
            return self.metrics["raw_sha"]
