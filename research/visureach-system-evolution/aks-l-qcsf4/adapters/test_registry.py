"""From aks-l-qcsf4: AKS_ROOT=... python -B -m unittest -v adapters.test_registry."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from urllib.parse import urlsplit

from adapters import (FIELDS, RAW, ROOT, PROJECTIONS, _positions, archive,
                      overview, q3, selector)
from adapters.batch_control import summarize
from registry import ARCHIVE_KEYS, BASE, REGISTRY, catalog

AKS_ROOT = os.environ.get("AKS_ROOT")


def example(name="greenland_nasa"):
    full = json.loads((RAW / (name + ".json")).read_text())
    data = {k: full[k] for k in FIELDS}
    return data, dict(task_id="q4", source=data["request"]["sha256"], scope="pinned_test_only")


def request(grant, provider, query="channel", k=4):
    return dict(grant, algorithm=provider, call_id="c1", query=query, limit=k)


class Registry(unittest.TestCase):
    def test_metadata_and_local_anchors(self):
        names = tuple(n for n, d in REGISTRY.items() if d["availability"] == "ARCHIVE_ADAPTER")
        self.assertEqual(names, ARCHIVE_KEYS)
        copy = catalog(names)
        copy["aks"]["code"].clear()
        self.assertTrue(REGISTRY["aks"]["code"])
        for d in REGISTRY.values():
            self.assertTrue(all(d.values()))
            for ref in d["code"]:
                self.assertEqual(urlsplit(ref).hostname, "github.com")
                self.assertRegex(ref, "/blob/[a-f0-9]{40}/")
                if ref.startswith(BASE):
                    path, _, lines = ref[len(BASE):].partition("#")
                    n = len((ROOT.parents[1] / path).read_text().splitlines())
                    for i in re.findall(r"L(\d+)", lines):
                        self.assertTrue(1 <= int(i) <= n, ref)

    def test_batched_selector_report(self):
        report = json.loads((Path(__file__).parent / "batch.json").read_text())
        self.assertEqual(report["pin"], selector.PIN)
        pairs = report["pairs"]
        self.assertEqual(len(pairs), 12)
        self.assertEqual(summarize(pairs), report["summary"])
        for case in RAW.glob("*.json"):
            a, b = [p for p in pairs if p["case"] == case.stem]
            self.assertEqual((a["repeat"], b["repeat"]), (0, 1))
            self.assertEqual(a["order"], b["order"][::-1])
            self.assertEqual(a["output_sha256"], b["output_sha256"])
            for p in (a, b):
                self.assertEqual((p["separate"]["calls"], p["batch"]["calls"]), (4, 1))
                self.assertEqual(p["separate"]["selector_input_bytes"] -
                                 p["batch"]["selector_input_bytes"], 6)

    def test_Q3_original_orders_and_scoped_exclusions(self):
        gold = json.loads((RAW.parent / "results.json").read_text())
        checked = 0
        pins = set()
        for f in RAW.glob("*.json"):
            r, grant = example(f.stem)
            pins.add(q3.digest(r))
            functions = archive(r, None, **grant)
            self.assertNotIn("aks", functions)
            for k in (3, 4):
                g = gold[f"{f.stem}@{k}"]
                for q in r["request"]["queries"]:
                    for name, role in (("peaks", "A"), ("events", "B"), ("delta", "C")):
                        qi = q["id"]
                        out = functions[name](request(grant, name, qi, k))
                        src = g["pair"]["AC" if role == "C" else "AB"]["arms"][role]
                        self.assertEqual([v["ordinal"] for v in out["candidates"]], src["picks"][qi])
                        self.assertEqual(list(map(int, out["excluded"])), g["excluded"][role][qi])
                        self.assertEqual("UNKNOWN", out["status"])
                        checked += 1
        self.assertEqual(pins, set(PROJECTIONS))
        self.assertEqual(checked, 144)

    def test_wrong_source_scope_score_and_unavailable_query(self):
        r, grant = example()
        p = archive(r, None, **grant)["peaks"]
        for field in ("task_id", "source", "scope", "algorithm"):
            req = request(grant, "peaks")
            req[field] = "foreign"
            with self.assertRaises(ValueError):
                p(req)
        self.assertEqual(p(request(grant, "peaks", "new_text"))["status"], "NOT_APPLICABLE")
        a = p(request(grant, "peaks"))
        r["measured"][5][4][0] += 1e-9
        with self.assertRaises(ValueError):
            archive(r, None, **grant)
        self.assertEqual(a, p(request(grant, "peaks")))
        a["candidates"].clear()
        self.assertEqual(len(p(request(grant, "peaks"))["candidates"]), 4)
        with tempfile.TemporaryDirectory() as name:
            (Path(name) / "frame_select.py").write_text("# not the pinned selector")
            with self.assertRaises(ValueError):
                archive(example()[0], name, **grant)

    def test_reference_position_and_empty_support(self):
        _, grant = example()
        for points in ([(0, 1), (1, 1)], [(1, 1), (0, 2)], [(True, 1)]):
            with self.assertRaises(ValueError):
                overview(points, **grant)
        self.assertEqual(overview([], **grant)(request(grant, "overview"))["status"], "NOT_SAMPLED")
        self.assertEqual(_positions(4, 3), [0, 2, 3])  # JS Math.round(1.5)
        self.assertEqual(_positions(6, 3), [0, 3, 5])  # JS Math.round(2.5) != Python round(2.5)

    @unittest.skipUnless(shutil.which("node"), "Node required for independent JS parity")
    def test_product_overview_kernel(self):
        # Execute only this constant kernel, after comparing it with the actual product source.
        code = """      if (mode === 'overview' && rows.length > pageSize) {
        picked = Array.from({ length: pageSize }, (_, slot) => (
          rows[Math.round((slot * (rows.length - 1)) / Math.max(1, pageSize - 1))]
        ))
      } else if (mode === 'latest') {
        picked = [...rows].reverse().slice(offset, offset + pageSize)
        nextCursor = offset + pageSize < rows.length ? offset + pageSize : undefined
      } else {
        picked = rows.slice(offset, offset + pageSize)
        nextCursor = offset + pageSize < rows.length ? offset + pageSize : undefined
      }"""
        path = ROOT.parents[1] / "video_observer_offline060/index.js"
        self.assertEqual(code.splitlines(), path.read_text().splitlines()[880:891])
        script = """
        const mode = 'overview', offset = 0, output = [];
        for (let n = 0; n <= 300; n++) {
          const rows = Array.from({length:n}, (_,i) => i);
          for(let pageSize = 1; pageSize <= 30; pageSize++) {
            let picked, nextCursor;
        """ + code + """
            output.push(picked);
          }
        }
        process.stdout.write(JSON.stringify(output));
        """
        got = json.loads(subprocess.check_output(["node", "-e", script]))
        self.assertEqual(got, [_positions(n, k) for n in range(301) for k in range(1, 31)])

    @unittest.skipUnless(AKS_ROOT, "AKS_ROOT with the external pinned frame_select.py required")
    def test_AKS_selector_depth_negative_control(self):
        # One batch per depth for the negative control; no LVB replay or fresh inference.
        scores, addresses = [], []
        for f in sorted(RAW.glob("*.json")):
            r, _ = example(f.stem)
            for j in range(len(r["request"]["queries"])):
                scores.append([row[4][j] for row in r["measured"]])
                addresses.append([row[0] for row in r["measured"]])
        with tempfile.TemporaryDirectory() as name:
            a, b = Path(name) / "scores", Path(name) / "frames"
            a.write_bytes(q3.encode(scores))
            b.write_bytes(q3.encode(addresses))
            chosen, stats = selector.select(AKS_ROOT, a, b, count=4, depth=2)
            empty, _ = selector.select(AKS_ROOT, a, b, count=4)  # CLI depth=5
        self.assertEqual([len(v) for v in chosen], [4]*24)
        self.assertEqual(stats["sha256"], "24c8c4a1512550233cc36ff0b3712e6ecf0482af04bbdc407be6c969d6fa076e")
        self.assertEqual(empty, [[]]*24)
        # Check every committed per-task digest against a fresh full-table control.
        pairs = json.loads((Path(__file__).parent / "batch.json").read_text())["pairs"]
        for i, f in enumerate(sorted(RAW.glob("*.json"))):
            data, _ = example(f.stem)
            by_id = {v[0]: v[1] for v in data["measured"]}
            rows = [dict(query=q["id"], order=[[v, by_id[v]] for v in chosen[4*i+j]])
                    for j, q in enumerate(data["request"]["queries"])]
            expected = q3.digest(dict(projection_sha256=q3.digest(data), rows=rows, proposal_only=True))
            self.assertEqual({r["output_sha256"] for r in pairs if r["case"] == f.stem}, {expected})
        r, grant = example()
        run = archive(r, AKS_ROOT, **grant)["aks"]
        out = run(request(grant, "aks"))
        self.assertEqual([v["ordinal"] for v in out["candidates"]], chosen[20])
        self.assertEqual(run(request(grant, "aks", k=3))["status"], "NOT_APPLICABLE")


if __name__ == "__main__":
    unittest.main()
