"""LAB-0 material audit. Reads only known oracle boxes. Never imports a locator."""
import argparse
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import hashlib
from itertools import product
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import zlib

from PIL import Image, ImageChops, ImageColor
from scoring import HYPOTHESES, ROLES, BUDGET, check_scan, PIXEL_LIMIT, score, score_verified

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / "aks-l"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def source(meta, raw):
    clock = {k: meta[k] for k in ("shape", "encoding", "time_base", "pts")}
    return sha(canonical(clock) + b"\n" + raw)


def check_header(obs, raw):
    assert set(obs) == {"shape", "encoding", "time_base", "pts", "source_sha256", "query"}
    assert obs["shape"] == [48, 112, 176, 3] and obs["encoding"] == "RGB24"
    assert len(raw) == 48*112*176*3 and obs["source_sha256"] == source(obs, raw)
    assert obs["time_base"] in ([1, 1000], [1, 90000])
    ts = obs["pts"]
    assert len(ts) == 48 and all(type(t) is int and t > 0 for t in ts)
    assert all(a < b for a, b in zip(ts, ts[1:]))
    q = obs["query"]
    assert set(q) == {"schema", "episode_key", "port_keys", "external_key", "slots", "budget"}
    assert q["schema"] == "circuit-0" and tuple(q["slots"]) == ROLES and q["budget"] == BUDGET
    assert len(q["port_keys"]) == 2 and len(set(q["port_keys"]+[q["episode_key"], q["external_key"]])) == 4


def witness_rect(scene, j, i):
    x, y = scene["anchors"][j]
    side = scene["size"]
    return [x + i//scene["drift"] % 5 - 2 - side//2, y-side//2, side, side]


def check_support(scene, obs, truth, frames, world):
    # Check ALL times at prescribed boxes (including off-times and decoy); no image search.
    _, route, pressed, shown, _ = world
    q = obs["query"]
    keys = q["port_keys"] + [q["external_key"]]
    active = scene["cycles"][scene["target"]]
    ts = obs["pts"]
    assert truth["route_identifiable"] is shown
    assert truth["visible_hypotheses"] == ([HYPOTHESES[route]] if shown else list(HYPOTHESES))
    effect = route == 2 or bool(pressed[route])
    assert truth["effect"] is effect
    ref = {w["slot"]: w for w in truth["witnesses"]}
    assert len(ref) == len(truth["witnesses"]) == len(set(active)) == 5
    for k, i in enumerate(active):
        assert ref[ROLES[k]] == dict(slot=ROLES[k], pts=ts[i],
                                    native_xywh=witness_rect(scene, min(3, k), i))
    assert max(active[:2]) < active[2] < active[3] < active[4]
    for i, frame in enumerate(frames):
        target = i//24 == scene["target"]
        cycle = scene["cycles"][i//24]
        im = Image.frombytes("RGB", (176, 112), frame)
        assert (im.getpixel((6, 103)) == ImageColor.getrgb(q["episode_key"])) == target
        for j in range(4):
            x, y, s, _ = witness_rect(scene, j, i)
            assert x+s <= 71 or x > 105
            assert y+s <= 48 or 54 < y < y+s <= 100
            patch = im.crop((x, y, x+s, y+s))
            idle = "#242a36"
            if j < 2:
                state = "#ffffff" if not target or pressed[j] else "#a0a7b1"
                expected = Image.new("RGB", (s, s), state if i == cycle[j] else idle)
                expected.paste(ImageColor.getrgb(keys[j]), (0, 0, s, 1))
            elif j == 2:
                key = keys[route] if target else keys[1]
                masked = i == cycle[j] and target and not shown
                fill = "#676767" if masked else key if i == cycle[j] else idle
                expected = Image.new("RGB", (s, s), fill)
                if masked:
                    for t in range(s):
                        expected.putpixel((t, t), (24, 24, 24))
            else:
                on = (effect or not target) and 0 <= i-cycle[4] <= 1
                expected = Image.new("RGB", (s, s), "#f3fc7d" if on else "#172531")
                if i in cycle[3:]:
                    strobe = "#f0a2ff" if i == cycle[3] else "#6bb7fa"
                    expected.paste(ImageColor.getrgb(strobe), (0, 0, 2, 2))
            assert patch.tobytes() == expected.tobytes()


def diff_bounds(frames, other):
    out = {}
    for i, (a, b) in enumerate(zip(frames, other, strict=True)):
        if a != b:
            left, right = (Image.frombytes("RGB", (176, 112), v) for v in (a, b))
            out[i] = ImageChops.difference(left, right).getbbox()
    return out


def counterfactuals(scene, data):
    # Compare bounding supports, not only counts of frames with changed hashes.
    c0, c1, g, _, p = scene["cycles"][scene["target"]]

    def region(j, i):
        x, y, s, _ = witness_rect(scene, j, i)
        return x, y+int(j < 2), x+s, y+s

    for a, b in (("base0", "base1"), ("base1", "other"), ("base0", "other"),
                 ("base0", "mask0"), ("base1", "mask1"), ("other", "maskX")):
        assert diff_bounds(data[a], data[b]) == {g: region(2, g)}
    for j, contact in enumerate((c0, c1)):
        assert diff_bounds(data[f"base{j}"], data[f"cut{j}"]) == {
            contact: region(j, contact), p: region(3, p), p+1: region(3, p+1)}
    nuisance = diff_bounds(data["base0"], data["noise"])
    assert len(nuisance) == 48 and all(71 <= x < r <= 106 for x, _, r, _ in nuisance.values())
    assert data["mask0"] == data["mask1"] == data["maskX"]


def recode(obs, label, raw, boundary):
    converted, record = deepcopy(obs), deepcopy(label)
    before = [Fraction(t, obs["time_base"][1]) for t in obs["pts"]]
    assert all((t*1000).denominator == 1 for t in before)
    if boundary:
        base = 90000
        ticks = [int(before[i//4*4]*base) + (-2, -1, 1, 2)[i % 4] for i in range(48)]
        assert all(t % 90 for t in ticks)
        assert len({t//90 for t in ticks}) == 24
        assert len({round(Fraction(t, 90)) for t in ticks}) == 12
    else:
        base = 90000 if obs["time_base"][1] == 1000 else 1000
        ticks = [int(t*base) for t in before]
        assert [Fraction(t, base) for t in ticks] == before
    converted.update(time_base=[1, base], pts=ticks)
    converted["source_sha256"] = source(converted, raw)
    check_header(converted, raw)
    for w in record["oracle"]["witnesses"]:
        w["pts"] = ticks[obs["pts"].index(w["pts"])]
    return converted, record


def write(root, obs, label, packed):
    key = obs["source_sha256"]
    (root/"input"/(key+".json")).write_bytes(canonical(obs)+b"\n")
    (root/"input"/(key+".rgb.z")).write_bytes(packed)
    (root/"oracle"/(key+".json")).write_bytes(canonical(label)+b"\n")


def rejected(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return 1
    raise AssertionError("invalid case admitted")


def test_score(obs, label):
    oracle = label["oracle"]
    ps = [dict(w, time_base=obs["time_base"], source_sha256=obs["source_sha256"])
          for w in oracle["witnesses"]]
    def checked(records):
        return score(obs, oracle, records, HYPOTHESES)
    for bits in range(32):
        items = [p for j, p in enumerate(ps) if (bits >> j) & 1]
        slots = {p["slot"] for p in items}
        m = checked(items)
        assert m == dict(hit_slots=sorted(slots), both_ports=set(ROLES[:2]) <= slots,
                         complete=len(items) == 5, preserved=True, false_exclusion=False)
    p = ps[0]
    x, y, s, _ = p["native_xywh"]
    assert checked([dict(p, native_xywh=[x, y, s//2, s])])["hit_slots"] == [p["slot"]]
    assert not checked([dict(p, native_xywh=[x, y, s//2-1, s])])["hit_slots"]
    assert not checked([dict(p, pts=ps[1]["pts"])])["hit_slots"]
    assert not checked(ps[:-1] + ps[:2])["complete"]
    assert checked(ps + [p])["complete"]
    for bits in range(1, 8):
        rivals = [h for j, h in enumerate(HYPOTHESES) if bits & (1 << j)]
        m = score_verified(obs, oracle, ps, rivals)
        missed = any(h not in rivals for h in oracle["visible_hypotheses"])
        assert m["false_exclusion"] == missed and m["preserved"] != missed
    bad = [dict(pts=True), dict(pts=float(p["pts"])), dict(pts=-1), dict(source_sha256="x"),
           dict(time_base=[True, obs["time_base"][1]]), dict(time_base=[1, 1]),
           dict(slot="invented"), dict(native_xywh=[0, 0, 0, 1]), dict(native_xywh=[175, 0, 2, 1]),
           dict(native_xywh=[0, 0, 21, 20]), dict(native_xywh=[0, True, 1, 1]), dict(claim=True)]
    return (sum(rejected(checked, [dict(p, **d)]) for d in bad) + rejected(checked, ps+[p, p])
            + sum(rejected(score, obs, oracle, ps, r)
                  for r in ([], ["port_0"], list(HYPOTHESES)+["port_0"], ["bogus"])))


def balanced(scene, render):
    # A separate crossed diagnostic. Do not pool repeated cells into primary estimates.
    cases = {}
    for route, pressed, shift in product(range(3), ((1, 1), (0, 1), (1, 0)), (False, True)):
        world = ("crossed", route, pressed, True, shift)
        obs, truth, frames, raw = render(scene, world)
        check_header(obs, raw)
        check_support(scene, obs, truth, frames, world)
        cases[route, pressed, shift] = (obs["source_sha256"], truth)
        if shift:
            assert truth == cases[route, pressed, False][1]
    for route, shift in product(range(3), (False, True)):
        for j, cut in enumerate(((0, 1), (1, 0))):
            assert cases[route, cut, shift][1]["effect"] == (route != j)
    assert len({v[0] for v in cases.values()}) == 18
    return [v[0] for v in cases.values()]


def audit(root):
    if not __debug__:
        raise RuntimeError("LAB-0 material audit requires enabled assertions")
    pins = {"bench.py": "f4aa775fee5c3b8107c29cd8273fa2aefbb8ea694e8c9fa7e8f277efd385adda",
            "manifest.json": "802ff73a2a2b09c5c9fec508ab85bf3bd3be9a9f8c006f5125276e7d2e88dbba",
            "contract.py": "596f89a5eee3b51aa6833652c1fbd62baf7bed318714acde6a189500e7a602cd"}
    assert all(sha((OLD/name).read_bytes()) == digest for name, digest in pins.items())
    sys.path.insert(0, str(OLD))
    import bench
    import contract

    manifest = bench.generate(root)
    assert manifest == json.loads((OLD/"manifest.json").read_bytes())
    for name in ("paired", "boundary", "mirror"):
        for sub in ("input", "oracle"):
            (root/name/sub).mkdir(parents=True)
    check_scan(48, PIXEL_LIMIT)
    invalid_scan = sum(rejected(check_scan, *x) for x in
                       [(49, 1), (48, PIXEL_LIMIT+1), (True, 1), (-1, 42), (48, None)])
    links, crossed, query_ids, allowed, lengths = {}, [], set(), set(), set()
    mirrors = {}
    invalid = weak = 0
    strata, drift, prior = Counter(), Counter(), Counter()
    for entry in manifest["manifest"]:
        seed = entry["seed"]
        scene = bench.geometry(seed)
        drift[str((scene["time_base"][1], scene["drift"]))] += 1
        strata[f'{entry["split"]}/target{scene["target"]}/size{scene["size"]}'] += 1
        trial, public_headers, observed = {}, set(), set()
        for world in bench.WORLDS:
            name = world[0]
            key = entry["sources"][name]
            obs = json.loads((root/"input"/(key+".json")).read_bytes())
            packed = (root/"input"/(key+".rgb.z")).read_bytes()
            label = json.loads((root/"oracle"/(key+".json")).read_bytes())
            raw = zlib.decompress(packed)
            check_header(obs, raw)
            assert obs["source_sha256"] == key
            assert label["family"] == seed and label["split"] == entry["split"]
            assert name in [w["name"] for w in label["worlds"]]
            frame = 176 * 112 * 3
            frames = [raw[i*frame:(i+1)*frame] for i in range(48)]
            check_support(scene, obs, label["oracle"], frames, world)
            trial[name] = frames
            public_headers.add(canonical({k: v for k, v in obs.items() if k != "source_sha256"}))
            if key in observed:
                continue
            observed.add(key)
            query_ids.add(sha(canonical(obs["query"])))
            lengths.add(len(packed))
            prior[",".join(label["oracle"]["visible_hypotheses"])] += 1
            # Raw baseline contract admits a self-declared measured route with no observation.
            e = contract.example(obs)
            e["coverage"]["route"] = "measured"
            e["remaining"] = ["port_0"]
            for h in HYPOTHESES[1:]:
                e["rivals"][h] = "inconsistent_under_model"
            assert contract.validate(e, obs)
            p = dict(label["oracle"]["witnesses"][0], source_sha256=key,
                     time_base=[True, obs["time_base"][1]], claim=True)
            assert bench.check_localization(obs, label["oracle"], [p])["hit_slots"]
            weak += 1
            invalid += test_score(obs, label)
            links[key] = {}
            for group in ("paired", "boundary"):
                alt, record = recode(obs, label, raw, group == "boundary")
                write(root/group, alt, record, packed)
                assert alt["query"] == obs["query"]
                links[key][group] = alt["source_sha256"]
                invalid += test_score(alt, record)
                cross = dict(p, time_base=alt["time_base"])
                cross.pop("claim")
                assert rejected(score, alt, record["oracle"], [cross], HYPOTHESES)
            # Force both possible target cycles in every family without changing query or clock.
            flipped = dict(scene, target=1-scene["target"])
            twin, ref, images, pixels = bench.render(flipped, world)
            twin = json.loads(canonical(twin))
            check_header(twin, pixels)
            check_support(flipped, twin, ref, images, world)
            assert twin["query"] == obs["query"] and twin["pts"] == obs["pts"]
            assert twin["time_base"] == obs["time_base"]
            copied = dict(label, oracle=ref)
            write(root/"mirror", twin, copied, zlib.compress(pixels, 6))
            invalid += test_score(twin, copied)
            mirrors[key] = twin["source_sha256"]
        assert len(public_headers) == 1 and len(observed) == 7
        assert observed.isdisjoint(allowed)
        allowed.update(observed)
        counterfactuals(scene, trial)
        crossed.extend(balanced(scene, bench.render))
    assert len(links) == 112 and len(allowed.union(*(m.values() for m in links.values()))) == 336
    assert len(mirrors) == 112 and len(allowed.union(mirrors.values(), *(m.values() for m in links.values()))) == 448
    (root/"mirror_links.json").write_bytes(canonical(mirrors)+b"\n")
    assert len(crossed) == len(set(crossed)) == 288
    assert len(allowed.intersection(crossed)) == 96
    (root/"links.json").write_bytes(canonical(links)+b"\n")
    return dict(baseline="442c487c8178a5205f34b6ff37f4bb95171828e0", pins=pins,
                gate="PASS: synthetic fixed-query localization only", no_locator_executed=True,
                independent_blind_claim="BLOCKED", families=16, splits=manifest["strata"],
                latent_worlds=144, primary_inputs=112, visible_route_counts_and_ambiguity=dict(prior),
                original_timebase_drift_counts=dict(drift), target_size_strata=dict(strata),
                distinct_query_hashes=len(query_ids), distinct_compressed_lengths=len(lengths),
                original_fractional_ms_pts=0, exact_recodings=112, boundary_inputs=112,
                fractional_boundary_pts=112*48, pair_index_sha256=sha(canonical(links)),
                balanced_visible_diagnostics=len(crossed), balanced_sha256=sha(canonical(crossed)),
                balanced_reuses=96, frozen_invalid_coverage_admitted=weak,
                frozen_invalid_clock_and_extra_field_admitted=weak,
                mirrored_inputs=112, mirror_index_sha256=sha(canonical(mirrors)),
                score_subset_checks=448*32, score_rival_subset_checks=448*7,
                invalid_record_rejections=invalid, cross_source_rejections=224,
                scan_limit_rejections=invalid_scan, scan_limit=PIXEL_LIMIT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit", type=Path, help="new private output directory")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        result = audit(args.emit or Path(tmp)/"audit")
    print(json.dumps(result, sort_keys=True, indent=2))
