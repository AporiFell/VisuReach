"""End-to-end checks. Run from this directory with the dependencies listed in the handoff."""
from fractions import Fraction as F
from pathlib import Path
import tempfile
import unittest

from contract import outcome
from fixtures import Case, SHIFT, SUPPORT, ZERO, ffmpeg, generate
from mcp import server
from run import experiment, subtitle


class Baseline(unittest.TestCase):
    def test_source_clocks_and_spoken_only_target(self):
        for case in (ZERO, SHIFT):
            with self.subTest(case=case.name), tempfile.TemporaryDirectory() as temp:
                result = experiment(Path(temp), case)
                sub, audio, frame, ocr = result["observations"]
                self.assertEqual([r["channel"] for r in (sub, audio, frame, ocr)],
                                 ["subtitle", "asr", "visual", "ocr"])
                self.assertEqual([a["state"] for a in result["attempts"][:3]],
                                 ["no_match", "dependency_missing", "hit"])
                self.assertEqual(audio["quality"], "uncalibrated_hypothesis")
                self.assertEqual(audio["payload"]["text"], "i saved the document")
                self.assertEqual(F(audio["span"]["start"])-F(case.audio_ms, 1000), F(66, 100))
                self.assertEqual(F(audio["span"]["end"])-F(case.audio_ms, 1000), F(222, 100))
                self.assertEqual(frame["anchor"]["pts"], 1500 if case == ZERO else 7000)
                self.assertEqual(ocr["payload"]["items"][0]["text"], "DRAFT")
                self.assertEqual(ocr["raw"]["png_sha256"], frame["payload"]["png_sha256"])
                self.assertEqual(ocr["parent"], frame["id"])
                self.assertEqual(result["finding"]["status_indicator"], "conflict")
                self.assertEqual(result["finding"]["button_press"], "unknown")
                self.assertEqual(result["finding"]["persisted"], "unknown")

    def test_caption_routes_without_speech(self):
        with tempfile.TemporaryDirectory() as temp:
            result = experiment(Path(temp), SUPPORT)
            self.assertEqual(result["attempts"][1]["state"], "not_run")
            self.assertEqual(result["observations"][-1]["payload"]["items"][0]["text"], "STORED")
            self.assertEqual(result["finding"]["status_indicator"], "consistent")
            self.assertEqual(result["finding"]["button_press"], "unknown")
            self.assertEqual(result["finding"]["persisted"], "unknown")

    def test_track_absence_and_boundary(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            clip = generate(root / "media", SHIFT)
            video = clip.path.with_name("video-only.mkv")
            ffmpeg("-i", clip.path, "-map", "0:v", "-c", "copy", video)
            with server(root / "host", clip.path.parent) as client:
                self.assertNotIn("use_cookies", client.schemas["video_open"]["properties"])
                client.call("video_open", path=str(clip.path))
                for delta, expected in [(0, "hit"), (0.001, "checked_empty")]:
                    response = client.value("video_text_search", channel="subtitle",
                                            start=float(clip.cue.end)+delta, end=8.75)
                    self.assertEqual(outcome(response), expected)
                client.call("video_open", path=str(video))
                for channel in ("asr", "subtitle"):
                    response = client.value("video_text_search", channel=channel)
                    self.assertEqual(outcome(response), "unavailable")

    def test_leading_audio_and_failed_ocr(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            clip = generate(root / "media", Case("lead", 5250, 5000, 5375))
            self.assertLess(clip.format_start, clip.frames[0].start)
            with server(root / "host", clip.path.parent,
                        tesseractPath=str(root / "not-installed")) as client:
                client.call("video_open", path=str(clip.path))
                response = client.value("video_text_search", channel="subtitle")
                row = subtitle(clip, response)
                self.assertEqual(F(row["span"]["start"]), F(43, 8))
                self.assertEqual(row["raw"]["format_origin"], "5")
                missing = client.value("frame_ocr", pts=clip.frames[4].pts, language="eng")
                self.assertEqual(outcome(missing), "dependency_missing")
            with server(root / "ocr", clip.path.parent) as client:
                client.call("video_open", path=str(clip.path))
                failed = client.value("frame_ocr", pts=clip.frames[4].pts, language="phase2_uninstalled")
                self.assertEqual(outcome(failed), "failed")
