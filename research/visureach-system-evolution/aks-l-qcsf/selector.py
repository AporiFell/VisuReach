"""External AKS reference adapter. No vendored code, public scores or weights."""
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time

PIN = "b0b8a58fedf1d05d78151e2969cecde60e83721d"
FILES = {
    "frame_select.py": "594557130aa702fb1c3eafae9df120514d36e9684443b415e0483dce14b4f149",
    "feature_extract.py": "51ef07af8c5a6e5a195ac71aadf5174cae07fbb258caf2d7ba90effddeab7d6f",
    "outscores/longvideobench/blip/frames.json": "d7b866856da7580553c8b3bb3334c4147297258737bed051192315164963debd",
    "outscores/longvideobench/blip/scores.json": "1abb68f9f371d5891050023a0250ed583457141c79fd3c9b37c9fdc3edb57475",
    "selected_frames/longvideobench/blip/selected_frames.json": "bb261e962c5452a66349c881de57414c25519cb3c2cf80b2afc357f273c8d75a"
}


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def checked(root, name):
    f = Path(root).resolve() / name
    if digest(f) != FILES[name]:
        raise ValueError("unrecognized AKS file: " + name)
    return f


def run(command, cwd):
    def cpu():
        r = resource.getrusage(resource.RUSAGE_CHILDREN)
        return r.ru_utime + r.ru_stime

    t, c = time.perf_counter(), cpu()
    subprocess.run(command, check=True, cwd=cwd, env=dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1"))
    return dict(wall_s=round(time.perf_counter() - t, 5), cpu_s=round(cpu() - c, 5))


def select(root, scores, frames, count=64, model="clip", depth=None):
    """Use trusted, frozen upstream CLI directly; do not repair upstream edge cases."""
    if model not in ("clip", "blip") or type(count) is not int or count < 1:
        raise ValueError("invalid selector parameters")
    with tempfile.TemporaryDirectory() as work:
        timing = run([sys.executable, "-IB", str(checked(root, "frame_select.py")),
                      "--extract_feature_model", model, "--score_path", str(Path(scores).resolve()),
                      "--frame_path", str(Path(frames).resolve()), "--max_num_frames", str(count),
                      "--output_file", work] + ([] if depth is None else ["--all_depth", str(depth)]), work)
        result = Path(work) / "longvideobench" / model / "selected_frames.json"
        return json.loads(result.read_text()), dict(timing, sha256=digest(result))


def replay(root, depth=None):
    b = "outscores/longvideobench/blip/"
    scores, frames = [checked(root, b + x + ".json") for x in ("scores", "frames")]
    published = checked(root, "selected_frames/longvideobench/blip/selected_frames.json")
    ref = json.loads(published.read_text())
    got, metrics = select(root, scores, frames, model="blip", depth=depth)
    n = [len(s) for s in json.loads(frames.read_text())]
    if len(got) != len(ref) or len(ref) != len(n):
        raise ValueError("row count changed")
    return dict(pin=PIN, depth=depth, rows=len(n), passthrough=sum(k < 64 for k in n), frame_query_pairs=sum(n), max_candidates=max(n),
                identical_rows=sum(a == b for a, b in zip(ref, got)),
                published_sha256=digest(published), underfilled_if_n_ge64=sum(
                    k >= 64 and len(g) < 64 for k, g in zip(n, got)), **metrics)


def clip_reference(root, weights, video, queries, dest, duration=128):
    """Run the official CLIP branch on CPU; skip unused imports and convert decord.NDArray explicitly."""
    from aks_clip import check_assets
    weights = check_assets(weights)
    work = Path(dest).resolve()
    work.mkdir()
    (work / "openai").mkdir()
    (work / "openai/clip-vit-base-patch32").symlink_to(Path(weights).resolve())
    (work / "videos").mkdir()
    (work / "videos/probe.mp4").symlink_to(Path(video).resolve())
    (work / "results").mkdir()
    (work / "lvb_val.json").write_text(json.dumps([
        dict(question=q["text"], video_path="probe.mp4", duration=duration) for q in queries]))
    source = checked(root, "feature_extract.py").read_text()
    # LAVIS, cv2 are imported unconditionally yet never referenced on the CLIP path.
    # Hash-pinned external research input, run in scratch only, not distributed.
    adapted = "\n".join(line for line in source.splitlines()
                        if not line.startswith(("from lavis.", "import cv2")))
    adapted = adapted.replace("np.array(vr[j*int(fps)])", "vr[j*int(fps)].asnumpy()")
    (work / "reference.py").write_text(adapted + "\n")
    timing = run([sys.executable, "-IB", "reference.py", "--device", "cpu",
                  "--dataset_path", ".", "--output_file", "results",
                  "--extract_feature_model", "clip"], work)
    b = work / "results/longvideobench/clip"
    chosen, stats = select(root, b / "scores.json", b / "frames.json")
    (work / "selection.json").write_text(json.dumps(chosen))
    return dict(feature_extract=timing, selector=stats, scores_sha256=digest(b / "scores.json"),
                frames_sha256=digest(b / "frames.json"), upstream=PIN,
                python_child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
