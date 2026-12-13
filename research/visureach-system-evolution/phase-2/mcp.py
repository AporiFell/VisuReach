"""Minimal JSON-RPC client for the pinned stdio entry points. No host edits."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
from select import select
import shutil
import subprocess
import sys

from fixtures import check, execute

BASE = Path(__file__).resolve().parents[3]
AUDIT = "88d7bfed8f00f789d9249eb2f57b89075ee62c41"
RC5 = "9b3a8d97fe67678a9011972bb0f298f8e5470bbf"
PLUGIN = "video_observer_offline060"
TREES = {AUDIT: "e96d93da65894ae874970df38c42c74f0abcd8a1",
         RC5: "3893ff5268ae9f69bd6bd15975630997eb85f1e3"}


def verify(root, version):
    def git(*args):
        return execute("git", "-C", root, *args).decode().strip()

    check(git("rev-parse", "HEAD:" + PLUGIN) == TREES[version], "unexpected plugin tree")
    check(not git("status", "--porcelain", "--untracked-files=all", "--", PLUGIN),
          "plugin worktree is not clean")
    if version == RC5:
        check(git("rev-parse", "HEAD") == RC5, "use a detached rc.5 checkout")
    return root / PLUGIN


class ToolFailure(RuntimeError):
    """A tool reported an execution error. Never propagate a raw MCP log."""


class Client:
    def __init__(self, process):
        self.process = process
        self.seq = 0

    def rpc(self, method, **params):
        self.seq += 1
        request = dict(jsonrpc="2.0", id=self.seq, method=method, params=params)
        self.process.stdin.write((json.dumps(request) + "\n").encode())
        self.process.stdin.flush()
        check(select([self.process.stdout], [], [], 90)[0], "MCP timeout")
        response = json.loads(self.process.stdout.readline())
        check(response["id"] == self.seq and "result" in response, "MCP response mismatch")
        return response["result"]

    def call(self, name, **args):
        result = self.rpc("tools/call", name=name, arguments=args)
        if result.get("isError"):
            raise ToolFailure(f"{name} failed")
        return result["content"]

    def value(self, name, **args):
        return json.loads(self.call(name, **args)[0]["text"])


@contextmanager
def server(scratch, media, *, rc5=None, **config):
    plugin = verify(rc5 or BASE, RC5 if rc5 else AUDIT)
    scratch.mkdir(parents=True, exist_ok=True)
    cfg = scratch / "config.json"
    cfg.write_text(json.dumps(dict(pythonPath=sys.executable, ffmpegPath=shutil.which("ffmpeg"),
                                   cacheDir=str(scratch / "cache"), compactEvidence=False,
                                   **config)), encoding="utf8")
    with subprocess.Popen(["node", plugin / "mcp_stdio.js", cfg, media],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, cwd=scratch,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1")) as proc:
        client = Client(proc)
        try:
            meta = client.rpc("initialize", capabilities={}, protocolVersion="2025-11-25",
                              clientInfo=dict(name="phase2", version="1"))
            client.version = meta["serverInfo"]["version"]
            client.schemas = {t["name"]: t["inputSchema"] for t in client.rpc("tools/list")["tools"]}
            yield client
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
