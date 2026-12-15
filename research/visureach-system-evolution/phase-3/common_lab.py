"""Local synthetic study only. Keep the pinned plugin and user caches untouched."""
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase-2"))
from mcp import AUDIT, BASE, TREES, check, server, verify  # noqa: E402

PLUGIN = verify(BASE, AUDIT)
TREE = TREES[AUDIT]
sys.path[:0] = [str(PLUGIN / "python"), str(PLUGIN / "vendor/P2_24")]
WINDOWS = [(0, 3), (1.5, 4.5), (3, 6)]


def digest(data):
    return sha256(data).hexdigest()


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def read(path):
    return json.loads(path.read_bytes())


def fixture(folder, long=False):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("tail.mp4" if long else "fixture.mp4")
    fmt = "320x180:rate=2:duration=63" if long else "640x360:rate=12:duration=6"
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-f", "lavfi", "-i", "testsrc2=size=" + fmt,
                    "-c:v", "libx264", "-threads", "1", "-preset", "fast", "-crf", "18",
                    "-pix_fmt", "yuv420p", path], check=True)
    return path


def index(video, out):
    subprocess.run([sys.executable, "-B", PLUGIN / "python/index_video.py", "--video", video,
                    "--out", out, "--keep-analysis"], check=True, stdout=subprocess.DEVNULL)


def size(folder):
    return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())


def timed(fn):
    def cpu():
        children = resource.getrusage(resource.RUSAGE_CHILDREN)
        return time.process_time() + children.ru_utime + children.ru_stime

    start_cpu = cpu()
    start = time.perf_counter()
    result = fn()
    elapsed = time.perf_counter() - start
    return result, dict(ms=round(1000 * elapsed, 2), cpu_ms=round(1000 * (cpu()-start_cpu), 2),
                        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


def child(script, *args):
    result = subprocess.check_output([sys.executable, "-B", HERE / script, *args],
                                     env=dict(os.environ, PYTHONHASHSEED="0"))
    return json.loads(result)
