# URO-01 / Full support, independent opinions

Research only. Parent `960f806af62e8410dd8e60a48c29f384caa1001d` remains PARTIAL.
This is a Q6 discovery + optional explicit original trajectory, **not** the entire
15-call composed workload, a strategy comparison, or production adoption.

## Which reads are duplicate?

In `aks-l-qcsf6/measurements.py`, `Measures._full` already builds one all-real-PTS
D1–D6 index. That does **not** leave every analysis image in memory.
`video_observer_offline060/python/resumable.py:scan` decodes selected RGB24 into
PNGs and drops non-nominated images after processing each complete 30 s support
window. The catalog cannot supply all the witnesses. Using only retained images
would change both the DACF adjacent-edge series and relationship comparison graph.

There are three distinct levels of reuse in the pinned EW code:

1. `indexing.index_full_source`, Q6 DACF binding, and global
   `relations.compute_relations` call the **same** EW probe. Reuse one task-private
   clock for the same grant, path, revision, stream 0 and stat identity only.
   Recheck the SHA on each saved probe. Keep the separate legacy description
   (including its stricter last-duration check), discovery stream check, global
   manifest/digest check, MCP index and evidence verification. Do not use
   `source_binding` to force a pool into the global relationship path: that would
   select scoped semantics, including different default evolution arms.
2. DACF and global relations use the **same** 320-wide EW BGR24 source stream,
   full order and OpenCV gray conversion. In a joint request reuse read-only
   BGR arrays and their gray conversions by identity. Do not share the
   comparison results, scores or nominations. Unchanged DACF computes every
   edge; unchanged relations computes R0/R1/R3/R4, spatial and E independently.
3. The legacy index requests RGB24, not BGR24. For the experimental split
   path feed two separate FFmpeg format branches from one compressed input
   decode, **not** a channel-swap assumption. Keep the full legacy select
   expression and RGB PNG path; map independent BGR24 into a private transient
   file. Check exact length and map read-only. Reuse this output rather than
   reopening the source. This replaces source traversal, not two output
   color conversions. A finite fixture comparison cannot certify identical
   format conversion for arbitrary source formats, decoder threading, FFmpeg
   versions or platforms. Require stock parity before qualifying any new case.

## Reproduce

Use a clean clone at this research revision, with the original Q6 and its
plugin unchanged. Set `Q5_EW` to a clean clone of AporiFell/EvidenWeft at
`323df669bb806984e18c25b3a75756504d646491`. From this directory in a fresh
Linux Python 3.12.16 venv with FFmpeg/ffprobe 7.1.6, Node 24.24.0 and Git:

```sh
python -m pip install numpy==2.3.5 opencv-python-headless==5.1.0.95 Pillow==13.0.0 psutil==7.2.2 scipy==1.17.0
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
python controls.py
python bench.py --suite > rerun.json
```

Only generated local sources. No downloaded videos, model, ASR, or network
calls during testing. Run one isolated worker per request. As with the pinned
EW instrumentation, this implementation temporarily binds module dependencies;
it is **not** a multithreaded or persistent service. The adapter accepts a
precommitted serial group; it does not speculate across Agent decisions.
The Q6 host still separately authorizes, budgets and records each call.
Switch with `Traversal(cp, mode, cap).run(actions, limits=...)`:
`stock` meters original readers, `share` reuses the clock and identical
DACF/relations input, `split` additionally attempts dual-format source
sharing. Stock remains the reference. Unsupported trajectories must use Q6.
The optional pool cap is 64 MiB of BGR+gray payload, **not** total memory.
Over cap: retain clock reuse but revert to stock raster reads. Any malformed
stream fails closed, never silently dropping a frame. A DACF-only request
streams without staging for future decisions. An explicit full+relations
pair can use split directly with no DACF at all.

## Gates and interpretation

* `controls.py`: direct full+relations without DACF, including the positive
  28-E case; finite unreservable sampling, denied relations, incorrect revision.
* `bench.py`: 17-frame textured FFV1, 60-frame Q6 short H.264 and 63-frame
  irregular FFV1 spanning two original windows. Each joint worker runs the
  real Q6 entry, inspects the first original with the unchanged independent
  MCP claim check, discloses one image, then stops UNKNOWN. First-frame RGB
  oracle is computed separately **before** the timed worker. The DACF-only
  control does not request an original; the 1-byte-cap control must retain
  all support and start all three analysis decoders.
* Compare all ordered pixel planes at algorithm boundaries, JSON replies and
  host artifacts (including all spatial/evolution routes and measurements,
  not just the first page). Normalize temporary paths, remove only the
  top-level runtime seconds from index/scan receipts, decompress gzip, sort
  object keys and compare SHA-256. Evidence IDs are session-specific: require
  a real reference, compare source/stream/PTS/time base/ordinal/RGB and scope,
  not receipt identity across sessions. Automatic candidate status stays
  separate from actual measurement and independent observation.
* In the raw rows the first stock `check` per fixture/control is expanded;
  subsequent checks contain its canonical wire SHA-256 after strict equality.
  `paths.analysis_decoders` counts analysis input passes only. EW's logical
  relation receipt still reports its input count as emitted; do not sum it
  with DACF or assume it represents another physical launch. Likewise Q6's
  binding-call counter is logical. Use `paths` for physical work and `cost`
  for full cold worker measurements (Q5 sampler, 4 ms nominal, shared pages
  may be counted repeatedly and peaks missed). Includes instrumentation,
  hashes, imports, artifacts and shutdown; excludes fixture setup and oracle.
  Shared machine; timing is descriptive. No inference about service-wide
  throughput, causal correctness, natural hour-long media or all workloads.
* Memory remains a limitation. Global relations retains BGR+gray; at
  108,000 × 320 × 180 × 4 bytes that alone is ~23.17 GiB before spatial
  work. A 900-frame window of float32 YCrCb adds ~593 MiB. These are
  payload calculations, not measured RSS. Never use the sparse Q6 hour
  measurement to justify this all-frame workload.

## Results (15 metered requests plus direct-pair and refusal checks)

**REJECTED:** one universal set of analysis pixels. Stock BGR *after* the
legacy RGB → PNG → OpenCV path had the same full-stream hash as EW BGR
on the 17-frame control only. On the 60-frame H.264 case the ordered
BGR digests started `5ed9322b` (index) vs `914e59d0` (EW); even the gray
digests differed (`f3dec967` vs `97b3c3f2`). The 63-frame FFV1 case also
differed. Both scaled inputs differ while the 17-frame example was native
analysis size; the design does not isolate the cause to scaling or a codec.
Neither reordering channels nor assuming that grayscale removes numerical
differences is an equivalence proof.

**Proven on these fixtures:** each intervention matched every comparison
gate above. The 17-frame positive retained R0/R1/R3/R4 counts
34/140/140/138, 108 spatial and 28 E records. On the short fixture 60/60
addresses survived each consumer with 59 DACF edges. Both 30 s support
windows survived the irregular 63-frame control. Stock → share → split:
physical EW clock enumerations 3 → 1 → 1, analysis source passes 3 → 2 → 1,
EW BGR-to-gray conversions 2N → N → N. N is the entire source, **not**
number of candidates. Index PNG and gray work remain. The short split
still wrote 13,824,000 BGR bytes to temporary storage and retained two
formatted outputs. The joint trajectory still had 4 observed FFmpeg
processes instead of 6, not one process for the whole request. All 13
joint requests delivered one independently verified original each.
Two DACF-only requests both needed two analysis passes (index and DACF),
with no speculative relation work. The cap fallback used three passes.

Wall seconds / CPU seconds / sampled process-tree peak MiB:

| Input | Stock | Shared EW | Split + shared EW |
|---|---:|---:|---:|
| 17-frame moving | 5.561 / 6.626 / 227 | 5.024 / 6.057 / 228 | 4.688 / 5.675 / 230 |
| 60-frame short, forward | 18.479 / 22.610 / 340 | 18.874 / 22.851 / 329 | 17.079 / 21.091 / 345 |
| 60-frame short, reverse | 18.410 / 22.536 / 340 | 19.363 / 23.871 / 341 | 18.924 / 23.407 / 345 |
| 63-frame irregular | 11.187 / 15.033 / 329 | 9.657 / 12.719 / 309 | 9.195 / 12.242 / 329 |

**CONDITIONAL** equivalence of the split on this tested domain only;
**INCONCLUSIVE** general latency/CPU and memory savings. The second short
comparison flips direction; even EW-only sharing lost both short trials.
Other research processes could overlap. Retain the negative, do not
enable split automatically, and compare the spool cost against traversal
in a controlled series before changing the host. More promising than
a universal feature cache: expose two format-preserving output ports on
one authorized decoder, with explicit support and lifetime, and retain
one independent native evidence path.
