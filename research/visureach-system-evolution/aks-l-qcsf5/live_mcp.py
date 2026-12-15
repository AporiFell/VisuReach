"""Task-owned stdio bridge to the actual unmodified Q4 VisuReach host."""
import base64
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
from select import select
import shutil
import subprocess
import sys
import tempfile
from threading import RLock

PLUGIN = "video_observer_offline060"
TREE = "3ab0ddd45badd4cc913182ca11a0706f5ea39953"
REPO = Path(__file__).resolve().parents[3]


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def source_digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class LiveMCP:
    """Allow exactly one whole, authorized file on stream 0 in a trusted scope.

    Merely entering the context does not index anything. The unchanged VisuReach
    server starts lazily at the first real request. Its own evidence checks run
    on every observation. No image is supplied to discovery callbacks.
    """
    def __init__(self, path, sha256, allowed_root):
        self.root = Path(allowed_root).resolve(strict=True)
        self.path = Path(path).resolve(strict=True)
        self.sha = sha256
        self._lock = RLock()
        self._seq = 0
        self._grant = None
        self._proc = None
        self._folder = None
        self._images = {}
        self._stats = dict(opens=0, calls=0, originals=0, source_checks=0,
                           request_bytes=0, response_bytes=0, image_bytes=0)
        require(self.root.is_dir() and self.path.is_relative_to(self.root)
                and self.path.is_file(), "outside authorized root")
        require(re.fullmatch("[0-9a-f]{64}", self.sha), "missing trusted source pin")

    def stats(self):
        return dict(self._stats)

    def _validate(self, req):
        require(self._folder is not None, "session not active")
        grant = tuple(req[k] for k in ("task_id","scope","source"))
        require(grant[2] == self.sha and self._grant in (None,grant), "incorrect source/task")
        require(self.path.resolve(strict=True) == self.path and self.path.is_relative_to(self.root),
                "source binding changed")
        self._stats["source_checks"] += 1
        require(source_digest(self.path) == self.sha, "source revision changed")
        self._grant = grant

    def __enter__(self):
        require(self._folder is None and self._grant is None, "already used")
        self._folder = tempfile.TemporaryDirectory(prefix="qcsf5-live-")
        return self

    def __exit__(self, *args):
        with self._lock:
            if self._proc is not None:
                self._proc.stdin.close()
                try:
                    self._proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                    self._proc.wait()
                self._proc.stdout.close()
                self._proc = None
            self._images.clear()
            if self._folder:
                self._folder.cleanup()
                self._folder = None

    def _rpc(self, method, **params):
        self._seq += 1
        raw = (json.dumps(dict(jsonrpc="2.0",id=self._seq,method=method,params=params))+"\n").encode()
        self._stats["request_bytes"] += len(raw)
        self._proc.stdin.write(raw)
        self._proc.stdin.flush()
        if not select([self._proc.stdout],[],[],240)[0]:
            self._proc.kill()
            raise TimeoutError("MCP timed out")
        line = self._proc.stdout.readline()
        self._stats["response_bytes"] += len(line)
        msg = json.loads(line)
        require(msg["id"] == self._seq and "result" in msg, "MCP protocol error")
        return msg["result"]

    def _tool(self, name, **arguments):
        self._stats["calls"] += 1
        res = self._rpc("tools/call",name=name,arguments=arguments)
        require(not res.get("isError"), "host refused "+name)
        return res["content"]

    def _open(self, req):
        self._validate(req)
        if self._proc is not None:
            require(self._stats["opens"] == 1, "broken session")
            return
        def git(*args):
            return subprocess.check_output(["git","-C",REPO,*args], text=True).strip()
        require(git("rev-parse","HEAD:"+PLUGIN)==TREE and
                not git("status","--porcelain","--untracked-files=all","--",PLUGIN),
                "unpinned VisuReach tree")
        metadata = json.loads(subprocess.check_output([
            "ffprobe","-v","error","-select_streams","v","-show_entries",
            "stream=index,time_base,width,height","-of","json",self.path]))
        info, = metadata["streams"]
        require(info["index"] == 0, "unsupported stream")
        self.time_base = info["time_base"]
        self.shape = (info["width"], info["height"])
        folder = Path(self._folder.name)
        config = folder / "host.json"
        config.write_text(json.dumps(dict(pythonPath=sys.executable, ffmpegPath=shutil.which("ffmpeg"),
                              cacheDir=str(folder/"cache"),compactEvidence=False)))
        self._proc = subprocess.Popen(["node",REPO/PLUGIN/"mcp_stdio.js",config,self.root],
                        cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        self._rpc("initialize", capabilities={},protocolVersion="2025-11-25",
                  clientInfo=dict(name="qcsf5-observation-host",version="1"))
        self._tool("video_open",path=str(self.path))
        self._tool("observation_goal",goal="Retrieve requested original frames for independent review")
        self._validate(req)
        self._stats["opens"] += 1

    def overview(self, req):
        with self._lock:
            k = req["limit"]
            if not (type(k) is int and 1 <= k <= 30):
                return dict(status="NOT_APPLICABLE",candidates=[])
            self._open(req)
            block, = self._tool("catalog_search",mode="overview",page_size=k)
            rows = [dict(id=str(int(i)),ordinal=int(i),pts=int(p),selected=True)
                    for p,i in re.findall(r"pts=(-?\d+) source_frame=(\d+)",block["text"])]
            self._validate(req)
            require(len(rows) <= k, "too many candidates")
            return dict(status="UNKNOWN" if rows else "NOT_SAMPLED",
                        candidates=rows, stream=0, time_base=self.time_base, origin="catalog_search")

    def verify(self, req, candidate):
        # Existing evidence path, not a QCSF candidate rebranded as evidence.
        with self._lock:
            self._open(req)
            p,i = candidate["pts"],candidate["ordinal"]
            require(type(p) is type(i) is int and i>=0, "invalid exact address")
            receipt, block = self._tool("delivery_request",pts=[p],reason="Inspect original source")
            m = re.search(r"\bpts=(-?\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)",receipt["text"])
            require(m and (int(m[1]),int(m[2])) == (p,i), "delivery address mismatch")
            require(block["type"]=="image" and block["mimeType"]=="image/png", "no original PNG")
            png = base64.b64decode(block["data"], validate=True)
            response, = self._tool("claim_verify",evidence_ids=[m[3]])
            proof = json.loads(response["text"])
            item, = proof["items"]
            frame = item["frame"]
            require(proof["video_sha256"]==self.sha and proof["source_integrity"]=="verified"
                    and proof["semantic_support"]=="requires_independent_review"
                    and (frame["pts"],frame["source_frame"],frame["time_base"])==(p,i,self.time_base),
                    "proof mismatch")
            from PIL import Image
            with Image.open(BytesIO(png)) as img:
                require(img.size == self.shape, "not full resolution")
                rgb = img.convert("RGB").tobytes()
            self._validate(req)
            self._stats["image_bytes"] += len(png)
            self._stats["originals"] += 1
            self._images[m[3]] = png
            return [dict(req,id=candidate["id"],pts=p,ordinal=i,stream=0,time_base=self.time_base,
                         sha256_rgb=hashlib.sha256(rgb).hexdigest(),reference=m[3],
                         semantic_support=proof["semantic_support"])]

    def image(self, receipt):
        with self._lock:
            self._validate(receipt)
            return self._images[receipt["reference"]]
