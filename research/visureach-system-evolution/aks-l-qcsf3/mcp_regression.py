"""Check locator-suggested addresses through the unchanged standalone MCP host.

Input is a trusted offline test selection, never an evidence ticket or an
authorization input. This helper is not part of the runtime.
"""
import argparse
import base64
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
from select import select
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

PINNED_TREE = "3ab0ddd45badd4cc913182ca11a0706f5ea39953"
PLUGIN = "video_observer_offline060"


def run(root, source, request, ordinals):
    root, source = root.resolve(), source.resolve()
    sys.path.insert(0, str(root / "research/visureach-system-evolution/phase-2"))
    from mcp import Client, ToolFailure

    class ControlClient(Client):
        def rpc(self, method, **params):
            # Cold indexing of 225s footage can exceed the small Phase-2 fixture
            # timeout under shared CPU. No evidence changes or assertions skipped.
            timeout = 240 if params.get("name") == "video_open" else 90
            self.seq += 1
            req = dict(jsonrpc="2.0",id=self.seq,method=method,params=params)
            self.process.stdin.write((json.dumps(req)+"\n").encode())
            self.process.stdin.flush()
            if not select([self.process.stdout],[],[],timeout)[0]:
                raise TimeoutError(f"MCP timed out at {params.get('name',method)}")
            response = json.loads(self.process.stdout.readline())
            assert response["id"] == self.seq and "result" in response
            return response["result"]

    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

    def sha(src):
        with src.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()

    assert git("rev-parse", f"HEAD:{PLUGIN}") == PINNED_TREE
    assert not git("status", "--porcelain", "--untracked-files=all", "--", PLUGIN)
    assert sha(source) == request["sha256"] and request["stream"] == 0
    tbase = request["time_base"]
    # Reprobe independently, never derive timestamp from fps or predictor output.
    vals = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=time_base:frame=best_effort_timestamp",
        "-show_frames", "-of", "json", str(source)
    ]))
    assert vals["streams"][0]["time_base"] == "/".join(map(str,tbase))
    stamps = [int(f["best_effort_timestamp"]) for f in vals["frames"]]
    rejected, verified = [], []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        media = work / "media"
        media.mkdir()
        copy = media / "source.mp4"
        shutil.copyfile(source, copy)
        assert sha(copy) == request["sha256"]
        config = work / "config.json"
        config.write_text(json.dumps(dict(pythonPath=sys.executable, ffmpegPath=shutil.which("ffmpeg"),
                                          cacheDir=str(work / "cache"), compactEvidence=False)))
        with subprocess.Popen(["node", root / PLUGIN / "mcp_stdio.js", config, media],
                              cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            client = ControlClient(proc)

            def reject(why, tool, **kwargs):
                try:
                    client.call(tool, **kwargs)
                except ToolFailure:
                    rejected.append(why)
                else:
                    raise AssertionError("host accepted " + why)

            try:
                client.rpc("initialize", capabilities={}, protocolVersion="2025-11-25",
                           clientInfo=dict(name="qcsf3-proof-control", version="1"))
                reject("outside_allowed_root", "video_open", path=str(source))
                client.call("video_open", path=str(copy))
                args = dict(pts=[stamps[ordinals[0]]], reason="Check source")
                reject("no_goal", "delivery_request", **args)
                client.call("observation_goal", goal="Inspect originals at suggested addresses")
                reject("unobserved_pts", "delivery_request", pts=[stamps[0] + 1], reason="No exact frame")
                diagnostic_token = hashlib.sha256(json.dumps(request,sort_keys=True).encode()).hexdigest()
                bad = client.value("claim_verify", evidence_ids=[diagnostic_token])
                assert bad["source_integrity"] == "failed"
                assert bad["items"][0]["integrity"] == "unknown_or_invalid_evidence_id"
                rejected.append("diagnostic_token_not_evidence")
                for i in ordinals:
                    assert 0 <= i < len(stamps)
                    p = stamps[i]
                    assert request["span"][0] <= p < request["span"][1]
                    receipt, block = client.call("delivery_request", pts=[p], reason="Check original source")
                    match = re.search(r"\bpts=(-?\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)",receipt["text"])
                    assert match and (int(match[1]),int(match[2])) == (p,i)
                    with Image.open(BytesIO(base64.b64decode(block["data"],validate=True))) as img:
                        rgb = img.convert("RGB").tobytes()
                    raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(copy),"-vf",
                          f"select=eq(n\\,{i})","-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","-"])
                    assert raw == rgb and len(rgb) > 0
                    check = client.value("claim_verify",evidence_ids=[match[3]])
                    item, = check["items"]
                    assert check["video_sha256"] == request["sha256"] and check["source_integrity"] == "verified"
                    assert check["semantic_support"] == "requires_independent_review"
                    assert (item["frame"]["pts"],item["frame"]["source_frame"]) == (p,i)
                    assert item["frame"]["time_base"] == "/".join(map(str,tbase))
                    verified.append(dict(ordinal=i, pts=p, rgb_sha256=hashlib.sha256(rgb).hexdigest()))
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    return dict(plugin_tree=PINNED_TREE, source=request["sha256"], stream=0, time_base=tbase,
                rejected=rejected, verified=verified)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("video", type=Path)
    p.add_argument("request", type=Path)
    p.add_argument("ordinals", type=int, nargs="+")
    opts = p.parse_args()
    fixture = json.loads(opts.request.read_text())
    result = run(opts.root, opts.video, fixture.get("request",fixture), opts.ordinals)
    print(json.dumps(result,indent=2))
