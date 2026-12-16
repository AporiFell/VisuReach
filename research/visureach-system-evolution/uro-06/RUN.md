# Reproduce URO-06

Use the pinned official media SHA-256 in the existing URO-03 manifest. Inputs are intact, authorized and private. Never commit media, original frames, or native route payloads. Use fresh per-request scratch on a disk with sufficient space; a long paged relation path can need many gigabytes independently of RSS. Adapt CPU IDs only to available cores, document differences, and do not share those cores with other calibration jobs inside a trial.

```bash
# From this research directory in AporiFell/VisuReach.
python -B verify.py --committed
export URO6_HOME="$PWD"
export URO5_RESEARCH="$(cd .. && pwd)"
export Q5_EW=/absolute/path/to/clean/EvidenWeft
test "$(git -C "$Q5_EW" rev-parse HEAD)" = 323df669bb806984e18c25b3a75756504d646491
export PYTHON=/absolute/venv/bin/python
export URO6_OUT_ROOT=/private/disk/uro6
export TMPDIR="$URO6_OUT_ROOT/tmp"
export URO4_SPILL_ROOT="$TMPDIR"
mkdir -p "$TMPDIR/media" "$URO6_OUT_ROOT/run"
# Place 4ZK-m01XSQ8.mp4 (#298), GWNzRtKzIRA.mp4 (#381), and
# EVBCLAaflaw.mp4 (#644) from already-authorized intact benchmark bytes.
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$URO5_RESEARCH/uro-04/relations:$URO5_RESEARCH/long-video/full:$URO5_RESEARCH/uro-05/agent:$URO6_HOME/run"
for test in a/test_a.py b/test_hybrid.py c/test_streaming.py; do "$PYTHON" -B "$test" -v; done
"$PYTHON" -B "$URO5_RESEARCH/uro-05/diagnostics/profile_request.py" "$TMPDIR/media/4ZK-m01XSQ8.mp4" "$URO6_OUT_ROOT/run/298-U5-replay.json" --cpu 5-6 --mode joint --seconds 600
bash run/matrix.sh
bash run/matrix-extended.sh
"$PYTHON" -B run/evaluate.py "$URO6_OUT_ROOT/run" "$URO6_OUT_ROOT/run/summary.json"
"$PYTHON" -B run/plots.py "$URO6_OUT_ROOT/run/summary.json" "$URO6_OUT_ROOT/run/figures"

# Dedicated D1-only work: same native support and output checks, no relationship inference.
taskset -c 4 "$PYTHON" -B run/d1_pairs.py "$TMPDIR/media/4ZK-m01XSQ8.mp4" "$(git rev-parse --show-toplevel)/video_observer_offline060" "$URO6_OUT_ROOT/run/d1-298-abba.json"
# Optional expanded C, unchanged 510-second guard.
URO5_NATIVE_CALL_TIMERS=0 taskset -c 0 "$PYTHON" -B run/profile381.py "$TMPDIR/media/GWNzRtKzIRA.mp4" "$URO6_OUT_ROOT/run/381-C-ordered.json" --mode C --cpu 5-6 --seconds 510
# Same-pin U5 control with the identical 510-second cutoff.
URO5_NATIVE_CALL_TIMERS=0 URO6_D1=off taskset -c 0 "$PYTHON" -B run/profile06.py "$TMPDIR/media/GWNzRtKzIRA.mp4" "$URO6_OUT_ROOT/run/381-U5-same-guard.json" --mode joint --cpu 5-6 --seconds 510
# #644 stage only, with independent exact clock/PTS rectification and every DACF edge.
taskset -c 4 "$PYTHON" -B "$URO5_RESEARCH/uro-04/streaming/scale.py" --disk "$TMPDIR" --video "$TMPDIR/media/EVBCLAaflaw.mp4" --out "$URO6_OUT_ROOT/run/644-dacf.json"
```

If a runtime dependency or original authorized file is unavailable, record a block. Never substitute generated footage for these three sources. For small correctness smoke, render the URO-04 51-frame burst control into private scratch and use the same profiles with 120 s guard; compare entire route/measurements/receipt and original, not just page length. Expanded C enters optional compute and ordered D1 contexts; do not substitute it for short-matrix C. Archive measurement results only after checking they contain no original media, application secrets or time-varying private paths.

Optional stage seal observer for #381: run run/seal381.py against the private scratch path and a fresh JSONL output during both full requests. It hashes existing completed stage documents only, not raw media. This observer is external to the worker; the reported observer time is not counted in the request CPU.
