# Video downloads, subtitles and speech

[Setup](SETUP.md) · [中文](MEDIA_zh.md) · [yt-dlp](https://github.com/yt-dlp/yt-dlp) · [FFmpeg](https://ffmpeg.org/download.html) · [Whisper GGML](https://huggingface.co/ggerganov/whisper.cpp/tree/main)

## Video downloads

Starting with 0.7.0-rc.4, `video_open` accepts a single HTTP or HTTPS video URL. The local yt-dlp installation downloads the file before analysis. Versions 0.6.0 and 0.7.0-rc.3 accept local paths only.

Install yt-dlp in the environment selected by `pythonPath` or point `ytDlpPath` to a standalone executable. Files stay in the cache’s `downloads` directory unless `downloadDir` overrides it. Reopening the returned `downloaded_path` reuses the local file.

Set `allowDownloads` to `false` to disable downloads in DSH. The standalone MCP server disables them by default.

## Sign-in and permissions

Only download content you have permission to access and save. Downloads are anonymous by default. For sign-in, set `cookiesFile` to a local Netscape file containing only the target site's cookies. Each download requires explicit authorization through `use_cookies`. The plugin works from a temporary copy. You retain the original.

Sites may restrict regions, resolution, subtitles and downloads. For HTTP 567, check session expiry and account permissions. Keep cookies out of chats, logs and public repositories.

## Text and audio tracks

| Mode | Behavior |
| --- | --- |
| `auto` | Default since rc.4. Check subtitles in the requested interval, then transcribe the first audio track if no text is available |
| `subtitle` | Read decodable text from the first subtitle track |
| `asr` | Transcribe the first audio track directly when captions are incomplete |

Versions 0.6.0 and rc.3 require an explicit choice between speech and subtitles. Automatic mode does not fill individual gaps in partial captions. Set `subtitleLanguages` to request selected site subtitles during download. Burned-in captions require visual inspection or OCR.

## Local speech recognition

FFmpeg must include the `whisper` filter. Set `whisperModel` to a compatible local GGML model file. For multilingual media, choose a model covering the required languages. Since rc.4, `whisperLanguage` supports automatic detection or an explicit language code.

Transcripts provide text and estimated timestamps. Background noise, overlapping speakers and language coverage affect accuracy. The plugin requires an audio track for transcription and does not perform music or acoustic analysis.
