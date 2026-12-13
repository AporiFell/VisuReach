# Reading video evidence

[Tool index](TOOLS.md) · [Settings](INTEGRATION.md) · [中文配置指南](SETUP_zh.md)

## What did the model actually see?

Opening a file gives the agent a way to navigate it. A search result points to a possible moment. To inspect that moment, ask for the original frames and their times.

| Question | What to check |
| --- | --- |
| Was a frame sent? | `evidence_list` shows delivered originals. `observation_coverage` separates delivery from scanning and candidate selection. |
| Did something happen between frames? | Ask for more frames from that interval with `source_resample`. A gap leaves the intervening action uncertain. |
| Is the text visible on screen? | Check the original or a labeled crop. Speech recognition and subtitle tracks describe separate sources. |
| Can I check a citation again? | Keep the source file, timestamp and evidence ID. `claim_verify` checks image integrity. A person or model must still interpret the image. |

## First image

With `purposeGate` enabled, record the question using `observation_goal` before requesting images. If the plugin asks why you want to watch the video, give a concrete goal such as “check whether a confirmation appeared after Save.”

## Timing and sampling

Use seconds for ranges and integer source PTS for individual frames. A PTS is a clock value belonging to a specific source. Use the value returned by the plugin. If the catalogue skips a short event, request a narrower interval directly from the source.

The default analysis rate is 5 samples per second. `sampleFps` adjusts the analysis rate, while `source_resample` requests frames for one interval. Higher sampling rates cannot add detail between recorded frames.

## How the catalogue works

`catalog_search` reports nomination dimensions from the frozen P2-24 retrieval
chain: D1 local region, D2 local state difference, D3 image relation, D4
viewpoint, D5 unknown or conflict, D6 temporal coverage. These are low-level
image measurements. A nomination is not an object identity, an event, a contact
or a cause, and an absent nomination does not mean the thing is absent from the
video.

Frames appear in the catalogue only when at least one channel nominated them.
`catalog_search` also reports sampled-but-not-nominated frames, so "the index has
no entry" stays distinguishable from "the video has nothing there".

## Privacy and storage

Local files are decoded on the host. The selected model may receive frames and text. Use `cacheDir` to choose where local indexes and session data live. Keep a copy of needed records before moving a cache or switching versions.

[Storage, verification and limits](INTEGRATION.md#source-and-stored-records)
