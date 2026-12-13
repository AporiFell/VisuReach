"""Accept only source-bound claims through actual registered tools."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab import SCENES, fixture, session
from advisor import Need, View, advise
from exercise import exercise
from trials import BOUNDED, FIND, FIRST, Request, trial


class EntryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_task(self, i, request, arm="adaptive"):
        clip = fixture(self.root/("media"+str(i)+arm), SCENES[i])
        return trial(self.root/("host"+str(i)+arm), clip, request, arm)

    def test_guide_computation_reread_and_parent(self):
        self.assertEqual(exercise()["visual_roots"], 1)

    def test_registry_disable_is_local(self):
        with session(self.root/"restricted", self.root, evidenceSearch=False, changeNavigation=False) as client:
            self.assertNotIn("evidence_search", client.tools)
            self.assertNotIn("change_search", client.tools)
            pts = tuple(range(0, 100, 10))
            given = View(pts, "1/1000", pts, "unknown", "unseen_frames", analysis_roi=(8, 8, 24, 24))
            self.assertEqual(advise(Need("exists"), given, client.tools).choice.tool, "delivery_request")

    def test_empty_keyword_and_catalog_still_extend(self):
        row = self.run_task(2, FIND)
        self.assertEqual(row["channels"], {"subtitle": "no_match"})
        self.assertEqual([s["total"] for s in row["trace"] if "total" in s], [0])
        self.assertEqual(row["witness"], 5375)
        self.assertEqual(row["status"], "present")

    def test_first_requires_prefix_and_respects_occlusion(self):
        local = self.run_task(4, FIRST, "local")
        self.assertEqual((local["status"], local["witness"]), ("unknown", 5750))
        self.assertEqual(local["trace"][-1]["decision"], "pause")
        earlier = self.run_task(4, FIRST)
        self.assertEqual(earlier["witness"], 5250)
        self.assertEqual(earlier["proof"], (5000, 5125, 5250))
        masked = self.run_task(5, FIRST)
        self.assertEqual(masked["unreadable"], (5250,))
        self.assertEqual(masked["trace"][-1]["decision"], "stop_unknown")
        self.assertEqual(masked["status"], "unknown")

    def test_authorized_window(self):
        result = self.run_task(3, BOUNDED)
        self.assertEqual(result["status"], "absent_on_frame_set")
        self.assertEqual(result["read_pts"], list(range(5250, 6750, 125)))

    def test_conflict_vs_agreement(self):
        task = Request("Compare the save subtitle with the visible marker at 5750.", Need("compare", 5750))
        for i, expected in ((0, "agreement"), (1, "conflict")):
            row = self.run_task(i, task)
            self.assertEqual(row["status"], expected)
            self.assertEqual(row["read_pts"], [5750])
            self.assertTrue(row["reviewed"])

    def test_no_visual_substitute(self):
        row = self.run_task(0, Request("Is the statement spoken?", Need("speech")))
        self.assertEqual(row["tools"], {"video_text_search": 1})
        self.assertEqual(row["reason"], "dependency_missing")
        row = self.run_task(1, Request("Were the bytes actually saved?", Need("persistence")))
        self.assertEqual(row["tools"], {})
        self.assertEqual(row["status"], "unknown")
