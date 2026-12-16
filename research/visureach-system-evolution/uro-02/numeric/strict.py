"""Opt-in Q6 experiment. No host, decoder, selector or grant bypass."""
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "aks-l-qcsf6"))
from checkpoint import Checkpoint
from adapters import SEMANTIC, aks_l, params


def chunks(ids):
    # Q5 semantic.Scorer.scores, aligned branch (locked revision only).
    for start in range(0, len(ids), 8):
        yield tuple(ids[start:start + 8])


class StrictCheckpoint(Checkpoint):
    """Match a fresh aligned *feature* cache per call, not packed or Q2-history."""
    def __init__(self, *args, cold_features=False, **kwargs):
        super().__init__(*args, **kwargs)
        if (not self.options["aligned"] or not self.options["reuse"] or
                self.parallel_safe or self.replacements):
            raise ValueError("requires serialized, unmodified aligned Q6 adapters")
        self.groups = {}
        self.text_batch = ()
        self.cold = cold_features

    def _reset(self, a):
        self.groups.clear()
        self.text_batch = ()
        a.features.clear()
        a.text.clear()

    def _prepare(self, a, req):
        q, n = params(req, a.grid)
        texts = tuple(dict.fromkeys(q.get("texts", [q.get("text")])))
        if self.cold or a.timeline is None:
            self._reset(a)
        if self.text_batch != texts or any(t not in a.text.data for t in texts):
            a.text.clear()  # padding and batch companions are part of the recipe
        self.text_batch = texts
        if not a.features.data:
            return None
        if "points" in q:
            ids = q["points"]
        else:
            pts = a.timeline.pts
            ids = aks_l.broad(pts, list(range(len(pts))), pts[0], pts[-1] + a.duration, n)
        for group in chunks(ids):
            if all(i in a.features.data and self.groups.get(i) == group for i in group):
                continue
            # Remove only affected feature entries, never originals, RGB or fields.
            for i in group:
                value = a.features.data.pop(i, None)
                if value is not None:
                    a.features.used -= value[1]
        return ids

    def _dispatch(self, req):
        if req["algorithm"] not in SEMANTIC:
            return super()._dispatch(req)
        a = self.adapters
        with a.lock:
            try:
                expected = self._prepare(a, req)
                out = super()._dispatch(req)
                if expected is not None and out["support"] != expected:
                    raise ValueError("support plan mismatch")
                for group in chunks(out["support"]):
                    for i in group:
                        self.groups[i] = group
                self.groups = {i: self.groups[i] for i in a.features.data}
                return out
            except BaseException:
                self._reset(a)
                raise

    def __exit__(self, *exc):
        self.groups.clear()
        self.text_batch = ()
        super().__exit__(*exc)
