"""Linux-only, local MCP replay. Keep source and installed controls separate."""
from collections import Counter
import argparse
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter, sleep

from packages import builds
from prototype import binding, check, digest, fixture, git, play
from lab import BASE, Client, EW, PL, RC5, env, events, verify

CANDIDATE = "459ac68276af6b6b4d2435c730c163340dcd6bb9"


def canonical(obj):
    return digest(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode())


class Trace(Client):
    def __init__(self, process):
        super().__init__(process)
        self.requests = []
        self.elapsed = Counter()
        self.d2 = 0

    def call(self, name, **args):
        # Only the source location and the session-issued handles vary between trials.
        fixed = dict(args)
        if name == "video_open":
            fixed["path"] = "fixture"
        for key in ("evidence_ids", "evidence_id", "ids"):
            if key in args:
                fixed[key] = len(args[key]) if isinstance(args[key], list) else "parent"
        self.requests.append([name, fixed])
        start = perf_counter()
        blocks = super().call(name, **args)
        elapsed = perf_counter() - start
        self.elapsed[name] += elapsed
        if name == "catalog_search":
            self.d2 += 1
            self.elapsed[f"d2_{self.d2}"] = elapsed
        if name == "video_open":
            self.uncomputed = "Visual measurements are uncomputed." in blocks[0]["text"]
        return blocks


def instrument(folder):
    """Count these known executables via exec (same PID), recording no arguments."""
    launchers = folder / "bin"
    launchers.mkdir()
    for name in ["python", "ffmpeg", "ffprobe", "tesseract"]:
        target = sys.executable if name == "python" else shutil.which(name)
        check(target and Path(target).is_absolute(), "tool location")
        script = launchers / name
        script.write_text(f'#!/bin/sh\nset -e\necho {name} >> "$VR6_COUNTS"\nexec {shlex.quote(target)} "$@"\n')
        script.chmod(0o700)
    return launchers


def close(proc):
    proc.stdin.close()
    until = perf_counter() + 10
    while perf_counter() < until:
        pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
        if pid:
            proc.returncode = os.waitstatus_to_exitcode(status)
            check(proc.returncode == 0, "stdio exit")
            return usage
        sleep(0.002)
    proc.kill()
    proc.wait()
    raise TimeoutError("stdio shutdown")


def trial(folder, plugin, options, clip, factory, mode, reused):
    cache = folder / "cache"
    bin_dir = folder / "bin"
    scratch = folder / "scratch"
    scratch.mkdir(exist_ok=True)
    count = folder / ("warm" if reused else "cold")
    config = dict(pythonPath=str(bin_dir / "python"), cacheDir=str(cache),
                  ffmpegPath=str(bin_dir / "ffmpeg"), tesseractPath=str(bin_dir / "tesseract"),
                  compactEvidence=False, **options)
    cfg = folder / "config.json"
    cfg.write_text(json.dumps(config))
    child_env = dict(env(), TMPDIR=str(scratch), VR6_COUNTS=str(count))
    child_env["PATH"] = str(bin_dir) + os.pathsep + child_env["PATH"]
    start = perf_counter()
    with subprocess.Popen(["node", plugin / "mcp_stdio.js", cfg, clip.path.parent], cwd=folder,
                          env=child_env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        try:
            c = Trace(process)
            meta = c.rpc("initialize", protocolVersion="2025-11-25", capabilities={},
                         clientInfo=dict(name="phase6", version="1"))
            tools = c.rpc("tools/list")["tools"]
            check({t["name"] for t in tools} >= {"video_open", "delivery_request", "claim_verify"},
                  "registry")
            state, times = play(c, clip, factory, mode, start)
            finished = perf_counter()
        finally:
            usage = close(process)
    check(c.uncomputed == ("evidenweftPath" in options and options.get("demandDriven", True)),
          "unexpected opening work")
    check(not list(scratch.iterdir()), "temporary worker cleanup")
    opens = events(folder, "video_open")
    check(len(opens) == (2 if reused else 1) and all(r["video_sha256"] == clip.source for r in opens)
          and sum(r["reused_index"] for r in opens) == int(reused), "index reuse")
    counts = Counter(count.read_text().splitlines())
    counts["node"] = 1
    check(counts["ffmpeg"] and (mode == "direct" or counts["python"]), "launch counters")
    files = [p for p in cache.rglob("*") if p.is_file()]
    index = [p for p in files if p.relative_to(cache).parts[0].startswith("observer-index-")]
    manifests = [p for p in index if len(p.relative_to(cache).parts) == 3 and p.name == "manifest.json"]
    check(len(manifests) == 1, "one top-level index")
    definitions = dict(version=meta["serverInfo"]["version"], tools=len(tools),
                       registry=canonical(tools), requests=c.requests, launches=dict(counts),
                       state=state)
    return definitions, dict(**times, total_ms=round(1000*(finished-start), 2),
        cpu_ms=round(1000*(usage.ru_utime+usage.ru_stime), 2), maxrss_kib=usage.ru_maxrss,
        launches=sum(counts.values()), index_bytes=sum(p.stat().st_size for p in index),
        cache_bytes=sum(p.stat().st_size for p in files),
        rpc_ms={k: round(v*1000, 2) for k, v in c.elapsed.items()})


def pin(args):
    for folder, version in [(args.pl, PL), (args.ew, EW)]:
        check(git(folder, "rev-parse", "HEAD") == version and
              not git(folder, "status", "--porcelain"), "engine checkout")
    return verify(args.rc5, RC5)


def replay(args, root):
    factory = binding(args.state)
    clip = fixture(root / "media")
    plugins, packages = builds(root, CANDIDATE)
    rc = pin(args)
    rc_config = dict(evidenweftPath=str(args.ew), prediloomPath=str(args.pl))
    plans = {
        "audit": (plugins["audit"], {}),
        "candidate": (plugins["candidate"], {}),
        "eager": (rc, dict(rc_config, demandDriven=False)),
        "capability": (rc, dict(rc_config, demandScope="capability")),
        "domain": (rc, rc_config),
    }
    result = dict(source_sha256=clip.source, packages=packages, rc5=RC5, engines=[EW, PL],
                  registry={}, requests={}, state={}, processes={}, samples=[])
    keys = ["delivery_ms", "verified_ms", "total_ms", "cpu_ms", "maxrss_kib",
            "launches", "index_bytes", "cache_bytes"]
    calls = ["video_open", "video_text_search", "catalog_search", "d2_1", "d2_2", "d2_3",
             "frame_ocr", "evidence_crop"]
    result["fields"] = ["round", "mode", "arm", "cache", *keys, *(name + "_ms" for name in calls)]

    def same(group, key, value):
        check(result[group].setdefault(key, value) == value, f"different {group} for {key}")

    # Alternate AB / BA on the product line. Rotate the three rc.5 policies separately.
    for index in range(args.rounds):
        for mode in ("direct", "stop", "full"):
            names = ["audit", "candidate"][::1 if index % 2 == 0 else -1]
            variants = ["eager", "capability", "domain"]
            if mode != "direct":
                names += variants[index % 3:] + variants[:index % 3]
            for name in names:
                plugin, options = plans[name]
                with tempfile.TemporaryDirectory(dir=root) as folder:
                    host = Path(folder)
                    instrument(host)
                    for warm in (False, True):
                        cache = "restart" if warm else "empty"
                        print(index+1, mode, name, cache, file=sys.stderr, flush=True)
                        d, sample = trial(host, plugin, options, clip, factory, mode, warm)
                        family = "rc5" if plugin == rc else "classic"
                        same("registry", family, [d["version"], d["tools"], d["registry"]])
                        same("requests", mode, d["requests"])
                        same("state", mode, d["state"])
                        same("processes", f"{mode}/{name}/{cache}", d["launches"])
                        result["samples"].append([index+1, mode, name, cache,
                            *(sample[k] for k in keys), *(sample["rpc_ms"].get(k) for k in calls)])
    stop = result["requests"]["stop"]
    check(stop == result["requests"]["full"][:len(stop)], "different prefixes")
    check(result["state"]["stop"]["pixels"] == result["state"]["direct"]["pixels"], "direct PTS")
    pin(args)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("state", "rc5", "ew", "pl"):
        parser.add_argument("--" + name, required=True, type=lambda x: Path(x).resolve())
    parser.add_argument("--rounds", type=int, default=6)
    args = parser.parse_args()
    check(platform.system() == "Linux" and args.rounds > 0, "Linux, positive rounds")
    with tempfile.TemporaryDirectory() as folder:
        result = replay(args, Path(folder))
    print(json.dumps(result, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
