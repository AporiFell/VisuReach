"""Independently re-decode all frozen T13 slots in one pass of the exact fixture.

Matches the previously recorded original-frame RGB hashes and exact PTS, not
source authorization or semantics. The separate live MCP run tests those gates.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def require(value, message):
    if not value:
        raise ValueError(message)


def recheck(source, raw_record):
    audits = [x["audit"] for x in json.loads(raw_record.read_bytes()).values()]
    with source.open("rb") as handle:
        sha = hashlib.file_digest(handle, "sha256").hexdigest()
    pool = {}
    for a in audits:
        require(a["source"] == sha and a["stream"] == 0, "fixture identity changed")
        for v in a["verified"]:
            i = v["ordinal"]
            key = (v["pts"], v["rgb_sha256"])
            require(i not in pool or pool[i] == key, "conflicting source address")
            pool[i] = key
    require(len(audits) == 5 and len(pool) == 12, "incomplete frozen control")
    probe = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_frames", "-show_streams",
         "-show_entries", "stream=width,height,time_base:frame=best_effort_timestamp", "-of", "json", source]))
    stream, = probe["streams"]
    frame_bytes = stream["width"] * stream["height"] * 3
    require(all("/".join(map(str, a["time_base"])) == stream["time_base"] for a in audits),
            "changed time base")
    selection = "+".join(f"eq(n\\,{i})" for i in sorted(pool))
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", source,
                                   "-vf", "select=" + selection, "-fps_mode", "passthrough",
                                   "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    require(len(raw) == len(pool) * frame_bytes, "missing or extra frame")
    for pos, i in enumerate(sorted(pool)):
        stamp, digest = pool[i]
        require(int(probe["frames"][i]["best_effort_timestamp"]) == stamp, "PTS mismatch")
        rgb = raw[pos * frame_bytes:(pos + 1) * frame_bytes]
        require(hashlib.sha256(rgb).hexdigest() == digest, "RGB mismatch")
    print(f"Verified stored RGB and exact PTS for {sum(len(a['verified']) for a in audits)} "
          f"slots ({len(pool)} distinct addresses) across {len(audits)} arms")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--record", type=Path, default=Path(__file__).parent / "raw/mcp.json")
    args = p.parse_args()
    recheck(args.source, args.record)
