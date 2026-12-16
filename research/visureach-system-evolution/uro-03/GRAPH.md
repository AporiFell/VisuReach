# URO-03 calculation dependencies and separate evidence path

```mermaid
flowchart TD
  S[Local source revision + stream + rational clock] --> G[Trusted per-task grant and source revalidation]
  G --> C[Complete enumerated PTS map]
  C --> P[Explicit address / temporal support planning]
  P --> Q[Lazy exact native delivery or on-demand navigation]
  C -. "exact same ffprobe schema and full support" .-> Q
  Q --> H[Verify seek output PTS and origin; fall back to native scan]
  H --> J[Journaled original or other traceable observation]
  J --> V[Independent original re-decode / modality verification]
  V --> U[Evidence review: does the content support the claim?]
  P --> D[Decode full or requested windows per original recipe]
  D --> B[Bounded immutable raster leases]
  B --> F[Measure DACF / relations on all required frames]
  B --> R[Native ROI measurement on each full local support]
  D --> X[VisuReach visual index / EvidenWeft full index: separate recipe]
  D --> A[Authorized analysis-only RGB inputs]
  A --> M[Ordered preprocessing + model/processor/dtype recipe]
  M --> K[Exact ordered text/image batch artifact or strict recompute]
  K --> N[Semantic candidate/rank output]
  F --> N
  R --> N
  X --> N
  N -. "proposal only; optional request for observation" .-> Q
  G --> T[Task-local scheduler / finite process and model leases]
  T -. "admission, eviction, drain; not evidence" .-> B
  T -. "bounded residency and request reset" .-> M
```

Raw input reads, packet/decode work, returned raster, visual encoding, temporal
measurements and verified evidence are different costs or outputs. A cache hit
is not a new observation. A full-support algorithm cannot consume a sparse
raster lease. Raster compatibility (including color path) is checked
independently of coverage. The file hash guards are deliberately retained and
can reread the source even when decoding and probing are avoided. The original
decoders and proof re-decode remain independent of the EW or CLIP leases.
Subtitle/audio/ASR receipts can be evidence when independently traceable and
reviewed; none of the resource changes forces their use or implements ASR.

The experiments share one identity/admission contract, not one global payload
or scheduling policy. Native clock handoff, EW rasters and model batches use
different keys, consumer whitelists, and bounded stores. Don't share source
credentials, mutable processors, algorithm judgments or cross-version native
outputs. Terminal failure/revocation retires access; bytes already handed to
trusted code are not magically revoked and publication rechecks ownership.
Neither byte accounting nor scheduler memory credits measure hard RSS.
