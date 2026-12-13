# MIE-01 第二阶段 RFC · 先选对轨道，再决定是否切换识别模型

**决策提案，尚未实现。** 保留 rc.5 默认行为。新增策略先证明轨道、窗口和证据可复核，再评价按语种切换的净收益。即使只采纳选轨和回退契约，或保留固定多语模型，也可结束研究。本文的参数是事前假设。实际验收见[配对实验设计](PHASE-02-EXPERIMENTS.md)。

## 1　版本和入口

2026-12-13 UTC 从 GitHub 读取 [4dd5cec 的第一阶段审计](https://github.com/AporiFell/dsh-visureach/blob/4dd5cec403f808d691e9523bd0027eda65b83ddb/docs/research/mie-01/PHASE-01-AUDIT.md#L12-L80) 和[同次状态锁](https://github.com/AporiFell/dsh-visureach/blob/4dd5cec403f808d691e9523bd0027eda65b83ddb/docs/research/mie-01/RESEARCH_STATE.json)。Git blob 分别为 `7ebd4ec4dbb7f69ae172b6397ac76167a564bb39`、`cae89c72aaf186bccc76d7d7c0a1271a97b40a2f`。与工作树对应提交一致，审计文件 SHA-256 也与状态锁一致。

| 固定量 | 值 |
|---|---|
| 产品 A | [npm dsh-visureach 0.7.0-rc.5 原始 tgz](https://registry.npmjs.org/dsh-visureach/-/dsh-visureach-0.7.0-rc.5.tgz)，501652 字节 |
| SHA-256 | `92946a7f435860d704fde6046fd75dfd0b834a1af27cc48cf6145ebf3db0cc38` |
| SRI | `sha512-LA+kh6M4khA/v1HAWNticM7HVnojY1KfNo1YibaEIQ32OXiu76keFDC2gPckb8fnl+PlE7mzQP/LOFGAZDWHvA==` |
| 代码定位 | [9b3a8d97fe67678a9011972bb0f298f8e5470bbf 的插件目录](https://github.com/AporiFell/dsh-visureach/tree/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060)，外部引擎 [EvidenWeft 323df669](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491) |

本轮在内存重新校验原包两项摘要，79/216 个文件原字节相同，统一 CRLF 到 LF 后 216/216 对应。npm 无 gitHead，文件对应不能证明构建出处。main、MCP 版本字符串和既有研究计时均不替代 A。未安装、未执行媒体处理，所有 A 的性能和识别质量仍未测。

**当前调用。** DSH 或 MCP 的 video_open 绑定源文件。随后 [integration.js L432–446](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/integration.js#L432-L446) 默认 channel=auto，[evidence.py L167–232](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/evidence.py#L167-L232) 决定走首字幕或首音轨，返回后 JS 才筛 query。这里的 auto 决定来源，whisperLanguage=auto 交给识别器判语种。两者分别控制。

## 2　协议边界与多轨优先级

采用能力协商。没有声明新能力时保持原工具、参数、返回形状、分页和旧引用。新客户端仅在 tools/list 明示支持后请求可选 `media_policy.version=1`。不支持时向调用方返回 unsupported_policy，禁止向旧服务发送可能被忽略的选轨要求。以下均为候选字段，当前软件不接受这些承诺。

| 责任 | 输入 | 决策与限制 |
|---|---|---|
| 下载 | 现有 subtitleLanguages | 只影响 [yt-dlp 的字幕请求与嵌入](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/download.js#L16-L33)。不承诺存在、顺序、语种正确或本地选中。后续缺轨不得触发额外联网。 |
| 本地轨道 | `subtitle_stream`、`audio_stream` 各为容器全局 index，另有各自的 `preferred_languages`、`strict_language` 和 `role` | 全量探测，记录原标签、规范化 BCP 47、类型内序号、default、forced、评论、描述音频、codec、可解码性、时基和起点。按全局 index 映射。指定索引对绑定的源 SHA 有效。 |
| 识别 | 操作方 whisperModel、whisperLanguage 及显式 `route=fixed / built_in / external` | 固定语言约束优先，禁用自动改语种。只在允许自动判别且已进入 ASR 时运行语音活动检测（VAD）和语种识别（LID）。标签或字幕翻译语种只作提示，不得覆盖语音证据。 |
| 查询 | 原 channel 与 query，另有 `fallback=usable / on_query_miss`、`allow_asr`、`budget_ms` | 显式 subtitle 不跨到 ASR，显式 asr 跳过字幕。auto 可走下表。策略不得放宽宿主权限，预算取宿主与请求更小值。 |

**确定性选轨。** 源变更或探测异常停止。先验证显式索引和类型，选错、不可用或与严格限制冲突则返回原因，绝不静默改用其他轨。没有显式索引时先按允许角色筛选，默认排除仅强制字幕、评论和描述轨，允许显式选择。按偏好列表顺序逐项匹配完整标签、再匹配允许的同主语言，保留文字系统差异。严格模式排除未知与不符。宽松模式再排未知、其他语言，披露降级。组内 default 优先，再按全局 index 升序。字幕顺序尝试至首个有效轨，默认最多 3 条，未查完且无有效轨返回 scan_incomplete。音频只选一个，不自动换配音。没有合格音轨返回 no_eligible_audio。下载偏好、轨道偏好和识别语言均单独留痕。

### 2.1　auto 判定表

先裁到视频源秒半开区间 [L,H)，新策略拒绝空或反向窗口。字幕经解码、合法正时长及严格交叠检查，保留原文。仅在判空副本剥离格式标记和不可见空白，不用关键词或语种推断判断是否有文本。部分覆盖仍算有效，另报覆盖区间和空洞。未解析条目单独计数。多个失败按尝试顺序全记，不让末条覆盖前因。

| 情况与原因码 | rc.5 兼容路径 | 新策略 usable 的决定和增量成本 |
|---|---|---|
| 无字幕流 `no_stream` | unavailable 后尝试 ASR | 无需转换，进入语音准入 |
| 图形、转换非零或解析失败 `unsupported / parse_error` | 转换非零通常 unsupported 后转 ASR，无匹配格式可为 completed 空，异常可终止 | 区分条目不可读和工具故障。前者试下一合格字幕，耗尽才进语音。每次整轨转换都计入时延 |
| 仅空白 `blank` | 有时间条目可阻止 ASR | 尝试下一轨，耗尽进语音。保留原条目与判空规则 |
| 语种不符 `language_mismatch` | 忽略标签，首轨有条目即返回 | 优先查合格轨。严格模式耗尽进语音，宽松可返回其他语种并标注。未知标签另记 language_unknown |
| 窗口内无有效条目 `window_empty` | completed 空后转 ASR | 确认非解析错误，尝试下一轨，耗尽进语音 |
| 有效且匹配，或没传词 `hit / unfiltered` | 返回字幕 | 返回字幕，不启动 LID、ASR，不按句补洞 |
| 有效但全窗口无匹配 `query_miss` | 返回 subtitle，total=0 | 保留字幕与零命中，默认停止。只有下述显式策略可增加一次窗口语音计算 |
| 探测失败、流清单损坏、工具缺失 `probe_failed / dependency_missing` | 可越过递归直接失败，缺通道或首步状态 | 终止并记录阶段与可重试性，既不能断言无轨也不盲试其他流 |
| 预算不足、取消或候选未查完 `budget / cancelled / scan_incomplete` | 无同等策略保证 | 停止，标记未检查范围，保留已完成观察，不产生“无内容”结论 |

**显式补查。** `on_query_miss` 继承 usable，仅当 auto、非空查询、全部有效条目过滤后总数为零、初始页请求且按分页前总数判定、允许 ASR 且预算足够时追加语音。翻到空页、结果压缩或回看详情均不能触发。只对原窗口追加一次逻辑请求，包含后述有界降级。返回原字幕主结果及独立 supplement 引用、实际状态和增量资源。即使 ASR 命中也保留字幕 no_match。语音准入统一检查权限、轨道、时间可映射性、依赖和预算。失败保留前一步，未运行记录 not_run。缺模型不等于静音。

## 3　证据与时钟先行

每次调用区分 **尝试、观察、推断**。尝试可没有观察。一段对话可产生字幕和语音两条不同来源的观察。推断引用两者并可标冲突，禁止强行合并或相加置信度。字幕不能证明发言，ASR 不能证明事件发生。

| 记录 | 最小内容 |
|---|---|
| 包络 | schema、源字节 SHA-256、media_id、包 SRI、引擎与工具构建指纹、请求和裁后范围、授权作用域、策略与校准版本。禁止记录密钥、路径、原始 URL 和私密提示 |
| attempts[] | 请求和实际 channel、候选列表、全局流号、语言标签与匹配等级、排除理由、解码/有效/命中条数、首步状态、下一步原因、预算前后值、分段开销、失败阶段及 ref。记录首次失败，即使降级成功 |
| observations[] | 不可变 id、asset、root、流号、整数包 PTS、time_base、duration、来源和父引用、原始文本或受控内容引用、时间变换 history、raw 与 span、估计误差来源、scope、模型哈希及真实结果引用。只在本地受权域保存正文 |
| decisions[] | VAD 分数与区间、LID 原分布和校准概率、备选语种、混语或未知、选型、是否复用、拒绝理由。预测标签与人工参考字段分离，语言概率不代表逐字可信度 |

**映射规则。** 全程以整数 tick 和有理数秒计算。保留视频、字幕、音频各自的首 PTS 及容器起点 F。字幕包源时刻为 PTS × time_base。若转换得到相对 SRT，另存 SRT 原值、转换依据和所加偏移，禁止叠加两次起点。rc.5 字幕加 F，ASR 加 max(F,L,音频流起点)，这是旧实现假设。新策略保留请求 seek、实际解码首包、解码器延迟、裁切、重采样群延迟、补零与实际首个保留样本。每个连续 PCM 块记录 `(首样本序号 n₀, 对应源秒 t₀, 采样率 r)`，已补偿延迟时 `t(n)=t₀+(n−n₀)/r`。VAD 删除空隙后逐块映射，保留上下文与核心区间。边界跨断点先拆分。保存模型本地 tick、还原前后时段及裁后可见范围。

字幕量化误差、音频锚点误差、模型边界误差各自记录。未校准时 guard 为未知，禁止填零。缺时基、无法解释的偏移或间断返回 clock_unresolved，隔离文本，不发精确跨通道结论。名义区间交叠才允许比较，仅容差相交标 possible 和 unresolved。结果引用归属当次源与会话。计算缓存键含源、轨、变换、区间、模型、策略与语言版本，查询过滤单独按词与分页键处理。缓存命中仍核源并重新授权，不跨会话转移收据。

## 4　只有进入 ASR 后才运行的候选路由

```mermaid
flowchart TD
  A[通过语音准入并选定一条音轨] --> B[解码一次并建立 PCM 到源时钟映射]
  B --> C[VAD 与连续块切段]
  C -->|确定无声| Z[记录覆盖和无语音假设]
  C -->|语音候选| D[内置或独立 LID]
  C -->|不确定或过短| F[固定多语]
  D --> E[校准与混语检查]
  E -->|稳定且收益覆盖切换成本| G[语言专用模型]
  E -->|混语或低置信| F
  G -->|允许降级且有余量| F
  G --> H[去重与还原时间]
  F --> H
  F -->|不可用| U[未知或部分完成]
  H --> I[分通道保存尝试和观察]
  U --> I
  Z --> I
```

**分段提案。** 以下数字均为预登记初值，调参只能在开发集完成。单轨分块解码，保留输入布局与下混矩阵，初选 16 kHz mono。32 ms 帧，VAD 连续 3 帧 ≥0.60 开始，连续 10 帧 <0.35 结束。两侧各扩 160 ms，间隙 <250 ms 且无断点时合并。超过 15 秒在末 2 秒最低活动处拆，找不到谷底则保留 320 ms 双侧上下文。重叠区按词中点所属核心区间归属，只有段时间时保留歧义并计重复风险，不凭相同文字去重。整窗 RMS ≤ −55 dBFS 且活动概率持续低于 0.10 的整窗记 no_speech_candidate，单独评估误删。噪声或音乐不直接判成静音。

**语言证据。** 每 1.5 秒滑动一次 3 秒有效语音窗，尾窗保留。有效语音不足 1.5 秒仅在同连续块内借相邻上下文并标注，不能独自触发换模。对每种 LID 和精度分别在说话人隔离的校准集拟合温度 T，概率用 softmax(logits/T)，若只有完整概率向量可用 log(p) 代替 logits。保留其他语种的概率质量。只给标签或单一未经验证的分值时禁止专用路由。校准集独立于策略开发与最终确认，使用多类负对数似然最小化拟合 T。单独评估域外语言、近似语种与低信噪比，缺校准或分布漂移时回固定多语。

**切换条件。** 连续两个合格窗同一首选，校准概率 ≥0.90、前二差 ≥0.25、候选稳定时长 ≥4.5 秒才允许专用模型。相邻窗首选变更时先退出专用路径，将争议区域按混语处理。在语音谷底切换，连续两窗确认后才进入新模型。重叠语音、快速交替、多个强候选或无清晰边界统一送固定多语，允许输出 mixed / und。不得用上一句标签填补无信息片段。若无法可信判别，文本可保留而语种标 unknown。模型不可用或无授权则保留未识别区间，无自动联网。

### 4.1　三种计算选择与注册表

| 选择 | 可复用部分 | 必须计入的成本或风险 |
|---|---|---|
| 单一多语模型 | 同一实例、相同特征与默认语言检测 | 无专用权重切换。内置检测即使不暴露分数仍可能消耗时间 |
| ASR 内置 LID | 多语权重已在内存时可复用实例。仅在后端提供可验证的中间状态时才计入编码复用 | 显式检测可能重做编码。若只能在整段转写后得到标签，只能作为诊断或下一段提示。不能用已经生成的文本为本段节省推理记账 |
| 独立 LID | 共用 PCM 和 VAD 核心段，可先决定是否加载大模型 | 独立特征、加载、额外线程与内存、模型切换和错路由。多语兜底可能与专用模型重复载入 |

设剩余稳定语音为 d，固定和专用的单位音频秒成本分别为 Rm、Rs。仅当开发集保守估计 `d × (Rm − Rs) > 检测增量 + 额外切段与对时 + 载入/逐出/同步 + 预期降级重算` 且质量、内存、权限通过时，性能路径才换模。未知成本视为不满足。质量优先实验另立一臂，不能在看到结果后更换目标。最终按完整工具链实测裁决。

**示例决策。** 目标窗口有一条中文译文，查询英语原话未命中。旧模式和 usable 都只记 subtitle、query_miss。显式补查获准时，按 audio_stream 选择原声，另记 asr 尝试。若 LID 不稳定则走固定多语，若语音模型不可用则仅补记 dependency_missing。三个结果均不能据此断言原话未出现。

| 本地候选与公开依据（2026-12-13 查阅） | 拟用方式与准入条件 |
|---|---|
| [FFmpeg whisper](https://ffmpeg.org/ffmpeg-filters.html#whisper) 与 [FFmpeg 许可说明](https://ffmpeg.org/legal.html) | A 原样 CPU、queue=15、本地多语 GGML。当前输出没有经校准的分段语种分布。按实际构建和链接库核对许可 |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) 与 [语种检测接口](https://github.com/ggml-org/whisper.cpp/blob/2eeeba56e9edd762b4b38467bab96c2517163158/include/whisper.h#L373-L390) | MIT，作为 B/C/D 首选同一多语后端，检查检测前置条件和是否重复编码。计划使用同一 [Whisper small 多语原权重](https://github.com/openai/whisper#license)，原权重 MIT，另锁转换工具和 GGML 字节 |
| [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) 与 [许可](https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE) | MIT，CTranslate2 备选。返回 language_probability 不能代替逐窗校准。需核对转换、量化、GPU 依赖和迭代器完全消费后的耗时，同后端另做完整配对 |
| [Silero VAD](https://github.com/snakers4/silero-vad) 与 [SpeechBrain VoxLingua107 ECAPA](https://huggingface.co/speechbrain/lang-id-voxlingua107-ecapa) | VAD 仓标 MIT，独立 LID 模型卡标 Apache-2.0。冻结实际权重、标签映射、前处理与输出分数定义 |
| [Vosk 官方逐模型许可表](https://alphacephei.com/vosk/models) | `vosk-model-small-cn-0.22` 和 `vosk-model-small-en-us-0.15` 均列 Apache 2.0。仅为普通话与美式英语候选，其他语言回多语。不能从项目许可推定全部模型许可 |

**模型注册表最小字段。** 每条包含 id、角色、引擎与模型版本、来源永久链接和 revision、原始与转换后 SHA-256、转换命令摘要、运行库与代码/权重许可证及 NOTICE、允许使用范围、支持语言和文字系统、采样率/布局、分段上下限、时间单位、是否可导出完整概率、状态复用证据、校准集与校准器哈希、设备/精度、线程、冷载时间、峰值 RAM/VRAM、每秒成本分位数、回退 id 和禁用理由。未知值写 null。未核实许可或哈希不加载，未测成本不启用自动择优。以上为候选目录，未取得任何权重。

**拟定资源上限。** CPU 主层整个进程树 4 核、8 GiB RAM、并发 1。可选 GPU 单独成层，主机限制同上、单卡最多 6 GiB VRAM，禁止把 GPU 收益归给路由。保留 20% 余量，新模型预计占用超过 6.4 GiB RAM 或 4.8 GiB VRAM 时先逐出闲置专用模型，仍不满足就跳过切换。固定模型与至多一个专用模型可驻留，记录驻留时间和冷载次数。每分钟最多两次专用加载，超限回多语。未获准用 GPU 不启动该层。

**失败有界。** VAD/LID 缺失时在预算内按原窗口走多语，记录缺失与未检查段。专用模型错误最多一次同段固定多语降级，禁止循环。OOM 后释放失败实例，只有资源重新满足才可重试。源漂移、取消、授权失效立即终止。时钟不连续保持分块，不能定位则显式 unknown。超时只交付已核验区间和未处理清单，不能把空转写当成成功无声。无远程兜底。

## 5　与 Full-System Evolution 的接口协调

只读关联 [EvidenWeft RFC](https://github.com/AporiFell/EvidenWeft/blob/9ee5cbd27ae686872eb65fb6af805c694d465053/docs/research/visureach-system-evolution/phase-2/rfc.md#L7-L35)、[phase2.v1 结构](https://github.com/AporiFell/EvidenWeft/blob/9ee5cbd27ae686872eb65fb6af805c694d465053/docs/research/visureach-system-evolution/phase-2/evidence.schema.json#L1-L127) 与 [VisuReach 旧断言](https://github.com/AporiFell/dsh-visureach/blob/7468673ef2918035da267b49dafb1f1861ada493/research/visureach-system-evolution/phase-2/compare.py#L85-L107)。

- 可共享 source、media_id、attempts、observations、root、anchor.stream/pts/time_base/duration、span.start/end/guard、raw、history、quality、ref 和 parent。扩展 root 需能区分同轨同起点的多段、不同变换和模型，同时保留共同 PCM 父源以免重复计证。
- 旧 schema 固定 88d7bfed、特定插件树、三种夹具、模拟或 PocketSphinx 以及 ASR ref=null，且禁止额外字段。真实 rc.5 ASR 可有产品 ref，新策略还要表示未知 guard、多语片段与扫描不完整。另拟 `mie.media.v1` 研究记录，不能伪装成旧记录或改旧检查器。缺字段只输出不兼容原因。
- 旧断言要求无关字幕命中为零时仍返回 subtitle，边界恰好结束时 auto 走 ASR，未配模型时 dependency_missing。旧模式逐项保留。补查另建策略断言。先协调 schema 所有权、证据 ID 稳定性、语言编码、跨段去重、容差和授权预算，再决定是否让需求规划使用新状态。未覆盖、合并或执行另一研究线。

**停止点。** 下一步只建议先验证媒体契约与样本锁。是否开始、是否允许本地模型及任何生产变更，均待后续调度。
