# 安装与运行环境

[插件介绍](../README.md) · [English](SETUP.md) · [媒体功能](MEDIA_zh.md) · [MCP](MCP_zh.md)

[npm](https://www.npmjs.com/package/dsh-visureach) · [0.7.0-rc.4](https://github.com/AporiFell/dsh-visureach/releases/tag/v0.7.0-rc.4) · [FFmpeg](https://ffmpeg.org/download.html) · [EvidenWeft](https://github.com/AporiFell/EvidenWeft/archive/323df669bb806984e18c25b3a75756504d646491.zip) · [PrediLoom](https://github.com/AporiFell/PrediLoom/archive/9e212088c930bce2e02d24ef74dbc337ab0a0726.zip) · [Issues](https://github.com/AporiFell/dsh-visureach/issues)

## 安装来源

在 DSH 的 **插件 → 添加插件** 中输入 npm 包名 `dsh-visureach`，安装并启用。包名安装采用 npm 的 `latest` 标签，具体功能以已安装版本号为准。视频链接和自动转写需要 0.7.0-rc.4 或更新的候选版。

输入仓库地址会安装默认分支的 0.6.1 本地视频版。通过 GitHub Release 安装时，解压所选版本的 `.tgz` 文件，选择包含 `cordis.patch.yml` 的 `package` 目录。只启用一个版本。升级前请保留旧配置、缓存和插件目录，以便回退。

## 从旧版仓库安装迁移

如果插件列表中显示 `@local/dsh-video-observer`，请先保存原有配置，停用并移除该旧条目，随后用仓库地址重新安装并启用 **VisuReach**。0.6.1 使用 `dsh-visureach` 作为包名。原来的 0.6.0 压缩包保留旧包名。无需删除视频缓存。

插件优先使用 `pythonPath`，其次读取 `DSH_PYTHON` 环境变量，再查找 DSH 自带的 Python，最后尝试系统的 `python`。如果找不到该命令或 Windows 返回 9009，插件会在 Windows 上尝试 `py`，在其他系统上尝试 `python3`。

## 必需组件

在运行 DSH 的电脑上准备 Python 3.12 或更新版本。使用插件实际调用的解释器安装 `numpy`、`opencv-python-headless` 和 `Pillow`。FFmpeg 和 FFprobe 应来自同一发行包，并能在插件进程中运行。

| 配置项 | 路径类型 | 作用 |
| --- | --- | --- |
| `pythonPath` | Python 可执行文件 | 选择装有图像处理依赖的环境 |
| `ffmpegPath` | FFmpeg 可执行文件 | 找不到系统命令时指定，同目录需包含 FFprobe |
| `evidenweftPath` | 解压后的引擎根目录 | 0.7 集成版使用。该层应直接包含 `evidenweft_runtime` 和 `p1` |
| `prediloomPath` | 包含 `prediloom` 的目录 | 仅结构化需求检索需要 |
| `cacheDir` | 可写目录 | 保存索引、会话和图像缓存 |

本页顶部的引擎下载链接指向匹配的版本。解压后如有多层目录，以表中列出的内容为准。配置变更需保存并重新加载插件。

## 常见问题

| 现象 | 检查重点 |
| --- | --- |
| 工具不可见 | 确认正在使用的版本已启用。重新加载后开启新会话。部分工具会按需显示 |
| 缺少 `cv2` 或 `PIL` | 核对 `pythonPath` 与安装 OpenCV、Pillow 的环境是否一致 |
| 缺少 `evidenweft_runtime` | 检查目录层级、引擎版本及读取权限 |
| 能打开视频但没有画面 | 确认模型支持图片输入，观察目标已记录，且已请求原图 |
| 网址被当作文件路径 | 核对插件版本和 `yt-dlp` 安装位置 |
| 缓存占用空间较多 | 迁移前备份观察记录和下载文件，再调整 `cacheDir` |

反馈问题时请附上插件版本、操作系统、复现步骤及脱敏报错。请勿公开私人画面、登录信息或带签名的链接。
