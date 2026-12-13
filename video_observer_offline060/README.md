# VisuReach

<img align="right" src="https://raw.githubusercontent.com/AporiFell/dsh-visureach/4235f7a64bd31874c304d3837f901426e9cb99f7/assets/brand/logo.svg" width="96" alt="VisuReach" />

### 通过 npm 或 GitHub 安装

1. 打开 DSH，进入 **插件 → 添加插件**。
2. 输入包名 `dsh-visureach`（或填入仓库地址 <https://github.com/AporiFell/dsh-visureach>），点击 **安装**。
3. 安装完成后点击 **立即启用**。

要使用最新候选版，请选择 npm 包名。仓库地址默认指向稳定分支。候选版需要在插件配置中将 `evidenweftPath` 指向包含 `evidenweft_runtime` 的 [EvidenWeft 目录](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491)。如需需求检索，将 `prediloomPath` 指向 [PrediLoom 目录](https://github.com/AporiFell/PrediLoom/tree/9e212088c930bce2e02d24ef74dbc337ab0a0726)。

### Install via npm or GitHub

1. Open DSH and go to **Plugins → Add plugin**.
2. Enter the npm package name `dsh-visureach` or the repository URL <https://github.com/AporiFell/dsh-visureach>, then click **Install**.
3. Once installation finishes, click **Enable now**.

Use npm for the latest candidate. The repository defaults to the stable branch. For the candidate, set `evidenweftPath` to the [EvidenWeft directory](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491) containing `evidenweft_runtime`. For optional requirement retrieval, set `prediloomPath` to the [PrediLoom directory](https://github.com/AporiFell/PrediLoom/tree/9e212088c930bce2e02d24ef74dbc337ab0a0726).

A DeepSeek Harness bundle for offline observation of a local video. A session may
switch videos. Each video has separate source evidence and task history.

### 下载视频与听取对白（npm 0.7.0-rc.5）

在 DSH 中试试「下载这个链接的视频，告诉我前一分钟讲了什么，并列出每段对白的时间」。已有本地文件时直接给出路径。

- **下载**　在插件使用的 Python 环境运行 `python -m pip install -U yt-dlp`，或将 `ytDlpPath` 设为可执行文件的绝对路径。调用 `video_open({path: "https://…"})` 下载单个视频并打开。文件保存在 `downloadDir`（默认缓存下的 `downloads`），返回 `downloaded_path`。再次打开这个路径可避免重复下载。可设置 `subtitleLanguages` 为 `zh.*,en`，尝试嵌入平台提供的字幕。
- **需要登录的视频**　仅下载有权访问和保存的内容。将目标网站的登录 Cookie 导出为 Netscape 格式，在本机插件配置里把 `cookiesFile` 设为该文件的绝对路径，再明确要求本次使用登录状态（`use_cookies: true`）。默认匿名。不要把 Cookie 内容发给模型或提交到仓库。遇到 B 站 HTTP 567 时请检查登录有效期、访问权限和站点限制。
- **听对白**　`video_text_search({channel: "auto", start: 0, end: 60})` 优先读取该段第一条内嵌文本字幕，无可用字幕时转写第一条音轨。用 `asr` 强制听音频，或用 `subtitle` 只读字幕。时间单位为秒，返回原文、时间范围和来源。语音时间是估计值。
- **本地语音识别**　确认 `ffmpeg -filters` 列出 `whisper`。下载 [whisper.cpp 多语言 GGML 模型](https://huggingface.co/ggerganov/whisper.cpp/tree/main)（如 `ggml-base.bin`），将 `whisperModel` 设为绝对路径，`whisperLanguage` 可选 `auto`、`zh` 或 `en`。保存并重载插件。音频在本机处理。只读字幕无需模型。

DSH 可用 `allowDownloads: false` 禁止下载。独立 MCP 默认禁止下载，需显式设置 `allowDownloads: true`，并将 `downloadDir` 设为授权目录下已存在的文件夹。仅向可信客户端开放网络下载。

### Download video and transcribe speech (npm 0.7.0-rc.5)

Ask DSH to download a video link and summarize the first minute with timestamps. Local paths still work.

- **Download** Install `python -m pip install -U yt-dlp` in the plugin’s Python environment or set `ytDlpPath` to an absolute executable path. Use `video_open({path: "https://…"})` for one authorized video. Reopen the returned `downloaded_path` to avoid another download. Files stay in `downloadDir` (default `downloads` under the cache). Set `subtitleLanguages` to `zh.*,en` to request embedded site subtitles.
- **Sign-in** Export only the target site’s cookies in Netscape format. Set `cookiesFile` to the absolute local path and explicitly authorize `use_cookies: true` per download. Never paste cookies into chat or commit them. Check account access and expiry if Bilibili returns HTTP 567.
- **Listen** Use `video_text_search({channel: "auto", start: 0, end: 60})` to read the first embedded subtitle track and fall back to local speech recognition if the interval lacks text. Choose `asr` for the first audio track or `subtitle` for subtitles only. Results include the source and timestamps in seconds. Speech timing is approximate.
- **Local ASR** Check that `ffmpeg -filters` lists `whisper`. Set `whisperModel` to the absolute path of a [multilingual GGML model](https://huggingface.co/ggerganov/whisper.cpp/tree/main) such as `ggml-base.bin`. Set `whisperLanguage` to `auto`, `en` or `zh` and reload. Subtitles work without a model.

Set `allowDownloads: false` to disable downloads in DSH. Standalone MCP requires explicit `allowDownloads: true` and an existing `downloadDir` under an authorized source root. Enable network access only for trusted clients.

## What it does

One video is indexed once into a keyframe catalogue. The Agent then queries
candidate frames as metadata, reads the real original frames at native
resolution, and re-decodes the source video for intervals the index covers too
sparsely. A cited original can be traced to the source SHA-256, PTS, image SHA-256
and tool receipt. Semantic support for a claim can be checked from those images.

## Tools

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
| `requirement_query` / `requirement_expand` | *(IC-01, optional)* Query structured PrediLoom observation requirements across attributes (including info-need attributes) & dynamic evidence weights (`progressive` or `full`). | no |
| `evidence_views` | *(IC-01)* Read-only multi-view projection (`time`, `dimension`, `temporal_ranges`, `spatial`, `common_root`, `endpoints`, `evolution_orders`, `combined`, `all`) plus optional CR-05 `strategy` (`cr05_*`). | no |
| `reference_sample` | *(IC-01, optional CR-07)* Select peak positive change centers and nearby non-positive before/after reference PTS with documented basis, parameters, and limits. | no |
| `context_resample` | *(IC-01)* Sparse/cross-dimension resampling anchored to an observation context via `previous_result_ref` while keeping fallback state. | no |
| `amr_query` / `amr_refine` | *(IC-01)* Query session-isolated Stage 18 AMR hierarchy, run temporal/spatial/nested child measurements (`visual_compare`/`compare_object_views`), persist in SQLite WAL (with memory fallback), and join via `evidence_routes(amr_node_id)`. | no |
| `amr_scope` | *(IC-01)* Attach an AMR scope node over `[lo_pts, hi_pts]` & optional `roi`, optionally attach `experimental` DACF gap advice, and optionally execute child refinement. | no |

The first image of a session requires a recorded purpose; both image tools
refuse until `observation_goal` has been set. When loaded via `./ic01` (`ic01_plugin.js`) or `mcp_stdio.js`, `ic01: true` and `frameLimit: 0` are active by default, `PrediLoom` requirement forms remain completely optional, Condition B exposes `40` tools and Condition C exposes `42` tools (differing only by `requirement_query` and `requirement_expand`), and `disclosureMode: "dynamic"` starts with `11` core tools and falls back cleanly to static `42`-tool registration whenever `ScopedLayers` is unavailable.

The ISI integrated candidate defaults to `isi02FeatureStorage: "zlib"` and
`isi02LazyTriggerRasters: true`. It requires the matching integrated EvidenWeft
runtime; the frozen CP03 runtime does not support the feature-cache parameter.
These settings affect requested computations only: opening a video still does
not run visual analysis or automatically attach images. Diagnostic callers can
explicitly set `isi02FeatureStorage: "off"` or `isi02LazyTriggerRasters: false`.

Install from this directory (or an `npm pack` `.tgz` bundle) with **Plugins** > **Add plugin**, or through `plugin_manager` `install_bundle`. Ensure `evidenweft_runtime` and `prediloom` are installed in the Python environment or reachable via `EVIDENWEFT_PATH` / `PREDILOOM_PATH` (or sibling checkouts). See `docs/DETAIL.md` and `../docs/ic01/AGENT_USER_GUIDE.md` for full behaviour and install/uninstall steps.

## Requirements

- `ffmpeg` and `ffprobe` on `PATH`, or an explicit `ffmpegPath` setting.
- A Python interpreter with `numpy`, `opencv-python-headless` and `Pillow`.
  Point `pythonPath` at it, or leave it empty to auto-detect.
- An image-capable model route; the tools refuse to send frames otherwise.
- Configure `semanticAssets` with a directory containing `assets/text.onnx`,
  `assets/vision.onnx` and `assets/tokenizer.json`. Use `semanticPythonPaths` if
  ONNX Runtime is installed outside the interpreter. For ASR configure
  `whisperModel` with a local whisper.cpp model and an FFmpeg build that has the
  `whisper` filter. OCR uses `tesseractPath`, Tesseract on `PATH`, or Windows OCR.

## Provenance

`vendor/P2_24/` carries the frozen P2-24 research source (IF-30) unchanged, which
supplies the D1–D6 nomination, merge and catalogue logic. `python/index_video.py`
feeds an arbitrary video through that chain instead of the historical frozen
batches, and `python/navigation.py` ports the frozen p223 timeline contract into
discrete navigation cues over that catalogue.

`integration: false` disables the extension group. Any extension can also be
turned off with its own setting. See [configuration and evidence contract](docs/INTEGRATION.md).
# Offline update 0.6.0

The offline workflow now connects figure measurements, candidate views, states, original and crop receipts, and observation revisions in `evidence_routes`. See [V060](docs/V060.md) for examples, evidence boundaries and migration. The existing file-simulated live module carries over from 0.5.0.

