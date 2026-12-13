"""Small ablations and contract checks. No media, network or model required."""
from fractions import Fraction as F
import unittest

from contract import evaluate, expressed, mapped, nearest, observation, outcome, overlap, window
from fixtures import Stamp


def row(channel="asr", text="I saved the document", *, source="x", at=1, width=1,
        guard=0, indicator="draft", parent=None, png="native"):
    stream = {"asr": 1, "subtitle": 2}.get(channel, 0)
    stamp = Stamp(stream, at, "1/1", width)
    return observation(source, channel, "test", stamp, window(at, at+width, guard),
                       dict(png_sha256=png), dict(text=text, indicator=indicator, png_sha256=png),
                       "unit", ["fixture"], parent=parent)


def decision(*rows):
    return evaluate(rows, "x", window(0, 10))


class Contract(unittest.TestCase):
    def test_missing_failed_empty_unmatched(self):
        for key in ("failed", "dependency_missing", "unavailable", "unsupported", "not_run"):
            self.assertEqual(outcome(dict(status=key)), key)
        empty = dict(status="completed", items=[])
        self.assertEqual(outcome(empty), "checked_empty")
        self.assertEqual(outcome(dict(empty, unfiltered_items=[{}])), "no_match")
        self.assertEqual(outcome(dict(empty, cursor=4)), "page_empty")
        self.assertEqual(outcome({"status": "completed"}), "failed")

    def test_rational_time_and_origins(self):
        audio = Stamp(1, 270000, "1/48000", 1024)
        self.assertEqual(mapped(audio, 4000, 8000, "1/16000", "1/4"),
                         window("47/8", "49/8", "1/4"))
        self.assertEqual(Stamp(0, 3003, "1/90000", 3003).start, F(1001, 30000))
        with self.assertRaises(ValueError):
            mapped(audio, 5, 4, "1/16000", 0)
        with self.assertRaises(ValueError):
            mapped(audio, 0, 1, "0", 0)
        with self.assertRaises(ValueError):
            window(0, 1, -1)

    def test_irregular_pts_and_no_sample(self):
        frames = [Stamp(0, t, "1/1000", 10) for t in (0, 19, 601, 670, 980)]
        self.assertEqual(nearest(frames, window("1/2", "4/5"), window(0, 1)), 3)
        self.assertIsNone(nearest(frames, window("1/10", "1/2"), window(0, 1)))

    def test_touching_is_not_overlap(self):
        self.assertEqual(overlap(window(1, 2), window(2, 3)), "disjoint")
        result = decision(row(guard="1/4"), row("visual", at=2))
        self.assertEqual(result["links"][0]["alignment"], "possible")
        self.assertEqual(result["status_indicator"], "unresolved")

    def test_wrong_scope_or_semantics(self):
        for line in ["I saved money", "Would you save the document?", "I saved another file",
                     "I almost saved the document", "The document was not saved"]:
            self.assertIsNone(expressed(row(text=line)))
        self.assertIsNone(expressed(row("visual")))
        self.assertFalse(decision(row(source="y"), row("visual"))["cues"])
        self.assertFalse(decision(row(), row("visual", at=6))["links"])

    def test_same_root_is_one_visual_observation(self):
        frame = row("visual")
        ocr = row("ocr", parent=frame)
        self.assertEqual(ocr["root"], frame["root"])
        self.assertEqual(ocr["parent"], frame["id"])
        self.assertNotEqual(ocr["id"], frame["id"])
        self.assertEqual(decision(row(), frame, ocr, frame)["visual_roots"], 1)
        for bad in [dict(png="other"), dict(source="y"), dict(at=2), dict(width=2)]:
            with self.assertRaises(ValueError):
                row("ocr", parent=frame, **bad)

    def test_text_and_ocr_cannot_supply_pixels(self):
        status = decision(row(), row("subtitle"), row("ocr", parent=row("visual")))
        self.assertEqual(status["status_indicator"], "unresolved")
        self.assertEqual(status["visual_roots"], 0)
        self.assertEqual(status["button_press"], "unknown")

    def test_conflicting_tracks_stay_visible(self):
        result = decision(row(), row("subtitle", text="I did not save the document"))
        self.assertEqual(result["links"][0]["relation"], "conflict")
        self.assertEqual(result["persisted"], "unknown")
        self.assertEqual(result["status_indicator"], "unresolved")

    def test_ablate_text_and_visual(self):
        consistent = row("visual", indicator="stored")
        self.assertEqual(decision(consistent)["status_indicator"], "unresolved")
        self.assertEqual(decision(row())["status_indicator"], "unresolved")
        self.assertEqual(decision(row(), consistent)["status_indicator"], "consistent")
        self.assertEqual(decision(row(), consistent)["persisted"], "unknown")
        self.assertEqual(decision(row(), row("visual"))["status_indicator"], "conflict")
