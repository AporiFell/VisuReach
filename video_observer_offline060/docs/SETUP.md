# Set up VisuReach in DSH

[Plugin overview](../README.md) · [中文](SETUP_zh.md)

## Choose one version

| Goal | In **Plugins → Add plugin** | Additional setup |
| --- | --- | --- |
| Open local files via npm | Enter `dsh-visureach`, install and enable | EvidenWeft |
| Open links or transcribe automatically | Extract [0.7.0-rc.4](https://github.com/AporiFell/dsh-visureach/releases/download/v0.7.0-rc.4/dsh-visureach-0.7.0-rc.4.tgz) and enable the `package` folder | EvidenWeft and [media tools](MEDIA.md) |
| Use fewer dependencies for local video | Enter <https://github.com/AporiFell/dsh-visureach> or select the `package` folder from [0.6.0](https://github.com/AporiFell/dsh-visureach/releases/download/v0.6.0/local-dsh-video-observer-0.6.0.tgz) | Video engine included |

Disable the previous copy before switching. Keep its settings and files for rollback. If extraction produces a `.tar` file, extract that too. The folder you select should contain `cordis.patch.yml`.

## Prepare Python and FFmpeg

On the DSH machine, install Python 3.12 or later and [FFmpeg with FFprobe](https://ffmpeg.org/download.html) from the same distribution. Open PowerShell in a working folder you plan to keep.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install numpy opencv-python-headless Pillow
.venv\Scripts\python.exe -c "import cv2, numpy, PIL, sys; print(sys.executable)"
ffmpeg -version
ffprobe -version
```

Copy the printed path to `python.exe`. The last two commands should each print a version. On macOS or Linux, use `python3` and replace `.venv\Scripts\python.exe` with `.venv/bin/python`.

## Set the paths

| Plugin setting | Value |
| --- | --- |
| `pythonPath` | The printed path, for example `D:/VisuReach/.venv/Scripts/python.exe` |
| `ffmpegPath` | Leave blank if DSH finds FFmpeg. Otherwise use the executable path, such as `D:/ffmpeg/bin/ffmpeg.exe`. Keep `ffprobe.exe` beside it. |
| `evidenweftPath` | For 0.7 candidates only. Extract [this matching build](https://github.com/AporiFell/EvidenWeft/archive/323df669bb806984e18c25b3a75756504d646491.zip) and select the folder directly containing `evidenweft_runtime` and `p1`. |

Save and reload. Leave other options at their defaults. Only advanced requirement queries need [PrediLoom](https://github.com/AporiFell/PrediLoom/archive/9e212088c930bce2e02d24ef74dbc337ab0a0726.zip). For those, point `prediloomPath` at the parent of the `prediloom` directory.

## Check your setup

Select a model that accepts images. Replace the path with a short video on the DSH machine.

> Open `D:/videos/demo.mp4`. I want to check the opening title. Show two original frames from the first three seconds, with timestamps.

The first run may take time to build an index. Once both images appear, ask about a detail.

## Troubleshooting

| Symptom | First check |
| --- | --- |
| No video tools | Enable and reload the plugin. Start a new session and ask if `video_open` is available. |
| Missing `cv2` or `PIL` | Run the import check above. Match `pythonPath` to the printed path. |
| Missing `evidenweft_runtime` | Check for an extra directory level after extraction. Select its parent folder. |
| Video opens without images | State the detail to verify, ask for original frames and confirm the model accepts images. |
| A link triggers a file error | Use 0.7.0-rc.4 or a later URL-capable build. Check [download settings](MEDIA.md). |
| Cache disk is full | Set `cacheDir` to a larger location. Keep the old directory until you have saved any records and downloads you need. |

If the problem persists, [open an issue](https://github.com/AporiFell/dsh-visureach/issues) with the plugin version, OS, steps and redacted error. Omit private frames, credentials and signed links.
