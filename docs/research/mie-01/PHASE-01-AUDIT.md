# MIE-01 第一阶段 · VisuReach 发布包与媒体执行链审计

**状态**　只读审计完成，等待下一阶段指令。2026-12-13 13:43–13:52 UTC 取证，来源为公开发行元数据、内存解包、固定 Git 对象及既有报告。[机器可读证据锁](RESEARCH_STATE.json) 保存精确摘要、分支快照和未测项。本次没有运行插件、下载媒体、读取凭据、推理、跑测试或建立新样本。

## 先看用户会遇到什么

- 按包名安装时，所见 npm `latest` 为 **0.7.0-rc.5**。仓库地址对应 main 的私有清单 **0.6.1**。GitHub 提供 **rc.4** 预发布附件。三条路径必须分别固定。未检查任何用户机器的实际安装。
- **`auto` 只看查询窗口内是否已有字幕条目。** 一个无关、空白或错语种的有效时段条目就能阻止 ASR。零关键词命中不能排除说过目标词。字幕轨缺失、转换返回非零或解析后无相交条目才有机会走语音。探测异常可能提前终止。
- **固定首轨。** 下载字幕语言、容器选轨、识别语言是三个不同决策。当前只可配置前者和后者。定位对白宜对目标窗口显式请求 `asr` 并核对实际通道、状态和估计区间。需要画面事实时另取原始帧。
- **性能缺口**　每次文字请求都重新校验全源、拉起 Python、探测和处理对应流。短窗口仍转换整条字幕。没有可归属于 npm rc.5 的端到端下载或 Whisper 时延分布。

## 1　发行物与版本分界

| 入口和可复核来源 | UTC / 发行包 | 逐文件比对的 Git 候选，含插件子目录 | 字节相同 / 仅统一 CRLF 后累计相同 |
|---|---|---|---:|
| [npm rc.3](https://registry.npmjs.org/dsh-visureach/-/dsh-visureach-0.7.0-rc.3.tgz) | 02:51:49.240 · 495034 B | [abb0995e19944dfb9a638e7296250eafe22fb402](https://github.com/AporiFell/dsh-visureach/tree/abb0995e19944dfb9a638e7296250eafe22fb402/video_observer_offline060) | 67 / 208 |
| [GitHub Release 480047984](https://github.com/AporiFell/dsh-visureach/releases/tag/v0.7.0-rc.4) · [附件](https://github.com/AporiFell/dsh-visureach/releases/download/v0.7.0-rc.4/dsh-visureach-0.7.0-rc.4.tgz) | 03:12:47 · 499033 B | [0199b3f23847a7d263353f0034f9a7e7a5f9cb33](https://github.com/AporiFell/dsh-visureach/commit/0199b3f23847a7d263353f0034f9a7e7a5f9cb33) | 67 / 209 |
| [npm rc.5](https://registry.npmjs.org/dsh-visureach/-/dsh-visureach-0.7.0-rc.5.tgz) | 07:27:57.404 · 501652 B | [9b3a8d97fe67678a9011972bb0f298f8e5470bbf](https://github.com/AporiFell/dsh-visureach/tree/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060) · `npm/visureach` | 79 / 216 |

**复核方法。** [npm 元数据](https://registry.npmjs.org/dsh-visureach) 当时只有 `0.0.0-stage`、rc.3、rc.5，dist-tags 只有 latest。rc.4 版本端点返回 404，不能推断历史上从未存在。对两个 RC 的 tgz 原字节重算 SHA-1、SHA-512 SRI，均匹配 dist。用 [npm 注册表公钥](https://registry.npmjs.org/-/npm/v1/keys) 对 `名称@版本:integrity` 作 ECDSA/SHA-256 验签，每版两条签名均通过且使用同一 keyid。元数据未给 gitHead，注册表签名不证明构建来自特定提交。GitHub [Release API](https://api.github.com/repos/AporiFell/dsh-visureach/releases/tags/v0.7.0-rc.4) 的 prerelease、target_commitish 与 Git 轻量标签指向相符，附件原字节 SHA-256 等于 API digest。远端 `v0.7*` 只见 rc.4，rc.5 对应 Release API 为 404。

仅解析归档普通文件，去掉 `package/`，分别与提交的 `video_observer_offline060/` 同名 blob 比较，再只把 CRLF 转为 LF。三包剩余内容差异均为零。Git 独有 `.npmignore`、`verify_ic01.mjs`，rc.4/5 另有 `verify_media.mjs`。rc.4→5 归一化后仅 README、docs、图标、package.json 和 `mcp_stdio.js:42` 版本串变化。`download.js` 原字节换行不同，JS 主入口、integration、Python 文字实现原字节相同。归档原始哈希用于锁定安装，归一化比较只用于源码定位。

**后文行号约定。** 默认均指上表 rc.5 候选的插件子目录，与 npm 文件从第 1 行起一一对应。`根/` 表示该提交仓根。另列的对照均使用独立提交。

| 版本 | 行级证据与差异 |
|---|---|
| [main b961c696e121abcf7bd72f7f55fea20b4922d655](https://github.com/AporiFell/dsh-visureach/tree/b961c696e121abcf7bd72f7f55fea20b4922d655) | 根及插件 `package.json:1–8` 均为 dsh-visureach 0.6.1、private。`README_zh.md:12–22` 和插件 `docs/MEDIA_zh.md:7–31` 将 URL 和自动回退标为 rc.4 起。实际 `index.js:717–765` 直接索引路径，`integration.js:327–334` 要求 channel，`python/evidence.py:145–182` 整轨 CPU queue=30。Cloud 原检出 88d7bfed 的 0.6.0 也不能代表当前 main。 |
| npm rc.3 | `index.js:922–974` 直接传本地路径，无 download.js。`integration.js:432–438` 要求 subtitle 或 asr。`python/evidence.py:164–202` 未实现 auto，非 subtitle 分到音频，整轨 queue=30、容器起点、触边计入。绕过 schema 传 auto 不具有新版语义。 |
| GitHub rc.4 → npm rc.5 | [package.json:1–51](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/package.json#L1-L51) 导出主入口、IC-01、图标和本地化，附带 JS、Python、P2_24 与说明。包内 `README.md:15–23`、`docs/SETUP_zh.md:5–15` 仍称 main 为 0.6.0。`index.js:856–860` 加载标记硬编码 0.6.0，`mcp_stdio.js:41–44` classic 也自报 0.6.0。应核对归档、清单及实际 tools/list。 |

## 2　入口、授权与下载

**注册路径。** [cordis.patch.yml:1–24](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/cordis.patch.yml#L1-L24) → `index.js:844–855` → `ic01_plugin.js:18–31,53–98,128–134` → offlineApply。DSH 补丁默认 IC-01、动态披露，两工具在核心集合。实验条件 A 的白名单排除文字，`integration=false` 或 `textTrack=false` 也关闭文字。`amr_runtime.js:416–418` 仅包装 evidence_routes，`guide.js:59–78` 加提示与报错上下文。独立 [mcp_stdio.js:9–67](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/mcp_stdio.js#L9-L67) 读 JSON，离线默认静态 IC-01，可显式 classic。streamDb 另走 live，本报告限定离线。stdio 传工具 schema，调用直接转交参数，不能假定客户端已做所有校验。

| 项目 | 从配置到生效位置 |
|---|---|
| 工具输入 | `index.js:922–944,961,974–980,1018–1029` 的 `video_open` 要求 path，另接收 use_cookies、analysis。trim 后按 HTTP(S) 前缀分流，其余当本地文件。下载器解析 URL，仅接收 HTTP(S) 且拒绝 URL 用户名或密码。 |
| 开关和目录 | `download.js:4–16` 仅严格 false 禁用，DSH 补丁为 true。MCP 在执行前要求严格 true 且 downloadDir 非空，先对已存在目录 realpath 并核对授权根，本地文件也检查。DSH 默认 `cacheDir` 或 DSH 主目录下 `video-observer-offline-060`，其下 `downloads`，可用 downloadDir 改写。每次新建 `video-*` 目录。见 `index.js:291–313`、`docs/MCP_zh.md:13–25`。 |
| 下载进程 | [download.js:16–33](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/download.js#L16-L33) 优先 ytDlpPath，否则 pythonPath → DSH_PYTHON → 内置候选 → python，运行 `-m yt_dlp`。独立 argv，忽略外部配置、禁播放列表、限第一项、禁止模拟、关闭进度，`bv*+ba/b`，分轨合并格式 mkv。传 ffmpegPath 到 `--ffmpeg-location` 并前置其目录到 PATH。未保证每个源都输出 MKV。 |
| 字幕 | 仅配置非空 subtitleLanguages 才传 `--write-subs --sub-langs <配置值> --embed-subs --remux-video mkv`。没有自动字幕专用开关、语言可用性预检、嵌入结果核验或下载后语言选轨。工具参数没有同名覆盖项。 |
| 文件与回执 | 输出模板 `source.%(ext)s`，取 `after_move:filepath` 最后一行，解析后要求同目录、source 加字母数字扩展名及普通文件。成功后才交索引。返回 `downloaded_path`，stdio 渲染为 Downloaded 行。再次用本地路径可复用文件，再给 URL 则重新下载。索引键使用本地字节 SHA-256，下载路径不证明远端身份。 |
| 授权与失败 | `download.js:9–11,23–42` 仅 `use_cookies === true` 时要求操作方 cookiesFile 为绝对路径，复制到临时目录、chmod 0600、传副本，finally 尝试移除。默认不传。工具布尔值本身不能证明本人授权。下载失败尝试清除本次目录，分取消、找不到模块或文件、通用失败。下载成功后索引失败不在该清理范围内。 |
| 探测与重试 | `index.js:315–351` spawn 并收集 stdout/stderr，取消终止直接子进程，非零拒绝。包装层一次调用，无独立 URL 探测、站点或格式重试、认证自动升级、显式超时或重试预算。yt-dlp 自身行为随安装版本变化。文档提及 HTTP 567，代码未专门处理。视频与文本 ffprobe 均发生在本地阶段。 |

**防御建议，仅静态审查。** 保留分层授权，明确用户逐次同意、站点和保存权，优先匿名。由运行环境约束出站目的地及重定向、文件系统和进程资源。对最终产物再核验真实路径、链接类型、大小和媒体格式。统一超时、取消、临时副本清理与成功文件留存策略。`index.js:994–1003` 记录本地路径，工具输出、进程参数及错误尾部可能涉及敏感信息，对外只保留脱敏状态和摘要。未访问媒体目标或任何真实凭据，也未验证部署边界。

## 3　从本地文件到真实时钟

1. `index.js:434–440,470–548,975–1029` 对本地文件做 stat 和全文件 SHA-256。默认 IC-01、fullSourceIndex 开启且未请求 full 时走按需绑定。索引命中前仍获取运行时身份，核验摘要和运行时键，命中时将源路径重绑到本次文件。冷建后再次核源。会话绑定 manifest、账本、目录，返回时长、时基与 reused_index。
2. `ic01_tools.js:29–47` → [python/ic01_bridge.py:16–60](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/ic01_bridge.py#L16-L60) 选择显式 evidenweftPath、环境变量或 Python 可导入包。runtime_identity 指纹含 runtime、p1、插件 Python/vendor、解释器和图像库版本、ffmpeg/ffprobe 版本及 decoder 设置。没有强制校验某 Git SHA。`docs/SETUP_zh.md:5,15–25` 和 `根/docs/ALGORITHM_BINDING.md:90–104` 对应 [EvidenWeft 323df669bb806984e18c25b3a75756504d646491](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491)，分支 `integration/isi-01-02-candidate`，该仓 main `f3330a0a586adc794bc44794d8196b33f7d929e9` 根下没有 `evidenweft_runtime`。未确认用户安装的引擎版本。
3. `python/ic01_bridge.py:363–386,431–449` → [demand.py:81–89](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/demand.py#L81-L89) → [clock.py:30–84](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/clock.py#L30-L84)。ffprobe 扫 `v:0` 全帧，要求原整数 pts 与 pts_time 严格递增，记录 time_base、源 SHA 和帧号。视频起点取首帧秒，终点取末帧秒加持续时间。末帧时长缺失用相邻间隔中位数，单帧无时长报错。默认写 clock、manifest、空目录和 wave，标记 uncomputed。仅有音频的文件不能通过该默认入口。
4. `analysis=full` 进入 index_full。非 IC-01 全源模式走 `python/index_video.py:21,50` 和 `python/resumable.py:36–69`，按真实帧时刻采样且要求末帧时长。视觉分析的 [clock.py:101–136](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/clock.py#L101-L136) 可选择序号、缩放和转换像素格式。原图回源 `index.js:666–690,707–787` 复用时间池或探测 v:0。长片靠后目标可提前 3 秒 seek，核对 showinfo PTS 和时基，未通过则按帧序号解码 RGB24。这种重试限于视觉取帧。
5. 文本路径 `index.js:356–365,380–399,660–663,868–881`、`integration.js:88–134,165–174` 每次核对会话和全源 SHA。时间参数为源秒，缺省用视频范围，检查有限且 start ≤ end，再与视频边界钳制。区间完全在片外时可能反转，等长请求也未显式拒绝。uncomputed 时 `demand.js:15–25` 会计算 PTS 边界，但文字走 default，未触发视觉提名。`request.json` 临时传给新建的 `python/evidence.py text` 进程，finally 清请求目录。模块顶层仍加载 cv2、NumPy、Pillow 和随包 vendor。ffmpegPath 同时决定文字用的 FFmpeg 与同目录 FFprobe，缺省靠 PATH。引擎探测按命令名执行，需核实两处实际二进制一致。未见独立 ffprobePath 生效。

## 4　文字工具的真实分支

[工具定义和调用](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/integration.js#L432-L446) → [Python 分派](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/evidence.py#L364-L386) → [get_text_track](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/evidence.py#L167-L232)。工具 schema 的 required 为空。可传 start、end、cursor、page_size、query、channel。JS 只把源、窗口、channel、两条可执行路径、模型和语言交给 Python。channel 缺省取 auto，whisperLanguage 为空也取 auto，两个 auto 作用不同。模型和识别语言用配置，不接受每次工具调用的语言、模型、流索引或声道覆盖。

### 4.1　可判定的回退矩阵

| 输入或第一步结果 | 实际执行和可见状态 |
|---|---|
| subtitle / asr | 只尝试相应流。强制 subtitle 失败不会转语音，强制 asr 不先查字幕。非枚举值若进入 worker，则 ValueError → failed。 |
| auto，s:0 不存在 | subtitle 为 unavailable，继续探测 a:0。 |
| auto，字幕 FFmpeg 转换非零退出 | 内层捕获 CalledProcessError 返回 unsupported，继续 ASR。不会再找第二条可读字幕。 |
| auto，SRT 不存在、空、没有可解析的正长度相交 cue | 读取为空或过滤为空，subtitle 为 completed 且 items 为空，继续 ASR。上述正常返回的回退在语音结果上附 subtitle_status，未保留完整首步原因。 |
| auto，有任意相交条目 | 立即返回 channel=subtitle。即使正文 strip 后为空、仅有标记、错语种、部分覆盖、内容无关或 query 未命中，也不转 ASR，不逐句补洞。 |
| auto，字幕探测命令失败、JSON/起点转换异常、文件或解码异常 | 若异常越过递归函数则没有回退。外层 ValueError / CalledProcessError → failed，FileNotFoundError 或捕获到的 ImportError → dependency_missing。可能缺 channel 或 subtitle_status。顶层导入失败或未捕获的 I/O 错误可能直接变成工具错误。 |
| ASR，首音轨缺失、模型缺失、语言不合格式、有效时长非正、FFmpeg 非零 | 依执行次序为 unavailable、dependency_missing、外层 failed、unavailable、内层 failed。正常退出但无可解析 SRT 仍可 completed 且零条。不能据此断言静音、模型有效或所有段均成功。 |

**后处理与留痕。** `integration.js:14–20,35–48,63–78,138–154,438–445` 才按不区分大小写的子串匹配，分页默认 12、上限 40，默认紧凑预览至多 4 项，未筛数组在预览中只报计数。完整结果可用 result_ref 查回，含可用时的 unfiltered_items。completed 按实际通道保存，其他状态归 computed。completed / unavailable 另存 track_ref，present 由状态推导，不能区分无流和窗口无音频。`proof.js:5–37` 按会话账本、源 SHA、内容摘要存储，subtitle_text、transcribed_audio、stream_metadata、ocr_text 与视觉作用域分开。结果落盘发生在计算之后，未见请求前查找已算文字。OCR 单独取原图，见 `integration.js:422–430`。

### 4.2　首轨、偏移与模型

- **选轨**　`python/evidence.py:180–193,210–213` 只向 ffprobe 请求 `s:0` 或 `a:0` 的 index、start_time、time_base、codec_name 及 format.start_time。只取首个 stream。映射固定 `0:s:0`、`0:a:0`，未读取 language、default、forced 或其他轨道排序信息。首音轨不等于第一声道。subtitleLanguages 影响上游请求，whisperLanguage 影响解码模型，均无法按语言选本地轨。
- **字幕时钟**　容器起点 F 缺字段时取 0。FFmpeg 对整个首字幕轨转 SRT，没有按请求 seek。读 UTF-8 BOM 兼容文本，将逗号或点分隔的秒数加 F，不再加字幕流起点。令查询为 [L,H)，仅保留 `lo < H && hi > L && hi > lo`，字幕不截短。对正长度窗口是严格交叠。零长窗口可能仍命中跨点字幕。未核对逐包字幕 PTS 或纠正作者偏移。
- **语音入口**　`python/evidence.py:194–216` 要求 whisperModel 是本地文件，未预检 GGML 格式、词表、多语能力或滤镜支持。工作目录中先硬链接为 model.bin，失败改复制。语言只检验 `auto|[a-z]{2,3}`，不验证语言代码是否得到模型支持。起点 S = max(F,L,音轨 start_time 或 F)，D = H − S。输入前 `-ss` 为 S − F，解码 a:0，再 `atrim=duration=D,asetpts=PTS-STARTPTS`。只限制计算区间，没有做逐样本对齐验证。
- **CPU 与分段**　实际参数 `whisper=model=model.bin:language=…:destination=text.srt:format=srt:queue=15:use_gpu=false`，输出到 null，SRT 是旁路结果。插件没有显式指定重采样率、声道混合矩阵、VAD 模型、重叠窗、说话人或词级边界。`python/evidence.py:217–232,30–35` 在 SRT 局部时间上加 S，ASR 结束截至 H，再做相交检查，返回 source_time_offset、stream、估计区间、文本和模型文件 SHA-256。未保存实际识别语言、逐词置信度或音频包时钟。哈希在成功路径推理后读取原模型文件。
- **上游参考，未绑定用户构建**　[FFmpeg n9.0 格式协商](https://github.com/FFmpeg/FFmpeg/blob/d32b387f2b0a484599d4587d651891f0c63c4238/libavfilter/af_whisper.c#L436-L470) 要求 float、单声道和 WHISPER_SAMPLE_RATE，[whisper.cpp v1.8.3](https://github.com/ggml-org/whisper.cpp/blob/2eeeba56e9edd762b4b38467bab96c2517163158/include/whisper.h#L33) 定义为 16000 Hz。需要的下混或重采样交由滤镜图协商，实际转换链未知。[缓冲与尾段](https://github.com/FFmpeg/FFmpeg/blob/d32b387f2b0a484599d4587d651891f0c63c4238/libavfilter/af_whisper.c#L319-L428) 用帧 PTS 定位缓冲起点，满队列或末尾处理。15 秒是队列目标，单条输出时长由模型分段决定。[段时间与错误](https://github.com/FFmpeg/FFmpeg/blob/d32b387f2b0a484599d4587d651891f0c63c4238/libavfilter/af_whisper.c#L216-L271) 使用段 tick × 10 ms 加缓冲起点，内部失败分支可能只写日志并返回。[非多语模型](https://github.com/FFmpeg/FFmpeg/blob/d32b387f2b0a484599d4587d651891f0c63c4238/libavfilter/af_whisper.c#L155-L166) 在 auto 下可退至英语，显式非英语可能失败。参见 [FFmpeg 滤镜说明](https://ffmpeg.org/ffmpeg-filters.html#whisper)。本次没有调用任何二进制验证这些行为。

## 5　数据流与计算依赖

### 数据流图

```mermaid
flowchart LR
  C[DSH 配置或 MCP JSON 与目录] --> O[video_open]
  U[授权 HTTP 或 HTTPS 地址] --> O
  O -->|通过下载策略| Y[yt-dlp 与可选合并或字幕嵌入]
  Y --> F[本地媒体文件]
  O -->|本地路径| F
  F --> B[源 SHA 与视频 PTS 时钟]
  B --> V[会话绑定与索引]
  V --> R[开片回执与可选 downloaded_path]
  V --> T[video_text_search 源秒窗口]
  F --> T
  C --> T
  T -->|subtitle 或 auto| S[首字幕流转 SRT]
  S -->|auto 无条目且正常返回| A[首音轨裁切与 Whisper]
  T -->|asr| A
  S -->|字幕结果| P[源秒条目或状态]
  A --> P
  P --> Q[关键词过滤与分页]
  Q --> E[来源引用与账本]
  E --> H[摘要与详情回查]
  V --> I[按需原图与独立 OCR]
  I --> E
```

### 单次开片后一次文字请求的计算 DAG

```mermaid
flowchart TD
  A[输入及权限] -->|URL| D[下载与后处理]
  A -->|本地| F[文件 stat 与全量 SHA]
  D --> F
  F --> K[引擎身份与索引键]
  K -->|命中| B[校验并绑定]
  K -->|默认冷建| C[视频全帧探测与时钟和摘要]
  C --> J[写索引并再核源]
  J --> B
  B --> X[文字请求重新校验源与裁定时间范围]
  X --> W[临时请求与 Python 导入]
  W -->|auto 或 subtitle| P[探测 s0]
  P -->|有轨| S[整轨转码与解析]
  P -->|无轨| G[回退判定]
  S --> G
  G -->|保留字幕或显式 subtitle| R[合并状态与条目]
  G -->|auto 正常返回无条目| M[探测 a0]
  W -->|显式 asr| M
  M -->|有轨| L[检查并链接或复制模型]
  L --> T[seek 解码 裁切 重置时间与格式协商]
  T --> I[模型加载和队列推理]
  I --> H[SRT 解析 时间还原与模型摘要]
  H --> R
  M -->|无轨| R
  W -->|外层异常| Z[结构化状态或工具失败]
  Z --> N[结果或错误账本]
  R --> Q[JS 匹配与分页]
  Q --> N
  N --> O[渲染响应]
```

箭头表示前置依赖，条件边只选实际路径。滤镜初始化与解码内部顺序需以构建跟踪为准。auto 回退串行承担字幕和 ASR 成本，同一个 Python 调用内至多两次文本流探测、两次转换进程，不含工具内部行为和开片。显式通道只走一支。重复 query 或翻页也会重新到达计算层。FFmpeg、Python、工具往返的嵌套区间不能累加。

## 6　已有基线与证据强度

| 类别与固定来源 | 可以复核的事实 | 不能外推的内容 |
|---|---|---|
| 发行前功能记录，[根/docs/ALGORITHM_BINDING.md:92–104](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/docs/ALGORITHM_BINDING.md#L92-L104) 和 [verify_media.mjs:30–44](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/verify_media.mjs#L30-L44) | rc.4 记录 Node 24、Python 3.14、FFmpeg 9、多语 tiny、合成英语与本机 HTTP。rc.5 记录两项检查通过。断言检查下载字节、清理、ASR 至少一条非空且落在 0.1–6 秒、auto 选中指定字幕。 | 未提供分阶段耗时、逐词误差或完整运行收据。脚本在 Git 源树，未随 tgz 分发。本次没有复跑。 |
| 历史 CR-08 [Windows DSH](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/docs/cr08/bm01/CR08_WINDOWS_REGRESSION_REPORT.md#L24-L44) | M02，750 帧，默认 C 动态开片 1658.42 ms，explicit_full 92990.29 ms。两次显式文字通道均 unavailable。 | 绑定和全计算工作量不同，未提供本媒体链下载或 ASR 计时。 |
| Full-System Evolution [第一阶段计时](https://github.com/AporiFell/dsh-visureach/blob/3e165cfcd69232e7bdd3a8bac7a70cb63f22bb6a/docs/research/visureach-system-evolution/phase-1/measurements.md#L9-L32) 及 [文字检查](https://github.com/AporiFell/dsh-visureach/blob/3e165cfcd69232e7bdd3a8bac7a70cb63f22bb6a/docs/research/visureach-system-evolution/phase-1/measurements.md#L90) | 88d7bfed8f00f789d9249eb2f57b89075ee62c41，Linux，合成片 6 秒 72 帧，5 轮 stdio，冷开中位 1784.9 ms、同源重开 14.4 ms。另一次字幕回查成功，ASR 缺依赖。 | 旧 0.6.0 本地入口。冷热仅指产品缓存。不可作为 rc.5 的延迟或优化比例。 |
| 独立专项已归档的 [源码对照](https://github.com/AporiFell/dsh-visureach/blob/7468673ef2918035da267b49dafb1f1861ada493/docs/research/visureach-system-evolution/phase-2/versions.md#L27-L31)、[交接记录](https://github.com/AporiFell/dsh-visureach/blob/7468673ef2918035da267b49dafb1f1861ada493/docs/research/visureach-system-evolution/phase-2/handoff.md#L47-L84) 与 [断言](https://github.com/AporiFell/dsh-visureach/blob/7468673ef2918035da267b49dafb1f1861ada493/research/visureach-system-evolution/phase-2/compare.py#L43-L107) | 9b3a8d97 源码对照的两组合成时轴均有无关字幕，auto 返回 subtitle、total=0。每片两段裁切与全解 PCM 的 [0,40000)、[4000,40000) 样本一致。另有本机下载与字幕回查记录。 | 使用 FFmpeg 7.1.5，模拟 SRT，独立 PocketSphinx 对照。未测产品 Whisper，未验 npm 安装。MIE-01 只读引用。 |

**当前包数值基线为空。** 下载时延、吞吐与重试次数，冷暖开片、FFprobe 和字幕转换时延，ASR 载模、实时率、峰值内存、字错率和时间误差均未测。上表历史结果只作分层对照。静态可见的成本是全源读取、全轨字幕转换、重复启动、可能的模型复制和模型摘要。没有证据为它们排序。

## 7　独立边界及后续建议

**交叉依赖。** Full-System Evolution 的 [原算法线](https://github.com/AporiFell/EvidenWeft/blob/130cc68fc23d750a9fbc909ea5e81b8a558f9c41/docs/research/visureach-system-evolution/phase-1/algorithm.md#L3-L14) 与此处 IC-01 外部引擎和随包 vendor 不同。[多模态收据 RFC](https://github.com/AporiFell/EvidenWeft/blob/9ee5cbd27ae686872eb65fb6af805c694d465053/docs/research/visureach-system-evolution/phase-2/rfc.md#L3-L35) 可对齐尝试、观测、推断与来源隔离，但研究中的有理数包 PTS、PCM 词时刻、guard 和独立识别器不能填充产品缺失字段。其“第一条可读字幕”须与产品只尝试 s:0 区别。若后续调整 query 回退、轨道、缓存键、时间映射或引用结构，应冻结旧行为对照，与该专项协调 schema 和断言。PrediLoom 仅涉及未来按问题选择执行路径，无需参与本轮提取。未改变研究分支外任何文件，未启动正式 BM02 或 BM03/AKS。

**以下仅为待授权方案，没有执行。**

1. 固定 tgz SRI、引擎 SHA、系统、CPU 配额、内存、存储、工具和模型文件哈希、过滤器能力及配置摘要。DSH 与 stdio 分表。只用获准合成样本，以独立包 PTS、时基和顺序 PCM 作参考。包含零与非零起点、音频早晚、VFR、跨队列边界、长短片、立体声 48 kHz 与 mono 16 kHz。区分无轨、图形或空字幕、错语言、关键词不匹配、多轨顺序、重叠与断点。逐例预登记预期分支。
2. 分离输入与索引。网络部分须另获授权，仅用隔离本机合成源、匿名、无凭据。否则保持未测。固定字节文件分别测新进程空产品缓存、同进程同源重开、进程重启保留缓存。每组建议 5 轮冷启动，每轮 10 次热请求，随机化组顺序，保留失败和原始分布。记录页缓存未知，不清全机缓存。下载 URL 与重用 downloaded_path 分列。
3. 对同一范围比较 subtitle、auto 命中、auto 回退、显式 asr、重复查询、仅换 query、换页与相邻窗口。分别测 5、15、60 秒和全长。记录请求与实际通道、首步状态、原始项数、命中数、所选流与模型摘要。无另行推理授权时仅做静态方案，模拟输出、独立对照和真实 Whisper 严格分表。
4. 客户端单调钟从送出请求到完整响应。另列握手、下载提取和后处理、源哈希、runtime_identity、时钟扫描、索引读写、Python 导入、各次探测、全字幕转换、模型链接或复制、seek 和解码、滤镜初始化与推理、解析、模型哈希、结果存储及渲染。`integration.js:125–154` 的 duration_ms 在追加账本前取值，不能覆盖传输和全部写入。不能拆分的 FFmpeg 子阶段合并标注。
5. 每组报告 n、失败分母、各轮、中位数、范围，样本充分才报 p95。记录子进程数、CPU 秒、峰值 RSS、读写字节、缓存命中、实际音频秒数和 ASR 墙钟/音频秒。对照首末边界绝对误差、偏移漂移、截断、漏段、重复、字错率及分语言选轨正确率。空结果、无轨、依赖缺失和异常分别报告。公开物仅含可授权摘要。
6. 下一阶段指令宜先明确“无有效字幕”的判据、是否允许关键词未命中时额外转写、语言偏好与显式流号优先级、失败时是否跨轨，以及本地滤镜和样本授权。将“探测失败”和“无字幕”区分，保留来源、选择理由与估计时间。任何产品修订、正式基准、外站下载及付费服务均需独立指令。

**停止点**　MIE-01 仅完成第一阶段。后续实验、实现、合并与发布均未启动。
