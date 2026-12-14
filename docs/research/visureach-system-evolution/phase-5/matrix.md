# 第五阶段 · 从开片到核验的可靠性矩阵

[结论、版本与交接](handoff.md) · [逐项摘要和工具名](observed.json) · [复跑](../../../../research/visureach-system-evolution/phase-5/README.md)

**读表。** T 为 v0.6.0 标签源码，A 为原审计基线，M 为固定的 0.6.1 主线源码，R 为 rc.5 源码。摘要中前缀分别为 `tag`、`audit`、`main`、`rc5`。实测指本轮通过对应断言，包括正确返回错误和未知。静读仅说明代码与配置意图。历史列不参与本轮计数。空白范围保持未验证。

## 1 · 下载、授权和保留范围

依据 R 的 [DSH 模板](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/cordis.patch.yml)、[stdio 入口](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/mcp_stdio.js)、[下载处理](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/download.js) 和 [开片与索引](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/index.js#L923-L1028)。历史正控来自[第二阶段交接](../phase-2/handoff.md)和[原检查](../../../../research/visureach-system-evolution/phase-2/download_check.py)。本轮没有运行下载器或用媒体地址发请求。

| 检查项 | 本次证据 | 历史证据 | 使用与验收边界 |
|---|---|---|---|
| D1 默认权限 | 静读。T/A/M 的开片只支持本地。R 的独立 MCP 默认不启用下载，需操作员明确开启且配置授权目录。R 的 DSH 模板启用下载，直接调用的配置语义单列 | 第二阶段 R 的真实 MCP 默认拒绝且服务无访问 | 按入口标示有效开关和输出位置。安装后的实际配置待验 |
| D2 合法输入与结果 | 静读。R 接收经授权的单条 HTTP(S) 视频，地址不含凭据。yt-dlp 交回成品文件后进入索引，位置回执与内容身份分离 | 第二阶段 R 的 stdio → yt-dlp → 本地合成片 → SHA → 字幕命中通过 | 仅对历史合成样本成立。外站、选质、重封装和认证站点未测 |
| D3 合法重定向及网络范围 | 静读。下载器负责传输。仅据产品源码不能验收每跳和最终目的地、非预期访问或内部目标限制 | 未作此项验收 | 保持未验证。建议宿主、下载器和部署网络统一授权范围，正常跳转也逐跳核准并明确结束条件 |
| D4 目录及路径 | 静读。MCP 由操作员声明根目录，开片前解析本地源或已配置的下载目录。下载处理另核成品位置和文件类型 | 第二阶段只验合法目录内正常落盘 | 建议将读写权限、最终成品和生命周期统一纳入部署检查。平台文件系统差异未验 |
| D5 匿名与空授权文件 | 静读。下载许可与使用登录资料分开。默认匿名，每次显式授权且由操作员提供配置才启用副本 | 第二阶段空格式头夹具，原件未变。注入执行器另核匿名和显式开关、0600 及字幕语言参数 | 未接触真实 Cookie。不能外推账号、跨平台文件权限或站点登录结果 |
| D6 临时副本与成品 | 静读。处理结束清理授权副本，下载失败清理该次目录。成功后保留成品供本地重开，后续索引是独立步骤 | 第二阶段成功路径仅留合成成品，副本已清理 | 未测异常停机、清理操作自身失败或下载完成后索引失败的端到端回收。建议区分可恢复文件与一次性文件 |
| D7 日志最小化 | 静读。下载失败有概括性提示，正常位置回执、会话账本和诊断仍需按本地资料管理 | 无端到端日志验收 | 公开摘要仅收状态、校验值、工具名和必要计数。建议宿主按用途保留最小字段和到期策略。未对所有日志出口作保证 |
| D8 正常取消与超时 | 静读。R 直接宿主可把执行信号交给下载子进程。仅凭 stdio 工具表不能确认用户取消传递或统一下载时限 | 未测下载取消 | 本次验证的是下表本地开片。传输超时、下载取消及其后重试继续未验 |
| D9 再次请求与复用 | 静读。R 每次下载准备独立目录，完成后以成品字节走索引 | 第二阶段只证明一次下载闭环 | 未测重复网络下载。缓存命中不能证明省去传输或成品字节相同 |

## 2 · 打开、重试和清理

以 [A 的索引](../../../../video_observer_offline060/index.js#L340-L396)、[M 的入口](https://github.com/AporiFell/dsh-visureach/blob/b961c696e121abcf7bd72f7f55fea20b4922d655/video_observer_offline060/index.js) 和 [R 的索引](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/index.js#L434-L566) 为准。重复测试使用固定配置。R 默认按需绑定源时钟，开片成功不表示已计算全片视觉特征。

| 检查项 | 本次实测与摘要键 | 历史或限制 |
|---|---|---|
| I1 正常输入 | T `smoke` 开片并查到 1 条字幕。A/M/R `order` 均由真实 stdio 开片，并用临时账本交叉核对源 SHA 与复用标志 | 全部为短合成片，无私有数据 |
| I2 同字节异名与同名异字节 | A/M/R `order` 依次打开英轨在先、异名副本、在原名放入中文轨在先的完整文件、再次打开。复用依次为否、是、否、是。四次都核对当前源与查询结果 | 每次完成写入后明确重开。未评价并发写入或跨算法复用 |
| I3 合成损坏 | A/M/R `damage` 均报工具错误，无完成清单和成功开片账目。恢复完整文件后新建，再次命中 | 仅一个不完整容器。旧内容的检查点目录仍在，完整文件重开后仍有 1 个。未判定长期回收，也未将它算作可用索引 |
| I4 正常取消 | A/M/R `cancel` 通过测试宿主在索引暂存阶段发标准信号。中止后无完成清单和开片账目，原字节重试新建，下一次复用，重试后暂存目录为零 | 第三阶段[研究原型](../../../../research/visureach-system-evolution/phase-3/bench.py)只提供设计参考。未测 stdio 取消通知或真实 DSH UI |
| I5 正常截止 | A/M/R `deadline` 由宿主给 75 ms 截止信号，均返回中止，无完成清单。重开和再次复用通过 | 截止可能早于建目录。时限仅是测试参数，不能据此估算生产响应时间 |
| I6 临时工作区 | `session` 检查各 stdio 子进程正常退出、独立临时目录为空。`recovery` 另核中止及重试后的工作目录。最外层合成材料随测试清理 | 进程临时文件、索引检查点、成功成品和会话账本有不同保留目的。建议给无后续重试的检查点明确保留期和回收状态 |
| I7 良性写入失败 | 本轮未注入写入故障 | [Archive 的 CP04 Windows 报告](https://github.com/AporiFell/EvidenWeft-Archive/blob/e7735762fd1abdf306a3c689bf4430e86d3575ee/bm01/research/isi-integration/ISI_HOST_ACCEPTANCE_REPORT.md)记载特征写失败时未发完成收据，重试恢复。不同宿主与版本，不能计入本轮 |

## 3 · 字幕、语音和 OCR

[合成器和逐包对照](../../../../research/visureach-system-evolution/phase-5/lab.py)使用 640×320、16 帧、4 fps 的 FFV1 和 16 kHz 单声道 PCM。源时基 1/1000，视频首 PTS 5000，音频 5625。两条字幕语言为 eng 和 zho，默认标志均为零，每轨各有两个 750 ms 的包，首 PTS 为 5375、7000。用 ffprobe 按语言逐包比对 PTS、时长和载荷 SHA-256，再核对全解 RGB、PCM 和视频帧时钟。容器 SHA 随轨序变化。只比较这些已验证的条件。

| 检查项 | 本次实测与摘要键 | 解读与限制 |
|---|---|---|
| S1 语言和轨序 | A/M/R `order` 中，查 [7.25, 7.50] 源秒内的 `Save` 和 `保存`。英文在先命中 [1,0]，中文在先 [0,1]。产品流索引均为 2。A/M 显式字幕，R 省略通道 | 两种语言始终都在片中。第一条字幕控制结果。`subtitleLanguages` 属下载侧，不能据此认定能选择检索轨或搜索全轨 |
| S2 缺口与关键词 | A/M/R `compact` 默认预览查询跨两句及中间空档。第二轨独有的中文词命中零，第一轨未过滤计数 2，回读第二句英文成功。R 仍返回字幕 | 区间有字幕时，关键词为空不会自动补查语音。文本和轨元数据的作用域分别为 `subtitle_text`、`stream_metadata` |
| S3 时间边界 | `boundaries` 检查 [6.124,6.5]、[6.125,6.5]、[6.126,6.5]、[6.5,7]、[6.5,7.001] 五组起止秒。A/M 条数为 1、1、0、1、1。R 为 1、0、0、0、1 | A/M 包含仅触边字幕，R 需严格相交。保留产品差异。两轨完整查询都还原到 5.375–6.125 和 7–7.750 源秒 |
| S4 缺字幕、缺音轨、缺模型 | `boundaries` 明确查无字幕轨返回 `unavailable`。有音轨未配置模型为 `dependency_missing`，无音轨为 `unavailable`。R 的 auto 在 [6.25,6.75] 空档转 ASR，字幕状态 `completed`。无字幕轨时转 ASR 并保留 `unavailable` | 一个空区间、缺轨、未能推理和零关键词命中要分别报告。没有据此推断静音或没说过 |
| S5 语音偏移和裁切 | R `simulation` 复用第二阶段 worker 对照，真实 FFmpeg 输出与顺序 PCM 的 [0,40000)、[4000,40000) 样本一致。模拟 SRT 局部 800、550 ms 都映到 6.425 源秒，末端均截至 8.125。模拟滤镜失败保留 `failed` | 本机 FFmpeg 无 whisper 滤镜，未配置 GGML。模拟只用于时标。第二阶段 PocketSphinx 是独立对照，真实 Whisper、词时间误差、多音轨选择未验 |
| S6 OCR | A/M/R `evidence` 在 PTS 7000 用真实 Tesseract eng 读取 DRAFT，原生框 [175,129,299,60]。无可执行文件 `no_ocr` 为 `dependency_missing`，缺语言数据 `ocr_retry` 为 `failed`，切回 eng 成功 | OCR 只支持文字，绑定该帧同一原生 PNG。Windows OCR 和多语言识别未验 |

实现参考为 [A 的文字 worker](../../../../video_observer_offline060/python/evidence.py#L126-L183)、[R 的文字 worker](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/evidence.py#L129-L232) 和 [R 的检索与记录](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/integration.js#L422-L455)。

## 4 · 可调用工具与证据

| 检查项 | 本次实测与摘要键 | 解读与限制 |
|---|---|---|
| M1 真实 stdio | `inventory` 实际握手、工具名、描述和输入 Schema。T/A/M 离线均 32 项，完整清单摘要相同。R 静态 42 项。`rc5.classic` 为 33 项，握手 0.6.0，含 auto | 工具名逐项见 [observed.json](observed.json)。所有测试的 stdio 均声明 `listChanged=false`。版本号本身不足以识别能力 |
| M2 动态与静态回退 | R `official` 跑官方 [verify_ic01.mjs](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/verify_ic01.mjs)。测试宿主初始 12 项，随后按会话展开，静态回退 42 项。另起真实 stdio，比对静态工具名并调用 `requirement_query`。测试宿主显式交付 4 图，元数据自动附图 0 | 动态作用域和交付数来自测试宿主。独立 stdio 的真实取图由 E1 验证。未做真实 DSH 安装或 Agent 自主调用评估 |
| M3 本地模拟流 | A/R `live` 均自报 0.5.0、5 项。6 次到达中保留一个显式缺口。水位从 6250 到 8750，可用原图从 5 到 15。续传前 5500 与 7000 均未交付，续传后 5500 仍缺，7000 的原图哈希与 RGB 通过 | 使用 [live_ingest.py](../../../../video_observer_offline060/python/live_ingest.py) 和 SQLite 模拟生产者。未测在线直播或长时间负载 |
| E1 源与原图 | A/M/R `evidence` 从英文轨在先的同一源取第 8 帧（从 0 起算），PTS 7000，时基 1/1000。核对整文件 SHA、交付账本、附件逐像素和独立重解原生 PNG。三线相同 | 源文件、原生 PNG、传输附件分别记账。PNG 交付可去除辅助块，原生和附件摘要不同。仅证明此帧和此源 |
| E2 派生和记录 | 由原图取 [16,16,48,48] 原生区域，1 倍。核对裁剪父 ID、父 PNG、裁剪附件哈希和独立 RGB。创建直接观察，再带原因和前版本修订，历史回读两版均在。原图与裁剪在 review 中同组，范围无冲突 | 原图可引用画面或区域，派生仅支持区域。OCR 和裁剪共用视觉根，不增加独立观察数 |
| E3 Claim | 原图修订按 revision 复核为 `verified`，原生与重解 SHA 一致。修订后同时引用原图和裁剪为 `mixed_evidence_scope`，父图通过，`crop_pixels_recomputed=false`。两次均为 `requires_independent_review` | 本轮额外比对裁剪像素由研究脚本完成。Claim 未代替该比对，也未替用户判定语义。色块无法证明保存动作或后端状态 |

R 比 A 新增的静态名称为 `amr_query`、`amr_refine`、`amr_scope`、`context_resample`、`evidence_view_pack`、`evidence_views`、`observation_query`、`reference_sample`、`requirement_expand`、`requirement_query`。R 的动态初始名称见 `rc5.cancel.initial`。R classic 相对 A 只多 `evidence_view_pack` 这个名称，参数和描述差异需另查清单摘要。发现工具不代表逐个功能均已验收。

### 单帧核对样例

| 对象 | SHA-256 |
|---|---|
| 英文轨在先的完整源 | `38d02bae180372883e566146467326a92c760c22ad9a03b6d512897ccaf31939` |
| 中文轨在先的完整源 | `1a35c85408da6cf7bddfb67a1e6c9115809ae02822f9cae928f4d8a997aa8fa7` |
| 英文轨在先，PTS 7000 原生 PNG 和重解结果 | `0e473d6cc3c06bf3118214d4a14876fa190cf2e9c62f1bbba9e6ff46a825b644` |
| 同一原图的 stdio 传输附件 | `ae950ecb70c6082040123e0d8007a200882d797d4623c6146a0009a58ea42236` |
| 同一父图的裁剪附件 | `002e660e974638e3ff77be1bd1c42b450684426778f7686581a944c905ff19e9` |

复查入口为 [A 的附件处理](../../../../video_observer_offline060/index.js#L466-L489)、[R 的附件处理](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/index.js#L635-L657)、[证据范围](../../../../video_observer_offline060/proof.js) 和 [观察修订、核源与裁剪](../../../../video_observer_offline060/integration.js#L337-L466)。每一项都可在[研究测试](../../../../research/visureach-system-evolution/phase-5/audit.py)中定位断言。
