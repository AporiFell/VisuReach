# URO-07 · Dependency-Level Acceleration

**Research only · PARTIAL · QCSF-6 PARTIAL.** [Results and limits](RESULTS.md) · [serial records](results/control.jsonl) · [entry point](trials.py).

No plugin or EW change. The analysis worker runs in a private process. No credentials, dataset prompts, downloaded assets, original files or evidence payloads belong in this directory. Scratch must stay outside git. Use the pinned research tree including its own video_observer_offline060 directory. Do not point it at main.

## Environment

Run in this directory. Use a clean existing EW checkout. Use a fresh private directory on disk, e.g. under a separate workspace scratch mount. Linux, Python 3.12, FFmpeg with filter file support, ffprobe, Node, taskset, git and procfs are required. Below, P is the private workspace, not a publish directory.

```bash
set -eu
export P=/absolute/private/empty-directory
export Q5_EW=/absolute/path/to/EvidenWeft
umask 077
mkdir -p "$P/tmp"
export TMPDIR="$P/tmp"
python3.12 -m venv "$P/env"
source "$P/env/bin/activate"
python -m pip install numpy==2.3.5 opencv-python-headless==5.1.0.95 scipy==1.17.0 pillow==13.0.0 psutil==7.2.2
source env.sh
test "$(git -C "$Q5_EW" rev-parse HEAD)" = 323df669bb806984e18c25b3a75756504d646491
git merge-base --is-ancestor 59f975c95e2a599c48073014d188244888c01366 HEAD
git diff --exit-code 59f975c95e2a599c48073014d188244888c01366 -- ../uro-05 ../uro-06 ../../../video_observer_offline060
python -B ../uro-05/verify.py
python -B ../uro-06/verify.py
python -B review.py
```

Use --committed on the corresponding **original** commits only. Each old verifier expects HEAD^ to be its own parent. Keep assertions enabled. The supervisor imports the exact U5 profiler through the guarded U6 driver, with common OpenCV, OpenCL, import audit and thread sampling controls. Use one private TMPDIR and one task at a time. Check cpuset, cpu.max, memory.max/current, disk, process list and host load first. On another host update both --cores and --monitor on every trials.py command and all taskset invocations consistently. The published review checks the recorded CPU IDs. Do not clear system caches.

## Private control reproduction

The only synthesised fixture is the existing 51-frame U4 stress regression. These commands are **not** natural measurements. Use fresh paths and serialize them. U5 profile provides independent diagnostic attribution. A warms up outside the paired observations. The U5 joint control does not activate D1 fast mode.

```bash
python -B -c 'import os; from bursts import Path, render; render(Path(os.environ["P"])/"control.mkv",180)'
taskset -c 0 python -B ../uro-06/run/profile06.py "$P/control.mkv" "$P/native.json" --mode profile --cpu 1-2 --seconds 120
URO6_D1=joint taskset -c 0 python -B worker.py "$P/control.mkv" "$P/first.json" --mode A --cpu 1-2 --seconds 120
for plan in baseline diagnosis ablate windows bundle medium; do
  python -B trials.py "$P" control "$plan"
done
taskset -c 1,2 python -B stages.py "$P" control > "$P/spatial.json"
taskset -c 1,2 python -B demand.py "$P" > "$P/demand.jsonl"
taskset -c 1,2 python -B scoped.py "$P" > "$P/scoped.jsonl"
taskset -c 1,2 python -B d1_check.py "$P" control > "$P/checkpoints.jsonl"
taskset -c 1,2 python -B prefix.py "$P" control > "$P/prefix.json"
ln "$P/control.mkv" "$P/bursts180.mkv"
U7='two reuse spatial views' URO6_D1=joint taskset -c 0 python -B worker.py "$P/bursts180.mkv" "$P/name.json" --mode A --cpu 1,2 --seconds 120
U7_CONTROL="$P/control.mkv" taskset -c 1,2 python -B test_u7.py -v
for t in ../uro-05/agent/test_lifecycle.py ../uro-05/diagnostics/test_audit_stream.py ../uro-06/a/test_a.py ../uro-06/c/test_streaming.py; do python -B "$t" -v; done
```

review.py without arguments audits the checked-in records. For a fresh private review use a separate copy of the research subtree, place the five manually inspected stage summaries in results/ and run python -B review.py "$P" there. This replaces control.jsonl and reference.json. Private rows include proof objects and must never be published. The published records contain SHA-256 of the proof and attestation, without those objects. Review all generated files before sharing. No release.

## Natural protocol (blocked in this environment)

Only preauthorized intact files listed by [U3](../uro-03/academic/videomme_media_hashes.json) may be placed directly in P. No network acquisition. Check the status printed by trials.py. Missing or wrong bytes return BLOCKED without creating a run. Use 4ZK-m01XSQ8.mp4, GWNzRtKzIRA.mp4 and EVBCLAaflaw.mp4 respectively. Stop at missing prerequisites. Verify each pair before advancing. Run the short case first.

```bash
python -B admission.py "$P/4ZK-m01XSQ8.mp4"
python -B trials.py "$P" 298 baseline
taskset -c 1,2 python -B prefix.py "$P" 298 > "$P/298-prefix.json"
taskset -c 1,2 python -B stages.py "$P" 298 > "$P/298-spatial.json"
taskset -c 1,2 python -B d1_check.py "$P" 298 > "$P/298-checkpoints.jsonl"
for plan in diagnosis ablate windows bundle; do python -B trials.py "$P" 298 "$plan"; done
taskset -c 1,2 python -B prefix.py "$P" 381 > "$P/381-prefix.json"
python -B trials.py "$P" 381 medium
taskset -c 1,2 python -B stages.py "$P" 644 > "$P/644-drain.json"
```

The frozen reference for #298 is U6's verified U5 replay. The short native spatial replay holds a full immutable input and one study window's results at once. Budget for this. Do not run it on long input. Medium is ordered C with U6 common compute, one window then two plus LK reuse and spatial specialization, 510 s each. Do not infer equal work from deadline counts. #644 drain only reads the original BGR pipe, verifies exact count and clock binding and measures CPU, elapsed and Linux I/O. It produces no valid DACF edges.

## Switches and failure model

trials.CONFIG lists every sequence. U7 is empty for controls. one/two use the audited U6 ordered scan with a result ledger. reuse applies root-local LK sharing. spatial narrows the private trace consumer. views is A only. profile adds diagnostic timing and per-root seals. No context is installed globally in a serving process. A and the joint fallback still execute all measurements and deliver and independently verify the original. admission.select is advisory, with a separate explicit research opt-in. No automatic promotion. Resource failure aborts the arm. Retry only as a fresh whole request under a feasible budget. demand.resolve is a separate measurement experiment with no proof or full-speed claim.

The driver stores private receipts for successful and stopped workers and process exit codes on failure. A worker killed by the guard may lack final counters. Never treat the last progress snapshot as a partial proof. A fresh trial directory prevents overwriting prior stops.
