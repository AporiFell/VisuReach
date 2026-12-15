"""Exercise the real pinned VisuReach overview tool and the research mirror.

Short synthetic clip, not the matched Q3 archive and not a semantic search.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from adapters import _positions


@contextmanager
def host(root, work, media):
    sys.path.insert(0, str(root / "research/visureach-system-evolution/phase-2"))
    from mcp import Client
    settings = work / "mcp.json"
    settings.write_text(json.dumps(dict(pythonPath=sys.executable, ffmpegPath=shutil.which("ffmpeg"),
                          cacheDir=str(work / "cache"), compactEvidence=False)), encoding="utf-8")
    plugin = root / "video_observer_offline060/mcp_stdio.js"
    with subprocess.Popen(["node", plugin, settings, media], cwd=work, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as proc:
        try:
            client = Client(proc)
            client.rpc("initialize", capabilities={}, protocolVersion="2025-11-25",
                       clientInfo={"name":"q4-overview", "version":"1"})
            yield client
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def run():
    root = Path(__file__).resolve().parents[3]
    plugin_dir = "video_observer_offline060"
    def git(*args):
        return subprocess.check_output(["git", "-C", root, *args], text=True).strip()
    if (git("rev-parse", "HEAD:"+plugin_dir) != "3ab0ddd45badd4cc913182ca11a0706f5ea39953"
            or git("status", "--porcelain", "--untracked-files=all", "--", plugin_dir)):
        raise ValueError("requires the unchanged pinned plugin tree")
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        media = work / "media"
        media.mkdir()
        video = media / "test.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=128x96:rate=5:duration=2.4",
                        "-threads","1","-c:v","libx264","-pix_fmt","yuv420p","-video_track_timescale","1000",video],
                       check=True)
        with host(root, work, media) as server:
            server.call("video_open", path=str(video))
            def points(size):
                blocks = server.call("catalog_search", mode="overview", page_size=size)
                if len(blocks) != 1 or blocks[0]["type"] != "text":
                    raise ValueError("metadata search was not text-only")
                return [(int(i),int(p)) for p,i in re.findall(r"pts=(-?\d+) source_frame=(\d+)",blocks[0]["text"])]
            support, picked = points(30), points(4)
            if len(support) < 5 or picked != [support[j] for j in _positions(len(support), 4)]:
                raise ValueError("overview mirror did not match the live original")
            return dict(support=support, picked=picked, scope="short synthetic metadata control; no RGB or semantic inference")


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
