# 下载视频、查字幕和听对白

[安装与排错](SETUP_zh.md) · [English](MEDIA.md)

只看本地画面可以跳过本页。下面三项按需设置，改完配置后重新加载插件。

## 从链接打开视频

请使用 [0.7.0-rc.4 安装包](https://github.com/AporiFell/dsh-visureach/releases/download/v0.7.0-rc.4/dsh-visureach-0.7.0-rc.4.tgz) 或支持网址的后续版本。0.6.0 和 npm 0.7.0-rc.3 需要先把视频保存到本地。

1. 在[配置指南](SETUP_zh.md)创建虚拟环境的目录下运行 `.venv\Scripts\python.exe -m pip install -U yt-dlp`。已有独立程序时，可直接把 `ytDlpPath` 设为程序的完整路径。
2. 发送「打开这个链接，只看前 30 秒，告诉我出现了哪些标题」，附上你有权下载的单个视频链接。
3. 想再次查看时，使用返回的 `downloaded_path`，避免重复下载。文件默认保存在缓存的 `downloads` 下，可用 `downloadDir` 指定其他目录。

**需要登录时**，仅导出目标站点的 Netscape 格式 Cookie 文件。在本机把 `cookiesFile` 设为文件的绝对路径，并明确告诉 AI 这次允许使用登录状态（`use_cookies: true`）。默认匿名。不要把 Cookie 内容发进聊天或提交到仓库。遇到 HTTP 567 时先核对登录有效期和账号权限。网站仍可能限制下载。

要完全关闭 DSH 下载功能，设置 `allowDownloads: false`。

## 查字幕

> 在前一分钟的字幕里找“确认”，列出原文和时间。

插件读取第一条内嵌文本字幕。下载时可设 `subtitleLanguages` 为 `zh.*,en`，尝试把平台提供的字幕嵌入视频。画面里直接印出的字需要查看原图或使用 OCR。

## 听对白

> 忽略字幕，听第 10 到 25 秒。按时间列出说话内容，听不清的地方请标明。

1. 在 PowerShell 运行 `ffmpeg -filters | Select-String whisper`。没有结果时，换用支持 `whisper` 滤镜的 FFmpeg。
2. 下载 [Whisper 多语言模型](https://huggingface.co/ggerganov/whisper.cpp/tree/main)，例如 `ggml-base.bin`。在 `whisperModel` 中填入文件的绝对路径。
3. 使用 0.7.0-rc.4 时，可用 `whisperLanguage` 指定 `zh` 或 `en`。默认 `auto` 自动判断语言。

0.7.0-rc.4 默认先查指定时段的字幕，找不到可用文本才转写第一条音轨。若字幕有缺漏，明确要求直接听音轨。0.6.0 和 rc.3 要显式指定字幕或语音。转写在本机进行，时间为估计值。静音视频没有对白可供转写。
