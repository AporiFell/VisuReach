"""Probe disclosure, on-demand preconditions and when a saved result is enough."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from lab import ROI, SCENES, check, fixture, session
from advisor import PROFILES, Need, advise, discover
from evidence_state import Evidence, Scope
from trials import plan_input, read


def pair_check(client, source):
    pair = dict(pts_a=5625, pts_b=5750)
    first = client.value("visual_compare", **pair)
    ref = first["result_ref"]
    check(first["status"] == "completed" and first["source_sha256"] == source
          and "exposure_mean" not in first["channels"], "expected a compact pair preview")
    guide = client.value("observer_guide", tool="evidence_detail")
    check(guide["when"] and guide["boundary"], "no saved-field guidance")
    method, = discover(client.tools, ("saved_field",))["matches"]
    params = dict(result_ref=ref, path=["channels", "exposure_mean", "0"])
    rows = {"detail_only": [], "compute_and_detail": []}
    value = None
    for turn in range(5):
        for arm in list(rows)[::(-1 if turn % 2 else 1)]:
            start = len(client.calls)
            if arm == "compute_and_detail":
                repeat = client.value("visual_compare", **pair)
                check(repeat == first, "measurement changed")
            detail = client.value(method, **params)
            check(detail["source_sha256"] == source and detail["channel"] == "computed"
                  and detail["result_ref"] == ref and isinstance(detail["value"], (int, float)), "wrong field")
            if value is None:
                value = detail["value"]
            check(value == detail["value"], "saved field changed")
            rows[arm].append(round(sum(r["ms"] for r in client.calls[start:]), 3))
    reverse = client.value("visual_compare", pts_a=pair["pts_b"], pts_b=pair["pts_a"])
    check(reverse["root"] != first["root"] and reverse["result_ref"] != ref, "direction collapsed")
    return rows


def exercise():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        clip = fixture(root / "input", SCENES[0])
        with session(root/"host", clip.path.parent) as client:
            info = client.value("observer_guide")
            check(set(info["available"]) == client.tools.keys(), "guide vs tools/list")
            for name in PROFILES:
                guide = client.value("observer_guide", tool=name)
                check(guide["tool"] == name and all(guide[k] for k in ("when", "boundary", "recovery", "example"))
                      and discover({name: client.tools[name]}, ())["matches"] == [name], "profile drift")
            client.call("video_open", path=str(clip.path))
            client.call("observation_goal", goal="Verify a local marker and its spatial evidence.")
            timings = pair_check(client, clip.source)
            method, = discover(client.tools, ("measurement", "region"))["matches"]
            args = dict(pts=5750, incremental=True, context_pts=[5625], regions_native=[list(ROI)])
            pre = client.value(method, **args)
            check(pre["status"] == "original_required" and pre["next_tool"] == "delivery_request"
                  and not sum(c["images"] for c in client.calls), "measurements cannot establish a receipt")
            scope = Scope(clip.source, "fixture", "point", 1, "1/1000", tuple(t.pts for t in clip.frames),
                          5000, 7000, ROI)
            book = Evidence(scope)
            task = Need("point", 5750)
            proposal = advise(task, plan_input(book, task, None), client.tools)
            check(proposal.choice.tool == pre["next_tool"], "wrong precondition")
            read(client, clip, book, proposal.choice.args)
            _, original, sha = book.visual[5750]
            post = client.value(method, **args)
            check(post["evidence_id"] == original, "wrong relation parent")
            state = client.value("evidence_detail", result_ref=post["result_ref"],
                                 path=["figure2", "physical_identity_or_contact"])
            check(state["value"] == "unknown", "2D measurement overclaim")
            crop = client.value("evidence_crop", evidence_id=original, native_xywh=list(ROI), scale=1,
                                reason="Inspect marker edges at native scale")
            check(crop["parent_png_sha256"] == sha and crop["parent_evidence_id"] == original, "parent")
            ids = [original, crop["derived_id"]]
            refs = client.value("evidence_reference", ids=ids)
            check(refs["items"][1]["allowed_scopes"] == ["visual_region"], "scope")
            report = client.value("observation_review", final_claims=[
                dict(content="Local green marker", claim_scope="visual_region", evidence_ids=ids, kind="direct")])
            result, = report["final_claim_checks"]
            check(result["same_source_groups"] == [ids] and not result["scope_mismatches"], "duplicate root")
            # The same-scope reread remains an explicit option even after a sufficient point answer.
            state = plan_input(book, task, None)
            check(advise(task, state, client.tools).decision == "stop_supported", "point unresolved")
            chosen = advise(task, state, client.tools, reread=5750)
            read(client, clip, book, chosen.choice.args)
            check(book.slots == 2 and len(book.visual) == 1, "reread counted as a new root")
            return dict(profiles=len(PROFILES), topics=len(info["topics"]), registry=client.catalog_hash,
                        before=pre["status"], region_identity="unknown", original_slots=book.slots,
                        derived_slots=1, visual_roots=len(book.visual), followup_ms=timings)


if __name__ == "__main__":
    print(json.dumps(exercise(), indent=2))
