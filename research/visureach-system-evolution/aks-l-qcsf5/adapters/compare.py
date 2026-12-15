"""Independent compatibility check against Q2, not a performance or recognition claim."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import os

from . import RuntimeAdapters, require, aks_l
from reuse import Session


def diagnostic(video, weights, grant, n=16, *, aligned=False):
    queries = ["a cat", "a cup of coffee"]
    answers = []
    with RuntimeAdapters(video, grant, grid=n, weights=weights, aligned=aligned) as a:
        launch = a.algorithms()["qcsf"]
        for k in (n, n+1, n):
            query = json.dumps(dict(texts=queries,grid=k))
            res = launch(dict(grant,algorithm="qcsf",query=query,limit=2*k))
            answers.append(res)
        t = a.timeline
        stop = t.pts[-1]+a.duration
        q5 = a.stats()
    # Q5 repetitions are a comparison of the same input under the same grants.
    require(answers[0]["candidates"] == answers[2]["candidates"])
    result = dict(sha256=t.sha256, queries=queries, grid=[n,n+1,n], Q5=q5, pairs=[])
    with Session(weights) as old:
        for v in answers:
            ids = v["support"]
            k = len(ids)
            req = dict(sha256=t.sha256, stream=t.stream, time_base=list(t.time_base),
                       span=[t.pts[0], stop], low_below=0.,
                       queries=[dict(id=f"q{i}",object=f"o{i}",hypothesis=f"h{i}",text=s)
                                for i,s in enumerate(queries)],
                       budget=dict(broad=k,local=0,pairs=k*len(queries),per_query=k,
                                   radius_pts=max(1,2*t.time_base[1]//t.time_base[0])))
            old_result, field, stats, _ = old.locate(video,req,source_revision=grant["scope"])
            require(ids == [s["ordinal"] for s in field["samples"]])
            new = {p["ordinal"]:p for p in v["candidates"]}
            require(len(new) == len(ids) and all(new[i]["pts"]==t.pts[i] for i in ids))
            gaps = [abs(record["matches"][j]["cosine"]-new[record["ordinal"]]["matches"][j]["cosine"])
                    for record in field["samples"] for j in ("q0","q1")]
            q2orders = [[p["ordinal"] for p in old_result["candidates"] if p["query"]==j]
                        for j in ("q0","q1")]
            q5orders = [[z[1] for z in sorted((entry["rank"],i) for i in ids
                       for entry in new[i]["nominations"] if entry["dimension"]==j)]
                       for j in ("q0","q1")]
            result["pairs"].append(dict(grid=k, absolute_max_cosine_delta=max(gaps), matched_address_pts=len(ids),
                 query_pairs=len(gaps), q5_new_encodings=v["metrics"].get("image_encodings",0),
                 q2_new_encodings=stats["image_encodings"],same_order=q2orders==q5orders,
                 q2_top4=[order[:4] for order in q2orders],q5_top4=[order[:4] for order in q5orders]))
    # These are full-queue requests, not default K=4 runs.
    return result


if __name__ == "__main__":
    import sys
    video = Path(sys.argv[1]).resolve(strict=True)
    # Caller must authorize full-file read; require a separately supplied SHA.
    require(sha256(video.read_bytes()).hexdigest()==sys.argv[2])
    grant = dict(source=sys.argv[2],task_id="comparison",scope="offline-controlled-complete")
    print(json.dumps(diagnostic(video,Path(os.environ["Q5_WEIGHTS"]),grant,aligned="--aligned" in sys.argv[3:]),indent=2))
