# Demand-driven relationship execution

Independent research branch based on URO-07. [Results](RESULTS.md) · [contract and computation](closure.py) · [differential](compare.py) · [evidence controls](evidence.py). QCSF-6 stays PARTIAL. This experiment changes requested work. It supplies no full-request acceleration number.

## Reproduce

Use the Linux environment and exact dependency versions from [URO-07](../uro-07/README.md). Work in this directory with Python 3.12, FFmpeg, ffprobe and Node. Use the checkout's own video_observer_offline060, never main. Use a fresh disk-backed private directory outside Git, and run serially.

```bash
set -eu
umask 077
export P=/absolute/private/demand
export Q5_EW=/absolute/clean/EvidenWeft
mkdir -p "$P/tmp"
export TMPDIR="$P/tmp"
source env.sh
test "$(git -C "$Q5_EW" rev-parse HEAD)" = 323df669bb806984e18c25b3a75756504d646491
git merge-base --is-ancestor 53f754f691e735539892298868434145252441d1 HEAD
python -B review_b.py
python -B -c 'import os; from bursts import Path,render; render(Path(os.environ["P"])/"control.mkv",180)'
taskset -c 1,2 python -B tests.py -v
taskset -c 1,2 python -B compare.py "$P" > "$P/trajectory.jsonl"
taskset -c 1,2 python -B evidence.py "$P" > "$P/proof.jsonl"
```

The fixture is the existing U4 deterministic control. No benchmark items, video files, originals, or proof objects are distributed. review_b.py checks the published summaries. The other commands run the live pinned algorithms and MCP control locally. Evidence hashes cover independent verification receipts, never the underlying bytes in the public report.

## Query and dependency contract

Only a trusted caller may instantiate a Grant after authorizing one immutable source and one task. A Grant is a binding check inside the research process, not an authentication service. One synchronous, process-private Task, one unrotated stream zero, exact digest, clock and time base. Query bounds are inclusive integer source PTS inside the first and last source PTS. Reversed, fractional, boolean and out-of-range bounds are errors. The sole supported scope is the entire image plane, without object identity. An unbound object or unsupported observation returns UNKNOWN. Revisions and recipes outside the pinned scale configuration invalidate the task.

Requests select ordered measurements for R0, R1, R3, R4 or E. The independently predeclared [projection](../uro-07/demand.py) returns ordered root, PTS, indices and requested measurements for intersecting roots, restricting R0 to near. E returns the pane, chain type and full record, including paths, in native order. Overlap means first PTS ≤ upper and last PTS ≥ lower. Results do not include unrelated panes, global counters, global route navigation, object identity or raw evidence. NOT_COMPUTED describes unrequested coverage, NOT_OBSERVED describes absence of an independent visual observation, NOT_FOUND covers zero measured hits within the executed support only. A nonempty root list may carry zero hits. UNKNOWN covers semantic ambiguity. Candidate IDs are addresses, never evidence.

### Why the E subset is sufficient under this pin

The scale planner produces a directed acyclic graph on an increasing clock. Near and long modes with the same endpoints coalesce, exactly as in the native loop. Native build_evolution only tests consecutive witnessed pairs sharing a precise endpoint. It emits all compatible two-edge links, and at most the first successful third for each compatible prefix. It has no mutable global competition across prefixes.

1. Enumerate every possible two-edge path with start at or before the upper bound. Keep its two edges when its end reaches the lower bound.
2. If any third can reach the lower bound, keep the prefix and **every** third from that endpoint, including earlier alternatives ending before the lower bound. A previously successful, invisible third can otherwise be lost and allow a false positive. The control in tests.py demonstrates that failure.
3. For every retained edge compute R3 and R4 jointly in that order. Track every intervening raster, including those outside the request. Keep rejected and competing witnesses. On every query rebuild the join from the sorted union of old and new observations in native order. Never append a later-discovered history after the old suffix.
4. Every intersecting native chain now has all its inputs. Conversely any intersecting two-edge output uses the same local tests. For any intersecting three-edge output all its earlier third candidates were also considered, so the first winner cannot change. Project only after the join. The proof concerns ordered measurements, not global join attempts or totals.

A non-forward or cross-native-window planner edge forces full execution and projection. An unreviewed executable or invalid identity fails closed. The local argument also requires unchanged per-root computation, deterministic operators and equal endpoint rasters. These are tested on the fixture only. No scoped call enters the URO paged adapter.

### Reuse and limits

The state key includes the task and grant epoch, exact source clock, revisions, recipe, OpenCV build and bindings, channel, scope, requested observation type and ordered root. E retains combined per-root observations including failed witnesses. Other channels retain the requested root measurement. State is verified by SHA on each read. Width expansion can reuse an old measurement because bounds select roots and do not change the pinned per-root operators. Reuse never crosses channels. State entries are committed only after successful completion. Each carries its origin round. Source bytes are rehashed on each request. There is a 128 MiB serialized payload limit, excluding interpreter overhead and working arrays. A failed expansion cannot publish a partial answer. Cooperative cancellation clears all entries and requires a new Task. No durable database or paging is introduced.
