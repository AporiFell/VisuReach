# Video tools

[Setup](SETUP.md) · [中文配置指南](SETUP_zh.md) · [Evidence and coverage](DETAIL.md) · [Configuration](INTEGRATION.md) · [Media](MEDIA.md) · [0.6 reference](V060.md)

## Tool availability

The available tools depend on the plugin version, active settings and host. With dynamic registration, the host exposes core tools first. The agent can discover additional capabilities through `observer_guide`. Static registration exposes the available set at startup.

## Frame selection

`video_open` binds a video to the current session. `observation_goal` records the question being investigated. Search intervals use seconds. Exact frame requests use identifiers or integer presentation timestamps from the same source. `source_resample` retrieves additional original frames within a selected interval.

## Tool index

| Tool | Purpose | Returns images |
|---|---|---|
| `video_open` | Open a local video or an authorized URL. Analysis runs on demand. | no |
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
| `frame_ocr` / `video_text_search` | Read text from a frame or search timed dialogue. Auto mode tries subtitles before local speech recognition. | no |
| `observation_record` / `claim_verify` | Append a finding or revision and validate cited images by fresh original-video decode. | no |
| `evidence_crop` | Produce a labelled crop/zoom derived from a previously delivered original. | derived only |
| `requirement_query` / `requirement_expand` | *(IC-01, optional)* Query structured PrediLoom observation requirements across attributes (including info-need attributes) & dynamic evidence weights (`progressive` or `full`). | no |
| `evidence_views` | *(IC-01)* Read-only multi-view projection (`time`, `dimension`, `temporal_ranges`, `spatial`, `common_root`, `endpoints`, `evolution_orders`, `combined`, `all`) plus optional CR-05 `strategy` (`cr05_*`). | no |
| `reference_sample` | *(IC-01, optional CR-07)* Select peak positive change centers and nearby non-positive before/after reference PTS with documented basis, parameters, and limits. | no |
| `context_resample` | *(IC-01)* Sparse/cross-dimension resampling anchored to an observation context via `previous_result_ref` while keeping fallback state. | no |
| `amr_query` / `amr_refine` | *(IC-01)* Query session-isolated Stage 18 AMR hierarchy, run temporal/spatial/nested child measurements (`visual_compare`/`compare_object_views`), persist in SQLite WAL (with memory fallback), and join via `evidence_routes(amr_node_id)`. | no |
| `amr_scope` | *(IC-01)* Attach an AMR scope node over `[lo_pts, hi_pts]` & optional `roi`, optionally attach `experimental` DACF gap advice, and optionally execute child refinement. | no |

## Optional tools

- For OCR, use `tesseractPath` or Tesseract on PATH. Windows OCR is another option.
- For local semantic search, point `semanticAssets` to the directory containing `assets/text.onnx`, `assets/vision.onnx` and `assets/tokenizer.json`. Use `semanticPythonPaths` for an external ONNX Runtime installation.
