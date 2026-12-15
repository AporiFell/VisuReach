"""Phase 6 real offline stdio regression. No baseline-tree override in older labs."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import json

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase-5"))
from lab import AUDIT, BASE, PLUGIN, check, digest, media_set, session, verify
from audit import boundaries, compact, evidence, inventory, opened, order
from extras import ocr_control, recovery


def visual(c, clip):
    opened(c, clip.path, clip.source, False)
    c.call("observation_goal", goal="Compare the printed state at two source ticks")
    forward = c.value("visual_compare", pts_a=5000, pts_b=7000)
    reverse = c.value("visual_compare", pts_a=7000, pts_b=5000)
    check(forward["root"] != reverse["root"] and forward["original"] == reverse["original"][::-1],
          "directed pair identity")
    views = c.value("compare_object_views", prototypes=[dict(pts=5000, native_xywh=[100, 60, 440, 200])],
                    samples=[dict(pts=7000, native_xywh=[100, 60, 440, 200])])
    triggers = c.value("change_triggers", start=5, end=8)
    missing = c.value("semantic_search", query="document")
    check(missing["status"] == "dependency_missing", "semantic assets unavailable")
    results = dict(forward=forward, reverse=reverse, views=views, triggers=triggers)
    check(all(r["status"] == "completed" for r in results.values()), "measurement status")
    # Hash entire responses locally, including abstentions, ordering and content references.
    return {k: digest(json.dumps(v, sort_keys=True).encode()) for k, v in results.items()}


def exercise(plugin, root, media, seed, pair):
    args = SimpleNamespace(rc5=None)

    def run(label, operation, **options):
        with session(plugin, root / label, media, args, **options) as client:
            inventory(client, "audit")
            return operation(client)

    return dict(
        visual=run("visual", lambda c: visual(c, pair["eng"]), compactEvidence=False),
        evidence=run("evidence", lambda c: evidence(c, pair["eng"]), compactEvidence=False),
        compact=run("compact", lambda c: compact(c, "audit", pair["eng"])),
        order=run("order", lambda c: order(c, "audit", media, pair), compactEvidence=False),
        edges=run("edges", lambda c: boundaries(c, "audit", media, pair), compactEvidence=False),
        missing=run("missing", lambda c: ocr_control(c, seed, True),
                    tesseractPath=str(root / "not-installed"), compactEvidence=False),
        retry=run("retry", lambda c: ocr_control(c, seed), compactEvidence=False),
    )


def compare(plugins):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        media = root / "input"
        seed, pair = media_set(media)
        records = {}
        for name, plugin in plugins.items():
            print("stdio", name, file=sys.stderr, flush=True)
            # Trigger receipts include absolute image paths in their content hash.
            # Give every host the same empty pathname, never the previous cache.
            work = root / "host"
            work.mkdir()
            records[name] = exercise(plugin, work, media, seed, pair)
            work.rename(root / name)
        reference = records["audit"]
        for name, record in records.items():
            for key, expected in reference.items():
                check(record[key] == expected, f"{name} differs in {key}")
        for action in ("cancel", "deadline"):
            recovery(plugins["source"], root / action, SimpleNamespace(rc5=None), seed, action)
        return dict(matching=list(records), checks=reference, source_recovery=["cancel", "deadline"])


if __name__ == "__main__":
    print(json.dumps(compare({"audit": verify(Path(sys.argv[1]).resolve(), AUDIT),
                              "source": BASE / PLUGIN}), indent=2))
