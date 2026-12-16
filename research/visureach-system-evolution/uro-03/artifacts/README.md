# URO-03 / A–B · Live intermediate leases

**Research only, conditional; QCSF-6 remains PARTIAL.** Pinned parent
`960f806af62e8410dd8e60a48c29f384caa1001d`. All media in this directory's
experiments were generated controls. No QA score, no learned policy trial.
Code extends the URO-01 traversal/model and URO-02 ROI/strict-batch experiments;
the only external inputs are the pinned checkouts, environment and optional
local CLIP assets. Saved results are not runtime inputs.

## What can survive a call?

* `Identity` is an immutable description of the ordered input and recipe.
  `CacheKey` pairs that identity with an explicit reuse/schema domain.
  `Scope` is a separate task, grant label and source binding; a cache hit
  is never permission. Adapters, not untrusted callers, define the semantics
  of each kind and validate their inputs. No bool/int, float/PTS, missing/zero
  equivalence, nearest lookup or anonymous cross-job sharing.
* A `Store` belongs to one trusted serialized owner. One producer publishes
  nonempty immutable bytes only after success. The consumer checks its live
  authorization before admission and the adapter checks before handoff.
  Duplicate keys with differing bytes flush and fail. Leases pin LRU entries;
  oversized or pinned-out inserts bypass retention, not computation.
  Creation and expiry use a monotonic clock. Default five minutes is a
  nonrenewing admission TTL checked lazily; already-pinned readers finish
  or fail the handoff guard. Invalidated pins drain on last release.
  Closing permanently denies use. No secure erasure of prior disclosures.
* Caps apply separately to retained bytes and logical metadata (default 64 MiB
  per store, not a Python heap estimate). Ordered supports and recipes are
  charged, even if another object already references them. Retain at most
  256 event records by default, dropping excess or overlong labels with a
  counter. Native EW staging, a copy during publication, Q6/EW's own caches,
  provider history, temporary files, model RAM, process-tree RSS and caller
  references are **not** covered by the store limits.
* `ReuseCheckpoint` intercepts ONLY the pinned serial discovery paths.
  Check SHA-256 and immutable source stamp before and after each affected
  call, with sticky cancellation/revocation and failure cleanup. Match
  stream 0, no rotation, exact time base and integer PTS/ordinal sequence,
  ffprobe codec/color metadata, dimensions, output dtype, noautorotate,
  pixel format, selection and conversion chain, EW pin, decoder binary stamp
  and FFmpeg version digest. Missing color metadata stays absent; no inferred
  conversion. Trust a fixed binary/library environment during a task.
  No concurrent EW users in this process: the instrumentation temporarily
  binds EW module functions under the Q6 external lock, restoring on exit.
  No cross-host credentials or disk cache import. Scope is whole:stream0:v1.
* DACF and global relations call the same EW full BGR reader. Whichever
  runs first can produce a complete immutable BGR set; the second must
  still compute its **own** gray transform, edges, comparisons and judgments.
  The lease must span the entire support or global reuse is bypassed.
  Neither a scoped relation API nor a sparse subset stands in for global E.
  The legacy index retains its distinct FFmpeg→RGB→PNG route. No assumption
  that its BGR or grayscale equals EW's native global path.
* ROI requests borrow **whole original 30 s windows** of EW RGB24, keyed by
  exact ordered support. A request crossing a boundary borrows only the
  matching complete parts. ROI and requested bounds affect the downstream
  local measurements, never these pre-crop bytes. Each call still executes
  all D1–D3 dimension-windows, guard/crop and ranking, and writes a new
  catalog. Empty ranges and time-only legacy full-index projection remain
  unchanged; this does not resolve the modern temporal-demand blocker.
* Model and native clock stores use separate typed implementations of
  this same contract. No raster lease can be used as a measured result,
  a nomination, a proof, a substitute for native delivery or independent
  re-decode. No authorized path skipped verification to obtain a hit.

## End-to-end controls

`results.json`: 12 fresh Q6 workers. Grid discovery → MCP original → full
D1–D6 → DACF → local ROI → relations → three more ROI calls → disclose the
original → UNKNOWN. Reverse swaps DACF/relations. Single uses just grid,
original, one ROI and disclosure. Two synthetic 320×192 FFV1 source clocks:
17 frames at 5 fps (positive 28 E records) or the same frames at 2/7 fps
across 30 s boundary (zero E, not a negative semantic conclusion).
Every worker checked one MCP original against an independent FFmpeg RGB
oracle, including exact stream/ordinal/PTS. Compared canonical complete
algorithm replies and all permitted EW catalog/measurement/route artifacts:
replace temporary roots, ignore elapsed seconds and only the ROI physical
emission count. Global EW relation receipt's historical
`raster_emitted_by_decoder` counts consumer input under its unscoped path;
see separate physical instrumentation, not this field, for decoder work.

| Prescribed calls | Analysis outputs stock→lease | Wall s | CPU s | Sampled tree MiB |
|---|---:|---:|---:|---:|
| Mixed, 8 MiB |119→51|8.482→7.660|9.649→8.667|191.3→179.2|
| Mixed, opposite arm order |119→51|8.393→7.798|9.267→8.762|179.4→180.9|
| Mixed, tight 3,133,440 B |119→85|8.393→9.307|9.267→9.083|179.4→185.6|
| Two windows, 8 MiB |94→51|9.259→8.407|8.880→7.178|194.7→193.9|
| Two windows, tight |94→77|9.259→8.730|8.880→8.313|194.7→194.5|
| Reversed algorithms, 8 MiB |119→51|13.418→13.745|10.433→9.481|221.6→175.4|
| Only one ROI, 8 MiB |17→17|4.876→5.484|4.101→4.465|171.8→164.5|

Tight rows reuse the adjacent stock reference; not independent pairs.
Mixed keeps 17 index + 34 global + 68 ROI supports and 12 ROI dimension-windows;
4/6 store lookups hit, 6,266,880 B retained peak. Tight mixed evicts 3 times,
loses the global hit and a subsequent ROI hit. Wide retains 43 ROI supports
and 15 dimension-windows. Twelve extra source hashes cost ~23.18 MB logical
reads per mixed task. Additional validation can lose even with fewer outputs.
Q5 parent meter includes cold process, request, proof, checks and teardown;
sampled RSS sums processes, can double-count or miss peaks. Overlapping
research on a shared machine makes timing exploratory. No throughput claim.

`decoder_audit.json`: four separate FFREPORT diagnostic executions, not
timings. Actual Python-launched EW FFmpeg **input frames decoded** were
119→51 (mixed) and 115→61 (wide), versus 119→51 and 94→51 output planes.
Selecting just the later eight ordinals still decoded all 17. No total
disk-I/O, packet, FFprobe, native MCP or model cost inferred from emissions.
The 12 initial rows and decoder diagnostics predate the extra bounded
metadata/event counters and raster attribute namespacing; same computation,
not a fresh measurement of those accounting costs. The integrated runs below
and 9 tests use the final limits.

## Combined semantic + EW + MCP

`joint.py` adds QCSF before full discovery and events after the last ROI,
same 9 addresses and two ordered texts. Compare stock EW + strict CLIP
recomputation against 8 MiB raster + 1 MiB whole-batch vector leases. Both
use the same guarded CPU model, no model residence between tasks. The
lifecycle timer records one load; adapter-local model_loads=0 because the
external lease supplied the model. Per-call semantic performance metrics
alone are removed from the semantic output comparison. Other checks as above.

| Pair | Wall s | CPU s | Sampled summed tree MiB |
|---|---:|---:|---:|
| Strict then shared |24.910→21.188|23.759→20.927|1968.7→1941.6|
| Shared then strict |23.099→18.218|26.453→18.813|1062.1→1052.8|

All 4 normalized comparisons agreed with the first strict request, including
candidate order. EW outputs 119→51, semantic image encodings 18→9 and text
encodings 4→2, but 36 field pairs, independent 28 E records and one original
receipt remained. Separate quotas: 6,266,880 B peak raster and 22,528 B
vector payload. RSS varies dramatically across pairs; no memory win claimed.

**Failure retained:** running semantic discovery first without prebinding
OpenCV caused Q6 full, DACF and relations failures with “bad parameters to
zlib”. In five isolated workers, an identical synthetic PNG decoded exactly
with cv2 alone, cv2 before decord or cv2 before torch/decord. Importing
decord before cv2 with or without preceding torch yielded unreadable PNG
in each tested order (see `png_order.json`). This isolates an order-sensitive
environment issue, not the underlying ABI cause or a general rule. Import
cv2 first in both joint workers (charged); do not reorder user actions.
A clean host should verify a PNG round trip before accepting this recipe.

## All three stores in a single request

`all_layers.py` adds `seek.route.LazyCheckpoint` and its complete predeclared
clock planner to the joint worker. Both arms use exactly [0,4,8,12,16] for
the initial plan and inspect ordinal 0, PTS 0. Reference: eager native
navigation index, stock EW and strict CLIP. Trial: defer native index,
transfer the authorized planner clock, lease compatible EW analysis rasters,
and reuse exact ordered CLIP batches. The model adapter's own timestamp
probe is **not** silently replaced by the native clock. This is one extra
fresh pair for integration, not summed effects or a representative speed test.

* Wall 19.475→16.558 s, CPU 22.214→18.070 s, summed tree peak
  1966.0→1945.3 MiB. Same 17-frame planner probe and clock hash in both;
  one 3,681-byte clock hit replaced the extra native probe, native navigation
  index starts 1→0. The independent EW index still ran in both.
* EW output planes 119→51 and CLIP encodings 18→9 images, 4→2 texts.
  Both 36 field pairs, 28 E records, 12 ROI dimension-windows and all
  ordered normalized outputs/measurements agreed. Each worker loaded its
  model once, closed the model and released all leases on exit.
* Native delivery and independent re-decode **both** ran in both arms.
  Their summed actual decoder frames were 6→8 (buffering can vary), not a
  saving. Native PNG, attachment and raw RGB hashes matched their respective
  counterparts across arms. Raw journal metadata is not byte-identical:
  `in_catalog` is true for the built index and null for the deferred index.
  Unknown index membership is not rejection or an absence claim.

## Reproduce

Use the QCSF-6 dependency lock, FFmpeg 7.1.6, Node and an unmodified
EvidenWeft checkout at `323df669bb806984e18c25b3a75756504d646491`.
Keep sibling `runtime` and `seek` directories. Run from this folder:

```sh
export Q5_EW=/absolute/path/to/EvidenWeft Q5_WEIGHTS=/absolute/path/to/locked/clip
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2 OMP_NUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
python verify.py                                # archived receipt consistency only
python -m unittest -v test_contract             # 5 contract + 4 live EW controls
python bench.py --suite > rerun.json
python decoder_audit.py > replay-decode.json
python png_order.py > replay-order.json
python joint.py --suite > replay-joint.json
python all_layers.py --suite > replay-all.json
```

Nine tests include overlapping pins, TTL, retire/drain, authorization,
same key with differing bytes, eviction, metadata/event caps, source
replacement, retry after native failure, revocation/cancel during native
handoff and the legacy time projection. Cancellation is cooperative, not
mid-kernel preemption. Metadata caps trade admission for safety: a complete
request still runs without retaining an oversize artifact. Native staging
is not globally bounded. Next: stable memory-pressure controls and broader
real, authorized long traces; do not extrapolate these short controls.
