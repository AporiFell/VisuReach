# Agent 如何取得、记录和复核视频证据

第一阶段 · `AporiFell/dsh-visureach` · [基线 88d7bfe](https://github.com/AporiFell/dsh-visureach/tree/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060)。下文行号均相对 `video_observer_offline060/`。以默认离线分支为主，单列流式分支。没有模型观察轨迹，无法把某次实际 Agent 调用归因于规划失误。

**首要发现**　一次读三张不同原图可以触发三次 FFmpeg，重复三个采样槽指向同一张冷图也可以触发三次。二者的消重条件不同。另一个关键边界是，原图来源校验、观察版本有效性、陈述是否成立需要分别判断。合成验证中，已经被修订的旧记录仍然可以通过原图校验。

## 入口与状态归属

| 路径 | 输入、输出和状态 | 源码 |
|---|---|---|
| 宿主 | [包入口](../../../../package.json#L7-L10) 导出 `index.js`。[默认配置](../../../../video_observer_offline060/cordis.patch.yml#L4-L11) 设 5 fps、无帧数上限、启用目的与覆盖查询。宿主提供工具注册、模型模态和附件服务，`apply` 注入 JS 后端。指南提供可选示例和错误恢复。 | [index.js:638–692](../../../../video_observer_offline060/index.js#L638-L692)，guide.js:54–86 |
| MCP stdio | `streamDb` 决定加载离线或流式入口。离线打开前解析授权目录。一个进程复用一个随机 Agent ID 和 session 对象。逐行等待 `execute → render → JSON-RPC`，把当次附件转成 Base64 后清空暂存。适配器声明图像能力，客户端实际接收和阅读仍需另证。 | [mcp_stdio.js:8–69](../../../../video_observer_offline060/mcp_stdio.js#L8-L69) |
| 视频绑定 | `video_open` 按源 SHA、索引版本、采样率、上限、是否保留分析图、禁用维度找索引。命中仍读 manifest、catalog、wave 并建立帧映射。未命中按目录合并构建，暂存检查点，复核后改名。打开时尝试归档会话日志，恢复该视频最近目标并替换当前绑定。 | index.js:262–295、323–397、694–703、750–805 |
| 会话、任务、图像 | WeakMap 键是 `exec.agent.session` 对象，日志文件按 Agent ID 命名。非空有效 `observation_goal` 每次建新任务。观看历史按日志和视频跨任务延续。重新启动 MCP 会产生新的 ID，磁盘索引命中不能推导有上次收据。 | index.js:38–48、412–441、1072–1129、1193–1245 |
| 流式旁路 | `python/live_ingest.py` 模拟生产者，先读全片 PTS，再按到达顺序事务提交 PNG 或缺口和游标。独立 `live_plugin.apply` 只读 SQLite 快照，`live_status / live_catalog / live_wave / live_read` 返回水位、提示、原图及 `live-` ID。此处没有离线日志或离线 Claim 工具。 | [live_ingest.py:63–160](../../../../video_observer_offline060/python/live_ingest.py#L63-L160)，[live_plugin.js:25–114](../../../../video_observer_offline060/live_plugin.js#L25-L114) |

## 从候选到可复核陈述

图中实线表示数据输入，虚线表示可选决策。每次调用各自检查前提，图中没有隐含的固定观看配额或必须走完的工作流。

```mermaid
flowchart TD
  Open["video_open · 绑定源和索引"] --> Meta["目录、变化、关系与文本线索"]
  Open --> Goal["本任务目标或恢复的目标"]
  Meta -.-> Choose["Agent 选择原始 PTS 或时间窗"]
  Open --> Choose
  Goal --> Read["delivery_request / source_resample"]
  Choose --> Read
  Read --> Native["定位、解码或取原生 PNG"]
  Native --> Attach["附件摘要、尺寸和源复核"]
  Attach --> Log["日志中追加原图收据"]
  Log --> Render["渲染图像块并返回调用方"]
  Log --> Crop["裁图收据与父 ID"]
  Log --> Typed["解析引用类型及支持范围"]
  Crop --> Typed
  Meta --> Stored["保存扩展计算结果及通道"]
  Stored --> Typed
  Typed --> Rev["追加观察版本、依赖与争议"]
  Rev --> Review["审查旧版本、共同来源与引用范围"]
  Rev --> Verify["独立重解原图或裁图父帧"]
  Log --> Verify
  Review -.-> Decide["Agent 独立判断、补证或保持未知"]
  Verify -.-> Decide
  Render -.-> Decide
```

### 导航和取图

1. `catalog_search` 默认扫采样池，指定维度才要求提名。`wave_query` 依窗口筛选、排序，另列未观察段。二者都重读源摘要报告版本，均不交付图像。前者没有对应的日志追加，后者会写日志。不能从日志还原所有调用。见 index.js:860–912、965–1035。
2. `evidence_search` 检索提名和分析坐标，`evidence_graph` 查直接比较、入边和共享根。`evidence_routes` 汇合来源、历史、已完成扩展结果，按请求构建邻接并遍历，也能比较两时刻的提名角色。共享根、时间相邻和同窗邻居各有不同含义。未命中的端点与不可读结果单列。见 integration.js:225–285、[navigation_links.js:8–75](../../../../video_observer_offline060/navigation_links.js#L8-L75)、84–238。
3. `relation_figure2` 的目录查询可直接用冻结分析图，增量目标要有同 PTS 原图收据并核对 PNG 哈希。上下文解码、`visual_compare`、`change_recheck` 和 `compare_object_views` 的计算本身不增加观看数。后者可共用原图，仍须保留每个原生矩形、原型、样本、上下文与比较方向。见 integration.js:151–222、287–300，observation_tools.js:98–155。
4. 原图入口先核源、检查理由、图像能力和默认目的门槛。`delivery_request` 每次至多 8 个不同帧，先处理池内 ID 与池内 PTS，再处理池外真实 PTS。混合请求应按返回清单配图。`source_resample` 按源秒裁范围，`count` 逐目标找最近帧，等距时保留先遇者，可重合。`fps` 按节拍遍历真实帧。默认扩展模式每页最多 8 个槽，可续页。两种采样规则不可互换。见 index.js:497–532、1480–1534、1606–1642、1721–1770。
5. 原生缓存位于该索引目录的 `native/frame_<序号>.png`。冷读长片且首目标离起点至少 30 秒时可尝试提前 3 秒定位，核对全部输出 PTS 和时基，不满足时回到从头按解码序号选帧。多缺帧的 `nativeBatch` 默认排序去重、单次前向解码、按原请求映射返回。见 [index.js:534–624](../../../../video_observer_offline060/index.js#L534-L624)。
6. `attachPng` 保留结构和像素相关 PNG 块，核附件 SHA、类型和尺寸。`delivery_request` 另对照 probe 尺寸。两条离线原图路径分别记录源 PNG 哈希与附件哈希。`ev-` 取 Agent ID、源 SHA、PTS、时基、原 PNG SHA 组合摘要前 12 个十六进制字符，不含任务号。短 ID 用于定位，复核保留完整摘要。写收据早于传输完成，`watched` 是工具侧交付计数，不能证明模型已理解画面。见 index.js:450–489、1539–1604、1644–1680、1771–1830。

### 证据类型、记录和验证

| 问题 | 实际依据与限制 |
|---|---|
| 持有哪些原图？ | `evidence_list` 按 `ev-` 合并，`observation_coverage` 统计该源范围内交付记录中的帧次。采样数、提名数、交付次数、唯一 ID 数分开报告。裁图不增加原图观看次数。分组采用采样间隔，未观察区间保持未知。index.js:169–199、1204–1319、1355–1375。 |
| 引用支持什么？ | [proof.js:5–39、62–96](../../../../video_observer_offline060/proof.js#L5-L96) 将原图映射到 `visual / visual_region`，带父收据的裁图仅到 `visual_region`，OCR、ASR、字幕、轨道元数据分别到对应文字或流范围，计算到 `measurement`，外部声明到 `external_statement`。扩展结果 `vo-` 以通道、源 SHA 和完整数据的 JSON 摘要命名，按日志与源隔离。可取回仅表示结果存在，还要看状态与实际支持。 |
| 能否修改已有观察？ | `observation_record` 对 direct 要求非空且每项引用都允许指定范围。修订要求当前版本与原因，保留前版。依赖必须已经存在。争议追加到原版本。候选视图及非 unknown 的状态要求该 PTS 的原图收据，状态列表显式保留时间缺口。integration.js:337–375、467–480，observation_tools.js:30–49、68–96、158–192。 |
| 哪些结论须再审？ | `observation_review` 遍历上游及下游、链接状态和争议。对提交的 final_claims 检查共同帧根、未知或陈旧版本、引用范围、声明的细节是否原文出现。遗漏项由 Agent 标记。该检查不能自动判断语义矛盾或物理身份。见 [observation_tools.js:194–251](../../../../video_observer_offline060/observation_tools.js#L194-L251)。 |
| 哪些字节已经复核？ | `claim_verify` 指定版本时采用其引用，或直接传 ID。按 PTS 回查帧号，以独立 `decodeFrame` 重解，比较源 PNG SHA、帧号及 probe 尺寸，调用内按原图 ID 去重。全部原图通过才是 `verified`。不匹配或无效引用可为 `failed`，包含合法异类引用一般为 `mixed_evidence_scope`。裁图仅验父帧，结果摘要不意味着算法重跑，语义始终需独立复核。见 [integration.js:377–430](../../../../video_observer_offline060/integration.js#L377-L430)。 |

扩展工具经 [integration.js:77–109](../../../../video_observer_offline060/integration.js#L77-L109) 统一核源、执行、按需保存结果、记账并输出预览。成功路径的 `duration_ms` 在最终 `extension_call` 追加之前取值，不包含该次追加、预览渲染与传输。基础工具也没有这一统一计时。各模块耗时不能只用此字段还原。

默认日志的每次读写都进入按文件排队的 `recover`，并行读取两份 JSONL，再解析、合并、排序及必要时修复。追加前重验修订前提，先同步副本再同步主本。进程锁由 SQLite 事务提供。[journal.js:29–99](../../../../video_observer_offline060/journal.js#L29-L99)、process_lock.js:12–35。插件加载与打开视频时的本地日志快照另有队列，内容去重仍需读文件算哈希，和研究仓库的归档发布无运行时关系。见 index.js:97–160、694–703、754–764。

## 合成入口核对

Node 24.22.3、Python 3.12.14、FFmpeg 7.1.5。临时目录生成 `ffmpeg -f lavfi -i testsrc2=size=128x96:rate=8:duration=2 -c:v ffv1 synthetic.mkv`。直接加载 `index.js.apply`，注入临时缓存、Python 解释器和 `sampleFps=2`，其余开关取默认值。宿主替身收集注册工具，声明 image 模态，按收到的字节算 SHA 和尺寸返回附件引用。调用真实 `execute` 与 `render`。计数在外层记录 Node 的 `spawn`、指定源文件的 `createReadStream` 以及附件保存次数，不含 Python 内部子进程、操作系统物理读盘或模型耗时。两次独立空缓存执行的基本序列结果一致。

离线注册 32 个工具。打开后源 16 帧、池 5 帧、提名 5 帧，时基 1/1000。记录目标并查询目录后依次执行下表，第三行后插入裁图、记录复核、路由和详情查询，未提前解码最后三帧。第三、四行后及重开确认新目标后各查一次覆盖与证据列表。

| 读图输入（秒窗或整数 PTS） | JS 源摘要扫描 | ffprobe | FFmpeg | 原图交付槽 / 本次唯一 ID |
|---|---:|---:|---:|---:|
| delivery，PTS 0、500、125 | 5 | 1 | 3 | 3 / 3 |
| 相同 delivery，热缓存 | 2 | 0 | 0 | 3 / 3 |
| resample，0.75–1.5，count 4 | 3 | 0 | 1 | 4 / 4 |
| resample，1.625–1.75，count 5 | 3 | 0 | 1 | 5 / 2 |
| resample，1.87–1.875，count 3 | 5 | 0 | 3 | 3 / 1 |

- 第三行后 `watched=10`、`evidence_list.total=7`。同一 Agent 另开目标再重开视频后，索引复用、最新目标恢复，两个数字分别为 18 和 10。此时两份日志逐字节相同，27 条连续事件，含 9 条 `extension_call`。不能用事件数代替调用数。
- 首帧裁图 `[2,2,16,16]` 放大 2 倍。创建原图 direct 记录和依赖其版本的推断，再以原图及裁图修订为区域记录。提交一个依赖该推断版本的 final_claim，以原图和裁图为全图 visual 引用，检测到 1 个陈旧上游版本、1 组共同帧根、1 个范围不符。旧版原图验证为 `verified`，新版为 `mixed_evidence_scope` 且 `crop_pixels_recomputed=false`，各启动一次 FFmpeg。
- `evidence_routes(channel=original,page_size=12)` 命中 7 项，预览 4 项，返回游标 4。`evidence_detail` 读取该结果 items 目录得到 7 项。重开后两次相同 `visual_compare(0,500)` 分别启动 2、0 个 ffprobe，各启 1 个 Python，返回相同结果引用。候选在 0、500 两点的状态查询保留 1 个未知间隔和 1 个需复审版本。
- 独立流式试验使用相同合成输入，`live_ingest.py --speed 0 --frames 6 --drop-frame 2` 后用 `live_plugin.apply` 查状态、目录、波形和原图，再以同库续采至结束。注册 5 个工具。水位 625 → 1875，可用帧 5 → 15。请求 PTS 0、250、500、1000 时，首轮缺 250 和 1000，续采后仍缺 250。缺口后 375 的差分为 null。该模拟只验证提交边界。

## 可释放的计算预算与约束

下表是同一输出契约下的**局部工作量上限**。各行开销重叠，不相加。没有把进程数、扫描次数或图像槽换算成端到端加速比。所有建议均未实现。分批、调用顺序和停止时点仍由 Agent 决定。

**可避免的往返**　若 Agent 已确定同一目标下的 n 个互异 PTS，且没有看图后再决策的依赖，逐张调用改为现有的每批最多 8 张，可省至多 n−⌈n/8⌉ 次工具往返。按现有实现，这也能省去相应的成对入口与出口源扫描，冷帧仍逐张解码。另一个例子是已有完整 PTS 却反复从目录找同一帧，保留目录结果即可省去同一绑定下的重复查找。需要更新版本信息、补看或核对不确定处时不适用。

| 机会和位置 | 何时发生、最多能省什么 | 必须保留 |
|---|---|---|
| 合并冷读，index.js:574–624、1539–1642，integration.js:206–212 | `delivery_request` 和 `change_recheck` 循环逐张 await。若 m 个不同冷帧可在同一窗口单遍解码，正常无回退时最多减少 m−1 次启动和 m−1 次冷帧发布前源扫描。对应上表第一行各 2 次，单个 8 帧 delivery 各至多 7 次。远隔时间可能多解中间帧，应独立估算。 | 逐帧序号、顺序、PTS、原图哈希、源不变性、失败回退和逐槽收据。多缺帧 resample 已批读，其正常单次启动无进一步合批收益。 |
| 共享单个在途解码，index.js:596–600 | 当只有一个缺失序号，`Promise.all` 仍按原行调用。r 个冷槽同帧至多省 r−1 次重复解码与对应发布检查。末行可省 2 次，附件和交付数仍为 3。热缓存可再省的解码为 0。 | 仅合并同源、同解码条件与帧序号的操作，失败清除在途状态。不得对采样目标或收据去重。 |
| 共享时间线初始化，index.js:497–517、1499–1502，integration.js:129–135、291 | p 个并行冷 `exact` 可重复启动 p 个探测，至多省 p−1 次，此次实见 2 → 理论 1。绑定内建一次 PTS 映射后，Q 次 exact 的全表查看可从 QN 降到 N 加 Q 次查表，N 为源帧数。 | 保留严格单调性、缺失检查与取消语义。重绑要重新确认来源。热探测已无重复。 |
| 扩展计算复用，integration.js:35–109、118–127，proof.js:15–59 | 默认预览只展示最多 4 个 items。若已保存结果包含目标字段，先读 `evidence_detail`。同一计算 K 次至多省 K−1 次 worker 启动与对应计算，此次同向比较可省 1 次。原工具只保存当前页时不能假设有全量数据。 | 完整原图与参数签名、方向、算法和依赖版本、通道及结果状态。读取详情仍有源扫描与日志成本，逐字段往返可能增加。 |
| 复用索引与历史，navigation_links.js:8–75、134–170，journal.js:76–97 | 同一目录 K 次邻域查询最多减少 K−1 次静态拓扑构建，仍合并新收据。同一有效日志前缀每份 B 字节，K 次对该前缀的重复恢复最多省 2B(K−1) 字节逻辑读取。新增事件、竞争、损坏或重建另计。 | 不能只凭时间戳跳过源摘要或将不同 Agent 的观察混用。日志追加顺序、锁内校验、双份同步、冲突恢复均为约束。 |
| 修订图，observation_tools.js:223–246 | 当前为每个选中版本重新遍历其他版本的祖先。R 个版本全选时仅下游判定即调用 R(R−1) 次顶层祖先遍历。单次查询若每版本缓存一次，R≥2 时最多减少 R(R−2) 次此类调用。若只查一个版本，优先按反向边遍历，避免全闭包存储。 | 版本依赖与取代关系分开，保留旧版、冲突及同根分组。全闭包最坏需平方空间。 |
| 规划与复核，index.js:1324–1375，integration.js:377–430 | 若仅需重新引用已有收据，K 次重复取图最多省 K 次传输，需找 ID 时减去查询开销。对同一验证请求的多张裁图，父图已按 ID 去重，重复父图重解可再省 0 次。 | 需要重新看图时仍允许回源。独立 Claim 复核不能改用生产缓存或旧报告。引用、已读、已核源和语义充分性均须分开。 |
| 流模拟续采，live_ingest.py:110–125 | 已提交 s 个输入位置后，续采从头读 PNG 并跳过旧位置。若能精确定位，最多省 s 个前缀图像的重解和管道传输，本次为 6 个位置。 | 时基、已提交游标、缺口、前驱状态与顺序不变。真实直播、长 GOP 和定位回退未测。 |

**验证边界**　这些检查覆盖临时宿主下真实工具与本地模拟生产者。未验证真实 DSH 附件持久化、客户端渲染与视觉判断、长片 seek、可变帧率、多进程压力、实际规划失误比例或任何正式观察成绩。仅保留上述复核方法和汇总，不附原图、日志、路径或会话标识。
