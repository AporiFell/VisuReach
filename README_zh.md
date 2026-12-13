# VisuReach

<img align="right" src="video_observer_offline060/icon.svg" width="88" alt="VisuReach" />

[English](README.md) · [安装与排错](video_observer_offline060/docs/SETUP_zh.md) · [视频下载与字幕](video_observer_offline060/docs/MEDIA_zh.md) · [MCP](video_observer_offline060/docs/MCP_zh.md)

**在 DSH 里问视频中的细节，让 AI 找到对应的画面和时间。**

> 帮我看 `D:/videos/demo.mp4`。第一次点击“保存”后，屏幕上出现了什么？请给出点击前后的原图和时间。如果看不清，放大提示框。

本分支是 **0.7.0-rc.5 源码**。要使用这一版，请在 DSH 中选择本仓库的 [插件目录](video_observer_offline060/)。

## 快速开始

### 1. 安装插件

**看本地视频**，用下面三步安装。**想直接粘贴网址**，请跳到下面的[视频链接版](#视频链接版)。

1. 打开 DSH，进入 **插件 → 添加插件**。
2. 输入包名 [`dsh-visureach`](https://www.npmjs.com/package/dsh-visureach)（或填入仓库地址 <https://github.com/AporiFell/dsh-visureach>），点击 **安装**。
3. 安装完成后点击 **立即启用**。

<a id="视频链接版"></a>

**视频链接版**（二选一） · 下载 [0.7.0-rc.4 安装包](https://github.com/AporiFell/dsh-visureach/releases/download/v0.7.0-rc.4/dsh-visureach-0.7.0-rc.4.tgz)。解压后，在 **添加插件** 中选择 `package` 文件夹。只需安装一个版本。

### 2. 配置一次

在 DeepSeek Harness（DSH）里选择能看图的模型。所有版本都需要 Python 和 FFmpeg。

- **用包名或下载包安装** → 还要指定视频分析引擎 EvidenWeft 的文件夹。
- **用仓库地址安装** → 默认是 0.6.0，已自带分析引擎。

[检查环境并填写路径](video_observer_offline060/docs/SETUP_zh.md) → 保存配置并重新加载插件。

### 3. 发出第一条消息

把路径换成自己的短视频，发送下面这句话。看到两张带时间的原图，就可以继续追问。

> 打开 `D:/videos/demo.mp4`，我要确认片头显示了什么。请给我前 3 秒的两张原图和时间。

## 可以接着问

| 想做什么 | 可以直接这样说 |
| --- | --- |
| 找到一闪而过的提示 | 只看第 8 到 10 秒，多取几帧，读出提示文字。 |
| 对比两处画面 | 对比开头和结尾的设置页，标出发生变化的选项。 |
| 找到一句话 | 查找字幕里提到“导出”的位置，给我时间和前后两句。 |

需要识别对白时，参照[本地语音转写设置](video_observer_offline060/docs/MEDIA_zh.md)。使用云端模型时，所选画面和文字可能发给模型服务商。请先确认可以分享这些内容。

## 更多帮助

[常见问题](video_observer_offline060/docs/SETUP_zh.md#常见问题) · [提交问题](https://github.com/AporiFell/dsh-visureach/issues) · [下载其他版本](https://github.com/AporiFell/dsh-visureach/releases) · [工具参考](video_observer_offline060/docs/TOOLS.md)

[研究记录](RESEARCH_INVENTORY.md) · [算法版本](docs/ALGORITHM_BINDING.md) · [Apache 2.0](LICENSE)
