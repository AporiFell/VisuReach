# Video tools

[Setup](SETUP.md) · [中文配置指南](SETUP_zh.md) · [Evidence and coverage](DETAIL.md)

In a DSH conversation, describe what to check in plain language. For a client integration, these are example tool calls. Replace the path and times with values from your session.

```javascript
video_open({path: "D:/videos/demo.mp4"})
observation_goal({goal: "Read the message after the Save click"})
catalog_search({start: 0, end: 5})
source_resample({start: 1, end: 3, count: 3, reason: "Check the message before it disappears"})
```

The first three calls return metadata. The last requests original frames. For an exact frame, pass an integer `pts` value from the current source or a returned frame ID to `delivery_request`. Search intervals use seconds.

## Tool index

The active tool list depends on your version and settings. Use `observer_guide` for available tools and schemas.

| Tool | Purpose | Returns images |
|---|---|---|
| `video_open` | Index a local video (cached by content hash) and bind it to the session. | no |
| `observation_goal` | Record the observation purpose, or read the session ledger. | no |
| `catalog_search` | Query frame identifiers, source times and nomination dimensions. | no |
| `wave_query` | Query navigation cues: rises, falls, plateaus, structure changes, unobserved gaps. | no |
| `observation_coverage` | Report scanned vs nominated vs actually watched, from delivery receipts. | no |
| `delivery_request` | Deliver a catalogued frame or any valid original PTS at native resolution. | yes |
| `source_resample` | Re-decode a chosen interval at a chosen density or sample count, using a cursor for further transport pages. | yes |
| `evidence_list` | List original evidence already delivered in this session and source. | no |
| `evidence_search` / `evidence_graph` / `change_search` | Retrieve nominations by root/region/relation, traverse actual 2D evidence edges, find candidate time brackets. | no |
| `visual_compare` | Run optional independent SIFT, color, quality, phase, local residual and photometry checks for two exact PTS. | no |
| `semantic_search` | Search catalogue regions with local CLIP when assets are configured. | no |
| `frame_ocr` / `video_text_search` | Check OCR at an exact PTS and query timed embedded subtitles or optional local ASR. | no |
| `observation_record` / `claim_verify` | Append a finding or revision and validate cited images by fresh original-video decode. | no |
| `evidence_crop` | Produce a labelled crop/zoom derived from a previously delivered original. | derived only |

## Optional tools

- For OCR, use `tesseractPath` or Tesseract on PATH. Windows OCR is another option.
- For local semantic search, point `semanticAssets` to the directory containing `assets/text.onnx`, `assets/vision.onnx` and `assets/tokenizer.json`. Use `semanticPythonPaths` for an external ONNX Runtime installation.
- For subtitles and local speech recognition see [media setup](MEDIA.md).

[Configuration and records](INTEGRATION.md) · [Advanced 0.6 examples](V060.md)
