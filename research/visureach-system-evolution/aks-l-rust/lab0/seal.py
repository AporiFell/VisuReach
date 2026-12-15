"""Independent replay guard, not a worker. Run on audited files, optionally frozen proposals."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from scoring import HYPOTHESES, require

HERE = Path(__file__).resolve().parent


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def index(root):
    audit = json.loads((HERE/"audit.json").read_bytes())
    links = json.loads((root/"links.json").read_bytes())
    mirrors = json.loads((root/"mirror_links.json").read_bytes())
    require(digest(links) == audit["pair_index_sha256"], "pair links")
    require(digest(mirrors) == audit["mirror_index_sha256"], "mirror links")
    rows = {}
    for original, siblings in links.items():
        for group, key in dict(primary=original, mirror=mirrors[original], **siblings).items():
            folder = root if group == "primary" else root/group
            obs = json.loads((folder/"input"/(key+".json")).read_bytes())
            label = json.loads((folder/"oracle"/(key+".json")).read_bytes())
            require(key == obs["source_sha256"], "identity")
            rows[key] = [group, digest(obs), digest(label), digest(obs["query"])]
        require(len({rows[k][-1] for k in (original, mirrors[original], *siblings.values())}) == 1,
                "query changed across panel")
    require(len(rows) == 448, "panel size")
    return rows


def check_raw(path, rows):
    # Enforce a closed non-authoritative projection *before* stripping fields for metrics.
    seen, arms = set(), Counter()
    fixed = {"proposal_only", "source_sha256", "time_base", "stream", "query_sha256",
             "candidates", "remaining", "reads", "pending"}
    address = {"slot", "pts", "native_xywh", "cue", "tested"}
    with path.open() as f:
        for line in f:
            record = json.loads(line)
            group, key, arm = record["group"], record["source"], record["arm"]
            require((group, key, arm) not in seen, "repeated row")
            seen.add((group, key, arm))
            arms[group, arm] += 1
            result = record["result"]
            require(set(result) == fixed and result["proposal_only"] is True, "result schema")
            require(result["stream"] == "single-rgb24" and result["source_sha256"] == key,
                    "result identity")
            require(group == rows[key][0] and result["query_sha256"] == rows[key][-1], "query pin")
            require(tuple(result["remaining"]) == HYPOTHESES, "premature exclusion")
            for proposal in result["candidates"]:
                require(set(proposal) in (address, address | {"tests", "pairs"}), "candidate schema")
    core = {"basic", "objects", "hypotheses", "multiscale", "joint", "combined"}
    for group in ("primary", "mirror", "paired", "boundary"):
        require(all(arms[group, arm] == 112 for arm in core), "missing comparison")
    require(all(c == 112 for c in arms.values()), "partial optional arm")
    print("Frozen non-authoritative proposal rows:", len(seen))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--raw", type=Path)
    args = parser.parse_args()
    records = index(args.root)
    require(digest(records) == (HERE/"panel.sha256").read_text().strip(), "header/label digest")
    print("Pinned metadata + labels:", len(records))
    if args.raw is not None:
        check_raw(args.raw, records)
