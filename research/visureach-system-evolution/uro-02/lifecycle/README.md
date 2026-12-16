# URO-02 · Task-private lifetime of ROI inputs

**CONDITIONAL, research only.** Parent QCSF-6 remains **PARTIAL** at
`960f806af62e8410dd8e60a48c29f384caa1001d`. No runtime replacement, acceptance or tag.
This experiment targets one actual intermediate and one consumer family. It does
not make every video a single-read workload.

## Where work is repeated

In Q6 `measurements.py`, `_fine` gives every ROI call a new output directory
and supplies the same task clock, but no shared rasters. Pinned EvidenWeft
`indexing.index_demand_source` groups by full 30-second windows and calls
`demand.read_rasters` once per missing window. Without a pool or a local pack,
the very same ordinal set goes back through FFmpeg. Reusing a catalog instead
would be wrong: different regions require different local measurements, guards,
ranking and output projection.

`LeasingCheckpoint` inherits the real Q6 entry. It scopes a binding of the
pinned EW function under Q6's process-global external lock, calling the actual
implementation with its existing `shared_rasters` argument. One trusted worker,
one immutable whole-source grant, one serial conversation; no parallel providers,
unvetted replacements, cross-version, cross-task, or disk-cache imports. Not safe
for unrelated threads importing EW concurrently. Unrecognized recipes fail
closed. The owner calls the stock `_valid` and checks source SHA-256, including
before borrow and after dispatch. Cancellation is cooperative at guard points,
not native process preemption or retroactive withdrawal of delivered data.

* Only immutable RGB24 analysis planes are retained. Key: task/source SHA/scope,
  source stat identity, stream 0 (stock EW restrictions), original rational
  time base, native and output shapes, pinned EW recipe, FFmpeg path/stat, and
  **entire ordered window** of ordinal + integer PTS. No floating-point PTS
  equivalence or partial-window stitching. Grouping is exactly EW's own. The
  trusted native libraries and executable must remain fixed over a task.
* ROI, cursor and requested subinterval do not enter the pixel key: those
  computations occur downstream. Every call gets a new catalog and independent
  D1–D3 evaluation. Coverage and emission counts are checked. A lease is not a
  nomination, a measurement, an observation, an authorization, or evidence.
  Host-only edges record producer, consumer, raster count and support digest;
  including aborted attempts, they are not successful-call or evidence counts.
* Cold decode → staged views → native return and Q6 checks → copy whole missing
  windows into immutable bytes → release all leases. Hits use read-only NumPy
  views. Pinned windows cannot be evicted. Oversized/busy entries bypass
  retention, not processing. LRU payload capacity excludes temporary work,
  Python overhead, metadata, private disk packs and native allocations. No
  physical secure-erasure or peak-RSS guarantee. On exception, drop the failed
  call's artifact binding and flush retained windows; retry with a new call ID.
  Revocation is sticky. Session end and context exit drop the store. Q6 private
  files follow the original context cleanup.
* Empty scope and non-ROI fine requests never call the new raster hook.
  Live mixed tests compare stock results for `NOT_SAMPLED` and the all-real-PTS
  time-only fallback (17 support frames → output PTS [200,400]); still
  `whole_index_time_projection`, **not** parity with modern EW demand indexing.
  No substitution for full-index, relation, model, original or verification work.

## Observed controls

10 cold worker requests, prescribed Q6 trajectories, not an Agent trial.
Each includes grid discovery, real MCP original verification, fine calls,
catalog reads, explicit disclosure of the original after the fine calls and
UNKNOWN stop. A separate FFmpeg RGB oracle checks frame zero outside timing.
All 10 agreed on source/PTS/RGB within each fixture, retained one verified
original requiring independent semantic review and ended UNKNOWN.
Every fine catalog matched byte-for-byte and every ordered result matched
after excluding **only** the physical decoder-emission counter. No fresh claim
or proof from an empty nomination list. Two 320×192 synthetic FFV1 clocks:
17 frames at 5 fps, or the same 17 at 2/7 fps across two windows.

| Case | Logical support / dimension-windows | EW emitted stock → leased | Complete wall seconds | Process-tree CPU seconds |
|---|---:|---:|---:|---:|
| Four ROI calls, 4 MiB, pair 1 | 68 / 12 | 68 → 17 | 5.512 → 4.352 | 6.189 → 4.957 |
| Same, reversed order | 68 / 12 | 68 → 17 | 5.542 → 5.263 | 6.367 → 5.946 |
| One ROI call, 4 MiB | 17 / 3 | 17 → 17 | 3.162 → 3.539 | 3.732 → 4.112 |
| Four ROI calls, 1 byte | 68 / 12 | 68 → 68 | 5.317 leased | 6.051 leased |
| Two windows, 4 MiB | 43 / 15 | 43 → 17 | 4.368 → 4.164 | 4.931 → 4.741 |
| Two windows, 1,658,880 B | 43 / 15 | 43 → 34 | 4.368 → 3.985 | 4.931 → 4.567 |

Two-window rows share one stock reference. At the smaller cap the first
nine-frame window was pinned during a mixed call, causing one bypass and later
two evictions. Fewer emissions did not guarantee lower time. Full retained
payload peaked at 3,133,440 bytes. Repeat sampled RSS peaks: stock 168.9/165.9
MiB vs leased 161.9/161.6 MiB. No memory or universal latency conclusion.
The inherited Q5 meter samples summed tree RSS (can double-count shared pages
or miss short peaks), child CPU and process observations; see `results.json`.
Emission counts are returned EW analysis planes, not compressed frames
internally decoded, disk reads or all MCP work.

**Counter-cost:** the conservative extra guard checks hash the source four
times per nonempty ROI call (30,904,336 extra logical bytes over four calls
on the first clip). Baseline checks remain in both arms. A single-call loss,
little support overlap, or large sources can erase benefits. Do not default
enable. Next test a trusted immutable source snapshot with revocation at every
consumer and unchanged source verification; measure total bytes and complete
requests before extrapolating. A preliminary large-gap VFR fixture did not
complete stock grid discovery and is not counted; these results are CFR only.

## Reproduce

Use the Q6 clean Git tree and its pinned host dependencies, FFmpeg/ffprobe,
Node, Python, NumPy, OpenCV, Pillow and psutil. Set Q5_EW to an unmodified
EvidenWeft Git checkout at `323df669bb806984e18c25b3a75756504d646491`.
Versions are in results.json. From this directory with assertions enabled:

```sh
export Q5_EW=/absolute/path/to/EvidenWeft
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
python -m unittest -v test_leases
python bench.py > rerun.json
```

Five tests passed: key/immutability and pinning, mixed fine fallback, identical
bytes at replaced inode, failure after native return plus retry and fresh owner,
and in-flight cancellation/revocation before handoff. Host fault controls are
not counted as end-to-end performance runs. No model assets, downloads or ASR.
