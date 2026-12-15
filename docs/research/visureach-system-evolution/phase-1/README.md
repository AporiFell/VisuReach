# VisuReach 全系统架构审计

**第一阶段 · 2026-12-13 · 四仓库源码与合成工程验证**

一次默认离线观察由 **dsh-visureach 本地完成**。插件携带 EvidenWeft 的算法副本，先生成可查询目录，再按 Agent 选择执行测量或交付原图。PrediLoom 提供历史规划研究，Archive 保存可追溯材料。两者均未出现在当前产品的必经调用链上。

**优先检查哪些成本取决于工作负载。** 反复短查询先看 Python 进程启动和全片候选计算，首次建库先看前景统计与分析图往返。五轮合成回放中，8 个启动证据进程的请求占工具时间 57.74%，冷开占 24.96%。单独的 32 秒算法样本中，同向相位复用最多约省建库入口的 2.98%。这些都是分项诊断，未实施加速，也没有新准确率结论。

[完整计算图](observation.svg) · [实测与复核步骤](measurements.md) · [重复计算、瓶颈与上限](opportunities.md) · [检索与图](retrieval.md) · [Agent 和 Claim](agent.md) · [后续交接](handoff.md)

## 四仓基线与分工

环境初始均为干净的 `work` 检出，指向下列保存的 main 基线。逐一核对 origin 归属及远端 main 后，使用独立的 `research/visureach-system-evolution` 分支记录研究。下表的“专题”指向研究提交，源码定位以各自基线为准。

| 仓库与基线 | 运行角色 | 专题与实际入口 |
|---|---|---|
| [dsh-visureach](https://github.com/AporiFell/dsh-visureach/tree/88d7bfed8f00f789d9249eb2f57b89075ee62c41) `88d7bfed8f00f789d9249eb2f57b89075ee62c41` | 工具注册、源绑定、索引、分析、交付、收据和复核 | 本目录。宿主加载 [index.js](../../../../video_observer_offline060/index.js#L670-L706)，stdio 走 [mcp_stdio.js](../../../../video_observer_offline060/mcp_stdio.js#L8-L69) |
| [EvidenWeft](https://github.com/AporiFell/EvidenWeft/tree/f3330a0a586adc794bc44794d8196b33f7d929e9) `f3330a0a586adc794bc44794d8196b33f7d929e9` | 算法、证据契约及离线评测。产品加载自己的冻结副本，评测反向调用指定的产品目录 | [算法专题](https://github.com/AporiFell/EvidenWeft/blob/130cc68fc23d750a9fbc909ea5e81b8a558f9c41/docs/research/visureach-system-evolution/phase-1/algorithm.md)。`if16_research/nominate.py`、`if17_research/catalog.py`、`benchmark/run.py`。研究 MCP 读取预制包 |
| [PrediLoom](https://github.com/AporiFell/PrediLoom/tree/94847b1235caaeb28fa48026fdd9b9fa178d37fc) `94847b1235caaeb28fa48026fdd9b9fa178d37fc` | 离线有限问题定位、成本与覆盖规划。视觉研究依赖历史提交 | [规划专题](https://github.com/AporiFell/PrediLoom/blob/c99431418cfa947c8409f06cea1cecae5a7d54cf/docs/research/visureach-system-evolution/phase-1/prediloom.md)。`pl03/measurement.py`、`planning.py` 及 `routes.mjs`。历史路由要求的 relation_evolution 不在当前产品枚举中 |
| [EvidenWeft-Archive](https://github.com/AporiFell/EvidenWeft-Archive/tree/e4cacc25cde6c054dc13502efc87228bc4dee6ef) `e4cacc25cde6c054dc13502efc87228bc4dee6ef` | 离线资料、来源及历史分母。不同于产品本地会话快照 | [归档专题](https://github.com/AporiFell/EvidenWeft-Archive/blob/f40de29501bc74c3196a9112233593a2467c574d/docs/research/visureach-system-evolution/phase-1/archive.md)。`tools/package_release.py` 读取审核清单，统计脚本依赖既有收据 |

### 架构图

实线表示所选入口的调用、读写或数据传递。虚线表示代码来源、历史适配或人工审核，不代表在线服务间请求。

```mermaid
flowchart TD
  Host["图像宿主"] --> Offline["离线 apply 与工具注册"]
  Mcp["MCP stdio"] --> Offline
  Mcp --> Live["streamDb → live_plugin"]
  Simulator["live_ingest 模拟生产者"] --> Stream["SQLite 原图、水位和缺口"]
  Stream --> Live
  Offline --> Binding["源摘要、视频绑定与目标"]
  Binding --> Indexer["index_video 与 resumable"]
  Binding --> Tools["工具调用与扩展"]
  Indexer --> Vendor["产品内 vendor/P2_24"]
  Indexer --> Catalogue["目录、采样池和波形"]
  Catalogue --> Tools
  Tools --> Worker["evidence.py 与研究适配器"]
  Worker --> Vendor
  Tools --> Source["源时钟与原图缓存"]
  Tools --> Ledger["双日志、引用和版本"]
  Tools --> Client["工具结果和图像附件"]
  Ledger --> Viewer["本地证据查看器与复核"]
  Source --> Viewer
  Catalogue --> Viewer
  EW["EvidenWeft 共享源码"] -.-> Vendor
  Bench["EvidenWeft 评测与清单"] --> Indexer
  Bench --> Reports["离线评测收据"]
  Hist["Stage 18 等历史快照"] -.-> PL["PrediLoom 视觉与策略回放"]
  Reports -.-> Archive["经许可审核的 Archive 资料"]
  Archive -.-> Matrix["PrediLoom 能力表"]
```

**运行版本不能根据名称推断。** [包清单](../../../../package.json#L1-L37) 和 [索引导入](../../../../video_observer_offline060/python/index_video.py#L14-L23) 表明默认运行时从产品目录加载。两仓核心、合并、目录及三份适配代码经比对一致，`nominate.py` 仅末尾空行有别。产品 vendor 子树与 B0 相同，但 [评测入口](https://github.com/AporiFell/EvidenWeft/blob/f3330a0a586adc794bc44794d8196b33f7d929e9/benchmark/run.py#L25-L29) 对 `python/*.py` 与 vendor 文件的整体摘要不等于 B0 锁，该摘要也不覆盖 JS。实际默认检查拒绝该组合。只在明确的合成候选模式下验证跨仓生成，未替换任何基准。

## 一次观察走过哪些模块

下表是**按依赖展开的示例**。源绑定之后，Agent 可选择任意适用工具、回源范围、次数和停止点。带旧收据的会话可以直接复审，原图交付也不要求先完成关系图或语义查询。文件路径相对 [插件目录](../../../../video_observer_offline060/)，`V/` 代表其中 `vendor/P2_24/`。

| 模块与代码定位 | 输入 → 输出 | 状态和限制 |
|---|---|---|
| 入口与互斥 · `index.js:340–396,750–805` | 本地源及配置 → 按 SHA、采样、维度等选择目录，热载或建库 | 同目录合并在建请求，可用时加跨进程锁。重绑恢复最近目的，日志和绑定的键不同 |
| 源钟与全局解码 · `python/resumable.py:26–145` | 首视频流 → 严格递增源 PTS、时基、采样位置 → 所有缺窗共用一次顺序输出 | 默认 5 fps、30 秒窗，保留真实源序号和时间。上限导致的降级须显式报告。缺窗可恢复但可能仍需解码前缀 |
| 栅格特征 · `V/if16_research/common.py:18–35`、`V/p1/core.py:84–91` | 320 宽分析 PNG → OpenCV BGR、灰度、锐度、对比度 | 按窗持有，源帧身份不由缩放图替代。按需原图和分析图的预处理链独立 |
| 邻域配准、仿射和前景 · `V/if16_research/nominate.py:33–146` | 同窗目标与最多前后各 4 帧 → 平移矩阵、投影图与有效域 → 中位背景、残差、局部区域 | D1、D3、D5 共享前景。质量不足或配准不足可弃判。使用 warpAffine 的平移不代表估计了完整仿射 |
| 相邻比较与汇合 · `V/p1/core.py:52–82`、`V/if16_research/nominate.py:149–199` | 相邻灰度 → 分块、相位与有效残差 → D2、D4、D5。另以窗内时间锚产生 D6 | 两组计算顺序执行但共享输入。关闭维度在返回时过滤。各窗口不补跨界相邻像素测量 |
| 全局目录与导航 · `V/if16_research/select.py:25–45`、`V/if17_research/catalog.py:56–114`、`python/index_video.py:50–142` | 窗提名 → 按源帧无损并集 → catalog、index、wave、manifest、可选分析图 | 全量池保留未提名项。按时间排序，归并不丢证据根。发布前复验源。热开不加载过滤用 index.json |
| 证据检索与关系图 · `integration.js:156–285`、`navigation_links.js:8–75,134–238` | 帧、时间、根、区域、已存结果 → 目录比较边、路线、变化触发或空间图 | 三种图有不同输入。`navigation.py` 的 S 是 D3 结构数，Figure 2 统计投影关系对，二者不可互用。增量图要求目标原图收据 |
| 局部采样与原图 · `index.js:497–624,1478–1679,1721–1829` | 精确 ID、PTS 或时间范围和 count/fps → 真实源帧 → 原生 PNG、附件、收据 | 缓存缺失时精确解码，可尝试核验后 seek。默认有目标、理由与图像能力要求。每次最多 8 张或每页 8 槽，允许续读 |
| 局部特征与几何 · `python/evidence.py:35–80`、`python/local_observation.py:13–110` | 指定原图对或原型、样本及原生框 → SIFT、单应或局部和框外仿射、留出误差及残差 | 局部框与外部背景分开拟合。上下文不支持时保留不可评估。计算结果不算交付 |
| 语义及文本 · `integration.js:301–335`、`python/evidence.py:81–180` | 文本和分析区域 → 可选 CLIP 排序。原图、字幕或音轨 → OCR、字幕或 ASR 片段 | 分开记录模型、时间、轨道及状态。无模型或轨道不支持“未出现”的判断 |
| 观察记录 · `integration.js:337–375,433–481`、`observation_tools.js:68–96,158–251` | 引用、内容、范围、父版本及依赖 → 追加记录、争议、候选视图与状态链 | 近似外观不确立实例。过期依赖需复审。原图、裁图、计算、外部声明的支持范围不同 |
| Claim 和后续选择 · `integration.js:377–430`、`proof.js:62–96` | 引用或版本 → 重解原图和裁图父帧、核对来源，另查支持范围与依赖 | 已验证来源不自动验证语义、裁图像素或版本新鲜度。Agent 可补证、修订或保留未知 |

## 计算依赖 DAG

[放大查看 SVG](observation.svg) · [可复用的 Graphviz 源文件](observation.dot)

一次离线决策展开为 **55 个节点、81 条边**。按请求选择相应分支，多个条件入边可表示备选输入。前轮的收据、独立源时钟和已经返回的内容也可作为输入。下一轮读取前一轮已提交状态，故不把反馈画成同轮循环。省略锁、文件名等实现细节，强制顺序和可拆分等待见 [瓶颈清单](opportunities.md)。

![从冷建库和检查点恢复，经按需测量、交付、版本记录到独立复核的计算依赖图](observation.svg)

## 数据怎样成为可引用的证据

```mermaid
flowchart TD
  File["源 SHA、帧号与时钟"] --> Sample["源时钟与采样池"]
  Sample --> Candidate["窗内提名与根"]
  Candidate --> Catalog["目录、区域、端点与空白"]
  Catalog --> Analysis["分析图和测量元数据"]
  File --> Exact["按需原图与未采样 PTS"]
  Exact --> Compute["解码供测量"]
  Analysis --> Compute
  Compute --> Value["带通道和状态的计算结果"]
  Value --> Stored["vo- 引用与完整结果文件"]
  Exact --> Attachment["原图和附件的两份摘要"]
  Attachment --> Original["ev- 原图交付收据"]
  Original --> Crop["derived- 裁图收据及父 ID"]
  Original --> Ledger["会话、源、任务与双份日志"]
  Stored --> Ledger
  Crop --> Ledger
  Statement["ext- 外部声明"] --> Ledger
  Ledger --> Revision["版本、依赖、争议和状态"]
  Revision --> Review["范围、共同根和过期依赖"]
  Original --> Verify["独立解码并校验原图"]
  File --> Verify
  Crop --> Verify
  Verify --> Decision["独立判断或保留未知"]
  Review --> Decision
```

- **样本空间分开计数。** 主样本有 72 个源帧、31 个采样点、21 个目录帧、105 条提名。每轮 9 张原生缓存图、10 次原图交付、7 个唯一原图 ID。一次额外裁图不增加原图覆盖。MCP 返回的图像块只证明传输路径，不证明模型理解。
- **原图与附件分开校验。** 源文件、解码原图 PNG、剥离部分元数据后的附件、裁图、序列化计算结果有各自摘要。`viewer.js:14–29,49–65` 从日志和 manifest 生成本地视图，再核验原图文件。它不是证据生产者。
- **实时分支单列。** `python/live_ingest.py:63–160` 用本地视频模拟到达。SQLite 中帧或明确缺口和游标一同提交。`live_plugin.js:25–114` 只读已提交水位，不提供离线打开或 Claim 工具。续传不能把缺口变成已观察，模拟结果不能外推到网络直播。

## 验证边界与交接

两组合成输入通过默认离线 MCP 的 **32 个工具入口**，另测宿主替身、独立流式路径、跨窗恢复、精确 seek、六次单维关闭、跨仓候选建库、规划策略回放和本地归档打包。语义及语音识别只走到缺少本地资产的分支。没有真实模型观察、私有固定回归、正式 BM02 或 BM03/AKS。告警与未验证范围见 [实测记录](measurements.md) 和 [交接](handoff.md)。

研究提交仅含文档及图源和图。无产品变更、基准升级、原始媒体、日志或新 Release。本阶段到此为止。
