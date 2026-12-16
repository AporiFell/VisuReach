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
