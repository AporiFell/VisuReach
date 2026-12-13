from dataclasses import replace
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from common_lab import WINDOWS, fixture, index, json_bytes, read
from overlap import Book, Scope, Session, bridge


class ProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.video = fixture(cls.root / "media")
        cls.folder = cls.root / "index"
        index(cls.video, cls.folder)
        cls.scope = Scope("session", "task", 11)

    def reference(self, folder, start, end):
        return bridge.research(dict(action="triggers", catalog=folder/"catalog.json",
                                    analysis=folder/"analysis", start=start, end=end))

    def compare(self, folder, requests):
        arms = [Session(folder, self.scope, mode) for mode in ("project", "shared", "pressure")]
        for bounds in requests:
            value = self.reference(folder, *bounds)
            for arm in arms:
                self.assertEqual(json_bytes(arm.run(self.scope, *bounds)), json_bytes(value))
            yield value

    def test_empty_gap_crossing_touch_and_full(self):
        empty, crossing, touch, full, clamped = self.compare(
            self.folder, [(2.25, 2.5), (.4, .4), (.833333, .833333), (0, 6), (7, 6)])
        self.assertEqual(clamped, empty)
        self.assertEqual(empty["candidates"], [])
        self.assertTrue(empty["outside_catalogue"])
        self.assertTrue(any(r["start"] < .4 < r["end"] for r in crossing["items"]))
        self.assertTrue(any(.833333 in (r["start"], r["end"]) for r in touch["items"]))
        self.assertEqual(len(full["candidates"]), 37)
        self.assertEqual(empty["outside_catalogue"], full["outside_catalogue"])

    def test_no_usable_pairs_vs_no_rows(self):
        folder = self.root/"fallback"
        shutil.copytree(self.folder, folder)
        catalog = folder/"catalog.json"
        data = read(catalog)
        for row in data["frames"]:
            row["nominations"] = []
        catalog.write_bytes(json_bytes(data))
        point, full, outside = self.compare(folder, [(.4, .4), (0, 6), (7, 8)])
        self.assertEqual([r["kind"] for r in point["items"]], ["no_frozen_visual_trigger"])
        self.assertEqual(len(full["items"]), len(data["frames"])-1)
        self.assertEqual(outside["items"], [])
        data["frames"] = []
        catalog.write_bytes(json_bytes(data))
        empty, = self.compare(folder, [(0, 6)])
        self.assertEqual((empty["items"], empty["outside_catalogue"]), ([], []))

    def test_pair_direction_mutability_and_scope(self):
        s = Session(self.folder, self.scope, "shared")
        args = dict(catalog=s.catalog, analysis=s.analysis)
        book = Book(args, s)
        a, b = list(book.by)[:2]
        first = book.compare(a, b)
        original = json_bytes(first)
        first["quality"].clear()
        again = Book(args, s)
        self.assertEqual(json_bytes(again.compare(a, b)), original)
        again.compare(b, a)
        self.assertEqual((s.stats["pair_hits"], s.stats["comparisons"]), (1, 2))
        with self.assertRaises(ValueError):
            again.image(a)[1][0, 0] = 0
        for change in (dict(session="other"), dict(task="other"), dict(grant_epoch=12),
                       dict(channel="delivery")):
            with self.assertRaises(PermissionError):
                s.run(replace(self.scope, **change), *WINDOWS[0])
        s.close()
        with self.assertRaises(PermissionError):
            s.run(self.scope, *WINDOWS[0])
        self.assertEqual(s.images.used + s.pairs.used, 0)

    def test_invalidation_including_off_window(self):
        for name in ("source", "catalog", "required", "outside", "missing"):
            with self.subTest(name=name):
                s = Session(self.folder, self.scope, "shared")
                s.run(self.scope, 0, 1)
                self.assertGreater(s.images.used, 0)
                path = dict(source=s.source, catalog=s.catalog, required=s.analysis/"0.png",
                            outside=s.analysis/"71.png", missing=s.analysis/"0.png")[name]
                data = path.read_bytes()
                try:
                    if name == "missing":
                        path.unlink()
                    else:
                        path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
                    with self.assertRaises(FileNotFoundError if name == "missing" else ValueError):
                        s.run(self.scope, 0, 1)
                    self.assertTrue(s.closed)
                    self.assertEqual(s.images.used + s.pairs.used, 0)
                finally:
                    path.write_bytes(data)

    def test_repeated_fixed_windows(self):
        s = Session(self.folder, self.scope, "shared")
        small = Session(self.folder, self.scope, "pressure")
        for bounds in WINDOWS * 2:
            expected = json_bytes(self.reference(self.folder, *bounds))
            for arm in (s, small):
                self.assertEqual(json_bytes(arm.run(self.scope, *bounds)), expected)
        self.assertEqual(s.stats["comparisons"], 30)
        self.assertEqual(s.stats["pair_hits"], 56)
        for store in (small.pairs, small.images):
            self.assertGreater(store.evictions, 0)
            self.assertLessEqual(store.peak, store.limit)
