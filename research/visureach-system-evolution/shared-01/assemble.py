"""Bundle only numeric, source-pinned receipts. Never include media or private logs."""
import json
from pathlib import Path
import sys

from readout01 import COUNTS, HERE, lines, main, require

OUT = HERE/"results"


def write(name, payload):
    raw = "".join(json.dumps(x,separators=(",",":"),allow_nan=False)+"\n" for x in payload)
    require(not any(x in raw for x in ("/tmp/","/workspace/","X-Amz-",".mp4","file:",
                "Bearer ","data:image/","/home/","https://","attachment_sha256","video_path")),
            "review private data")
    (OUT/name).write_text(raw)


def collect(p):
    OUT.mkdir(exist_ok=True)
    for case in COUNTS:
        group=[]
        for prefix in (("a","bc","de") if case=="298" else ("bc","de")):
            group.extend(lines(p/(prefix+case+".jsonl")))
        write(case+".jsonl",group)
        if case!="298":
            write("ref"+case+".jsonl",lines(p/("ref"+case+".jsonl")))
    main(OUT,True)


def native(p):
    historical = json.loads((HERE.parent/"ner-02/results/298-all-audit-trace.json").read_bytes())
    reference = historical["result"]
    diagnostics=lines(p/"native.jsonl")
    require([r["arm"] for r in diagnostics]==["stock","audit","pair","pyramid","pyramid","pair"],
            "incomplete native matrix")
    full=lines(p/"subgraph.jsonl")
    shadow,=lines(p/"shadow.json")
    require(full and all(row["counts"]["roots"]==3818 for row in full),"short full run")
    write("native.jsonl",diagnostics)
    write("subgraph.jsonl",full)
    write("shadow.json",[shadow])
    print("Full graph exact",[(row["arm"],row["seal"]==reference["seal"] and
                              row["counts"]==reference["counts"]) for row in full])
    print("96-root ordered signatures",len({r["seal"] for r in diagnostics}))


if __name__=="__main__":
    root=Path(sys.argv[1])
    collect(root)
    if (root/"native.jsonl").exists():
        native(root)
