"""URO-06 runner: pin URO-05 and compare research-only adapters in fresh workers."""
from pathlib import Path
from hashlib import sha256
import sys, os

HERE=Path(__file__).resolve().parent
U6=Path(os.environ.get("URO6_HOME", HERE.parent)).resolve()
RESEARCH=Path(os.environ.get("URO5_RESEARCH",str(U6.parent))).resolve()
PIN="d2c5ea5dd8c3bea6fffd57eac41c2973c4bf6022e9b886e8d6a678e463bcae0b"
prior=RESEARCH/"uro-05/diagnostics/profile_request.py"
raw=prior.read_bytes()
if sha256(raw).hexdigest()!=PIN: raise ValueError("wrong published URO-05 profiler")
s=raw.decode()
def replace(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected source anchor")
    s=s.replace(a,b)

def disk_sample(w,pids):
    logical=allocated=0
    visited=set()
    def add(stat):
        nonlocal logical,allocated
        import stat as sm
        key=stat.st_dev,stat.st_ino
        if key not in visited and sm.S_ISREG(stat.st_mode):
            logical+=stat.st_size;allocated+=stat.st_blocks*512;visited.add(key)
    for base,dirs,files in os.walk(w,followlinks=False):
        for name in files:
            try:add((Path(base)/name).lstat())
            except OSError: pass
    for pid in pids:
        fd=Path(f"/proc/{pid}/fd")
        try:entries=list(fd.iterdir())
        except OSError:continue
        for p in entries:
            try:
                link=os.readlink(p)
                if link.startswith(str(w)+"/") and link.endswith(" (deleted)"):
                    add(p.stat())
            except OSError: pass
    return dict(logical=logical,allocated=allocated,files=len(visited))

def arm(variant):
    import importlib
    mods={"A":("a","optimized_a"),"B":("b","hybrid"),"C":("c","streaming")}
    if variant=="joint":
        return importlib.import_module("lifecycle").activate()
    folder,name=mods[variant]
    sys.path.insert(0,str(U6/folder))
    return importlib.import_module(name).activate()

def fast():
    import d1_fast
    return d1_fast.activate(os.environ.get("URO6_D1","off"))

replace('str(RESEARCH/"uro-04/relations"),str(RESEARCH/"long-video/full"),str(HERE.parent/"agent")',
        'str(RESEARCH/"uro-04/relations"),str(RESEARCH/"long-video/full"),str(RESEARCH/"uro-05/agent"),str(RESEARCH/"uro-05/diagnostics")')
replace('variant in ("stream","joint")','variant in ("stream","joint","A","B","C")')
# Both occurrences of the state gate must be extended.
assert s.count('variant in ("state","joint")')==3
s=s.replace('variant in ("state","joint")','variant in ("state","joint","A","B","C")')
replace('            from lifecycle import activate\n            pipeline=stack.enter_context(activate())',
        '            pipeline=stack.enter_context(arm("joint" if variant=="state" else variant))')
replace('        chain.integrated=exe',
        '        experiment=stack.enter_context(fast())\n        chain.integrated=exe')
replace('        out["worker_rusage"]=diff(t)','        out["worker_rusage"]=diff(t)\n        out["d1"]=experiment')
replace('pss_period_s=.75,','pss_period_s=2.,')
replace('if full: next_pss=now+0.75','if full: next_pss=now+2.')
replace('FFREPORT="",URO5_RESEARCH=str(RESEARCH),PYTHONHASHSEED="0"','FFREPORT="",URO5_RESEARCH=str(RESEARCH),URO4_SPILL_ROOT=folder,PYTHONHASHSEED="0"')
replace('cause=None; stages={}; total={}; pid_max={}; next_pss=0.; samples=0',
'''cause=None; stages={}; total={}; pid_max={}; next_pss=0.; samples=0
        disks={}; next_disk=0.; pressure_start=system_pressure(); reaped_cpu_start=psutil.cpu_times()''')
replace('                samples+=1\n',
'''                samples+=1
                if now>=next_disk:
                    next_disk=now+2.
                    d=disk_sample(w,(x["pid"] for x in procs))
                    if not disks.get(tag) or d["allocated"]>disks[tag]["allocated"]:
                        disks[tag]=d
''')
replace('peaks=total,phase_peaks=stages,pid_max=list(pid_max.values()),profile=optional_json(w/"profile.json"),',
'''peaks=total,phase_peaks=stages,pid_max=list(pid_max.values()),profile=optional_json(w/"profile.json"),
                    disk_peaks=disks,system_io_pressure_start=pressure_start,system_io_pressure_end=system_pressure(),
                    system_iowait_delta=psutil.cpu_times().iowait-reaped_cpu_start.iowait,
                    task_iowait="unavailable: process block-delay not measured; host pressure separate",
                    d1_mode=os.environ.get("URO6_D1","off"),native_api_timers=os.environ.get("URO5_NATIVE_CALL_TIMERS","unset"),''')
replace('choices=["profile","stream","state","joint"]','choices=["profile","stream","state","joint","A","B","C"]')
def system_pressure():
    try:return Path("/proc/pressure/io").read_text().strip()
    except OSError:return None

# Keep __file__ as this runner, so subprocesses re-enter here.
exec(compile(s,str(prior),"exec"),globals())
