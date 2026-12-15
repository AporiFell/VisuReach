# VisuReach

**[中文](README_zh.md)** · [Setup](video_observer_offline060/docs/SETUP.md) · [Downloads and speech](video_observer_offline060/docs/MEDIA.md) · [MCP](video_observer_offline060/docs/MCP.md) · [Tools](video_observer_offline060/docs/TOOLS.md) · [Architecture and benchmarks](https://github.com/AporiFell/VisuReach/blob/main/docs/RESEARCH.md)

[npm](https://www.npmjs.com/package/dsh-visureach) · [GitHub Releases](https://github.com/AporiFell/VisuReach/releases) · [EvidenWeft](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491) · [PrediLoom](https://github.com/AporiFell/PrediLoom/tree/9e212088c930bce2e02d24ef74dbc337ab0a0726) · [Benchmark report](https://github.com/AporiFell/EvidenWeft-Archive/blob/e78cdabf09af45101ff4cc1f4b5b4337db8edf12/bm02/benchmark/BENCHMARK.md) · [Issues](https://github.com/AporiFell/VisuReach/issues) · [Apache 2.0](LICENSE)

<img align="right" src="video_observer_offline060/icon.svg" width="88" alt="VisuReach" />

**VisuReach lets an AI agent locate events in video, inspect original frames and tie its findings to timestamps you can revisit.** It runs as a DeepSeek Harness (DSH) plugin or as a standalone server for Model Context Protocol (MCP) clients.

The agent can search a long recording for changes, inspect the relevant frames and return to the source for a closer look. When an event is brief, it can request more frames from a narrower interval. Images, subtitles and speech transcripts retain separate source records.

## Versions and installation sources

**[0.7.0-rc.6 release notes](docs/releases/0.7.0-rc.6.md)** · [QCSF-6 research](research/visureach-system-evolution/aks-l-qcsf6/README.md)

The GitHub repository is now **VisuReach**. The DSH and npm identifier remains `dsh-visureach`. For rc.6, use the GitHub release or this checkout. QCSF-6 is an opt-in research checkpoint with partial validation.

| Source | Version | Capabilities and dependencies |
| --- | --- | --- |
| npm package `dsh-visureach` in DSH | Follows the `latest` tag | The 0.7 candidates use the external EvidenWeft engine by default |
| GitHub repository URL in DSH | `main`, 0.7.0-rc.6 | Configure EvidenWeft or set `ic01: false` for the bundled engine |
| GitHub Release archive | Selected tag | A fixed build for distribution or rollback. 0.7.0-rc.4 includes video downloads and automatic transcription fallback |

Version 0.7.0-rc.3 accepts local files only. **Starting with rc.4**, the plugin can open video URLs and transcribe an interval when it has no usable subtitles. **rc.5** retains these features and updates the icon and documentation. The `rc` suffix denotes a release candidate. The npm `latest` tag selects the default package. GitHub checkpoint numbers track research snapshots independently.

## Install in DSH

1. Open **Plugins → Add plugin** in DSH.
2. Enter the package name `dsh-visureach` or the repository URL `https://github.com/AporiFell/VisuReach` and click **Install**.
3. Select **Enable now**.

Configure dependencies on the DSH machine, save the settings and reload the plugin. Disable the previous copy before switching versions to avoid registering duplicate tools.

## How video analysis works

### Finding a moment

VisuReach identifies the source file and reads its timing information. The integrated 0.7 build maps frames to source times first and runs visual analysis on demand. Local changes, scene structure, viewpoint and temporal coverage help the agent choose which frames to inspect.

Search ranges use seconds. Exact frame retrieval uses the source presentation timestamp (PTS) and the video’s time base. This preserves the mapping to actual frames even when the frame rate varies.

### Inspecting original frames

Search returns timestamps, frame identifiers and cues about changes. Once the agent records an observation goal, it can request native-resolution frames, enlarge a region or sample a shorter interval more densely. Frames outside the candidate list remain directly accessible.

VisuReach tracks which portions were scanned, which frames were selected as candidates and which originals reached the agent. Actions between delivered frames can remain unseen. The accuracy of a claim about a brief event depends on the frames actually inspected.

### Subtitles, speech and visible text

| Source | Method | What it provides |
| --- | --- | --- |
| Embedded subtitles | Read the first subtitle track if it contains decodable text | Dialogue searchable by time and keyword |
| Speech | Run Whisper locally on the first audio track | A transcript with estimated times. Language, noise and model choice affect quality |
| Visible text | Inspect the original frame or run optical character recognition (OCR) | Text in the picture, including burned-in captions |

Automatic mode checks the requested interval for subtitles first. When subtitles cover only part of the dialogue, the agent can request the audio track directly. A transcript alone cannot establish who is visible or what happened on screen.

### Checking a citation

Original frame records contain the video identifier, source timestamp and image checksum. Crops retain their parent frame and coordinates. To verify an image, the plugin decodes the source again and compares the result. This establishes whether the image matches. Interpreting it still requires context.

## Runtime requirements

| Component | Role |
| --- | --- |
| Image-capable model | Receives and interprets frames. A text-only model cannot inspect the images |
| Python with NumPy, OpenCV and Pillow | Local indexing and image processing. Python 3.12 or later is recommended |
| FFmpeg and FFprobe | Video decoding, stream inspection and timing. Use both from the same distribution |
| EvidenWeft | Video engine for integrated 0.7 builds. Set `evidenweftPath` to the directory containing `evidenweft_runtime` and `p1` |
| PrediLoom | Optional structured requirement queries. General video inspection works without it |
| Node.js 24 | Standalone MCP server. The DSH plugin uses its host runtime |

### Downloads and local transcription

The plugin uses a local `yt-dlp` installation. Only download videos you have permission to access and save. Downloads are anonymous by default. For restricted content, configure a local cookie file and authorize its use for each download. Available resolutions and subtitles depend on the site and account permissions.

Local transcription requires an FFmpeg build with the `whisper` filter and a compatible GGML model. You supply the model, downloader and credentials separately. Embedded text subtitles work without a speech model.

## Data and privacy

Indexing, decoding and speech recognition run locally. Opening an online video contacts the source site. When you use a cloud model, selected images and text may reach the provider. The cache may contain original frames, downloaded media and observation records. Protect it as you would the source video.

The standalone MCP server restricts files to authorized directories. Network downloads are disabled by default and require a download directory within those authorized roots.

## Evaluation scope

BM02 Preview 02 compared three systems over seven tasks using four video sources, for 63 observations in total. The VisuReach CP04 research build covered all required facts in its 21 observations. In 19 of those runs, the evaluation also recorded no tool errors.

These findings apply to a specific research build and a limited set of tasks. Models, hardware and tool versions can change the results. The benchmark does not establish a general accuracy rate for installed releases.
