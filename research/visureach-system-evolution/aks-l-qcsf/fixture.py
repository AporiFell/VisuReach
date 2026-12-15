"""Reproducible CC0 photo timeline for a controlled CLIP test, NOT natural video."""
import json
from pathlib import Path
import subprocess
import sys

from selector import clip_reference, digest, replay

QUERIES = [
    dict(id="cat", object="animal", hypothesis="cat_visible", text="a photograph of a cat"),
    dict(id="coffee", object="drink", hypothesis="coffee_visible", text="a cup of coffee on a table"),
    dict(id="camera", object="person", hypothesis="photographer_visible", text="a photographer with a tripod"),
    dict(id="tea", object="drink", hypothesis="tea_visible", text="a cup of tea on a table")
]
# Display-order indices, half open; narrow events deliberately fall between 1 Hz ticks.
SHOTS = [
    (10, 26, "cat"), (55, 56, "coffee"), (62, 79, "camera"), (87, 100, "coffee"),
    (131, 132, "cat"), (157, 174, "cat"), (190, 204, "coffee"), (216, 224, "camera"),
    (249, 250, "camera")
]


def fixture(path):
    from PIL import Image, ImageOps
    from skimage import data

    images = {k: Image.fromarray(getattr(data, k)()).convert("RGB")
              for k in ("cat", "camera", "coffee", "astronaut", "rocket")}
    with subprocess.Popen([
        "ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-pixel_format", "rgb24",
        "-video_size", "256x256", "-framerate", "2", "-i", "-", "-an", "-pix_fmt", "yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-qp", "0", "-threads", "1", "-g", "8",
        "-bf", "0", "-video_track_timescale", "1000", str(path)
    ], stdin=subprocess.PIPE) as proc:
        for i in range(256):
            name = next((k for lo, hi, k in SHOTS if lo <= i < hi),
                        ("astronaut", "rocket")[(i // 24) % 2])
            # Mild camera movement, not a known frame hash lookup.
            frame = ImageOps.fit(images[name], (270, 270))
            x, y = i % 15, i * 7 % 15
            proc.stdin.write(frame.crop((x, y, x + 256, y + 256)).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("ffmpeg failed")


if __name__ == "__main__":
    root, weights, work = map(Path, sys.argv[1:])
    work.mkdir()
    movie = work / "probe.mp4"
    fixture(movie)
    (work / "queries.json").write_text(json.dumps(QUERIES))
    stats = dict(blip_selector_replay=replay(root), source_sha256=digest(movie))
    print(stats, flush=True)
    stats["clip_reference"] = clip_reference(root, weights, movie, QUERIES, work / "ref")
    (work / "reference.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(stats["clip_reference"])
