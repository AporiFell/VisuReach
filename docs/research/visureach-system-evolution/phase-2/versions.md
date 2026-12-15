# 媒体输入与文字工具的源码边界

**只比较 Git 源树。** 以下行号相对于各提交的 `video_observer_offline060/`。没有安装、提取或鉴定来自 npm registry 的 dsh-visureach 软件包。源码清单、MCP 自报版本和可执行文件字节分别核对。

| 源码线 | Git SHA 与插件身份 | 入口观察 |
|---|---|---|
| A，原型基线 | [88d7bfed8f00f789d9249eb2f57b89075ee62c41](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/package.json#L1-L12)，私有清单 0.6.0，插件树 `e96d93da65894ae874970df38c42c74f0abcd8a1` | 离线 stdio 32 项。第一阶段研究提交至本次测试的插件树未变 |
| B，只读对照 | [9b3a8d97fe67678a9011972bb0f298f8e5470bbf](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/package.json#L1-L19)，`npm/visureach` 源清单 0.7.0-rc.5，插件树 `3893ff5268ae9f69bd6bd15975630997eb85f1e3` | 默认 IC-01 静态 stdio 42 项。显式 `ic01: false` 的 classic 自报 0.6.0，实际注册仍有 auto。单看握手版本不足以区分 A 和 B |

B 默认开片时显式绑定 [EvidenWeft 323df669bb806984e18c25b3a75756504d646491](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491) 的 `evidenweft_runtime` 和 `p1`，清单 0.7.0rc3。首次无运行时不能开片，早期集成 04ba762 缺少 `demand`，按源码线匹配后成功。见 [桥接代码](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/ic01_bridge.py#L361-L377) 和 [绑定记录](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/docs/ALGORITHM_BINDING.md#L71-L90)。该对照未调用 PrediLoom 需求工具。A 继续只用原插件自带算法。

**变化发生在哪个提交。** 沿 B 的历史检查 [abb0995e，源清单 rc.3](https://github.com/AporiFell/dsh-visureach/tree/abb0995e19944dfb9a638e7296250eafe22fb402/video_observer_offline060) 仍要求 subtitle 或 asr，未带 download.js。[0199b3f2，源清单 rc.4](https://github.com/AporiFell/dsh-visureach/commit/0199b3f23847a7d263353f0034f9a7e7a5f9cb33) 引入下载、auto 和区间转写。该点与 B 的 `download.js`、`index.js`、`integration.js`、`python/evidence.py` 各自 Git blob 相同。`mcp_stdio.js` 差异仅为默认版本字符串。未在两处历史节点另跑服务器。

## 能力与边界

| 功能 | A | B |
|---|---|---|
| 源与权限 | [mcp_stdio.js L8–48](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/mcp_stdio.js#L8-L48) 的开放目录按 realpath 解析，`video_open` 仅受理授权本地路径。[index.js L706–754](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/index.js#L706-L754) 直接索引本地源。无 URL 下载路径、Cookie 选项、字幕下载配置或下载回执字段 | [mcp_stdio.js L10–55](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/mcp_stdio.js#L10-L55) 对 HTTP(S) 还要求 `allowDownloads === true`、已配置且可解析的 `downloadDir` 在操作员授权根中。本地文件照旧核对。[直接宿主的下载函数](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/download.js#L4-L14) 单独处理显式禁用，缺省可选缓存目录。不能把直接宿主默认值套给 MCP |
| 下载与回执 | 不适用 | [index.js L923–1027](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/index.js#L923-L1027) 将下载产物交现有索引，`downloaded_path` 是成功下载后返回的本地文件名，stdio 呈现为首行 Downloaded。它只提供位置，身份仍取文件摘要。路径和原始 URL 不进入研究结果 |
| yt-dlp 与字幕语言 | 不适用 | [download.js L15–33](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/download.js#L15-L33) 使用 `ytDlpPath` 或选定 Python 的 `-m yt_dlp`，忽略外部配置，单视频，分轨合并可用 MKV。读取 after_move 输出的最终文件。配置 `subtitleLanguages` 时才添加写字幕、选择语言、嵌入和重封装选项。后续搜索仍取第一条字幕流，不能保证目标语言一定存在或搜索全部语言 |
| Cookie | 不适用 | [download.js L4–43](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/download.js#L4-L43) 要求调用侧明确 `use_cookies: true`，操作员提供绝对路径。使用新建目录中的临时副本，设置 0600，finally 清理，下载失败还会尝试清理下载目录。参数不能代替真实授权。这里只检查正常配置、空格式文件和默认拒绝，不评价外站策略 |
| 文字检索 | [integration.js L327–337](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/integration.js#L327-L337) 要求声明 `subtitle` 或 `asr` | [integration.js L432–447](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/integration.js#L432-L447) 新增缺省 `auto`。两版均先由 Python 选区间项，再由 JS 做不区分大小写的子串筛选和分页。结果的实际通道、未筛选项及源 SHA 可用于复核 |
| 字幕与区间 | [evidence.py L145–183](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/python/evidence.py#L145-L183) 获取 s:0，FFmpeg 转 SRT，加容器起点，触边算相交 | [evidence.py L167–232](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/evidence.py#L167-L232) 同样选择 s:0，解码失败可为 unsupported，要求正长度且严格相交。字幕保留原始区间，不按查询末端截断 |
| FFmpeg Whisper | A 对 a:0 整轨执行 CPU filter，queue=30，SRT 加容器起点，再按请求筛选。没有针对晚起音轨运行真实滤镜，不推断其偏差 | B 的 ASR 取容器起点、请求起点与音频流起点的最大值，按与容器起点的差 seek，atrim 后重置时间，CPU queue=15，可配置语言。SRT 加裁切起点，末端截到请求上界。两版都需要本地 GGML，临时工作目录内硬链接或复制模型。实际识别未验证 |
| OCR | [integration.js L317–325](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/integration.js#L317-L325) 和 [evidence.py L126–142](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/python/evidence.py#L126-L142) 按精确 PTS 取原生帧，Tesseract TSV 保留词、矩形和引擎分值。无可用 Tesseract 时 Windows 有平台分支 | [integration.js L422–430](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/integration.js#L422-L430) 和 [evidence.py L129–164](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/evidence.py#L129-L164) 仍区分 OCR 和画面，另解析 Windows 返回的状态与语言信息。Windows 未执行 |

## 为什么 auto 没命中不能代表没说过

[B 的 Python 选择分支](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/evidence.py#L167-L177) 只看区间字幕是否有条目。有条目就直接返回 subtitle，无条目时才尝试 asr 并带上 `subtitle_status`。此时还未收到 JS 侧的关键词。不能用请求的 channel 替代返回通道，也不能从一次空搜索推导音轨无内容。

在两个独立合成片的真实 B 默认 MCP 上，`query=saved`、`channel=auto` 都得到 `completed`、`channel=subtitle`、`total=0` 和 1 条无关的未筛选字幕。独立音频对照在同一查询内找到目标词。显式 asr 均返回依赖缺失。在字幕结束边界开始的新区间，显式字幕检查成功且无条目，省略通道则转向 asr。A 在同一字幕末端仍返回该字幕，再前移查询起点 1 ms 后才为空。研究适配器保留该差异，没有修订任一处理器。

[合成输入、独立时间复核和验证结果](handoff.md) · [对照代码](../../../../research/visureach-system-evolution/phase-2/compare.py)
