# VisuReach

This integration branch also supports [Shared-04 offline tasks](docs/SHARED04.md). Enable them in host configuration with the complete repository or root package.

**[中文](https://github.com/AporiFell/dsh-visureach/blob/main/README_zh.md)** · [Setup](https://github.com/AporiFell/dsh-visureach/blob/main/video_observer_offline060/docs/SETUP.md) · [Downloads and speech](https://github.com/AporiFell/dsh-visureach/blob/main/video_observer_offline060/docs/MEDIA.md) · [MCP](https://github.com/AporiFell/dsh-visureach/blob/main/video_observer_offline060/docs/MCP.md) · [Tools](https://github.com/AporiFell/dsh-visureach/blob/main/video_observer_offline060/docs/TOOLS.md) · [Architecture and benchmarks](https://github.com/AporiFell/dsh-visureach/blob/main/docs/RESEARCH.md)

[npm](https://www.npmjs.com/package/dsh-visureach) · [GitHub Releases](https://github.com/AporiFell/dsh-visureach/releases) · [EvidenWeft](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491) · [PrediLoom](https://github.com/AporiFell/PrediLoom/tree/9e212088c930bce2e02d24ef74dbc337ab0a0726) · [Benchmark report](https://github.com/AporiFell/EvidenWeft-Archive/blob/e78cdabf09af45101ff4cc1f4b5b4337db8edf12/bm02/benchmark/BENCHMARK.md) · [Issues](https://github.com/AporiFell/dsh-visureach/issues) · [Apache 2.0](https://github.com/AporiFell/dsh-visureach/blob/main/LICENSE)

<img align="right" src="https://raw.githubusercontent.com/AporiFell/dsh-visureach/main/assets/brand/logo.svg" width="88" alt="VisuReach" />

**VisuReach 0.6.0 · Local video plugin for DSH and MCP**

This directory contains the stable plugin shipped on the default branch. It includes the video analysis engine. The 0.7 candidate builds distributed separately use an external engine.

## Video inspection

The plugin indexes a local video and lets an agent choose which frames to inspect. Searches return time ranges, frame identifiers and changes in the picture. The agent can inspect native-resolution frames, enlarge specific regions and request additional frames from a short interval. Original images and derived crops retain separate records.

## Text and audio

Version 0.6.0 supports embedded text subtitles, local speech recognition and OCR. The agent selects the text source explicitly. Downloads from URLs and automatic fallback from subtitles to speech are available in 0.7.0-rc.4 and later candidates.

## Installation and runtime

Select the directory containing `cordis.patch.yml` in DSH under **Plugins → Add plugin**. Enable the plugin and configure a Python environment with NumPy, OpenCV and Pillow, plus FFmpeg and FFprobe. The model must accept images to inspect frames. The standalone MCP entry point uses Node.js 24 and requires an authorized source directory.

## Storage and privacy

Indexing runs locally. The cache stores indexes, image data and session records. When a cloud model is selected, images and text supplied to the model may reach the provider.
