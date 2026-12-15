"""One-shot local JSON proposal service. Disabled unless host explicitly opts in."""
import argparse
import json
import sys

from aks_l import disclose, locate, validate, wire


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("request", help="request JSON; no paths or grants inside")
    parser.add_argument("--source", help="trusted host-selected local movie, not a URL")
    parser.add_argument("--clip-dir", help="explicit opt-in; offline checked assets")
    parser.add_argument("--section", choices=["samples", "unknown_display_runs", "distributions"])
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=4)
    args = parser.parse_args()
    try:
        with open(args.request) as f:
            req = json.load(f)
        validate(req)
        plugin = None
        if args.clip_dir:
            if not args.source:
                parser.error("--source required when enabling CLIP")
            from aks_clip import Clip
            plugin = Clip(args.source, req, args.clip_dir)
        result, detail = locate(req, plugin)
        if args.section and detail:
            result = disclose(result, detail, args.section, args.offset, args.limit)
        print(wire(result).decode())
    except Exception as exc:
        # Never turn a blocked backend into a successful search with zero hits.
        print(json.dumps(dict(status="unavailable", proposal_only=True, coverage={"state": "unknown"},
                              candidates=[], reason=type(exc).__name__)))
        print(str(exc), file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
