import unittest
from relation_preflight import estimate


class RelationPreflight(unittest.TestCase):
    def test_hour_floor(self):
        meta = {"width": 1920, "height": 1080, "time_base": "1/30"}
        rows = (dict(frame=i, pts=i, seconds=i/30) for i in range(108000))
        x = estimate(meta, rows, spatial=True)
        self.assertEqual(x["analysis_wh"], [320, 180])
        self.assertEqual(x["full_frames"], 108000)
        self.assertEqual(x["largest_window_frames"], 900)
        self.assertEqual(x["gray_payload_bytes"], 6_220_800_000)
        self.assertEqual(x["bgr_payload_bytes"], 18_662_400_000)
        self.assertEqual(x["spatial_photo_payload_bytes"], 622_080_000)
        self.assertFalse(x["is_peak_rss"])

    def test_uses_actual_window_counts_and_explicit_spatial(self):
        meta = {"width": 1920, "height": 1080, "time_base": "1/1000"}
        rows = [dict(frame=i, pts=p, seconds=p/1000) for i,p in enumerate((0, 29999, 30000, 30001, 30002, 61001))]
        a, b = (estimate(meta, rows, spatial=mode) for mode in (False, True))
        self.assertEqual(a["largest_window_frames"], 3)
        self.assertEqual(a["spatial_photo_payload_bytes"], 0)
        self.assertEqual(b["spatial_photo_payload_bytes"], 3*320*180*12)
        self.assertEqual(b["full_frames"], 6)
        with self.assertRaises(ValueError):
            estimate(meta, rows[1:], spatial=True)
        with self.assertRaises(ValueError):
            estimate(meta, rows[:2] + [dict(frame=2,pts=29999,seconds=29.999)], spatial=False)


if __name__ == "__main__":
    unittest.main()
