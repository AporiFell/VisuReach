import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from common_lab import digest, read
from pipeline import MIB, Pipeline, original, slots


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.video = self.root / "vfr.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=320x180:rate=4:duration=5", "-vf", "setpts=PTS+20+floor(N/3)",
                        "-fps_mode", "vfr", "-c:v", "libx264", "-bf", "0", "-threads", "1", self.video], check=True)
        self.out = self.root / "experiment"

    def run_scan(self, job, out=None, disabled=None):
        folder = out or self.out
        folder.mkdir(exist_ok=True)
        return job.scan(self.video, folder, 5.0, 0, 320, 2, disabled or [], 0)

    def compare(self):
        ref = self.root / "reference"
        self.run_scan(original, ref)
        def signature(folder):
            return {p.name: digest(p.read_bytes()) for p in (folder/"checkpoints").iterdir()
                    if p.name.startswith("window-") or p.suffix == ".png"}
        self.assertEqual(signature(ref), signature(self.out))

    def test_unavailable_duration_remains_an_error(self):
        self.video = self.root / "vfr.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=320x180:rate=4:duration=5", "-vf", "setpts=PTS+20+floor(N/3)",
                        "-fps_mode", "vfr", "-c:v", "ffv1", self.video], check=True)
        probe = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_frames", "-select_streams", "v:0",
            "-show_entries", "frame=duration_time,pkt_duration_time", "-of", "json", self.video]))
        tail = probe["frames"][-1]
        if float(tail.get("duration_time", tail.get("pkt_duration_time", 0)) or 0) > 0:
            self.skipTest("this muxer supplies a last-frame duration")
        for job in (original, Pipeline()):
            with self.assertRaisesRegex(ValueError, "Missing last-frame duration"):
                self.run_scan(job)

    def test_admission_and_order(self):
        self.assertEqual(slots(8, 256*MIB, 320*180, 60)[0], 2)
        self.assertEqual(slots(2, 128*MIB, 320*180, 60)[0], 1)
        with self.assertRaises(MemoryError):
            slots(2, 1, 320*180, 60)
        later = Event()
        finished = []

        def interleave(event, key):
            if event == "started" and key == 2:
                self.assertTrue(later.wait(20))
            if event == "finished":
                finished.append(key)
                if key == 3:
                    later.set()

        job = Pipeline(hook=interleave)
        frames, src, channels, count, reused = self.run_scan(job)
        self.assertEqual((src["start"], count, reused), (5.0, 4, 0))
        self.assertGreater(len({b["pts"]-a["pts"] for a, b in zip(frames, frames[1:])}), 1)
        self.assertTrue(channels)
        self.assertEqual(finished[0], 3)
        self.assertEqual(job.stats["published"], [2, 3, 4, 5])
        self.assertEqual((job.stats["decoders"], job.stats["selected"]), (1, len(frames)))
        self.compare()

    def test_cancel_resume_damage_and_binding(self):
        def stop(event, key):
            if (event, key) == ("before_publish", 3):
                job.stop.set()

        job = Pipeline(hook=stop)
        with self.assertRaises(InterruptedError):
            self.run_scan(job)
        self.assertEqual(job.stats["published"], [2])
        self.assertEqual(list(self.out.iterdir()), [self.out/"checkpoints"])
        retry = Pipeline()
        self.assertEqual(self.run_scan(retry)[-1], 1)
        self.assertEqual(retry.stats["published"], [3, 4, 5])
        self.compare()
        for what in ("missing", "same_length", "receipt"):
            cache = self.out / "checkpoints"
            window = cache / "window-3.json"
            idx = read(window)["nominated_indices"][0]
            path = cache / f"{idx}.png"
            if what == "missing":
                path.unlink()
            elif what == "same_length":
                path.write_bytes(b"0"*path.stat().st_size)
            else:
                window.write_text(json.dumps({}))
            repair = Pipeline()
            self.assertEqual(self.run_scan(repair)[-1], 3)
            self.assertEqual(repair.stats["published"], [3])
            self.compare()
        with self.assertRaises(ValueError):
            self.run_scan(Pipeline(scope="new-task"))
        with self.assertRaises(ValueError):
            self.run_scan(Pipeline(), disabled=["D6"])

    def test_failed_worker(self):
        def fail(event, key):
            if (event, key) == ("finished", 3):
                raise RuntimeError("worker failed")

        job = Pipeline(hook=fail)
        with self.assertRaisesRegex(RuntimeError, "worker failed"):
            self.run_scan(job)
        self.assertEqual(job.stats["published"], [2])
        self.assertEqual(self.run_scan(Pipeline())[-1], 1)
        self.compare()
