# P10-S1 reproduction

[结果与局限](../../../docs/research/visureach-system-evolution/phase-10/results.md) · [预设判据](../../../docs/research/visureach-system-evolution/phase-10/protocol.md)

From the repository root, Linux x86_64, Python 3.12.16 (assertions on), Node 24.24.0, FFmpeg + ffprobe 7.1.6 (libx264), Pillow 13.0.0, numpy 2.5.5, opencv-python-headless 5.1.0.95. Use a fresh private directory. No API or weights. The Phase 9 helpers are imported directly. The frozen rc.5 object must be locally available (not a shallow main-only clone). EW and PL must point to clean independent checkouts at the exact SHAs below.

~~~sh
P=research/visureach-system-evolution/phase-10
python -B "$P/audit.py"    # stdlib only, read-only recomputation of projection stats
git cat-file -e 9b3a8d97fe67678a9011972bb0f298f8e5470bbf^{commit}
test "$(git -C "$EW" rev-parse HEAD)" = 323df669bb806984e18c25b3a75756504d646491
test "$(git -C "$PL" rev-parse HEAD)" = 9e212088c930bce2e02d24ef74dbc337ab0a0726
W=$(mktemp -d)
unset P10_ONLY P10_CAP
python -B "$P/run.py" main "$W/media-lab" "$W/main" "$EW" "$PL"
python -B "$P/run.py" cases "$W/media-lab" "$W/cases" "$EW" "$PL"
python -B "$P/audit.py" "$W/projection" "$W/main" "$W/cases"
~~~

A/B labels correspond to a fresh archive versus the generated p10_proto.py arm, not product releases. Timings are not expected to repeat bit-for-bit. The harness checks the pinned byte digests and clean dependency checkouts, records full private RPC traces under W, and publishes projections only. Keep W private. The offline audit checks record consistency and thresholds, **not** the deleted/transient worker bytes or original pixels; regenerate them to verify those assertions. No shared cache, daemon, installed runtime or package switch.

- records/{main,cases}.jsonl: one ordered run each line. ms, cpu, text_ms in ms; calls = [op,duration,cumulative]. wait4 rss and 30 ms process-tree aggregate in KiB, scratch_sample/srt_sample = 25 ms TMPDIR logical bytes, held = max serialized sheet bytes retained, cache = logical end bytes. Zero sample does not mean no export. starts = Node + wrapped Python/ffprobe/ffmpeg; extract counts subtitle attempts including failures; subprobes/audioprobes distinct. Each shell wrapper execs the executable except injected controls.
- ledger = [status, channel, subtitle_status, item_count, next_cursor, goal_ordinal_or_null]. failed counts rejected text calls lacking successful refs, not returned unavailable or dependency_missing values. signature follows Phase 9 (ordered requests/responses and frame+verification semantics without variable evidence IDs; revision uses two full successful response objects). citations.json maps signatures to ordered [source SHA, result_ref, track_ref or null]; no private path, raw media or task IDs. exports.json records independent successful first-track SRT exports, not the forced empty/failure wrappers.
- cases.py uses exact-source checked edits of the Phase 9 harness in memory. Generated fixture and transient arms are the only runtime input. Extra fault hooks and citation reads make diagnostics unsuitable for combining with primary timings. No comparison with the old joint prototype.
