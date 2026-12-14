# 版本化计算依赖和消除边

[研究约定与提交](plan.md) · [原 DAG](../phase-1/observation.dot) · [rc.5 入口](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/index.js) · [EW 实际算法](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime)

```mermaid
flowchart TD
 U[授权本地路径或已准许获取] --> H[修订 SHA 与流]
 H --> K[探测 全帧原始时钟]
 K --> D[按需绑定 完整 pool]
 K --> F[全量建库]
 K --> S[经典采样 只留子集]
 F --> M[解码 特征 配准 前景 提名]
 S --> M
 D --> R[需求和检索规划]
 M --> R
 H --> T[首字幕轨探测 导出 解析]
 H --> A[音轨 裁切 重采样 ASR]
 T --> Q[分窗 过滤 分页 文本证据]
 A --> Q
 Q --> R
 R --> I[授权请求 选原始 PTS]
 D --> I
 F --> X[另枚举时钟]
 S --> X
 X --> I
 I --> N[原图解码 原生图 附件 交付账本]
 N --> P[父引用与声明]
 P --> V[按引用独立核对]
 H --> B[另一源读取和解码]
 I --> B
 B --> V
 V --> E[核验结果与未知边界]
```

图为一次前向请求。后续建议建立新请求，不能把回看边写入不可变父链。节点标记 ①完全重复、②部分重叠、③上游已有、④语义不同、⑤独立核验。R 为 rc.5 默认按需，F 为同版 full，S 为同版经典。H 为历史私有包和单列 0.6.1 的共同经典结构，各版本不合并成本。以下频次为对应分支执行时，未拆时间为未知。实际测量见[成本表](performance-budget.md)。

| 节点与实现 | 输入 → 输出与频次/进程 | 已有复用、上限及资源 | 约束 |
|---|---|---|---|
| U mcp_stdio.trustedInputPath、downloadVideo | 路径或授权 URL → 成品，R/F/S URL 每开一次 yt-dlp，可另起合并进程。H 仅本地 | 同修订 k 开最多免 k−1 次重复传送①，落盘和临时分轨与大小相关，网络成本未知 | 有效授权、轨道、最新性、配额先决 |
| H indexVideo、assertSource | 字节 → SHA，开片、发布及工具检查，Node 流读 | 同路径非同修订，保留验证⑤。无额外视频副本 | 变更拒绝并重新绑定 |
| K probe_source、resumable.describe | SHA、v:0 → 流身份、整数 PTS、时基、时长，Python → ffprobe | 新建至少一次完整枚举，O(N)，S 另探元数据。实际 EW 只选相对流，研究端核对绝对号 | 段、末帧原时长与估计分开，缺失不可填成已知 |
| D bind_source | 完整时钟 → clock.json、全 pool，一次桥接 | R 的 uncomputed 已用 pool，新增时钟收益 0。按需另算需求窗 | computation coverage 不等于观看 |
| F/S index_full、index_video.main | 时钟、采样参数 → 目录、检查点、分析图，首次 Python/FFmpeg | F 全点，S 5 fps 及尾帧。已完成窗可恢复。输出与分析分辨率和帧数相关 | 不能替换采样相位、方向或维度 |
| X sourceTimeline | 绑定 → 完整 PTS 表，F/S 首次取图另起 ffprobe | ③至多免 1 次，已有 binding.timeline 供后续用。F 关系计算另有探测，不计入该收益 | 禁用样本表冒充原表，需独立完整性依据 |
| T get_text_track | 修订、s:0 → 元信息与派生 SRT，每请求 Python、ffprobe、FFmpeg | ①同配置 q 次最多免 q−1 次，留存 O(导出长度) | 不得称原始字幕字节，流序变更失效 |
| Q get_text_track、integration.page | SRT、偏移、端点 → 条目、页和引用 | ③解析至多省 q−1 次，条目占 O(条数+文字)。过滤和留证逐次执行 | H 闭端无 auto，rc.5 严格相交，空窗决定 auto |
| A text worker | a:0、窗、模型 → 估时 SRT。Python 与 FFmpeg，重采样在滤镜内未拆 | ②重叠 PCM 不保证相同上下文。模型临时链接或复制，推理未知 | 语言、裁切、队列④，不能推出视觉发生 |
| M raster_stream、nominate、pair_metrics | 源窗 → BGR/灰度、特征、有向配准和仿射、掩膜前景、维度支持 | 窗内每帧或有向对，Python/OpenCV，已有局部共享。额外收益至多同输入重复准备，像素 O(WH×窗长) | 支撑窗、方向、框、掩膜、协议④，不能复用最终结论 |
| R demand、ic01_tools、PL bridge | 请求、当前覆盖、约束 → 需求、候选，按需 JS/Python | 规划和视觉测量分开，重复查询可用既有计算单元。目录页非原图 | 允许中止、改窗、再采样，无法判定须显式保留 |
| I/N delivery_request、nativeFrame | PTS、流、修订 → 解码、PNG、附件、账本。每个缺帧常起 FFmpeg | ②已有原图命中、短片冷 ID 批取与重采样批取。k 个冷 PTS 同批最多免 k−1 次启动。磁盘与所选 PNG 成正比 | 支撑解码帧不可计为观察，交付按原序 |
| P saveResult、ledger | 原图、测量、查询 → 内容引用和事件，每工具一次 Node 处理 | 已有按内容寻址，引用可相同，交付记录须新建。输出随请求增长 | 目标、父链、权限和未知分离 |
| B/V claim_verify.verifyOriginal | 当前引用、绑定源 → 重新解码、核 PTS/尺寸/摘要，每唯一父一 FFmpeg | ⑤同次已有 checkedOriginals，可独立合批，临时 PNG 随批大小增长 | 不读已交付 PNG 作真值。核源不裁决语义 |
| E mcp_stdio.dispatch | 文本/图 → JSON/base64 和客户端，逐请求 | 保留全部请求与发现。编码工作随附件长度增长 | 只对当前调用生成附件，不能复用票据 |
