"""Bounded single-decoder scheduler for the synthetic index experiment only."""
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Event
from unittest.mock import patch

from common_lab import TREE, check, digest, json_bytes, read, size, timed
import index_video
import resumable as original
from PIL import Image

MIB = 1024**2


def slots(requested, budget, pixels, length):
    # Estimate only. Raw RGB + decoded BGR/gray + float YCrCb and temporary workspace.
    reserve = pixels * (19 * length + 768)
    count = min(2, requested, budget // reserve)
    if count < 1:
        raise MemoryError("cannot admit a complete window")
    return count, reserve


class Pipeline:
    """One owner per output directory. Only the coordinator publishes receipts."""
    def __init__(self, workers=2, budget=256*MIB, *, hook=None, scope="synthetic-v1"):
        self.workers, self.budget = workers, budget
        self.scope = scope
        self.hook = hook or (lambda event, key: None)
        self.stop = Event()
        self.stats = dict(decoders=0, selected=0, peak_pending=0, published=[], reused=0)

    def guard(self):
        if self.stop.is_set():
            raise InterruptedError("cancelled synthetic index")

    def scan(self, video, out, fps, limit, width, seconds, disabled, interrupt_after):
        check(not interrupt_after, "use the lab cancellation event")
        self.guard()
        root = out / "checkpoints"
        root.mkdir(exist_ok=True)
        src, frames = original.describe(video, root, fps, limit, width, seconds, disabled)
        binding = dict(tree=TREE, scope=self.scope, source=digest((root/"source.json").read_bytes()))
        pin = root / "binding.json"
        if pin.exists():
            check(read(pin) == binding, "checkpoint outside this scope")
        else:
            check(not list(root.glob("window-*.json")), "unbound checkpoint")
            original.atomic(pin, binding)
        positions = {original.frame_key(src, row): i for i, row in enumerate(frames)}
        groups = defaultdict(list)
        for frame in frames:
            groups[int(frame["t"] // seconds)].append(frame)
        self.stats["lengths"] = list(map(len, groups.values()))
        missing = {}
        for key, group in groups.items():
            if self.valid(root, key):
                self.stats["reused"] += 1
            else:
                missing[key] = group
        if missing:
            height = max(8, round(src["probe"]["height"] * width / src["probe"]["width"]))
            count, reserve = slots(self.workers, self.budget, width*height, max(map(len, missing.values())))
            self.stats.update(slots=count, reserve=reserve)
            with TemporaryDirectory(dir=out) as temp:
                self.decode(video, root, Path(temp), missing, width, height, count, src, positions, disabled)
        self.guard()
        check(all(self.valid(root, key) for key in groups), "incomplete publication")
        # Let the real reader restore channel order, frame paths and global sample numbering.
        result = original.scan(video, out, fps, limit, width, seconds, disabled)
        check(result[-1] == len(groups), "reader rejected a receipt")
        return (*result[:-1], self.stats["reused"])

    @staticmethod
    def valid(root, key):
        receipt = root / f"window-{key}.json"
        proof = root / f"proof-{key}.json"
        try:
            pinned = read(proof)
            if digest(receipt.read_bytes()) != pinned["receipt"]:
                return False
            return pinned["images"] == {
                str(i): digest((root / f"{i}.png").read_bytes())
                for i in read(receipt)["nominated_indices"]}
        except (FileNotFoundError, KeyError, ValueError, TypeError):
            return False

    def process(self, key, group, pixels, folder, dims, src, positions, disabled):
        self.guard()
        self.hook("started", key)
        folder.mkdir()
        local = []
        for row, data in zip(group, pixels, strict=True):
            self.guard()
            path = folder / f'{row["source_frame"]}.png'
            Image.frombytes("RGB", dims, data).save(path)
            local.append(row | {"image": str(path)})
        pixels.clear()
        self.guard()
        channels, _, _ = original.nominate(original.sequence(local), src, disabled=disabled)
        self.guard()
        rows = {name: [r | {"sample": positions[r["frame_id"]], "analysis_window": key} for r in found]
                for name, found in channels.items()}
        source_indices = {original.frame_key(src, row): row["source_frame"] for row in group}
        wanted = sorted({source_indices[r["frame_id"]] for found in rows.values() for r in found})
        self.hook("finished", key)
        return folder, dict(nominated_indices=wanted, channels=rows)

    def publish(self, root, pending):
        key, future = pending.popleft()
        folder, receipt = future.result()
        self.hook("before_publish", key)
        self.guard()
        images = {}
        for idx in receipt["nominated_indices"]:
            path = folder / f"{idx}.png"
            images[str(idx)] = digest(path.read_bytes())
            os.replace(path, root / path.name)
        # A proof alone cannot be resumed. Publish the ordinary window receipt last.
        raw = json.dumps(receipt, ensure_ascii=False).encode()
        original.atomic(root / f"proof-{key}.json", dict(images=images, receipt=digest(raw)))
        self.guard()
        original.atomic(root / f"window-{key}.json", receipt)
        self.stats["published"].append(key)
        for path in folder.iterdir():
            path.unlink()
        folder.rmdir()

    def decode(self, video, root, temp, missing, w, h, count, src, positions, disabled):
        distinct = [r["source_frame"] for rows in missing.values() for r in rows]
        script = root / "select.ffilter"
        script.write_text(f"select='{original.select_expression(distinct)}',scale={w}:{h},format=rgb24",
                          encoding="ascii")
        argv = ["ffmpeg", "-v", "error", "-xerror", "-noautorotate", "-i", str(video), "-map", "0:v:0",
                "-/filter:v", str(script), "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
        pending = deque()
        self.stats["decoders"] += 1
        with ThreadPoolExecutor(count) as pool, TemporaryFile() as errors, \
             subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=errors) as reader:
            try:
                for key, group in missing.items():
                    if len(pending) == count:
                        self.publish(root, pending)
                    pixels = []
                    for row in group:
                        self.guard()
                        data = reader.stdout.read(w*h*3)
                        check(len(data) == w*h*3, "short RGB frame")
                        pixels.append(data)
                        self.stats["selected"] += 1
                    job = pool.submit(self.process, key, group, pixels, temp / str(key), (w, h),
                                      src, positions, disabled)
                    pending.append((key, job))
                    self.stats["peak_pending"] = max(self.stats["peak_pending"], len(pending))
                    self.hook("submitted", key)
                check(not reader.stdout.read(1) and reader.wait() == 0, "RGB decoder failed")
                while pending:
                    self.publish(root, pending)
            except BaseException:
                self.stop.set()
                for _, job in pending:
                    job.cancel()
                if reader.poll() is None:
                    reader.kill()
                reader.wait()
                raise


def build(video, out, pipeline=None):
    argv = ["index_video.py", "--video", str(video), "--out", str(out), "--keep-analysis"]
    with patch.object(sys, "argv", argv), redirect_stdout(StringIO()), \
         patch.object(index_video, "scan", pipeline.scan if pipeline else original.scan):
        index_video.main()


def signatures(out):
    manifest = read(out / "manifest.json")
    for k in ("catalog_path", "index_path", "wave_path", "analysis_path", "window_receipts_reused"):
        manifest.pop(k)
    files = [out/name for name in ("catalog.json", "index.json", "wave.json")]
    files.extend((out / "checkpoints").glob("window-*.json"))
    files.extend((out / "analysis").glob("*.png"))
    return dict(manifest=digest(json_bytes(manifest)), **{
        str(f.relative_to(out)): digest(f.read_bytes()) for f in files})


if __name__ == "__main__":
    video, out = map(Path, sys.argv[1:3])
    mode = sys.argv[3]
    if mode.endswith("-cv1"):
        import cv2
        cv2.setNumThreads(1)
        check(cv2.getNumThreads() == 1, "OpenCV worker setting")
        mode = mode.removesuffix("-cv1")
    controls = {"base": None, "one": (1, 256*MIB), "two": (2, 256*MIB), "pressure": (2, 128*MIB)}
    cfg = controls[mode]
    runner = Pipeline(*cfg) if cfg else None
    _, cost = timed(lambda: build(video, out, runner))
    print(json.dumps(dict(**cost, disk_bytes=size(out), **(runner.stats if runner else {}),
                          reused_manifest=read(out / "manifest.json")["window_receipts_reused"])))
