# URO-03 academic track

This directory carries small configs, frozen IDs and resource receipts only. The
three benchmark releases and label splits are independently pinned in
[`protocols.json`](protocols.json). Official refs:
[LongVideoBench](https://github.com/longvideobench/LongVideoBench/tree/fc3c553250cfee6853a722f9b181f1b69f478426),
[Video-MME](https://github.com/MME-Benchmarks/Video-MME/tree/06c2315b892f88578f81d73205d07cf576f292b9),
[MLVU](https://github.com/JUNJIE99/MLVU/tree/bc1a68d1efbcdb949a20a83677e1e8b4ec9f3e79).
Do not substitute another release, republish samples, or report a score for a
blocked subset. Start after lawful access, without sharing auth material.

## Freeze and evaluate independently

- Video-MME sample: all 900 source IDs and 20 archive directories were joined
  without opening questions, options, labels, or outputs for selection. Freeze
  6 short, 7 medium, 7 long, by SHA order within 128 MiB per-member cap; no
  replacement for selected but unavailable video. The cap makes this **a size-
  restricted sample**, not representative of the official 900-video evaluation.
  All three QA IDs per frozen video are in the manifest. Archive byte offsets and
  CRCs identify the published artifact; keep extracted media outside the repo.
  To reproduce the selection, use the pinned parquet and each official ZIP's
  last 65,536 bytes (store `01.zip` … `20.zip` with HTTP `Content-Range` in
  sibling `01.headers` … `20.headers`) and run `videomme_sample.py META TAILS`.
- LongVideoBench validation and MLVU Dev require authorized local copies. Both
  official publisher annotation probes returned **401 GatedRepo** in this
  environment. No sample files or scores masquerade as verified. Freeze IDs
  using the policy in the JSON only after access; preserve the blocked result.
- QA uses the authors' official evaluation code or their linked LMMs-Eval
  integration with the pinned task files. Use a compatible local video QA
  model, lock its weights, processor, prompts and decoding/frame/audio policy.
  For subset runs, adapt only dataset row selection by sealed IDs, not the
  official question format, response parser, labels or aggregation. Report
  number of exercised videos and questions and all missing/invalid responses.
  The Video-MME project describes its first-party scorer in the README; the
  documented direct script URL returned 404 at the pinned release, so the
  authors' linked LMMs-Eval tasks above are the configured path (not run here).
- Output a separate provenance ledger keyed by claim/question and video
  revision. A QA grade and an evidence review are different outputs. Accept
  original frame, exact interval, subtitle cue, existing ASR cue, audio range
  or multiple modalities; record stream/track, rational timebase, address or
  interval and retrieval/verification method. Record human or independent review
  of whether the content actually supports the claim; `unreviewed` and
  `unknown` are allowed. Do not confuse a checksum match, cache hit, locator
  result or correct option letter with evidence of a claim. Do not replace the
  official score with this review.

## Paired resource run (not a QA score)

Use exact untouched Q6 commit as `BASELINE_REPO`, FFmpeg plus Python 3.12,
`pyarrow==21.0.0`, `numpy==2.2.4`, `psutil==7.0.0`.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python resource_pair.py \
  --repo BASELINE_REPO --media VIDEO_DIR --annotations METADATA_PARQUET \
  --out resource_replay.json
```

The actual Q6 program runs two predeclared delta requests with identical
support and approved clip bytes, either keeping its stock task-private clock/RGB
cache or discarding it between calls. The first real question per video is the
request intent; the trace intentionally does not use it for frame selection or
answering. No observation or model inference is triggered here. Each arm
re-enumerates the entire media time map at least once, while actual delta work
is sparse and limited to early fixed ordinals. Long-video real native seek
and full-measurement parity are separate experiment lanes. Counts for
`frames_walked` are preselect filter frames, not an internal codec-work total.
Timing is one pair per source, reverse arm order by sample index and no OS
page-cache reset. The resource process uses 15 ms sampled tree RSS, not PSS or
a hard maximum. The receipt normalizes away counters before comparing outputs.

## Separate scoped experiment on actual benchmark clips

`window_pairs.py --media VIDEO_DIR --out window_replay.json` applies the
URO-03 typed store to two exact early contiguous windows. The same 26 logical
frame slots are always processed, with only five coincident raster outputs
eligible for reuse. This micro-trajectory deliberately decodes from the
start for each nonempty miss group, so it **does not** skip GOP forward work
just by reusing a plane. Native RGB plus ordinal/PTS hashes are compared over
all slots. Frames are not published, and the loop does not issue a new
observation, verify a semantic claim or answer a question. This stage runs
on intact source files independently of the much slower true Q6 full-clock
calibration; the latter may have fewer recorded pairs.

For authorized LongVideoBench/MLVU releases, use `cohort.py` with the
corresponding release's annotation file/directory, a `--local-revision` pin
and optionally `--exclude` containing IDs used in development. The planner
does not validate permission or media itself; do so before any replay, and
check for byte-identical duplicate sources across official IDs. If an
MLVU subset does not represent all seven official multiple-choice tasks,
do not present its official aggregate as a comparable full M-Avg; report
coverage and the tested per-task counts alongside any subset metric.
