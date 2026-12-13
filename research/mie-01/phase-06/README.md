# MIE-01 phase 6 · local replication

Read PLAN.md before running. Only synthetic development data. No installer hooks, inference, provider account or external media. Use a clean Linux environment matching the inventory. Start here with this directory as cwd. The harness uses Python 3.12.14 with Pillow and psutil. Set PRODUCT_PY to an absolute Python executable in a separate environment matching the product inventory. Set EW to a local EvidenWeft repository containing the pinned commit and TGZ to the archived package. To retrieve just the public software archive if absent, use a new output location.

```sh
work=$(mktemp -d)
TGZ="$work/rc5.tgz"
curl -q --fail --silent --show-error https://registry.npmjs.org/dsh-visureach/-/dsh-visureach-0.7.0-rc.5.tgz -o "$TGZ"
```

Keep Node, FFmpeg and ffprobe from lock.json on PATH, including /usr/bin/ffmpeg. Run with assertions enabled. If using a previously saved TGZ, create a new work directory and keep TGZ pointing to that file.

```sh
python3 -B fixture.py "$work/check" "$TGZ" "$EW" > "$work/lock.json"
cmp lock.json "$work/lock.json"
python3 -B controls.py "$TGZ" "$EW" "$PRODUCT_PY" > "$work/controls.json"
cmp controls.json "$work/controls.json"
python3 -B run.py "$TGZ" "$EW" "$PRODUCT_PY" > "$work/primary.jsonl"
python3 -B run.py --mid "$TGZ" "$EW" "$PRODUCT_PY" > "$work/pressure.jsonl"
python3 -B analyze.py "$work/primary.jsonl" "$work/pressure.jsonl" > "$work/summary.json"
python3 -B analyze.py > "$work/archive-summary.json"
cmp summary.json "$work/archive-summary.json"
```

Only locks, controls and reanalysis of the original receipts are expected to compare exactly. Timings, process samples, session references, block allocation and ordering of simultaneous touches can change. A different binary hash stops the exact run. A new environment needs a separately labelled lock and results. Do not erase failed runs. Reanalysis refuses to score an incomplete or failed matrix.

## Inventory and permissions

- Synthetic pattern and subtitle literals generated in fixture.py for this test, two generated sine tones, no external media, speech or font. Regenerate locally. Only digests, short synthetic text, timings and reduced evidence receipts are archived. No generated container, source pixels, installed package or weights committed.
- lock.json pins the raw npm 0.7.0-rc.5 SHA-256, SHA-512 SRI, file count, manifest identity, entry SHA, media, references and executable SHA-256. Package license Apache-2.0. Verify before extraction. The documented unpacked package entry is run unmodified using node, not a git checkout or global install. This does not validate a DSH installation or build lineage.
- EvidenWeft 323df669bb806984e18c25b3a75756504d646491 (project metadata 0.7.0rc3, Apache-2.0), read via git archive. Runtime tree 13d7322e78955167b9862449929d0f3bd7998474, p1 58c545b0e767e1126b059313c58158bdead29599, p224_research 0594a181ea28d62e423b6912880b47d896e86608, vendor 4abe7b92ca4b309cddf1a182a8b069004c1c2be5. No checkout changes. Source distribution layout exposed via evidenweftPath.
- Debian 13 x86_64, Intel Xeon Platinum 8573C reported, cgroup quota 200000/100000 CPU and 8589934592 B RAM. CPU only. Node v24.22.3 (MIT project), FFmpeg and ffprobe 7.1.5-0+deb13u1 (this build reports GPL-2.0-or-later), Python 3.12.14 (PSF), psutil 7.2.2 (BSD-3-Clause), Pillow 13.0.0 (MIT-CMU). Product interpreter has NumPy 2.5.5 (BSD-3-Clause project), opencv-python-headless 5.0.0.93 (MIT packaging, Apache-2.0 OpenCV core) and Pillow 13.0.0. Licenses describe upstream projects, not a redistribution review of transitive binaries. No redistributions or new dependency installations.
- No approved ASR/LID weights, tokenizer and license combination was locked. No inference or language scores. Never supply credentials or a user media path. Use only this generated fixture and the given inputs.

## Receipts

Each JSONL line is one fresh process sequence. Cold includes process startup. Rows report checked cue arrival and complete delivery from the same start in ns. The product has four rows. The adapter adds parser and context rows and a separate batch of two concurrent subscribers. For the pair, only aggregate completion is measured. The timer includes the stdio client decoding, assertions and reference checks. Per-process resource totals include the pair, unlike sequence_ns. The worker serializes each node under one mutex in every arm, including bypass. D probes packets, S extracts SRT, U parses it and K extracts RGB with a PTS filter. K emits the target only after processing its requested context. The warm worker has no model.

For exact script history use commit 695b4d22626ed2c5fcbf7f5ea8faeac5d74dbd1a for the primary. The current runner adds --mid and the 65536 B option. It uses the same primary operations. The supplementary run has its own bypass. SHA-256 digests of serialized cache values remain in the in-memory LRU. Every successful read checks the full file, key and body. The tool rehashes the entire source before and after each issued request. Logical capacity excludes that source, concurrent output buffers, index RAM and filesystem overhead. No durable cache is opened across process lifetimes.
