"""Real offline CLIP compatibility control, not an event-recall or throughput test."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from reuse import Session
from aks_clip import Clip, sha
from aks_l import disclose, locate, require
from fixture import QUERIES, fixture


def verify(weights, movie):
    source = sha(movie)
    q = dict(sha256=source, stream=0, time_base=[1, 1000], span=[0, 128000],
             low_below=0.2, queries=QUERIES,
             budget=dict(broad=4, local=0, pairs=32, radius_pts=2000, per_query=3))
    changed = q | {"queries": [dict(id="dog", text="a dog", object="animal",
                                     hypothesis="dog_visible")] + QUERIES[1:]}
    expanded = changed | {"budget": q["budget"] | {"broad": 8}}
    with Session(weights) as s:
        rounds = [s.locate(movie, req) for req in (q, changed, expanded)]
    # Source checks, model and tokenization here come from the original, unmodified scorer.
    fresh, detail = locate(expanded, Clip(movie, expanded, weights))
    reused, private, _, _ = rounds[-1]
    disclose(reused, private)
    require(reused["coverage"] == fresh["coverage"] and
            private["unknown_display_runs"] == detail["unknown_display_runs"], "coverage changed")

    def candidates(result):
        return [(x["query"], x["ordinal"], x["pts"], x["inspect_span"], x["low"])
                for x in result["candidates"]]

    def scores(field):
        return {(x["ordinal"], x["pts"], k): m["cosine"] for x in field["samples"]
                for k, m in x["matches"].items()}

    x, y = scores(private), scores(detail)
    require(x.keys() == y.keys(), "support changed")
    delta = max(abs(x[k]-y[k]) for k in x)
    same = candidates(reused) == candidates(fresh)
    keys = ("model_loads", "probes", "decoded_frames", "image_encodings",
            "feature_hits", "text_encodings", "text_hits")
    measurements = [{k: r[2][k] for k in keys} for r in rounds]
    print(json.dumps(dict(source_sha256=source, rounds=measurements, compared_pairs=len(x),
                          max_abs_cosine_delta=delta, candidates_equal=same), indent=2))
    require([tuple(row.values()) for row in measurements] == [
        (1, 1, 4, 4, 0, 4, 0), (0, 0, 0, 0, 4, 1, 3), (0, 0, 4, 4, 4, 0, 4)
    ], "reuse counts changed")
    require(delta <= 1e-5 and same, "compatibility control failed")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("python -m reuse.verify_clip MODEL_DIR [QCSF1_PHOTO_PROBE_MP4]")
    with TemporaryDirectory() as tmp:
        if len(sys.argv) == 2:
            movie = Path(tmp) / "probe.mp4"
            fixture(movie)
        else:
            movie = Path(sys.argv[2])
        verify(Path(sys.argv[1]), movie)
