"""Independent fresh B replay for follow-ups chosen by the external DACF client."""
import json
from pathlib import Path
import sys

from bench import MEDIA, PINS
from closure import Grant, digest, wire
from planner import require
from session import session
from run import delta, stats


def verify(media, data):
    d,e = map(json.loads,data.read_text().splitlines())
    case = d["case"]
    require(d["lane"]=="D" and e["lane"]=="E" and case==e["case"], "missing pair")
    name = MEDIA[case]
    grant = Grant("follow-up-audit",PINS[name],1)
    t = stats()
    with session(media/(name+".mp4"),grant,lambda g:g==grant,"B") as b:
        for x,y in zip(d["events"],e["events"],strict=True):
            if x.get("k",0)<=10:
                continue
            require(x["query"]==y["query"],"client disagreement")
            reply = b.observe(*x["query"])
            h = digest(reply["data"])
            print(wire(dict(case=case,query=x["query"],k=x["k"],result=h,
                            accounting=reply["accounting"],elapsed=delta(t))).decode(),flush=True)
            require(h==x["result"]==y["result"],"incompatible follow-up projection")


if __name__ == "__main__":
    verify(*map(Path,sys.argv[1:]))
