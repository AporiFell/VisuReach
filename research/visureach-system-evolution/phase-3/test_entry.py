"""Drive real offline MCP, compare full stored triggers and independently check images."""
import base64
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from common_lab import WINDOWS, digest, fixture, json_bytes, server
from mcp import ToolFailure
from overlap import Scope, Session

PTS = [0, 3072, 1024]
BOXES = [[30, 30, 90, 90], [500, 60, 80, 80]]


def attachment(block):
    data = base64.b64decode(block["data"], validate=True)
    with Image.open(BytesIO(data)) as raw:
        return digest(data), raw.convert("RGB")


class EntryTest(unittest.TestCase):
    def test_mcp(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            video = fixture(root/"source")
            host = root / "host"
            with server(host, video.parent) as client:
                client.call("video_open", path=str(video))
                client.call("observation_goal", goal="Check overlapping synthetic changes and two local regions")
                catalog, = (host / "cache").rglob("catalog.json")
                ref = self.triggers(client, catalog.parent, host)
                ids = self.originals(client, video)
                self.regions(client, ids[-1])
                derived = self.crop(client, ids)
            # A second real MCP session can reopen the same video, never inherit the first ledger.
            with server(host, video.parent) as client:
                client.call("video_open", path=str(video))
                for previous in (ref, ids[0], derived):
                    with self.assertRaises(ToolFailure):
                        client.call("evidence_reference", ids=[previous])

    def triggers(self, client, folder, host):
        scope = Scope("mcp-control", "overlap", 1)
        session = Session(folder, scope, "shared")
        refs = []
        for lo, hi in WINDOWS * 2:
            actual = client.value("change_triggers", start=lo, end=hi, page_size=4)
            ref = actual.pop("result_ref")
            path, = host.rglob(ref + ".json")
            self.assertEqual("vo-" + digest(path.read_bytes()), ref)
            saved = json.loads(path.read_bytes())
            self.assertEqual(saved["channel"], "computed")
            self.assertEqual(actual, saved["data"])
            replay = json.loads(json_bytes(session.run(scope, lo, hi)))
            n = len(replay["items"])
            replay.update(items=replay["items"][:4], total=n, cursor=0, next_cursor=4 if n > 4 else None)
            self.assertEqual(actual, replay)
            if not refs:
                first = actual["items"][0]["trigger_id"]
            refs.append(ref)
        session.close()
        self.assertEqual(refs[:3], refs[3:])
        result = client.value("change_recheck", trigger_result_ref=refs[0], trigger_id=first,
                              start=0, end=1, fps=3)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["trigger_id"], first)
        self.assertTrue(result["actual_source_pts"])
        return refs[0]

    def originals(self, client, video):
        clock = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_frames",
            "-show_entries", "frame=pts:stream=time_base", "-of", "json", video]))
        raw = subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", "-noautorotate",
                                       "-i", video, "-map", "0:v:0", "-fps_mode", "passthrough",
                                       "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"])
        stride = 640*360*3
        self.assertEqual(len(raw), stride*len(clock["frames"]))
        copies = []
        for _ in range(2):
            text, *items = client.call("delivery_request", pts=PTS, reason="Verify selected frame pixels")
            stamps = re.findall(r"\bpts=(-?\d+) .*?source_frame=(\d+) .*?evidence_id=(\S+)", text["text"])
            self.assertEqual([int(s[0]) for s in stamps], PTS)
            receipts = []
            for (pts, index, eid), item in zip(stamps, items, strict=True):
                i = int(index)
                self.assertEqual(int(pts), clock["frames"][i]["pts"])
                sha, image = attachment(item)
                self.assertEqual(image.size, (640, 360))
                self.assertEqual(image.tobytes(), raw[i*stride:(i+1)*stride])
                receipts.append((eid, sha))
            copies.append(receipts)
        self.assertEqual(*copies)
        self.parent_pixels = Image.frombytes("RGB", (640, 360), raw[:stride])
        ids = [r[0] for r in copies[0]]
        self.assertEqual(len(set(ids)), 3)
        proof = client.value("claim_verify", evidence_ids=ids)
        self.assertEqual(proof["source_integrity"], "verified")
        self.assertEqual(proof["video_sha256"], digest(video.read_bytes()))
        self.assertEqual(proof["semantic_support"], "requires_independent_review")
        for i, (item, (eid, sha)) in enumerate(zip(proof["items"], copies[0], strict=True)):
            self.assertEqual(item["evidence_id"], eid)
            self.assertEqual(item["frame"]["time_base"], clock["streams"][0]["time_base"])
            self.assertEqual(item["frame"]["pts"], PTS[i])
            self.assertEqual(item["original_sha256"], item["redecoded_sha256"])
            self.assertNotEqual(item["original_sha256"], sha)
        self.native = proof["items"][0]["original_sha256"]
        return ids

    def regions(self, client, target):
        def measure(boxes):
            result = client.value("relation_figure2", pts=PTS[-1], incremental=True,
                                  context_pts=PTS[:2], regions_native=boxes)
            self.assertEqual(result["evidence_id"], target)
            self.assertEqual(result["figure2"]["physical_identity_or_contact"], "unknown")
            self.assertEqual([r["pts"] for r in result["source_originals"]], sorted(PTS))
            return {root: (node["box"], node["contrast"], node["appearance"])
                    for node in result["figure2"]["nodes"] for root in node["roots"]
                    if root.startswith("ROI:")}

        both = measure(BOXES)
        left = measure([BOXES[0]])
        right = measure([BOXES[1]])
        self.assertEqual(len(both), 2)
        self.assertEqual(both, left | right)
        self.assertEqual(both, measure(BOXES[::-1]))
        self.assertEqual(left, measure([BOXES[0]]*2))
        for x, y, w, h in BOXES:
            self.assertEqual(both[f"ROI:{target}:{x},{y},{w},{h}"][0], [x//2, y//2, w//2, h//2])

    def crop(self, client, ids):
        text, image = client.call("evidence_crop", evidence_id=ids[0], native_xywh=BOXES[0],
                                  scale=1, reason="Check the left patch at native scale")
        derived = json.loads(text["text"])
        sha, pixels = attachment(image)
        self.assertEqual(derived["parent_evidence_id"], ids[0])
        self.assertEqual(derived["parent_png_sha256"], self.native)
        self.assertEqual(derived["attachment_sha256"], sha)
        self.assertEqual(pixels.tobytes(), self.parent_pixels.crop((30, 30, 120, 120)).tobytes())
        key = derived["derived_id"]
        proof = client.value("claim_verify", evidence_ids=[ids[0], key])
        self.assertEqual(proof["source_integrity"], "mixed_evidence_scope")
        original, child = proof["items"]
        self.assertEqual(child["allowed_scopes"], ["visual_region"])
        self.assertEqual(child["parent_verification"], original)
        self.assertIs(child["crop_pixels_recomputed"], False)
        self.assertIs(child["original_verified"], False)
        return key
