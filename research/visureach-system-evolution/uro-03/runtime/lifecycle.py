"""URO-01, explicitly owned single-process CPU CLIP lifecycle. No service or global patch."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from threading import Lock
from time import perf_counter_ns as ns
import sys

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "aks-l-qcsf6"))
from checkpoint import Checkpoint, require
from adapters import SEMANTIC, params
import aks_clip
from aks_l import digest
from reuse.session import _ClipCPU, _assets


def timed(m, key, fn, *args):
    start = ns()
    try:
        return fn(*args)
    finally:
        m[key] += ns() - start


def libraries():
    import torch, decord, transformers, PIL
    from transformers import CLIPModel, CLIPProcessor
    identity = dict(model=aks_clip.MODEL, revision=aks_clip.REV, lock_sha256=digest(aks_clip.LOCK),
                    device="cpu", transformers=transformers.__version__, torch=torch.__version__,
                    decord=decord.__version__, pillow=PIL.__version__, dtype="float32")
    return CLIPModel, CLIPProcessor, identity


def seal(net):
    # Mutation tripwire for a trusted host, not a hostile-code sandbox or a byte digest.
    require(all(not m.training for m in net.modules()) and
            all(not p.requires_grad for p in net.parameters()), "not frozen")
    return tuple((id(t), t.data_ptr(), t._version, tuple(t.shape), t.dtype)
                 for t in (*net.parameters(), *net.buffers()))


class Lease(_ClipCPU):
    """Reuse unmodified Q2 text/vision paths with a task-local processor and metrics."""
    def __init__(self, bundle, metrics):
        self.model, processor, identity, self.version = bundle
        self.processor = timed(metrics, "processor_clone_ns", deepcopy, processor)
        self.identity = identity.copy()
        self.metrics = metrics

    def text(self, texts):
        if "first_text_call_ns" not in self.metrics:
            return timed(self.metrics, "first_text_call_ns", super().text, texts)
        return super().text(texts)

    def vision(self, rgb, stats):
        before = stats["vision_s"]
        vectors = super().vision(rgb, stats)
        self.metrics.setdefault("first_image_forward_ns", round(1e9*(stats["vision_s"]-before)))
        return vectors


class Pool:
    """One pinned model at most. Only one trusted serial request owns it at a time."""
    def __init__(self, weights, *, resident=False, overlap=False):
        self.weights = Path(weights).resolve(strict=True)
        self.resident, self.overlap = resident, overlap
        self.bundle = self.stamp = None
        self.lock = Lock()
        self.closed = False

    def close(self):
        require(self.lock.acquire(False), "pool busy")
        try:
            self.bundle = self.stamp = None
            self.closed = True
        finally:
            self.lock.release()

    def _bind(self, owner, m):
        root = owner.weights
        require(root == self.weights, "wrong bundle root")
        stamp = _assets(root)
        # Mandatory byte-level validation on EVERY fresh task, even when resident.
        if self.overlap and self.bundle is None:
            with ThreadPoolExecutor(max_workers=1) as ex:
                checked = ex.submit(timed, m, "verify_assets_ns", aks_clip.check_assets, root)
                libs = timed(m, "imports_ns", libraries)
                checked.result()  # gate before any model-file load
        else:
            timed(m, "verify_assets_ns", aks_clip.check_assets, root)
            if self.bundle is None:
                libs = timed(m, "imports_ns", libraries)
        require(_assets(root) == stamp, "asset revision changed")
        if self.bundle is not None:
            require(self.stamp == stamp and seal(self.bundle[0]) == self.bundle[3],
                    "resident changed")
            m["resident_hits"] += 1
        else:
            model_cls, proc_cls, identity = libs
            net = timed(m, "construct_ns", lambda: model_cls.from_pretrained(
                root, local_files_only=True, use_safetensors=False, weights_only=True
            ).eval().requires_grad_(False))
            template = timed(m, "processor_ns", lambda: proc_cls.from_pretrained(
                root, local_files_only=True, use_fast=False))
            self.bundle = net, template, identity, seal(net)
            self.stamp = stamp
            m["loads"] += 1
        lease = Lease(self.bundle, m)
        require(_assets(root) == stamp, "changed before lease")
        owner.model, owner.asset_id = lease, stamp


class ScopedCheckpoint(Checkpoint):
    """Add a lazy trusted binding to the existing Q6 entry. No worker-thread dispatch."""
    def __init__(self, *args, pool, **kw):
        super().__init__(*args, **kw)
        require(not self.parallel_safe and self.options["reuse"] and not self.replacements,
                "only default, serial, task-private adapter state supported")
        self.pool, self.timers = pool, Counter()

    def __enter__(self):
        p = self.pool
        require(not p.closed and p.lock.acquire(False), "closed or busy pool")
        try:
            require(not p.closed, "closed pool")
            return super().__enter__()
        except BaseException:
            p.lock.release()
            raise

    def _dispatch(self, req):
        name = req["algorithm"]
        if name in SEMANTIC and self.adapters.model is None:
            a = self.adapters
            require(name in self.selected and self._valid(req) and not a.closed, "denied")
            params(req, a.grid)
            a._guard()  # no source reads shared across trust boundaries
            timed(self.timers, "inclusive_bind_ns", self.pool._bind, a, self.timers)
            require(self._valid(req), "revoked")
        output = super()._dispatch(req)
        if name in SEMANTIC:
            lease = self.adapters.model
            require(lease and seal(lease.model) == lease.version, "model changed during scoring")
        return output

    def __exit__(self, *exc):
        p = self.pool
        try:
            super().__exit__(*exc)
            keep = (p.resident and exc[0] is None and not self.revoked
                    and not any(k.endswith("_errors") and v for k,v in self.metrics.items()))
            if not keep or (p.bundle is not None and
                            (p.stamp != _assets(p.weights) or p.bundle[3] != seal(p.bundle[0]))):
                p.bundle = p.stamp = None
        except BaseException:
            p.bundle = p.stamp = None
            raise
        finally:
            p.lock.release()


# URO-03 extension. Pool, Lease and ScopedCheckpoint above are imported
# unchanged from URO-01. Only the trusted driver sets numerical policy.
import json
import os
import platform
from importlib.metadata import version
import aks_l
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artifacts.contract import Identity, CacheKey, Scope, Store


def recipe(lease):
    import torch
    locked=json.loads((BASE / "aks-l-qcsf6/environment.lock.json").read_bytes())
    require(locked["python"]==platform.python_version() and
            all(os.environ.get(k)==v for k,v in locked["execution"].items()), "process recipe drift")
    pkgs=tuple((k,version(k)) for k in ("transformers","torch","tokenizers","Pillow","numpy","decord"))
    require(all(locked["python_packages"][k]==v for k,v in pkgs),"runtime version drift")
    require(lease.identity["revision"]==locked["clip"]["revision"] and
            lease.identity["lock_sha256"]==digest(locked["clip"]["files"]), "CLIP lock drift")
    require(torch.get_num_threads()==2 and torch.get_float32_matmul_precision()=="highest" and
            not torch.is_autocast_enabled("cpu") and torch.get_default_dtype()==torch.float32 and
            all(p.device.type=="cpu" and p.dtype==torch.float32 for p in lease.model.parameters()),
            "unsupported numeric recipe")
    return ("clip:q6:cpu:f32:normalize:slow-processor:aligned-8",pkgs,platform.machine(),
            torch.backends.cpu.get_cpu_capability(),torch.get_num_threads(),torch.get_num_interop_threads(),
            int(torch.backends.mkldnn.enabled),torch.get_float32_matmul_precision(),
            tuple(sorted((k,str(v)) for k,v in lease.identity.items())),tuple(sorted(locked["execution"].items())))


class Guarded(ScopedCheckpoint):
    """Use the Q5 LRU as single-call staging only; retain immutable ordered batches."""
    def __init__(self,*args,policy="strict",vector_cap=1<<20,**kwargs):
        super().__init__(*args,**kwargs)
        require(policy in {"strict","fast_exact","historical_unsafe"} and self.options["aligned"]
                and self.options["feature_bytes"]>=256*2048,"unsupported adapter or policy")
        self.policy,self.cap=policy,vector_cap
        self.store=self.bound=None
        self.batches=[]

    def _dispatch(self,req):
        name=req["algorithm"]
        if name not in SEMANTIC:
            return super()._dispatch(req)
        import numpy as np
        a=self.adapters
        with a.lock:
            require(name in self.selected and self._valid(req) and not a.closed,"denied")
            q,n=params(req,a.grid)
            a._guard()
            if a.model is None:
                timed(self.timers,"inclusive_bind_ns",self.pool._bind,a,self.timers)
            require(seal(a.model.model)==a.model.version and _assets(a.weights)==a.asset_id,
                    "model mutation before scoring")
            rc=recipe(a.model)
            t=a._clock()
            source=(t.sha256,a.identity,t.stream,t.time_base,t.size)
            if self.store is None:
                self.bound=rc
                self.scope=Scope(self.grant["task_id"],self.grant["scope"],source)
                self.store=Store(self.scope,self.cap,lambda:self.active and self._valid(self.grant))
            require(rc==self.bound and source==self.scope.source and self._valid(req),"execution drift")
            if self.policy=="historical_unsafe":
                return super()._dispatch(req)
            ids=q["points"] if "points" in q else aks_l.broad(t.pts,list(range(len(t.pts))),
                                                           t.pts[0],t.pts[-1]+a.duration,n)
            require(ids and ids[-1]<len(t.pts),"range")
            texts=tuple(dict.fromkeys(q.get("texts",[q.get("text")])))
            plans=[(a.text,texts,Identity("text",source,texts,rc+("raw,ordered,dedup,pad-longest",)))]
            for start in range(0,len(ids),8):
                group=tuple(ids[start:start+8])
                plans.append((a.features,group,Identity("vision",source,
                    tuple((i,t.pts[i]) for i in group),rc+("ffmpeg-copyts-rgb24/noautorotate/full-frame",))))
            a.text.clear()
            a.features.clear()
            try:
                from contextlib import ExitStack
                with ExitStack() as pins:
                    missing=[]
                    for cache,keys,ident in plans:
                        key=CacheKey(ident,"normalized:<f4:512:v1")
                        rows=(pins.enter_context(self.store.borrow(self.scope,key,consumer=name))
                              if self.policy=="fast_exact" else None)
                        self.batches.append(dict(kind=ident.kind,ordered=list(keys),hit=rows is not None,
                                                 consumer=name))
                        if rows is None:
                            missing.append((cache,keys,key))
                        else:
                            for k,b in zip(keys,rows,strict=True):
                                require(len(b)==2048,"feature size")
                                cache.put(k,np.frombuffer(b,dtype="<f4"),len(b),a.m)
                    require(self._valid(req),"revoked before scoring")
                    out=super()._dispatch(req)
                    require(out["support"]==ids and self._valid(req) and recipe(a.model)==rc,"drift")
                    if self.policy=="fast_exact":
                        for cache,keys,key in missing:
                            rows=tuple(cache.data[k][0].tobytes() for k in keys)
                            require(all(len(b)==2048 for b in rows),"feature size")
                            self.store.put(self.scope,key,rows,producer=name)
                    require(self._valid(req),"revoked before publication")
                    return out
            except BaseException:
                self.store.invalidate()
                raise
            finally:
                a.text.clear()
                a.features.clear()

    def __exit__(self,*exc):
        try:
            if self.store is not None:
                self.store.close()
                require(not self.store.pins and self.store.payload==0,"retained vectors")
        finally:
            super().__exit__(*exc)
