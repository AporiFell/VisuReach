"""In-session cross-ABI audit, including repeated Gray pages and the E witness path."""
import json
from pathlib import Path
import sys

from bench import MEDIA, PINS
from closure import Grant, digest
from planner import require
from session import session


def shadow(media, library, run):
    name = MEDIA["298"]
    grant = Grant("native-audit",PINS[name],1)
    rows = json.loads(run.read_text().splitlines()[0])
    require(rows["case"]=="298" and rows["status"]=="complete" and rows["lane"]=="B",
            "not the full short reference")
    checked = 0
    with session(media/(name+".mp4"),grant,lambda g:g==grant,"D") as s:
        s.shared.audit_native(library)
        for item in rows["events"]:
            if item["kind"] != "round":
                continue
            answer = s.observe(*item["query"])
            require(digest(answer["data"])==item["result"],"fallback differential")
            checked += 1
        require(checked==12,"missing short round")
        counts = s.shared.finish_audit()
        print(json.dumps(dict(checked=checked,source=grant.source,shadow=counts,
                              compatible=not any(k.startswith("different") for k in counts),
                              frozen_fallback=True)))


if __name__=="__main__":
    shadow(*map(Path,sys.argv[1:]))
