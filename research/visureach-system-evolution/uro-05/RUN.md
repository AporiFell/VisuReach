# Reproduction

Work on the **published URO-04** parent. No production, default branch, or product execution path changes. Run in a fresh subprocess with a single authorized task, not as a shared worker plug-in.

Inputs are the already-authorized intact benchmark files whose content hashes are pinned in the URO-03 academic manifest. Do not substitute streams or re-encode. Do not commit media, captions, questions, images, artifact bytes or grant material. The fixed trajectory uses no official QA prompts, paid model calls or Agent cognition experiment. The preparation (checking the source clock and obtaining an external RGB oracle) is outside measured request time. It does not replace the separate proof decode inside the request.

1. Run python -B verify.py --committed to verify research artifacts and the public parent.
2. Use a clean EvidenWeft checkout at 323df669bb806984e18c25b3a75756504d646491. Dependencies are in results/environment.json and URO-04 documentation. Use enough disk-backed task scratch space for raster, SQLite and output staging.
3. On your own host, map CPU numbers to available cores and keep the same affinity for a pair. Keep instrumentation, source pre-read and concurrency fixed. Never evict other users' page cache. These results are not a cold-device benchmark. URO-05 monitors on a separate core where possible. RSS and wall limits are measuring guards, not hard OS quotas.

```bash
export Q5_EW=/absolute/clean/EvidenWeft
export URO5_RESEARCH="$(cd .. && pwd)"
export PYTHONPATH="$PWD/agent:$URO5_RESEARCH/uro-04/relations:$URO5_RESEARCH/long-video/full"
export TMPDIR="$(mktemp -d /disk/private/uro05.XXXXXXXX)"
export URO4_SPILL_ROOT="$TMPDIR"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2 OMP_NUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
py=/absolute/venv/bin/python
out=/private/empty/results
media=/private/authorized/Video-MME
mkdir -p "$out"
"$py" -B diagnostics/test_audit_stream.py -v
"$py" -B agent/test_lifecycle.py -v

taskset -c 5-6 "$py" -B "$URO5_RESEARCH/uro-04/relations/request.py" \
  "$out/298-stock.jsonl" "$media/4ZK-m01XSQ8.mp4" 600 --native-hash
taskset -c 4 "$py" -B diagnostics/profile_request.py "$media/4ZK-m01XSQ8.mp4" "$out/298-profile.json" --mode profile --cpu 5-6 --seconds 600
taskset -c 4 "$py" -B diagnostics/profile_request.py "$media/4ZK-m01XSQ8.mp4" "$out/298-joint.json" --mode joint --cpu 5-6 --seconds 600

# Do not relax the natural long comparison deadline.
taskset -c 1 "$py" -B diagnostics/profile_request.py "$media/GWNzRtKzIRA.mp4" "$out/381-joint.json" --mode joint --cpu 7-8 --seconds 510
taskset -c 1 "$py" -B diagnostics/profile_request.py "$media/GWNzRtKzIRA.mp4" "$out/381-profile.json" --mode profile --cpu 7-8 --seconds 510
"$py" -B diagnostics/state_scale.py "$out/state-scale.json"
"$py" -B diagnostics/plan_curve.py "$out/plan-curve.json" "$media"/{4ZK-m01XSQ8,GWNzRtKzIRA,EVBCLAaflaw}.mp4
```

For synthetic ABBA, render the URO-04 burst fixture with span 180 using bursts.render, then pass that fresh .mkv and distinct result paths to the profiled harness in profile/joint/joint/profile order. The synthetic fixture is a mechanism check, not footage performance. For isolated audit ABBA retain the completed private native files only within the authorized task, and pass the intact routes.json and measurements.json.gz to diagnostics/replay_audit.py. Its RSS is a process peak, not a whole request. The optional diagnostics/watch_progress.py only observes atomic stage counters. At a stop, the last snapshot is a lower bound on finished roots, not a verified partial output. URO5_NATIVE_CALL_TIMERS=0 disables selected Python/OpenCV/NumPy API wrappers to test observer sensitivity; it does not reproduce the exact URO-04 monitor.

On completed requests compare every normalized response, all raw relation artifacts, and the original and independent proof. Small timing-bearing raw summaries need not have identical bytes. On cutoff record the last completed stage and durable progress. Failed requests cannot resume mid-computation. If original inputs or dependencies are unavailable under existing authorization, record BLOCKED rather than substituting footage.

For the #298 recovery comparison, run diagnostics/recover_natural.py with the complete private routes file, the matching original full-request JSON seal and an empty output path. Keep the file in authorized task scratch. This is a read/recovery experiment, not recovery of unfinished algorithm work. The stock arm verifies the raw seal before parsing/collecting random-access samples; the rebuilt arm verifies the same SHA-256 while scanning. Both compare channel sizes and the same selected ordered positions.
