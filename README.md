# VisuReach for DeepSeek Harness (IC-01 Integrated Candidate)

<img align="right" src="https://raw.githubusercontent.com/AporiFell/dsh-visureach/4235f7a64bd31874c304d3837f901426e9cb99f7/assets/brand/logo.svg" width="96" alt="VisuReach" />

[![IC-01 Branch](https://img.shields.io/badge/candidate-IC--01%20(0.7.0--rc.5)-0b6e4f)](docs/ic01/INTEGRATION_MANIFEST.md)
[![Stable 0.6.0](https://img.shields.io/badge/stable-v0.6.0-2b7a4b)](https://github.com/AporiFell/dsh-visureach/releases/tag/v0.6.0)
[![Research Directory](https://img.shields.io/badge/base-4b600cc-5865F2)](RESEARCH_INVENTORY.md)
[![Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

VisuReach 是 DeepSeek Harness（DSH）与独立 MCP 客户端的视频观察插件。npm 分支 0.7.0-rc.5 支持下载视频、读取字幕和本地语音转写。

- 主分支保留 v0.6.0，使用 npm 安装最新候选版。
- 所有历史实验脚本、脱敏汇总、协议锁与测试夹具统一归档于 [EvidenWeft-Archive (`integration/visureach-ic01@579735f`)](https://github.com/AporiFell/EvidenWeft-Archive/tree/integration/visureach-ic01)。

## 核心能力（IC-01）

1. **打开视频与全源真时钟索引**：自动构建或复用基于 `sha256`、`time_base` 与真实整数 PTS 的全源索引，区分 `catalog`、`full_source` 与未观察区间；关闭累计观看数量限制（`frameLimit: 0`）。
2. **自主与渐进工具发现（动态披露 + 静态回退）**：在支持 Cordis `ScopedLayers` 时默认初始暴露 12 个核心自主工具，其余能力按 `observer_guide` / `capability` 树按需展开；宿主不支持动态注册时自动合法回退为 42 工具静态模式，全程零自动附图。
3. **可选 PrediLoom 结构化需求表达（`requirement_query` / `requirement_expand`）**：支持 `yes`/`no`/`unknown`/`not_needed` 与明确排除、未知属性联合可满足性判定、保留全部兼容能力及当前视频动态权重（`unknown` / `n=0 -> None` 与理论属性分离），Agent 亦可跳过需求表直接调用工具。
4. **多维证据检索与只读视图（`evidence_views` / `evidence_routes`）**：在不交付原图的前提下支持 `by_time`、`by_dimension`、`by_interval`、`by_space`、`common_root`、`by_endpoint`、`combined` 与关系拓扑视图。
5. **在已有观察 A 基础上自主选择 B 与跨维再采样（`context_resample`）**：保留筛选上下文、显式回退入口，并支持基于稀疏阈值 `max_gap_s` 或原片范围的局部再采样。
6. **原生原片与局部范围调查（`delivery_request` / `source_resample` / `amr_scope`）**：任何合规原图按真实整数 PTS 按需交付；`amr_scope` 严格零自动附图并将 DACF 标记为 `experimental`。
7. **不可变观察台账与复核（`observation_record` / `claim_verify` / `evidence_list`）**：引用实际交付过的原图 ID 形成修订链，通过独立重解码核对源字节哈希、PTS 与分辨率。

## 项目截图

<!-- 在这里添加 DSH 界面、视频时间轴或原图证据查看截图。 -->

## 快速开始

准备 DSH 和图像输入能力的模型路线。建议使用 Node.js 24（包含 `node:sqlite`）或已验证的 Electron 宿主、Python 3.12，以及同一发行包中的 FFmpeg 和 FFprobe。

~~~powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install numpy opencv-python-headless Pillow
ffmpeg -version
ffprobe -version
~~~

### 通过 npm 或 GitHub 安装

1. 打开 DSH，进入 **插件 → 添加插件**。
2. 输入包名 `dsh-visureach`（或填入仓库地址 <https://github.com/AporiFell/dsh-visureach>），点击 **安装**。
3. 安装完成后点击 **立即启用**。

要使用最新候选版，请选择 npm 包名。仓库地址默认指向稳定分支。候选版需要在插件配置中将 `evidenweftPath` 指向包含 `evidenweft_runtime` 的 [EvidenWeft 目录](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491)。如需需求检索，将 `prediloomPath` 指向 [PrediLoom 目录](https://github.com/AporiFell/PrediLoom/tree/9e212088c930bce2e02d24ef74dbc337ab0a0726)。

### 下载视频与听取对白（npm 0.7.0-rc.5）

在 DSH 中试试「下载这个链接的视频，告诉我前一分钟讲了什么，并列出每段对白的时间」。已有本地文件时直接给出路径。

- **下载**　在插件使用的 Python 环境运行 `python -m pip install -U yt-dlp`，或将 `ytDlpPath` 设为可执行文件的绝对路径。调用 `video_open({path: "https://…"})` 下载单个视频并打开。文件保存在 `downloadDir`（默认缓存下的 `downloads`），返回 `downloaded_path`。再次打开这个路径可避免重复下载。可设置 `subtitleLanguages` 为 `zh.*,en`，尝试嵌入平台提供的字幕。
- **需要登录的视频**　仅下载有权访问和保存的内容。将目标网站的登录 Cookie 导出为 Netscape 格式，在本机插件配置里把 `cookiesFile` 设为该文件的绝对路径，再明确要求本次使用登录状态（`use_cookies: true`）。默认匿名。不要把 Cookie 内容发给模型或提交到仓库。遇到 B 站 HTTP 567 时请检查登录有效期、访问权限和站点限制。
- **听对白**　`video_text_search({channel: "auto", start: 0, end: 60})` 优先读取该段第一条内嵌文本字幕，无可用字幕时转写第一条音轨。用 `asr` 强制听音频，或用 `subtitle` 只读字幕。时间单位为秒，返回原文、时间范围和来源。语音时间是估计值。
- **本地语音识别**　确认 `ffmpeg -filters` 列出 `whisper`。下载 [whisper.cpp 多语言 GGML 模型](https://huggingface.co/ggerganov/whisper.cpp/tree/main)（如 `ggml-base.bin`），将 `whisperModel` 设为绝对路径，`whisperLanguage` 可选 `auto`、`zh` 或 `en`。保存并重载插件。音频在本机处理。只读字幕无需模型。

DSH 可用 `allowDownloads: false` 禁止下载。独立 MCP 默认禁止下载，需显式设置 `allowDownloads: true`，并将 `downloadDir` 设为授权目录下已存在的文件夹。仅向可信客户端开放网络下载。

### 手动安装（v0.6.0）

1. 从 [v0.6.0 Release](https://github.com/AporiFell/dsh-visureach/releases/tag/v0.6.0) 下载 `local-dsh-video-observer-0.6.0.tgz` 并解压到新目录。压缩包里的 `package/` 即插件根目录。
2. 在 DSH 的 **Plugins → Add plugin** 中选该目录，或用宿主的 `plugin_manager` 执行 `install_bundle`。手动配置时使用插件目录的 `index.js` 和 [Cordis 配置模板](video_observer_offline060/cordis.patch.yml)。
3. 若运行时没有自动找到依赖，在插件配置中填写 `pythonPath` 和 `ffmpegPath`，然后重新加载插件。

### 使用示例

可以告诉 Agent “打开这段视频，找出面板首次亮起的证据。对照发生前后原图，并给出可回查的引用”。工具的实际参数可按当前会话结果填写。

~~~javascript
video_open({path: "D:/videos/panel.mp4"})
observation_goal({goal: "核验面板亮起前后的状态变化"})
catalog_search({start: 0, end: 5})
~~~

`catalog_search` 的范围用秒。原图交付的 `pts` 要使用本次索引返回的真实整数 PTS。工具示例和证据解释见 [0.6.0 使用指南](video_observer_offline060/docs/V060.md)，也可通过 `observer_guide` 按需查看。

### 独立 MCP

需要在 DSH 之外使用时，stdio 入口可绑定一个或多个明确授权的本地视频目录。以下命令从源码仓库根运行，`config.json` 可按下一节填写。

~~~powershell
node video_observer_offline060/mcp_stdio.js config.json D:/videos
~~~

## 配置

| 项目 | 用途 |
|---|---|
| `pythonPath` · `ffmpegPath` | 可执行文件的绝对路径。配置 FFmpeg 时，FFprobe 应在同一目录。 |
| `cacheDir` | 索引与观察缓存目录。迁移或对照版本时可显式指定独立目录。 |
| `sampleFps` · `frameLimit` | 基础扫描默认 5 FPS，`frameLimit: 0` 表示基础扫描无配置帧数上限。原片回查有独立采样参数。 |
| `integration` | 设为 `false` 可关闭扩展工具组。 |
| `semanticAssets` · `semanticPythonPaths` | 可选语义模型资产目录和额外 Python 模块路径。 |
| `tesseractPath` · `whisperModel` | 可选 OCR 可执行文件及本地语音模型。ASR 还需要 FFmpeg 的 whisper 滤镜。 |

基本离线功能使用以上插件配置。可选能力的依赖、开关与完整数据契约见 [INTEGRATION.md](video_observer_offline060/docs/INTEGRATION.md)。

~~~json
{
  "pythonPath": "D:/visureach/.venv/Scripts/python.exe",
  "ffmpegPath": "D:/ffmpeg/bin/ffmpeg.exe",
  "cacheDir": "D:/visureach/cache",
  "sampleFps": 5
}
~~~

## 架构与目录

~~~mermaid
flowchart LR
    H["DSH / MCP 客户端"] --> T["Node.js 工具和会话"]
    V["本地视频"] --> P["Python / FFmpeg 索引和比较"]
    T --> P
    P --> C["候选目录、图和波形"]
    V --> O["真实 PTS 原图与裁切"]
    T --> O
    C --> R["证据查询与可修订台账"]
    O --> R
    R --> H
~~~

Node.js 负责工具接口、会话和证据收据，Python 与 FFmpeg 负责索引、回源和局部测量。原图、派生图、计算和文字各自保留来源，使用者可以按观察目的选择查看范围和精度。

| 路径 | 内容 |
|---|---|
| [video_observer_offline060/](video_observer_offline060/) | IC-01（`0.7.0-rc.1`）离线插件源码、动态/静态入口（`ic01_plugin.js` / `index.js`）、`ic01_bridge.py`、配置模板和 MCP 入口 |
| [python/](video_observer_offline060/python/) · [vendor/](video_observer_offline060/vendor/) | 视频索引、解码、EvidenWeft/PrediLoom 桥接与随包交付算法 |
| [RESEARCH_INVENTORY.md](RESEARCH_INVENTORY.md) | 跨四仓库（EvidenWeft / VisuReach / PrediLoom / Archive）完整研究成果清单 |
| [docs/ALGORITHM_BINDING.md](docs/ALGORITHM_BINDING.md) | 从 v0.6.0 到 IC-01 的冻结算法与外部依赖绑定记录 |

## 测试、引用与参考

- IC-01 端到端闭环验证：`node video_observer_offline060/verify_ic01.mjs <out-dir> <python>`。
- 历史回归与归档复现见 [EvidenWeft-Archive 测试与复现](https://github.com/AporiFell/EvidenWeft-Archive/tree/integration/visureach-ic01#测试与复现)。源码采用 [Apache 2.0](LICENSE) 许可证。

[IC-01 集成清单](docs/ic01/INTEGRATION_MANIFEST.md) · [算法绑定](docs/ALGORITHM_BINDING.md) · [EvidenWeft (`04ba762`)](https://github.com/AporiFell/EvidenWeft/tree/integration/visureach-ic01) · [PrediLoom (`f55faec`)](https://github.com/AporiFell/PrediLoom/tree/integration/visureach-ic01) · [EvidenWeft-Archive (`579735f`)](https://github.com/AporiFell/EvidenWeft-Archive/tree/integration/visureach-ic01)
