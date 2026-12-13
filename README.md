# VisuReach

<img align="right" src="video_observer_offline060/icon.svg" width="88" alt="VisuReach" />

**[中文使用指南](README_zh.md)** · [Setup and troubleshooting](video_observer_offline060/docs/SETUP.md) · [Downloads and speech](video_observer_offline060/docs/MEDIA.md) · [MCP](video_observer_offline060/docs/MCP.md)

**Ask about a moment in a video and get the original frames with timestamps.** Try this in DeepSeek Harness (DSH).

> Open `D:/videos/demo.mp4`. What appeared after I first clicked Save? Show the frames just before and after the click, with timestamps. Zoom in on the message if it’s hard to read.

This branch contains **0.7.0-rc.5 source**. To run this build, select the [plugin directory](video_observer_offline060/) from your local checkout in DSH.

## Quick start

### 1. Install the plugin

**For local files**, follow these three steps. **For video links**, skip to the [download option](#video-links).

1. Open **Plugins → Add plugin**.
2. Enter the npm package name [`dsh-visureach`](https://www.npmjs.com/package/dsh-visureach) or the repository URL <https://github.com/AporiFell/dsh-visureach> and click **Install**.
3. Click **Enable now**.

<a id="video-links"></a>

**For video links**, download [0.7.0-rc.4](https://github.com/AporiFell/dsh-visureach/releases/download/v0.7.0-rc.4/dsh-visureach-0.7.0-rc.4.tgz), extract it and select the `package` folder in **Add plugin**. Choose just one installation method.

### 2. Set up the runtime

Choose a model that accepts images. You’ll need Python and FFmpeg. The npm and download options also need the path to EvidenWeft. The repository URL installs 0.6.0 with its own video engine.

[Check dependencies and set paths](video_observer_offline060/docs/SETUP.md), then save and reload the plugin.

### 3. Ask your first question

Replace the path with a short video on the DSH machine. Once both frames appear with timestamps, you can ask a follow-up.

> Open `D:/videos/demo.mp4`. I want to check the opening title. Show two original frames from the first three seconds with timestamps.

## Try a follow-up

| Goal | Prompt |
| --- | --- |
| Catch a brief message | Look more closely between 8 and 10 seconds. What did the notification say? |
| Compare two moments | Compare the settings at the start and end. Which options changed? |
| Locate a quote | Find “export” in the subtitles. Give me the timestamp and the surrounding lines. |

For spoken dialogue, [set up local transcription](video_observer_offline060/docs/MEDIA.md). If you use a cloud model, selected images and text may reach its provider. Only share material you have permission to send.

## More help

[Troubleshooting](video_observer_offline060/docs/SETUP.md#troubleshooting) · [Report an issue](https://github.com/AporiFell/dsh-visureach/issues) · [Releases](https://github.com/AporiFell/dsh-visureach/releases) · [Tool reference](video_observer_offline060/docs/TOOLS.md)

[Research](RESEARCH_INVENTORY.md) · [Runtime versions](docs/ALGORITHM_BINDING.md) · [Apache 2.0](LICENSE)
