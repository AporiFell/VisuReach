"""Offline LAB-1 *metrics*, never an authorization or evidence API.

Pass only proposal records projected onto the five frozen address fields.
score_verified measures outcomes AFTER a separate independent observation;
it cannot itself certify observation or authorize exclusion.
"""
ROLES = ("contact_0", "contact_1", "route", "before", "after")
HYPOTHESES = ("port_0", "port_1", "external")
BUDGET = {"boxes": 6, "roots": 6, "area_each": 400}
PIXEL_LIMIT = 5 * 48 * 176 * 112


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_scan(decoded_frames, pixel_reads):
    require(type(decoded_frames) is int and 0 <= decoded_frames <= 48, "decode cap")
    require(type(pixel_reads) is int and 0 <= pixel_reads <= PIXEL_LIMIT, "scan cap")


def overlaps(a, b):
    """Half-open native rectangles; test IoU >= 1/2 without rounding."""
    x, y, w, h = a
    u, v, r, s = b
    inter = max(0, min(x+w, u+r)-max(x, u)) * max(0, min(y+h, v+s)-max(y, v))
    return 3*inter >= w*h + r*s


def _score(obs, oracle, proposals, remaining, *, measured):
    require(type(remaining) in (list, tuple) and 0 < len(remaining) <= 3, "hypotheses")
    require(all(h in HYPOTHESES for h in remaining) and len(set(remaining)) == len(remaining),
            "unknown or duplicate rival")
    require(measured or set(remaining) == set(HYPOTHESES), "premature exclusion")
    expected = set(oracle["visible_hypotheses"])
    truth = {w["slot"]: w for w in oracle["witnesses"]}
    require(len(oracle["witnesses"]) == 5 and set(truth) == set(ROLES), "oracle")
    require(obs["shape"] == [48, 112, 176, 3] and obs["query"]["budget"] == BUDGET, "scope")
    require(tuple(obs["query"]["slots"]) == ROLES, "query")
    require(type(proposals) in (list, tuple) and len(proposals) <= BUDGET["boxes"], "boxes")
    hits, roots = set(), set()
    for p in proposals:
        require(type(p) is dict and set(p) == {"slot", "pts", "source_sha256", "time_base",
                                              "native_xywh"}, "address fields")
        require(p["source_sha256"] == obs["source_sha256"], "source")
        tb = p["time_base"]
        require(type(tb) is list and all(type(t) is int for t in tb)
                and tb == obs["time_base"], "clock")
        require(type(p["pts"]) is int and p["pts"] in obs["pts"], "PTS")
        require(p["slot"] in ROLES, "slot")
        rect = p["native_xywh"]
        require(type(rect) is list and len(rect) == 4 and all(type(v) is int for v in rect),
                "native rectangle")
        x, y, w, h = rect
        require(0 <= x < x+w <= 176 and 0 <= y < y+h <= 112 and w*h <= BUDGET["area_each"],
                "out of bounds or area")
        roots.add(p["pts"])  # Single bound stream; alternate encodings are distinct tasks.
        ref = truth[p["slot"]]
        if p["pts"] == ref["pts"] and overlaps(rect, ref["native_xywh"]):
            hits.add(p["slot"])
    require(len(roots) <= BUDGET["roots"], "roots")
    preserved = expected.issubset(remaining)
    return dict(hit_slots=sorted(hits), both_ports=set(ROLES[:2]) <= hits,
                complete=len(hits) == 5, preserved=preserved, false_exclusion=not preserved)


def score(obs, oracle, proposals, remaining):
    return _score(obs, oracle, proposals, remaining, measured=False)


def score_verified(obs, oracle, proposals, remaining):
    # Do not censor failures by dropping observations with incorrect exclusions.
    return _score(obs, oracle, proposals, remaining, measured=True)
