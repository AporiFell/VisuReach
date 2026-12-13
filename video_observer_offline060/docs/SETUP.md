# Installation and runtime

[Overview](../README.md) · [中文](SETUP_zh.md) · [Media](MEDIA.md) · [MCP](MCP.md)

[npm](https://www.npmjs.com/package/dsh-visureach) · [0.7.0-rc.4](https://github.com/AporiFell/dsh-visureach/releases/tag/v0.7.0-rc.4) · [FFmpeg](https://ffmpeg.org/download.html) · [EvidenWeft](https://github.com/AporiFell/EvidenWeft/archive/323df669bb806984e18c25b3a75756504d646491.zip) · [PrediLoom](https://github.com/AporiFell/PrediLoom/archive/9e212088c930bce2e02d24ef74dbc337ab0a0726.zip) · [Issues](https://github.com/AporiFell/dsh-visureach/issues)

## Installation sources

In DSH, open **Plugins → Add plugin**, enter `dsh-visureach`, install and enable it. This resolves the npm `latest` tag. Check the installed version before using video links or automatic transcription fallback. Both require 0.7.0-rc.4 or a later candidate.

The repository URL installs 0.6.1 from the default branch for local video. For a fixed GitHub Release, extract the `.tgz` archive and select the `package` folder containing `cordis.patch.yml`. Enable only one copy. Keep your previous folder, cache and settings for rollback.

## Migrating from the old GitHub installation

If DSH lists `@local/dsh-video-observer`, save your settings, disable and remove that old entry, then reinstall from the repository URL and enable **VisuReach**. Version 0.6.1 uses the package name `dsh-visureach`. The original 0.6.0 archive still carries the old name. Keep your video cache.

The plugin checks `pythonPath`, then the `DSH_PYTHON` environment variable, then the bundled DSH interpreter and finally `python` on the system path. If that command is missing or exits with Windows code 9009, the plugin tries `py` on Windows or `python3` elsewhere.

## Required components

Use Python 3.12 or later on the DSH machine. Install `numpy`, `opencv-python-headless` and `Pillow` with the interpreter the plugin uses. FFmpeg and FFprobe should come from the same distribution and be accessible to the plugin process.

| Setting | Path type | Purpose |
| --- | --- | --- |
| `pythonPath` | Python executable | Select the environment with image processing dependencies |
| `ffmpegPath` | FFmpeg executable | Set this when the system command is unavailable. Keep FFprobe alongside it |
| `evidenweftPath` | Extracted engine root | Integrated 0.7 builds need the directory directly containing `evidenweft_runtime` and `p1` |
| `prediloomPath` | Parent of the `prediloom` directory | Only required for structured requirement queries |
| `cacheDir` | Writable directory | Stores indexes, session data and images |

The engine downloads above point to matching revisions. Check the extracted directory structure before setting the paths. Save the settings and reload the plugin.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Missing tools | Enable the intended version, reload and open a new session. Some tools appear on demand |
| Missing `cv2` or `PIL` | Match `pythonPath` to the interpreter used to install OpenCV and Pillow |
| Missing `evidenweft_runtime` | Verify the directory level, runtime revision and read permissions |
| Video opens without images | Check model image support, the observation goal and whether the agent requested frames |
| URL treated as a file | Check the plugin version and the `yt-dlp` installation |
| Growing cache | Back up records and downloads before changing `cacheDir` |

Issue reports should include the plugin version, OS, steps and redacted error. Omit private frames, credentials and signed links.
