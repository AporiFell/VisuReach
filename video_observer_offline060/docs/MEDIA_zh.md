# 视频下载、字幕与语音识别

[安装与排错](SETUP_zh.md) · [English](MEDIA.md) · [yt-dlp](https://github.com/yt-dlp/yt-dlp) · [FFmpeg](https://ffmpeg.org/download.html) · [Whisper GGML](https://huggingface.co/ggerganov/whisper.cpp/tree/main)

## 视频下载

0.7.0-rc.4 起，`video_open` 可以接收单个 HTTP 或 HTTPS 视频地址。插件调用本机的 yt-dlp 下载文件，再交给本地视频分析流程。0.6.x 和 0.7.0-rc.3 仅接收本地视频路径。

yt-dlp 可安装在 `pythonPath` 指定的环境中，也可以用 `ytDlpPath` 指定独立可执行文件。下载文件默认保存在缓存下的 `downloads` 目录，`downloadDir` 可更改位置。返回的 `downloaded_path` 指向本地文件，后续可以直接从该路径打开。

DSH 中可将 `allowDownloads` 设为 `false` 禁用下载。独立 MCP 服务默认禁用下载。

## 登录与权限

只下载有权访问和保存的内容。默认使用匿名请求。登录内容需要在本机设置 `cookiesFile`，指向仅包含目标网站登录信息的 Netscape 格式文件。每次使用都需明确授权 `use_cookies`。插件使用临时副本，原文件由用户保管。

网站可能限制地区、画质、字幕或下载权限。遇到 HTTP 567 时应检查登录状态和账号权限。请勿把 Cookie 文件或内容发送到聊天、日志或公开仓库。

## 字幕和音轨

| 模式 | 工作方式 |
| --- | --- |
| `auto` | rc.4 起的默认模式。先查指定时段的字幕，没有可用文本时转写第一条音轨 |
| `subtitle` | 只读取第一条字幕轨中的可解码文本 |
| `asr` | 直接转写第一条音轨，适合字幕不完整的情况 |

0.6.x 和 rc.3 需明确选择字幕或语音。自动模式不会逐句补齐缺失的字幕。下载时可通过 `subtitleLanguages` 请求嵌入指定语言的站点字幕。直接印在画面上的硬字幕需要读图或 OCR。

## 本地语音识别

FFmpeg 必须支持 `whisper` 滤镜。`whisperModel` 指向本机 GGML 模型文件，多语言内容应选择支持对应语言的模型。rc.4 起，`whisperLanguage` 默认为自动识别，也可设置语言代码。

音频转写结果包含文字与估计时间。识别质量受背景声、多人重叠讲话和模型语言覆盖影响。没有音轨时无法转写，声学特征和音乐分析也不属于这项功能。
