"""Pixel floors for the pinned global relations path; never probes/decodes media.

Feed an already-bound EvidenWeft clock. This is a reject/defer hint, not a
reservation or an assertion about peak memory. It must not change support.
"""
from collections import Counter
import math
from fractions import Fraction


def estimate(stream, clock, *, spatial):
    width, height = stream["width"], stream["height"]
    if not (type(width) is type(height) is int and min(width, height) > 0):
        raise ValueError("invalid source shape")
    if type(spatial) is not bool:
        raise ValueError("spatial must be explicit")
    time_base = Fraction(stream["time_base"])
    if time_base <= 0:
        raise ValueError("invalid time base")
    analysis_width = 320
    # Keep the upstream multiplication/division/rounding order.
    analysis_height = max(8, round(analysis_width * height / width))
    windows = Counter()
    previous = None
    for ordinal, row in enumerate(clock):
        pts, seconds = row["pts"], row["seconds"]
        if (
            type(pts) is not int or type(row["frame"]) is not int
            or row["frame"] != ordinal or (previous is not None and pts <= previous)
            or not math.isfinite(seconds)
        ):
            raise ValueError("expected a complete, ordered source clock")
        previous = pts
        # Do not correct the pinned partition in a resource-only estimate.
        windows[int(seconds // 30)] += 1
    count = sum(windows.values())
    if not count:
        raise ValueError("empty clock")
    area = analysis_width * analysis_height
    gray = count * area
    bgr = 3 * gray
    largest = max(windows.values())
    spatial_photo = 12 * area * largest if spatial else 0
    return {
        "analysis_wh": [analysis_width, analysis_height],
        "full_frames": count,
        "largest_window_frames": largest,
        "gray_payload_bytes": gray,
        "bgr_payload_bytes": bgr,
        "spatial_photo_payload_bytes": spatial_photo,
        "concurrent_pixel_floor_bytes": bgr + gray + spatial_photo,
        "is_peak_rss": False,
    }
