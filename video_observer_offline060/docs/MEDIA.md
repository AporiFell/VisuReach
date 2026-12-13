# Download video, read subtitles or transcribe speech

[Setup](SETUP.md) · [中文](MEDIA_zh.md)

Skip this page if you only need local frames. Configure just the feature you need and reload the plugin.

## Open a link

Use [0.7.0-rc.4](https://github.com/AporiFell/dsh-visureach/releases/download/v0.7.0-rc.4/dsh-visureach-0.7.0-rc.4.tgz) or a later build with URL support. On 0.6.0 or npm 0.7.0-rc.3, save the video locally first.

1. From the folder used in [setup](SETUP.md), run `.venv\Scripts\python.exe -m pip install -U yt-dlp`. For a standalone executable, set `ytDlpPath` to its full path instead.
2. Share a single video URL you have permission to download. Ask “Open this link and list the titles shown in the first 30 seconds.”
3. Reopen the returned `downloaded_path` to avoid another download. Files stay in `downloads` under the cache unless you set `downloadDir`.

**For sign-in**, export only the target site's cookies in Netscape format. Set `cookiesFile` locally to the absolute file path. Explicitly authorize the use of your session for that call (`use_cookies: true`). Downloads are anonymous by default. Keep cookies out of chats and repositories. For HTTP 567, check session expiry and account permissions. Site restrictions can still apply.

Set `allowDownloads: false` to disable DSH downloads.

## Search subtitles

> Find “confirm” in the first minute of subtitles. Give the exact lines and timestamps.

The plugin reads the first embedded text subtitle track. For downloads, set `subtitleLanguages` to `zh.*,en` to request matching site subtitles. For text burned into the picture, ask for a frame or OCR.

## Transcribe dialogue

> Ignore the subtitles. Listen from 10 to 25 seconds. Give me timestamped dialogue and mark unclear words.

1. In PowerShell, run `ffmpeg -filters | Select-String whisper`. If nothing matches, choose an FFmpeg build with the `whisper` filter.
2. Download a [multilingual Whisper model](https://huggingface.co/ggerganov/whisper.cpp/tree/main) such as `ggml-base.bin`. Set `whisperModel` to its absolute file path.
3. With 0.7.0-rc.4, optionally set `whisperLanguage` to `en` or `zh`. The default is `auto`.

In 0.7.0-rc.4 the plugin checks subtitles first. It transcribes the first audio track if the selected interval has no usable text. For partial subtitles, explicitly request speech. On 0.6.0 and rc.3, specify subtitles or speech. Transcription runs locally and timestamps are approximate. A silent video cannot provide dialogue.
