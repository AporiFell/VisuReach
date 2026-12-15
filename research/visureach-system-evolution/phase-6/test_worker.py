"""Exercise dependency selection in fresh worker interpreters, without model assets."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase-2"))
from fixtures import SHIFT, generate

WORKER = HERE.parents[2] / "video_observer_offline060/python/evidence.py"


class Worker(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.png = self.root / "marker.png"
        Image.new("RGB", (16, 16), "red").save(self.png)

    def invoke(self, operation, **request):
        path = self.root / "request.json"
        path.write_text(json.dumps(request, default=str))
        process = subprocess.run([sys.executable, "-B", "-X", "utf8", "-X", "importtime",
                                  WORKER, operation, path], check=True, capture_output=True,
                                 cwd=self.root, timeout=45, encoding="utf8")
        modules = {line.rsplit("|", 1)[-1].strip().split(".")[0]
                   for line in process.stderr.splitlines() if line.startswith("import time:")}
        self.assertIn("argparse", modules)  # Avoid a vacuous exclusion on an unreadable trace.
        if operation in ("text", "ocr", "crop"):
            self.assertFalse(modules & {"cv2", "numpy", "if16_research", "p1", "p14_scene_prototypes"})
            self.assertEqual("PIL" in modules, operation == "crop")
        return json.loads(process.stdout)

    def test_tracks(self):
        clip = generate(self.root / "input", SHIFT)
        args = dict(source=clip.path, ffmpeg=shutil.which("ffmpeg"), ffprobe=shutil.which("ffprobe"),
                    start=8.125, end=8.5)
        # The 0.6 audit counted edge contact. Since rc.4 the query needs positive overlap.
        result = self.invoke("text", channel="subtitle", **args)
        self.assertEqual(result["items"], [])
        result = self.invoke("text", channel="subtitle", **(args | {"start": 8.124}))
        self.assertEqual(result["items"], [
            dict(start_seconds=5.375, end_seconds=8.125, text=SHIFT.caption)])
        self.assertEqual(self.invoke("text", channel="asr", **args)["status"], "dependency_missing")

    def test_missing_ocr(self):
        result = self.invoke("ocr", path=self.png, executable=self.root / "uninstalled")
        self.assertEqual(result["status"], "dependency_missing")

    def test_crop(self):
        target = self.root / "out.png"
        result = self.invoke("crop", path=self.png, native_xywh=[1, 2, 3, 4], scale=2, out=target)
        self.assertEqual(result, dict(status="completed", width=6, height=8))
        with Image.open(target) as image:
            self.assertEqual(image.getcolors(), [(48, (255, 0, 0))])

    def test_semantic_without_assets(self):
        result = self.invoke("semantic", assets=self.root)
        self.assertEqual(result["status"], "dependency_missing")

    def test_worker_without_site_packages(self):
        # Only a worker diagnostic. A normal full index still needs the vision dependencies.
        clip = generate(self.root / "input", SHIFT)
        other = self.root / "other.png"
        Image.new("RGB", (16, 16), "green").save(other)
        requests = {
            "text": dict(source=clip.path, channel="subtitle", start=5, end=8,
                         ffmpeg=shutil.which("ffmpeg"), ffprobe=shutil.which("ffprobe")),
            "ocr": dict(path=self.png, language="eng"),
            "crop": dict(path=self.png, native_xywh=[0, 0, 4, 4], scale=1, out=self.root / "out.png"),
            "pair": dict(paths=[self.png, other], root="dependency-check"),
        }
        path = self.root / "request.json"
        for name, request in requests.items():
            with self.subTest(operation=name):
                path.write_text(json.dumps(request, default=str))
                output = subprocess.check_output([sys.executable, "-B", "-E", "-S", WORKER, name, path],
                                                 cwd=self.root, timeout=45)
                expected = "completed" if name in ("text", "ocr") else "dependency_missing"
                self.assertEqual(json.loads(output)["status"], expected)


if __name__ == "__main__":
    unittest.main()
