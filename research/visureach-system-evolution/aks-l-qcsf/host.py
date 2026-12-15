"""Exercise an AKS-L proposal through the actual pinned, unmodified MCP host."""
import base64
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image
from aks_l import require
from aks_clip import sha

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research/visureach-system-evolution/phase-2"))
from mcp import Client, ToolFailure  # existing client only, not a different version's server

PLUGIN = "video_observer_offline060"
TREE = "3ab0ddd45badd4cc913182ca11a0706f5ea39953"


def regression(work, arm="shared"):
    def git(*args):
        return subprocess.check_output(["git", "-C", ROOT, *args]).decode().strip()

    require(git("rev-parse", "HEAD:" + PLUGIN) == TREE and
            not git("status", "--porcelain", "--untracked-files=all", "--", PLUGIN), "unlocked host")
    src = work / "probe.mp4"
    request = json.loads((work / arm / "request.json").read_text())
    proposal = json.loads((work / arm / "proposal.json").read_text())
    from aks_l import digest
    require(proposal["proposal_only"] is True and proposal["request_sha256"] == digest(request)
            and proposal["source"] == request["sha256"] == sha(src)
            and proposal["stream"] == 0 and proposal["time_base"] == [1, 1000], "proposal binding")
    # Frozen experimental client policy: choose one point per query; not an Agent rule.
    picks = [next(c for c in proposal["candidates"] if c["query"] == q["id"])
             for q in proposal["queries"]]
    rejected, verified = [], []
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        media = scratch / "media"
        media.mkdir()
        video = media / "probe.mp4"
        shutil.copyfile(src, video)
        require(sha(video) == proposal["source"], "copy changed")
        config = scratch / "config.json"
        config.write_text(json.dumps(dict(pythonPath=sys.executable, ffmpegPath=shutil.which("ffmpeg"),
                                          cacheDir=str(scratch / "cache"), compactEvidence=False)))
        with subprocess.Popen(["node", ROOT / PLUGIN / "mcp_stdio.js", config, media], cwd=scratch,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            client = Client(proc)

            def reject(why, tool, **kwargs):
                try:
                    client.call(tool, **kwargs)
                except ToolFailure:
                    rejected.append(why)
                else:
                    raise AssertionError("host accepted " + why)

            try:
                client.rpc("initialize", capabilities={}, protocolVersion="2025-11-25",
                           clientInfo=dict(name="aks-l-probe", version="1"))
                tools = {t["name"] for t in client.rpc("tools/list")["tools"]}
                require({"video_open", "observation_goal", "delivery_request", "claim_verify"} <= tools,
                        "host tools missing")
                reject("outside_allowed_root", "video_open", path=str(src.resolve()))
                client.call("video_open", path=str(video))
                reject("no_goal", "delivery_request", pts=[picks[0]["pts"]], reason="Check source")
                client.call("observation_goal", goal="Inspect original frames at proposed positions")
                reject("unobserved_pts", "delivery_request", pts=[1], reason="No exact source frame")
                bad = client.value("claim_verify", evidence_ids=[proposal["field_sha256"]])
                require(bad["source_integrity"] == "failed" and
                        bad["items"][0]["integrity"] == "unknown_or_invalid_evidence_id",
                        "proposal digest was mistaken for evidence")
                rejected.append("proposal_is_not_evidence")
                for c in picks:
                    p, i = c["pts"], c["ordinal"]
                    require(p == i*500 and 0 <= i < 256, "fixture PTS mismatch")
                    text, block = client.call("delivery_request", pts=[p], reason="Check original source")
                    match = re.search(r"\bpts=(-?\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)", text["text"])
                    require(match and (int(match[1]), int(match[2])) == (p, i), "receipt PTS mismatch")
                    png = base64.b64decode(block["data"], validate=True)
                    with Image.open(BytesIO(png)) as image:
                        rgb = image.convert("RGB").tobytes()
                    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", video,
                                                   "-vf", f"select=eq(n\\,{i})", "-frames:v", "1",
                                                   "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
                    require(raw == rgb and len(rgb) == 256*256*3, "independent RGB mismatch")
                    check = client.value("claim_verify", evidence_ids=[match[3]])
                    item, = check["items"]
                    require(check["video_sha256"] == proposal["source"] and
                            check["source_integrity"] == "verified" and
                            check["semantic_support"] == "requires_independent_review" and item["frame"]["pts"] == p
                            and item["frame"]["time_base"] == "1/1000" and item["frame"]["source_frame"] == i,
                            "verification failed")
                    verified.append(dict(query=c["query"], ordinal=i, pts=p,
                                         rgb_sha256=hashlib.sha256(rgb).hexdigest()))
            finally:
                proc.stdin.close()
                proc.wait(timeout=10)
    return dict(plugin_tree=TREE, rejected=rejected, verified=verified)


if __name__ == "__main__":
    work = Path(sys.argv[1]).resolve()
    record = regression(work)
    (work / "host.json").write_text(json.dumps(record, indent=2) + "\n")
    print(record)
