"""Summarize only aggregate diagnostics and addresses; no media or upstream score arrays."""
import json
from pathlib import Path
import sys
from aks_l import require
from selector import PIN
from fixture import SHOTS


def read(p):
    return json.loads(p.read_text())


def report(photo, actual, depth):
    arms = ["shared", "serial", "mixed", "dense", "serial-2", "shared-2"]
    rows = [read(photo / arm / "result.json") for arm in arms]
    for k in ("shared", "serial"):
        a, b = [r for r in rows if r["arm"] == k]
        require(a["field_sha256"] == b["field_sha256"], "same-arm instability")
        require(a["unchanged_aks_64_overlap"] == [64]*4, "reference selector drift")
    require(rows[0]["selected"] == rows[1]["selected"], "matched-arm rank drift")
    a, b = [read(photo / arm / "scores.json") for arm in arms[:2]]
    delta = max(abs(p-q) for u, v in zip(a, b, strict=True) for p, q in zip(u, v, strict=True))
    field = read(photo / "shared/field.json")
    tea = min(field["samples"], key=lambda s: s["matches"]["tea"]["rank"])
    case = dict(ordinal=tea["ordinal"], pts=tea["pts"], tea=tea["matches"]["tea"],
                coffee=tea["matches"]["coffee"])
    sensitivity = read(depth)
    require([s["depth"] for s in sensitivity] == list(range(1, 7)), "depth sweep incomplete")
    reference = read(photo / "reference.json")
    require(reference["blip_selector_replay"]["sha256"] == sensitivity[4]["sha256"], "default != depth 5")
    return dict(base="7d474d52592286e81efd7706d07e714dd40fb476", aks=PIN,
                photo_reference=reference, blip_replay_depth=sensitivity,
                shots=SHOTS, photo_arm_order=arms, photo_arms=rows, host=read(photo / "host.json"),
                serial_vs_shared_max_abs_delta=delta, competition_example=case,
                apollo=read(actual / "result.json"))


if __name__ == "__main__":
    print(json.dumps(report(*map(Path, sys.argv[1:])), indent=2, allow_nan=False))
