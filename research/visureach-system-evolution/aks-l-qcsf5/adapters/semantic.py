"""Bound CPU CLIP live scorer: QCSF-1 locator + QCSF-2 encoders on shared RGB.

No archive fallback, no inference on missing inputs, no model transfers. This is
a new FFmpeg RGB recipe, not a claim that decord and FFmpeg are identical.
"""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns as ns

import numpy as np
from . import require
import aks_clip
import aks_l
from reuse.session import _assets, _ClipCPU, _freeze, _Vectors
import selector


class Scorer:
    def __init__(self, owner, req, ids, explicit):
        self.r = owner
        self.request_sha256 = aks_l.digest(req)
        self.ids = ids if explicit else None
        t = owner.timeline
        self.timeline = (aks_l.Timeline(t.sha256,t.stream,t.time_base,tuple(t.pts[i] for i in ids),t.size)
                         if explicit else t)
        self.seal = _assets(owner.weights)
        if owner.model is None:
            tic = ns()
            directory = aks_clip.check_assets(owner.weights)
            owner.model = _ClipCPU(directory)
            owner.asset_id = self.seal
            owner.m["model_loads"] += 1
            owner.m["model_ns"] += ns()-tic
        require(self.seal == owner.asset_id)
        self.identity = dict(owner.model.identity, decoder="ffmpeg-copyts-rgb24/v1",
                             scope=aks_l.digest(owner.grant), explicit=explicit,
                             support=aks_l.digest(ids), outside_crop="unknown",
                             score="cosine_uncalibrated")
        if owner.aligned:
            self.identity["batch_layout"] = "q2-slices"
        texts = [q["text"] for q in req["queries"]]
        lookup = {s:owner.text.get(s, owner.m) for s in dict.fromkeys(texts)}
        missing = [k for k,v in lookup.items() if v is None]
        if missing:
            t0 = ns()
            for key,vec in zip(missing,owner.model.text(missing),strict=True):
                lookup[key] = _freeze(vec)
                owner.text.put(key, lookup[key], vec.nbytes, owner.m)
            owner.m["text_ns"] += ns()-t0
            owner.m["text_encodings"] += len(missing)
        self.text = np.stack([lookup[s] for s in texts])
        self.vectors = {}

    def scores(self, indices):
        r = self.r
        org = [self.ids[i] for i in indices] if self.ids is not None else indices
        found = {i:r.features.get(i,r.m) for i in org}
        missing = [i for i in org if found[i] is None]
        if missing:
            rgb = r._images(missing)
            timing = Counter()
            if r.aligned:
                # Preserve Q2's grouping of misses within each original 8-row
                # support slice. Keep the single batched source decode.
                miss = dict(zip(missing,rgb))
                groups = [[i for i in org[j:j+8] if i in miss] for j in range(0,len(org),8)]
            else:
                groups = [missing[j:j+8] for j in range(0,len(missing),8)]
            start = 0
            for group in groups:
                if not group:
                    continue
                features = r.model.vision(rgb[start:start+len(group)],timing)
                start += len(group)
                r.m["image_encodings"] += len(group)
                r.m["image_batches"] += 1
                for i,vec in zip(group,features,strict=True):
                    found[i] = _freeze(vec)
                    r.features.put(i,found[i],vec.nbytes,r.m)
            for stage in ("vision","preprocess"):
                r.m[stage+"_ns"] += round(timing[stage+"_s"]*1e9)
        self.vectors.update((i,found[j]) for i,j in zip(indices,org,strict=True))
        r.m["field_pairs"] += len(indices)*len(self.text)
        if r.aligned:
            rows = []
            for start in range(0,len(org),8):
                rows.extend((np.stack([found[j] for j in org[start:start+8]]) @ self.text.T).tolist())
            return rows
        return (np.stack([found[j] for j in org]) @ self.text.T).tolist()

    def finish(self):
        require(self.seal == _assets(self.r.weights))
        # Source SHA is independently rechecked by the owner before disclosure.


def run(r,name,q,ids,n,k):
    t = r.timeline
    texts = q.get("texts", [q.get("text")])
    require(type(texts) is list and 1 <= len(texts) <= min(k,32) and
            all(type(s) is str and s.strip() and len(s) <= 512 for s in texts))
    each = k // len(texts)
    explicit = "points" in q
    queries = [dict(id=f"q{i}",object=f"o{i}",hypothesis=f"h{i}",text=s) for i,s in enumerate(texts)]
    request = dict(sha256=t.sha256,stream=t.stream,time_base=list(t.time_base),low_below=0.,
                   span=[t.pts[0],t.pts[-1]+(r.duration or 1)],queries=queries,
                   budget=dict(broad=n,local=0,pairs=n*len(texts),per_query=each,
                               radius_pts=max(1,2*t.time_base[1]//t.time_base[0])))
    scorer = Scorer(r,request,ids,explicit)
    result, field = aks_l.locate(request,scorer)
    def native(i):
        return ids[i] if explicit else i
    samples = field["samples"]
    require([native(s["ordinal"]) for s in samples] == ids and
            [s["pts"] for s in samples] == [t.pts[i] for i in ids])
    lookup = {native(s["ordinal"]):s["matches"] for s in samples}
    notes = dict(field_sha256=result["field_sha256"], score="cosine_uncalibrated",
                 crop_outside="unknown", unsampled=len(t.pts)-len(ids), between_pts="unknown",
                 fields=[v["id"] for v in queries], per_query=each)
    if name == "aks":
        # The unmodified CLI normalizes by range. Fail closed on constant score columns.
        values = [[lookup[i][v["id"]]["cosine"] for i in ids] for v in queries]
        require(len(ids) < each or all(max(v)>min(v) for v in values))
        depth = min(2,each.bit_length()-1)
        with TemporaryDirectory() as tmp:
            scores, frames = Path(tmp)/"scores.json",Path(tmp)/"frames.json"
            scores.write_bytes(aks_l.wire(values))
            frames.write_bytes(aks_l.wire([ids]*len(queries)))
            r.m["selector_input_bytes"] += sum(f.stat().st_size for f in (scores,frames))
            r.m["selector_starts"] += 1
            tic = ns()
            queues, stats = selector.select(r.aks_root,scores,frames,count=each,model="clip",depth=depth)
            r.m["selector_ns"] += ns()-tic
        require(len(queues)==len(queries) and all(len(order) <= each and all(type(i) is int for i in order)
                and order == sorted(set(order)) and set(order) <= set(ids) for order in queues))
        notes.update(selector=selector.PIN,depth=depth,selector_sha256=stats["sha256"])
        by_query = {v["id"]:order for v,order in zip(queries,queues)}
    elif name == "events":
        from events import nominate
        groups = nominate(field,_Vectors(scorer.vectors,field),k=each)
        by_query = {j:[native(x["ordinal"]) for x in group] for j,group in groups.items()}
    else:
        by_query = {v["id"]:[native(row["ordinal"]) for row in result["candidates"]
                            if row["query"]==v["id"]] for v in queries}
    # Multiple dimensions can propose the same physical address. Keep every
    # originating query, its place in its own queue and the independent readings.
    picks = {}
    for j,order in by_query.items():
        for rank,i in enumerate(order,1):
            row = picks.setdefault(i,dict(ordinal=i,pts=t.pts[i],matches=lookup[i],nominations=[]))
            row["nominations"].append(dict(dimension=j,rank=rank))
    return list(picks.values()), notes
