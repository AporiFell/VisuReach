"""Run isolated Phase 5 checks. Emit only an allowlisted observation summary."""
import argparse
from base64 import b64decode
from io import BytesIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import traceback

from PIL import Image
from lab import (CAPTIONS, HERE, VERSIONS, check, digest, events, media_set,
                 pin, session)
from run import original
from extras import live, ocr_control, recovery, simulate, upstream


def opened(c, path, sha, reused):
    block, = c.call("video_open", path=str(path))
    text = block["text"].splitlines()[0]
    expected = ("Reused the cached index.", "Reused the cached binding.") if reused else (
        "Built a new index.", "Created a new binding.")
    check(text.startswith("Video bound:") and text.endswith(expected), "open result")
    row = events(c.root, "video_open")[-1]
    check(row["video_sha256"] == sha and row["reused_index"] is reused, "open ledger")


def track(c, sha, expected_channel, status, **query):
    row = c.value("video_text_search", **query)
    check(row["source_sha256"] == sha and row["metadata_only"] and row["status"] == status
          and row["channel"] == expected_channel, "text channel/status")
    return row


def inventory(c, name):
    check(c.version == VERSIONS[name] and len(c.tools) == (42 if name == "rc5" else 32), "inventory")
    check(("use_cookies" in c.tools["video_open"]["properties"]) == (name == "rc5"), "open schema")
    check(("auto" in c.tools["video_text_search"]["properties"]["channel"]["enum"]) ==
          (name == "rc5"), "channel schema")
    return dict(version=c.version, tools=sorted(c.tools), tools_list_sha256=c.registry)


def order(c, name, media, pair):
    # Change only which track appears first. Reopen explicitly after each completed copy.
    current, alias = media / f"{name}-current.mkv", media / f"{name}-copy.mkv"
    results = []
    for lang, path, hit in [("eng", current, False), ("eng", alias, True),
                                   ("zho", current, False), ("zho", current, True)]:
        clip = pair[lang]
        if not hit or path == alias:
            shutil.copyfile(clip.path, path)
        check(digest(path.read_bytes()) == clip.source, "source bytes")
        opened(c, path, clip.source, hit)
        row = track(c, clip.source, "subtitle", "completed", channel="subtitle")
        items = row["items"]
        check(row["stream"]["index"] == 2 and row["source_time_offset"] == 5
              and [(item["text"], item["start_seconds"], item["end_seconds"]) for item in items] ==
                  list(zip(CAPTIONS[lang], [5.375, 7], [6.125, 7.75], strict=True)), "s:0 and offset")
        query = {} if name == "rc5" else dict(channel="subtitle")
        counts = []
        for key in ["Save", "保存"]:
            match = track(c, clip.source, "subtitle", "completed", **query, query=key, start=7.25, end=7.5)
            check(len(match["unfiltered_items"]) == 1 and match["total"] ==
                  int(key in CAPTIONS[lang][1]), "keyword or wrong auto fallback")
            counts.append(match["total"])
        results.append(dict(first=lang, reused=hit, hits=counts))
    return results


def compact(c, name, clip):
    opened(c, clip.path, clip.source, False)
    options = {} if name == "rc5" else {"channel": "subtitle"}
    summary = track(c, clip.source, "subtitle", "completed", **options, query="保存",
                    start=5.375, end=7.75)
    check(summary["total"] == 0 and summary["unfiltered_items"]["count"] == 2, "partial preview")
    ref = summary["result_ref"]
    detail = c.value("evidence_detail", result_ref=ref, path=["unfiltered_items", "1", "text"])
    check(detail["value"] == CAPTIONS["eng"][1] and detail["source_sha256"] == clip.source
          and detail["channel"] == "subtitle", "read back first-track detail")
    refs = c.value("evidence_reference", ids=[ref, summary["track_ref"]])["items"]
    check([r["allowed_scopes"] for r in refs] == [["subtitle_text"], ["stream_metadata"]],
          "text vs metadata")
    return dict(hits=summary["total"], first_track_cues=summary["unfiltered_items"]["count"],
                returned_channel=summary["channel"])


def boundaries(c, name, media, pair):
    clip = pair["eng"]
    opened(c, clip.path, clip.source, False)
    counts = []
    for lo, hi in [(6.124, 6.5), (6.125, 6.5), (6.126, 6.5), (6.5, 7), (6.5, 7.001)]:
        row = track(c, clip.source, "subtitle", "completed", channel="subtitle", start=lo, end=hi)
        counts.append(row["total"])
    check(counts == ([1, 0, 0, 0, 1] if name == "rc5" else [1, 1, 0, 1, 1]), "edge comparison")
    track(c, clip.source, "asr", "dependency_missing", channel="asr", start=6.25, end=6.75)
    if name == "rc5":
        gap = track(c, clip.source, "asr", "dependency_missing", start=6.25, end=6.75)
        check(gap["subtitle_status"] == "completed", "partial subtitle gap")
    for key, status in [("av", "dependency_missing"), ("video", "unavailable")]:
        path = media / (key + ".mkv")
        sha = digest(path.read_bytes())
        opened(c, path, sha, False)
        track(c, sha, "subtitle", "unavailable", channel="subtitle")
        track(c, sha, "asr", status, channel="asr")
        if name == "rc5":
            check(track(c, sha, "asr", status, channel="auto")["subtitle_status"] == "unavailable",
                  "missing subtitle")
    return dict(edge_hits=counts, with_audio="dependency_missing", no_audio="unavailable")


def evidence(c, clip):
    opened(c, clip.path, clip.source, False)
    c.call("observation_goal", goal="Check the top left marker and printed state at one source tick")
    i, pts = 8, clip.frames[8].pts
    blocks = c.call("delivery_request", pts=[pts], reason="Check marker and printed state")
    visual = original(c, clip, i, blocks)
    parent, packet = visual["ref"], visual["payload"]
    delivery, = events(c.root, "delivery_request")
    frame, = delivery["frames"]
    check(delivery["video_sha256"] == clip.source and frame["evidence_id"] == parent
          and frame["pts"] == pts and frame["source_frame"] == i and frame["time_base"] == "1/1000"
          and frame["png_sha256"] == packet["png_sha256"] and packet["indicator"] == "draft"
          and frame["attachment_sha256"] == packet["attachment_sha256"], "image receipt")
    ocr = c.value("frame_ocr", pts=pts, language="eng")
    check(ocr["status"] == "completed" and ocr["engine"] == "tesseract" and ocr["metadata_only"]
          and ocr["video_sha256"] == clip.source and ocr["png_sha256"] == packet["png_sha256"]
          and ocr["source_frame"]["pts"] == pts and ocr["source_frame"]["source_frame"] == i
          and ocr["source_frame"]["time_base"] == "1/1000" and ocr["items"][0]["text"] == "DRAFT",
          "OCR parent")
    x, y, w, h = ocr["items"][0]["native_xywh"]
    check(0 <= x < x+w <= 640 and 0 <= y < y+h <= 320, "OCR bounds")
    roi = [16, 16, 48, 48]
    desc, image = c.call("evidence_crop", evidence_id=parent, native_xywh=roi, scale=1,
                         reason="Inspect the marker")
    crop = json.loads(desc["text"])
    data = b64decode(image["data"], validate=True)
    with Image.open(BytesIO(data)) as png:
        check(png.size == (48, 48) and png.convert("RGB").tobytes() ==
              Image.frombytes("RGB", (640, 320), clip.pixels(i)).crop((16, 16, 64, 64)).tobytes(),
              "independent crop pixels")
    check(crop["parent_png_sha256"] == frame["png_sha256"] and crop["parent_evidence_id"] == parent
          and crop["native_xywh"] == roi and crop["attachment_sha256"] == digest(data), "crop receipt")
    ids = [parent, crop["derived_id"]]
    refs = c.value("evidence_reference", ids=ids + [ocr["result_ref"]])["items"]
    check([r["allowed_scopes"] for r in refs] == [["visual", "visual_region"], ["visual_region"],
          ["ocr_text"]], "reference scope")
    base = dict(kind="direct", claim_scope="visual_region", evidence_ids=[parent])
    first = c.value("observation_record", action="create", content="A red marker is visible.", **base)
    first_check = c.value("claim_verify", revision_id=first["revision_id"])
    verified, = first_check["items"]
    check(first_check["source_integrity"] == "verified" and verified["original_sha256"] ==
          verified["redecoded_sha256"] == frame["png_sha256"], "revision source verification")
    rev = c.value("observation_record", action="revise", kind="direct", evidence_ids=ids,
                  claim_scope="visual_region", content="At PTS 7000 the top left marker is red.",
                  observation_id=first["observation_id"], supersedes_revision=first["revision_id"],
                  reason="Specify the region and tick after crop review")
    history = c.value("observation_record", action="list", observation_id=first["observation_id"])
    check([r["revision_id"] for r in history["items"]] == [first["revision_id"], rev["revision_id"]]
          and rev["supersedes_revision"] == first["revision_id"], "revision history")
    mixed = c.value("claim_verify", revision_id=rev["revision_id"])
    derived = mixed["items"][1]
    check(mixed["source_integrity"] == "mixed_evidence_scope"
          and derived["parent_verification"]["integrity"] == "verified"
          and derived["crop_pixels_recomputed"] is False and all(r["video_sha256"] == clip.source
          and r["semantic_support"] == "requires_independent_review" for r in [first_check, mixed]),
          "verification scope")
    review = c.value("observation_review", final_claims=[
        dict(content=rev["content"], claim_scope="visual_region", kind="direct", evidence_ids=ids)])
    result, = review["final_claim_checks"]
    check(result["same_source_groups"] == [ids] and not result["scope_mismatches"], "one root")
    return dict(pts=pts, png_sha256=frame["png_sha256"], attachment_sha256=frame["attachment_sha256"],
                crop_attachment_sha256=digest(data), text_box=[x, y, w, h],
                claim=[first_check["source_integrity"], mixed["source_integrity"]],
                semantic_support=mixed["semantic_support"])


def damage(c, name, media, clip):
    # A short, incomplete copy of our own generated container, then a normal complete replacement.
    path = media / f"{name}-partial.mkv"
    path.write_bytes(clip.path.read_bytes()[:64])
    error = c.rpc("tools/call", name="video_open", arguments=dict(path=str(path)))
    check(error.get("isError") and not events(c.root, "video_open")
          and not list((c.root/"cache").rglob("manifest.json")), "incomplete source acceptance")
    staged = set((c.root/"cache").rglob("*-checkpoint"))
    shutil.copyfile(clip.path, path)
    opened(c, path, clip.source, False)
    opened(c, path, clip.source, True)
    remaining = set((c.root/"cache").rglob("*-checkpoint"))
    check(not remaining - staged and len(list((c.root/"cache").rglob("manifest.json"))) == 1,
          "restoration left a new stage or unexpected manifests")
    return dict(incomplete="error", checkpoint_dirs_after_error=len(staged),
                checkpoint_dirs_after_retry=len(remaining),
                restored_reuse=[False, True])


def run(args, root, record):
    plugins, record["sources"] = pin(args)
    media = root / "media"
    seed, pair = media_set(media)
    record["media_sha256"] = dict(seed=seed.source, **{k: v.source for k, v in pair.items()},
                                  **{k: digest((media/(k+".mkv")).read_bytes()) for k in ["av", "video"]})

    def test(key, fn):
        try:
            record["checks"][key] = fn()
            print("ok", key, file=sys.stderr, flush=True)
        except Exception as e:
            frames = traceback.extract_tb(e.__traceback__)
            loc = [(Path(f.filename).name, f.lineno) for f in frames if Path(f.filename).parent == HERE]
            record["failed"][key] = dict(kind=type(e).__name__, location=loc)
            print("FAIL", key, type(e).__name__, loc, file=sys.stderr, flush=True)

    for name, plugin in plugins.items():
        def entry(suffix, fn, **cfg):
            def attempt():
                with session(plugin, root/(name+"-"+suffix), media, args, **cfg) as c:
                    return fn(c)
            test(name+"."+suffix, attempt)

        entry("inventory", lambda c: inventory(c, name))
        if name == "tag":
            def smoke(c):
                opened(c, seed.path, seed.source, False)
                row = track(c, seed.source, "subtitle", "completed", channel="subtitle", query="menu")
                check(row["total"] == 1, "smoke")
                return dict(hits=row["total"])
            entry("smoke", smoke, compactEvidence=False)
            continue
        entry("compact", lambda c: compact(c, name, pair["eng"]))
        entry("order", lambda c: order(c, name, media, pair), compactEvidence=False)
        entry("boundaries", lambda c: boundaries(c, name, media, pair), compactEvidence=False)
        entry("evidence", lambda c: evidence(c, pair["eng"]), compactEvidence=False)
        entry("damage", lambda c: damage(c, name, media, seed))
        entry("no_ocr", lambda c: ocr_control(c, seed, True), compactEvidence=False,
              tesseractPath=str(root/"not-installed"))
        entry("ocr_retry", lambda c: ocr_control(c, seed), compactEvidence=False)
        for action in ("cancel", "deadline"):
            test(name+"."+action, lambda: recovery(plugin, root/(name+action), args, seed, action))
        if name == "rc5":
            def classic(c):
                channels = c.tools["video_text_search"]["properties"]["channel"]["enum"]
                check(c.version == "0.6.0" and "auto" in channels, "classic channel")
                return dict(version=c.version, tools=sorted(c.tools), tools_list_sha256=c.registry)
            entry("classic", classic, ic01=False)
            test("rc5.simulation", lambda: simulate(plugin, root/"simulation", seed))
            test("rc5.official", lambda: upstream(plugin, args, root))
        if name in ("audit", "rc5"):
            db = root / (name+".sqlite")
            entry("live", lambda c: live(c, plugin, db, seed), streamDb=str(db))
    pin(args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("tag", "main", "rc5", "ew", "pl"):
        parser.add_argument("--"+key, type=lambda x: Path(x).resolve(), required=True)
    args = parser.parse_args()
    record = dict(checks={}, failed={})
    with tempfile.TemporaryDirectory() as folder:
        run(args, Path(folder), record)
    check(not Path(folder).exists(), "lab cleanup")
    print(json.dumps(record, indent=2, sort_keys=True))
    return int(bool(record["failed"]))


if __name__ == "__main__":
    sys.exit(main())
