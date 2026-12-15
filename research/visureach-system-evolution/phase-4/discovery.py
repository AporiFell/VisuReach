"""Read-only comparison of optional PL-04 retrieval with the actual rc.5 MCP registry."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from lab import IC_EW, IC_PL, RC5, ROI, check, session
from trials import Need, Scope, Evidence, advise, plan_input, read, review
from fixtures import SUPPORT, generate
from pl02.domain import filter_capabilities


# Expectations from the pinned bridge profiles. No knowledge of fixture content is needed.
NEEDS = {
    "local_change_detection": {"catalog_search", "evidence_views", "evidence_routes_local",
                               "context_resample", "reference_sample"},
    "spatial_context_support": {"evidence_routes_local", "visual_compare"},
    "temporal_evolution_tracking": {"evidence_routes_evolution", "amr_scope"},
    "hierarchical_refinement": {"amr_scope"},
    "separated_reference_candidates": {"reference_sample"},
    "ordered_retrieval_views": {"evidence_views"},
    "pixel_level_verification": {"delivery_request", "source_resample"},
}


def question(*terms, answer="yes", operator="any"):
    return dict(terms=list(terms), answer=answer, operator=operator)


def query(client, *questions, **kwargs):
    return client.value("requirement_query", questions=list(questions), **kwargs)


def ids(result):
    return {o["id"] for o in result["compatible"]}


def costs(calls):
    return dict(tools=dict(Counter(c["name"] for c in calls)), ms=round(sum(c["ms"] for c in calls), 2),
                text_bytes=sum(c["text_bytes"] for c in calls), images=sum(c["images"] for c in calls))


def projected(empty, name):
    """Only a single, positive, unweighted clause in one unchanged registry snapshot."""
    check(name in empty["available_attributes"], "unknown property")
    support = []
    for opt in empty["compatible"]:
        flag = None if name in opt.get("unknown_support", []) else int(name in opt["support"])
        support.append(dict(id=opt["id"], support=[flag]))
    compatible = filter_capabilities(support, (0,), ())
    return [(row["id"], kind, row["tools"]) for key, kind in
            (("matches", "match"), ("possible_with_unknown", "possible_with_unknown"))
            for row in empty["compatible"] if row["id"] in compatible[key]]


def compare_projection(empty, name, doc):
    check(empty["scope"] == doc["scope"] and projected(empty, name) == [
        (opt["id"], opt["compatibility"], opt["tools"]) for opt in doc["compatible"]
    ], "scope or projected shortlist changed")


def discover(client):
    empty = query(client)
    check(len(empty["available_attributes"]) == 29 and len(ids(empty)) == 11
          and not empty["capability_discovery_bridge"]["mandatory"], "expected optional PL-04")
    rows = {}
    for name, expected in NEEDS.items():
        doc = query(client, question(name))
        check(ids(doc) == expected and name in doc["attribute_descriptions"], "capability mismatch")
        compare_projection(empty, name, doc)
        methods = set()
        for option in doc["compatible"]:
            check(option["compatibility"] == "match" and option["activation"]["status"] == "active_in_session"
                  and option["capability_ids"] and option["tools"], "not an active method")
            methods.update(option["tools"])
        check(methods <= client.tools.keys(), "tool missing from public registry")
        rows[name] = sorted(methods)
        if name == "separated_reference_candidates":
            option, = doc["compatible"]
            expanded = client.value("requirement_expand", handle=option["details"])
            check(expanded["id"] == option["id"]
                  and name in expanded["theory"], "wrong profile")
    return rows, empty


def uncertainty(client, empty):
    unknown = query(client, question("physical_identity", answer="unknown"),
                    question("native_original", answer="not_needed"))
    check(len(ids(unknown)) == 11 and unknown["condition_summary"]["unknown_answers"] == 1
          and unknown["condition_summary"]["not_needed_answers"] == 1, "unknown dropped options")
    maybe = query(client, question("physical_identity"))
    compare_projection(empty, "physical_identity", maybe)
    check(len(ids(maybe)) == 4 and all(row["compatibility"] == "possible_with_unknown"
                                      for row in maybe["compatible"]), "unsupported identity")
    conflict = query(client, question("physical_identity"), question("physical_identity", answer="no"))
    check(not ids(conflict), "joint contradiction")
    terms = ("local_change_detection", "pixel_level_verification")
    both = query(client, question(*terms, operator="all"))
    either = query(client, question(*terms))
    check(not ids(both) and ids(either) == NEEDS[terms[0]] | NEEDS[terms[1]], "compound semantics")
    full = query(client, question(*terms), mode="full")
    check([(x["id"], x["compatibility"], x["methods"]) for x in full["options"]]
          == [(x["id"], x["compatibility"], x["tools"]) for x in either["compatible"]],
          "full and progressive match sets diverge")
    excluded = query(client, question("pixel_level_verification"), excluded=["resample"])
    check(ids(excluded) == {"delivery_request"}, "exclusion failed")
    return dict(unspecified=len(ids(unknown)), possible_identity=len(ids(maybe)), conflict=len(ids(conflict)),
                single_profile_all=len(ids(both)), any=len(ids(either)), exact_only=sorted(ids(excluded)))


def demand(client, clip, rows):
    bounds = [1000, 1750]  # inclusive source PTS
    params = dict(goal="静态读数", bounds_pts=bounds, roi=[16, 16, 48, 48])
    before = client.value("observation_query", **params, lookup_only=True)
    computed = client.value("observation_query", **params)
    after = client.value("observation_query", **params, lookup_only=True)
    for result in (before, computed, after):
        check(result["computed_scope"]["bounds_pts"] == bounds and not result["delivered_in_window"]["count"]
              and result["query_understanding"]["mapped_dimensions"] == ["D6"], "scope or intent")
    check(before["candidates"]["status"] == "uncomputed" and computed["candidates"] == after["candidates"]
          and computed["candidates"]["items"] and after["computed_scope"]["demand_cache_hit"], "lookup")
    # The inferred path is lexical. Explicitly isolate dimensions and avoid launching more measurements.
    other = client.value("observation_query", goal="文字", bounds_pts=bounds, lookup_only=True)
    override = client.value("observation_query", goal="文字", dimensions=["D6"], bounds_pts=bounds, lookup_only=True)
    check(other["query_understanding"]["mapped_dimensions"] == ["D2"]
          and override["query_understanding"]["mapped_dimensions"] == ["D6"], "unexpected mapping")

    # Same request shape, progressively obtain measured weights from a separate carrier.
    weights = dict(weights_for=["D2", "D6"], weight_carrier="D6", weight_bounds_pts=bounds)
    initial = query(client, **weights)
    fresh = query(client, **weights, measure_weights=True)
    cached = query(client, **weights)
    check(initial["inventory_statistics"]["weight_status"] == "uncomputed"
          and not fresh["native_measurement_cache_hit"] and cached["native_measurement_cache_hit"]
          and fresh["dynamic_attribute_matrix"] == cached["dynamic_attribute_matrix"]
          and cached["native_computation"]["raster_emitted_by_decoder"] == 0, "weight reuse")
    cell = fresh["dynamic_attribute_matrix"]["D6"]["D2"]
    check(cell["scope"]["source_sha256"] == clip.source and cell["scope"]["pts_bounds"] == bounds
          and cell["n"] == sum(cell[key] for key in ("pass", "fail", "unknown")), "weight scope")

    regional = query(client, **weights, weight_roi=[16, 16, 48, 48])
    regional_cell = regional["dynamic_attribute_matrix"]["D6"]["D6"]
    check(regional_cell["unknown"] == regional_cell["n"] > 0 and regional_cell["interval"] == [0, 1],
          "D6 has no regional truth")
    # Resolve actions from actual matches and execute them. Inspect a saved result, not another measurement.
    method, = rows["separated_reference_candidates"]
    sample = client.value(method, dimension="D2", max_centers=2, bounds_pts=bounds)
    check(sample["source_sha256"] == clip.source and sample["automatic_attachments"] == 0
          and all(bounds[0] <= t <= bounds[1] for t in sample["sequence"]), "reference scope")
    method, = rows["ordered_retrieval_views"]
    views = client.value(method, view="time", dimension="D6", start_pts=bounds[0], end_pts=bounds[1])
    detail = client.value("evidence_detail", result_ref=views["result_ref"], path=[])
    check(detail["source_sha256"] == clip.source and detail["entries"], "saved view")
    routes = {r["tool"] for r in computed["further_investigation"]}
    missing = sorted(set().union(*map(set, rows.values())) - routes)
    return dict(bounds=bounds, lookup=[x["candidates"]["status"] for x in (before, computed, after)],
                mapped_short_form=other["query_understanding"]["mapped_dimensions"],
                explicit=override["query_understanding"]["mapped_dimensions"],
                output_pts=computed["computed_scope"]["output_pts_count"],
                native_rasters=[x["native_computation"]["raster_emitted_by_decoder"] for x in (fresh, cached)],
                D2_on_D6={k: cell[k] for k in ("pass", "fail", "unknown", "n", "interval")},
                regional_D6={k: regional_cell[k] for k in ("n", "unknown", "interval")},
                sequence=sample["sequence"], route_count=len(routes), not_in_static_routes=missing)


def follow(client, clip, rows, findings):
    """Go from an actual suggestion to a single explicit image and check delivered scope."""
    target = findings["sequence"][0]
    lo, hi = findings["bounds"]
    client.call("observation_goal", goal="Check one suggested document marker at its exact PTS")
    book = Evidence(Scope(clip.source, "comparison", "point", 1, clip.frames[0].time_base,
                          tuple(f.pts for f in clip.frames), lo, hi + 1, ROI))
    task = Need("point", target)
    offer = advise(task, plan_input(book, task, None), client.tools).choice
    check(offer.tool in rows["pixel_level_verification"] and offer.args["pts"] == [target],
          "PL-04 exact access not discovered")
    read(client, clip, book, offer.args)
    answer = book.answer(task.kind, task.at)
    check(answer.status == "stored", "unexpected synthetic marker")
    review(client, book, answer)
    params = dict(goal="静态读数", bounds_pts=[lo, hi], roi=list(ROI), lookup_only=True)
    before = client.value("observation_query", **params)
    after = client.value("observation_query", **params, known_pts=[target])
    for doc in (before, after):
        delivered = doc["delivered_in_window"]
        check(delivered["count"] == 1 and delivered["items"][0]["pts"] == target, "delivery ledger")
    check(after["candidates"]["total_matching"] + after["candidates"]["known_pts_excluded_count"]
          == before["candidates"]["total_matching"], "known points changed other candidates")
    return dict(pts=target, marker=answer.status, known_excluded=after["candidates"]["known_pts_excluded_count"],
                seen=book.slots, still_unseen=book.unseen)


def check_integration(comparison):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        clip = generate(root/"media", SUPPORT)
        with session(root/"host", clip.path.parent, comparison.resolve()) as client:
            check(len(client.tools) == 42, "rc.5 tool list")
            client.call("video_open", path=str(clip.path))
            rows, empty = discover(client)
            discovery_cost = costs(client.calls[1:])
            cursor = len(client.calls)
            unknown = uncertainty(client, empty)
            tests = costs(client.calls[cursor:])
            cursor = len(client.calls)
            scope = demand(client, clip, rows)
            check(not costs(client.calls)["images"], "metadata must not deliver images")
            demand_cost = costs(client.calls[cursor:])
            cursor = len(client.calls)
            point = follow(client, clip, rows, scope)
            return dict(product=RC5, engine=IC_EW, planner=IC_PL, registry=client.catalog_hash, source=clip.source,
                        methods=rows, clauses=unknown, scope=scope, discovery_cost=discovery_cost,
                        initial_directory=costs(client.calls[1:2]),
                        seven_single_clauses=costs([r for r in client.calls[2:10]
                                                  if r["name"] == "requirement_query"]),
                        clause_test_cost=tests, demand_cost=demand_cost,
                        explicit_point=point, explicit_point_cost=costs(client.calls[cursor:]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("comparison", type=Path, help="directory with the three detached rc.5 checkouts")
    print(json.dumps(check_integration(parser.parse_args().comparison), indent=2))
