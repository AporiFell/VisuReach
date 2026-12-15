"""Re-run unchanged original-frame and authority boundaries via real stdio MCP.

The finite synthetic clip exercises delivery, not semantic retrieval.
Python stdlib + Pillow, Node, FFmpeg/FFprobe and existing plugin dependencies.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile


def run():
    location = Path(__file__).resolve().parent
    root = location.parents[2]
    script = location.parent / "aks-l-qcsf3" / "mcp_regression.py"
    module = importlib.util.module_from_spec(spec := importlib.util.spec_from_file_location("q3_mcp", script))
    spec.loader.exec_module(module)
    with tempfile.TemporaryDirectory(prefix="q4-proof-") as temporary:
        video = Path(temporary) / "original.mp4"
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
            "testsrc2=size=128x96:rate=5:duration=2.4", "-threads", "1", "-c:v",
            "libx264", "-pix_fmt", "yuv420p", "-video_track_timescale", "1000", str(video)
        ], check=True)
        with video.open("rb") as handle:
            fingerprint = hashlib.file_digest(handle, "sha256").hexdigest()
        return module.run(root, video, dict(sha256=fingerprint, stream=0,
                          time_base=[1, 1000], span=[0, 2400]), [0, 5, 10])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    out = json.dumps(run(), indent=2) + "\n"
    if args.output:
        args.output.write_text(out, encoding="utf-8")
    else:
        print(out, end="")


if __name__ == "__main__":
    main()
