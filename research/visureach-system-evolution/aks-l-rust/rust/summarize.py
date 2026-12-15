"""Render result tables and verify stored paired observations."""
import json
from statistics import median as med
from pathlib import Path
import sys
from bench import ARMS, SIZES, BATCHES, REPEATS, digest

data = json.loads(Path(sys.argv[1] if len(sys.argv) == 2 else "results.json").read_text())
for name, sha in data["host"]["sources"].items():
    # The archived run preceded removal of one trailing blank line in *.py.
    src = Path(name).read_bytes()
    if digest(src) != sha and not (name.endswith(".py") and digest(src + b"\n") == sha):
        raise ValueError("source mismatch: " + name)
runs = data["runs"]
assert __debug__ and len(runs) == len(SIZES)*len(BATCHES)*len(ARMS)*REPEATS
print("## Request medians")
print("All times in ms. Memory columns in KiB. Δ = paired inline minus Rust, positive favors Rust.")
print()
print("|Rows|Q|Arm|Returns|Wall|Kernel|CPU total|Host HWM|Worker HWM|")
print("|---:|---:|:--|---:|---:|---:|---:|---:|---:|")
groups = {}
for n in SIZES:
    for k in BATCHES:
        subset = [v for v in runs if (v["n"], v["k"]) == (n, k)]
        assert len({(v["input_hash"],v["output_hash"]) for v in subset}) == 1
        for arm in ARMS:
            g = sorted((v for v in subset if v["arm"] == arm), key=lambda r:r["pair"])
            assert [v["pair"] for v in g] == list(range(REPEATS))
            groups[n,k,arm] = g
            for v in g:
                v["cpu"] = v["host_cpu"]+v["worker_cpu"]
                v["serialization"] = sum(v[a] for a in ("parse","pack","emit","unpack"))
                v["residual"] = v["wall"]-v["serialization"]-v["kernel"]-v["join"]
            fields = [n,k,arm,g[0]["result_count"]]
            fields += [f'{med(v[a] for v in g)/1e6:.3f}' for a in ("wall","kernel","cpu")]
            fields += [med(v[a] for v in g) for a in ("host_peak_kib","worker_peak_kib")]
            print("|"+"|".join(map(str,fields))+"|")

print("\n## Within-block wall differences and Rust boundary controls (ms except bytes)\n")
print("|Rows|Q|Δ min/median/max|Rust wins|Input/output bytes|Codec|Residual|No-op|Echo|Copy probe|Join|")
print("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
for n in SIZES:
    for k in BATCHES:
        g = groups[n,k,"rust"]
        delta = [(v["wall"]-w["wall"])/1e6 for v,w in zip(groups[n,k,"inline"],g)]
        fields = [n,k,"/".join(f"{f(delta):.3f}" for f in (min,med,max)),
                  f"{sum(d>0 for d in delta)}/{len(delta)}",
                  f'{g[0]["input_bytes"]}/{g[0]["output_bytes"]}']
        fields += [f'{med(v[a] for v in g)/1e6:.4f}' for a in
                   ("serialization","residual","noop","echo","copy_probe","join")]
        print("|"+"|".join(map(str,fields))+"|")
