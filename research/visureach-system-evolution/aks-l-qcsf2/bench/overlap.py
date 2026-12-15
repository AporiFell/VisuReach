"""Stress address reuse under a one-point change of budget on the actual movie."""
import json
import os
from pathlib import Path
import sys

from run import CAP, ENV, plan, require, digest, wire


def measure(weights, video):
    os.environ.update(ENV)
    from reuse import Session
    (_, first), (_, follow) = plan("long", "resident")
    rows = []
    observed = set()
    with Session(weights, **CAP) as session:
        for n, req in [(16, first), (17, follow), (32, follow), (16, follow)]:
            current = dict(req, budget=dict(req["budget"], broad=n, pairs=2*n))
            result, field, stats, _ = session.locate(video, current)
            support = [(r["ordinal"], r["pts"]) for r in field["samples"]]
            hits = sum(p in observed for p in support)
            require(len(support) == n == len(set(support)) and hits == stats["feature_hits"]
                    and stats["image_encodings"] == stats["decoded_frames"] == n-hits
                    and stats["feature_evictions"] == 0, "wrong exact-address accounting")
            observed.update(support)
            rows.append(dict(request_sha256=digest(current), grid=n, support=support,
                             prior_intersection=hits, unique_so_far=len(observed),
                             reply_bytes=len(wire(result)), stats=stats))
    return dict(source=first["sha256"], time_base=first["time_base"], stream=first["stream"],
                span=first["span"], env=ENV, cap=CAP, scorer=result["scorer"], calls=rows)


if __name__ == "__main__":
    print(json.dumps(measure(*map(Path, sys.argv[1:])), indent=2, allow_nan=False))
