# 从目录到证据引用的实际检索路径

审计基线为 `AporiFell/dsh-visureach@88d7bfed8f00f789d9249eb2f57b89075ee62c41`。下文路径相对 [video_observer_offline060](../../../../video_observer_offline060/)，`V/` 指其中的 `vendor/P2_24/`。行号对应这个提交。所有计数和时间来自独立的合成工程检查，未做正式观察、效果评测或代码改动。

**结论。** 当前版本已复用完成的索引、窗口和部分像素。重复调用相关工具仍会重建关系、重算变化候选，或再次提取图像特征。可以先检查窄区间触发器、长目录导航和相同请求翻页。对单次短视频查询，建立更多永久索引的净收益还不清楚。

## 1. 四种可复用状态

| 状态 | 生成与消费 | 已有边界与缺口 |
|---|---|---|
| 源和窗口 | `index.js:340–396 indexVideo` 取源 SHA-256，以 `observer-index-v5`、摘要、采样率、显式帧数上限、是否保留分析图、禁用维度区分目录。同进程的在建项用 Promise 合并，可用且启用 SQLite 锁时还有跨进程锁。新键无可用索引时走 `python/index_video.py:26–52 main` → `python/resumable.py:26–145 describe/scan` | 默认 5 fps、无数量上限、30 秒窗。ffprobe 读取原始 PTS，保留真实帧号及 time base，按目标间隔选样并补末帧，再执行显式上限及降级标注。按绝对源秒整除窗长分组。断点签名还含分析宽度和窗长，已完成窗检查所需提名 PNG 是否存在。缺窗走一次 FFmpeg 选择流，逐窗写 PNG、读回分析、持久化提名，删除未提名的窗口栅格。窗收据可避免再次分析，但缺窗重跑仍可能解码前缀 |
| 冻结目录 | `V/if16_research/common.py:18–19 frame_key` 与 `V/if16_research/select.py:7–45 merge` 按源 SHA、源帧号、PTS、time base 聚合，按共同根或证据族分组。`V/if17_research/catalog.py:56–114 build_catalog` 以 PTS 排序，保留提名、同序 observations、坐标及未知项，写 `catalog.json` 和 `index.json`。`python/index_video.py:52–142` 写 `wave.json`、可选分析图与含完整采样池的 `manifest.json` | 目录仅含获提名帧。池里的 `in_catalog=false` 不能与未采样混同。原始分辨率引用初始为 `materialized=false`。启用默认研究导航时，提名图从 checkpoints 复制到 analysis。JS 校验源摘要后整体更名发布目录，保留检查点。再次打开时加载 manifest、catalog、wave 并重建简化 Map，**没有读取检索用的 index.json**。工具版本、算法及协议内容没有分别进入最终目录键，改变语义时需显式版本隔离 |
| 原图与局部上下文 | `index.js:497–517 sourceTimeline` 首次按需再次取全源时间线，此后在当前绑定复用。原图走 `index.js:534–624` 精确解码或批量解码、缓存。`integration.js:156–182` 和 `python/research_bridge.py:85–120` 用原图及选定上下文生成增量关系 | 采样池无法替代完整时间线。缓存存在不表示已向本会话交付。增量路径须有目标原图回执且匹配其 PNG 摘要。可指定精确上下文 PTS，默认取至多四个邻近已看时刻。原生 ROI 按比例映射到分析层。增量输出带 `session_incremental`，不会改写冻结目录 |
| 结果与引用 | `integration.js:77–141` 校验当前源，执行扩展工具，记录状态、耗时和引用。`proof.js:5–60 saveResult/loadResult/resultPage` 把通道、源摘要和数据的序列化字节按 SHA-256 寻址，文件按账本名和源隔离，读时重新校验。默认压缩展示见 `integration.js:35–75` | 先存工具实际返回值，再生成预览。普通查询通常只保存当页，有些还含全量附加字段。相同结果能共用文件，但写入前计算和临时文件写入仍会发生。`evidence_detail` 从保存的结果逐字段读，仍校验当前源。换会话、源或引用失效需重新确认。保存的计算结果只支持对应测量范围 |

这条路径直接导入本仓库的冻结代码。`V/p224_research/access.py:13–55 Video` 的历史输入含 proposal、goal、features 和 navigation，所用字段包括 R。当前离线入口 `index.js:670–692,750–805` 绑定 manifest、catalog、wave 和会话账本，调用 Python 子进程。不能根据 vendor 中存在历史脚本推断运行时需要另一个仓库的现成证据包。具体的授权原图、修订和引用流程见 [Agent 调用与证据契约](agent.md)。

## 2. 查询执行与三种关系

```mermaid
flowchart TD
    W["窗口提名与采样表"] --> C["按源帧合并的目录"]
    W --> P["采样池与成员标记"]
    C --> I["倒排表和时间线文件"]
    C --> N["离散 I 与 S、相邻提示和未知区间"]
    C --> A["可选分析图和目录记录"]
    P --> CS["catalog_search"]
    C --> CS
    N --> WQ["wave_query"]
    C --> F["evidence_search 与 evidence_graph"]
    C --> G["evidence_routes 的静态邻接"]
    P --> G
    A --> B["冻结 Figure 2 与 Figure 1"]
    A --> T["触发候选与弃权"]
    A --> V["可选 CLIP 区域向量"]
    M["本地模型"] --> V
    M --> Q["查询文本向量"]
    V --> Z["区域相似度与逐帧排序"]
    Q --> Z
    O["原图及其回执、按需解码的上下文"] --> D["增量 Figure 2 与 Figure 1"]
    O --> R["新采样的反馈测量"]
    T --> R
    B --> S["会话结果和调用回执"]
    D --> S
    Z --> S
    F --> S
    T --> S
    R --> S
    G --> U["后续 routes 查询"]
    S --> U
    O --> U
    S --> E["evidence_detail 与 evidence_reference"]
```

图中 O 包括原图访问和已交付记录两种输入。`change_recheck` 可只计算、不交图。routes 读取先前结果中受支持的通道，未把所有历史调用都解释为图边。图只展开一次读取与随后的查询，倒排文件目前没有运行时读取边。

* **时间、区域与来源。** `index.js:323–338,860–910` 从池按时间和可选维度筛选，overview 超页时均匀取样，连续浏览需选择 earliest 或 latest。`integration.js:113–116,225–240,272–285` 的 `evidence_search` 与 `change_search` 扫描已提名帧，按同一条 observation 检查根、角色、维度、分析坐标矩形相交等条件。D3 的具体距离和上下文边来自同序原提名。索引文件中的倒排表只到帧粒度，直接求交可能把不同 observation 的条件拼在一起，必须回查。`catalog_search` 和 `wave_query` 带源状态标记，扩展工具则先 `assertSource`，见 `index.js:262–283,901,1030`、`integration.js:89`。
* **时间导航。** `python/navigation.py:34–171 frame_axes/build/_roots` 仅按获提名帧的真实 PTS 计算。I 是去重区域标识数，S 是 D3 的区域与证据族组合数。相邻帧产生变化标志，三帧可产生局部峰。相邻间距排序后取中间值，偶数时取偏大的一项。超过该值 2.5 倍的间隙可标未知，空目录整个区间未知。S 与 Figure 2 的无向边数口径不同。`index.js:977–1034` 每次过滤并排序提示。未检出提示不排除事件。
* **直接比较图。** `integration.js:242–270 evidence_graph` 接受目录 frame_id。按出向比较、入向比较、共享根连边，同类型同终点合并根及角色。比较目标不在目录时 endpoint 可为空。
* **会话导航图。** `navigation_links.js:8–76,84–141,163–238` 每次按需重建双向比较边、同根组相邻边、同窗相邻且共享非 D6 维度的边，再把回读到的目录外时刻接至前后目录邻居。以池或已交付时刻为锚做有界深度广度优先遍历，保留缺失端点。返回边数可超过访问节点数。普通 routes 还扫描同源历史、修订、争议和特定已保存计算、文本结果，当前调用内按引用合并异步读取，记录不可读项。`compare_to_pts` 切换到角色和已录图的元数据对照。两帧角色相同不能推出视觉冗余。
* **空间测量图。** `python/research_bridge.py:15–46,85–120` 选冻结分析图或增量原图上下文。后者按时间重新提名，附带显式 ROI 根。`python/p223_runtime.py:26–89,96–151` 的 `node_bundle` 保留 D1/D2/D3/D5 有根且通过尺寸与可见性检查的框，按 IoU 合并，并抽取 D3 参考边。`figure2` 先配参考边，再枚举区域对，排除共享根的邻近推断，按投影间距和重叠条件连边。`graph` 合并无向端点对、类型和根，给出度分布。`figure1` 读取该结构，报告区域数 I、关系数 R 和视图颜色网格。物理身份、接触及语义标签仍未知。

## 3. 像素、语义与文本的依赖

每次 `compute` 经临时 JSON 和独立 Python 进程，见 `integration.js:118–127`、`index.js:688–690`、`python/evidence.py:198–218`。`integration=false` 不安装这些扩展。各项开关可单独停用，安装工具并不保证本地模型、语言包、音轨或源栅格可用。

| 入口与源码 | 实际计算 | 复用和限制 |
|---|---|---|
| `change_triggers`、`change_recheck`，`integration.js:183–214`、`python/research_bridge.py:47–62`、`python/p217_runtime.py:66–97,127–269` | LocalBook 读完整目录。D2–D5 按比较端点归组，缺失端点另记，跨维度复用同向帧对比较和已读像素。按通道另算位移后的 ROI、D3 关系及弃权。全局无事实时生成相邻诊断。最后以区间相交过滤。复查从保存结果找触发器，剔除端点，按所需密度和页号逐个取原图，测量相对变化 | 现有像素和比较缓存只活在单次工作进程。若提前缩小范围，要保留跨界端点、全局无事实时的回退判定、缺失清单和全局排序。反馈中的 `remains_unknown` 或 `no_new_evidence` 不能变成否定 |
| `appearance_search`、`visual_compare`，`integration.js:215–222,287–300`、`python/research_bridge.py:63–81`、`python/evidence.py:35–80` | 前者将原图锚与区间内其他目录分析图直接做 SIFT 匹配，后者从两张精确原图计算 SIFT、HSV、边缘、相位、光度和有效重叠区残差 | 锚描述子在单次搜索内只计算一次。跨调用需区分 FFmpeg 分析栅格、PIL 缩放原图、裁框和原生图，不能仅以 PTS 命中。直接匹配没有传递等价关系 |
| `semantic_search`，`integration.js:302–315`、`python/evidence.py:83–113`、`V/p215_research/semantic.py:35–65,94–140`、`V/p215_research/protocol.json:7` | 有本地配置和非空范围时，读取 text.onnx、vision.onnx、tokenizer.json 的摘要，初始化 CPU ONNX 会话和分词器，用模板编码查询。每帧由整图、饱和连通域、观察框和左右上下文选至多 5 个区域，补边到 224×224。按帧成批编码，单位向量点积，取该帧最佳区域，按分数降序、秒数升序排列，再分页 | 产品未调用该文件的 `indexed_case` 批量建库流程。结果保留 `all_scores`、`compared_regions`、模型签名和分析图摘要。不同文本可复用完全相同的图像向量。相似度只用于找候选，不能证明缺席、动作或身份 |
| `frame_ocr`、`video_text_search`，`integration.js:317–335`、`python/evidence.py:126–183` | 精确原图可走 Tesseract 或 Windows OCR。字幕提取首字幕轨，ASR 需音轨、FFmpeg whisper 滤镜和本地模型。先转换整轨，按格式起点对 SRT 校时，再按区间、关键词和页码过滤 | 无轨为 unavailable，缺依赖可为 dependency_missing，执行失败须单独记录。OCR、字幕和估计的 ASR 时间各自有范围，仍需原图核对视觉陈述。不要让相同内容在多个通道重复计票 |

`integration.js:35–67,89–104` 默认只预览至多四项。普通带整数 cursor 的结果可能按可见项调整下一页。语义检索子进程返回 next_cursor 而无 cursor，预览不会自动补齐其余项。需要全量信息时检查 `returned_in_full_result`，用 `evidence_detail` 逐层读已有页或 `all_scores`、`comparisons`、`candidates`，再决定是否请求新计算。详情接口返回嵌套字段的目录或叶值，多个深层字段可能需要多次调用。尚无真实 Agent 轨迹可判断这种取舍的发生率。

## 4. 性能预算与验收约束

以下估算给出局部可省的工作量。N 为目录帧数，K 为提名记录数，q 为可复用请求数，U 为其中不同计算键的数量。一个候选阶段在关键路径占时 T，若最多可消除其中比例 p，墙钟收益不超过 pT，且需扣除建表、回查、校验和争用。不同方案存在重叠，不可相加。没有实际调用分布的项不推断产品加速比。

| 方向 | 理论可释放上限 | 保留条件与优先级 |
|---|---|---|
| 长目录预建根映射 | 对无峰、按 PTS 排序的 N≥1 行，取相邻端点根的线性搜索共做 `N²−1` 次 frame_id 比较，存在局部峰时还要加上各峰行的查找。一次提取 N 行后每对只需两次键查找。量级可由二次降至近线性，保留排序和根展开开销 | 长目录优先。用同序输入逐项核对 points、cues、根集合、峰的根顺序及 unknown_intervals。短目录收益被建库其余工作限制 |
| 窄区间或重复触发检索 | 全局有 P 个唯一端点对，窗口只涉及 p 个，至多省 P−p 个帧对比较。相同全目录查询 q 次，持久化事实后最多省 q−1 次构建。当前同一请求已有的配对命中不能重复计入 | 优先。可分离全局端点及缺失登记与像素计算。窗口外起点、窗口内终点仍需保留。维度、弃权、触发 ID、原图回查能力均应逐项一致 |
| 同帧同条件的空间计算 | q 次关系图查询含 U 个互异输入，最多省 q−U 次图计算。单次有 m 个保留区域时最多触及 m(m−1)/2 个区域组合，参考边单列。复用同框可省重复可见性计算 | 优先复用确有重复的请求。键含图层、源帧、像素摘要、上下文及顺序、区域与根、维度和算法协议。不得跨增量与冻结层混用。m 小时专门优化两两枚举的收益上限低 |
| 复用倒排表、静态边和时间线 | 元数据检索的全扫描部分至多省去每次不相关的 K−k 条记录检查，k 是须回查的提名数。q 次同目录 routes 至多免 q−1 次静态建图。缓存完整时间线可省首次回源重复的全源逐帧探测，若从未回源则为零 | 先测筛选率和源检查占比。保留顺序、端点缺失、会话动态边、修订及争议。若缓存动态层，键须含会话、源、账本位置和结果版本。不要以文件名、mtime 或采样池替代源完整性校验 |
| 复查原图的串行取图 | 一页有 b≥2 个独立未缓存帧，且每次解码首次即成功时，由逐帧取图改为单次批量解码，最多可省 b−1 次 FFmpeg 启动和相应重复前缀解码。b≤1 时无此收益，定位失败时另计回退 | 可评估复用 `index.js:593–624 nativeBatch`。核对排序、回填、PTS、time base、PNG 摘要和取消行为。不可合并必须独立重解的验证调用 |
| 局部特征与可选模型 | 同范围查询 q 次、每次 B 个相同裁框，最多省 (q−1)B 次图像向量计算及 q−1 次模型初始化。多锚搜索同理，最多省描述子请求数减不同栅格与配置键数。不同文本点积、不同帧对几何核验仍需执行 | 仅在依赖可用且存在重复时投入。键含模型及分词器摘要、预处理版本、实际栅格摘要、区域位置与类型、区域提议和坐标契约。验证排序、并列次序与每区域得分。此环境没有实测模型耗时 |
| 文字及翻页 | 同一轨道、模型与时间基的 q 次不同过滤可省至多 q−1 次整轨转换。已保存附加字段能覆盖的新页，每页至多避免一次重复运行计算子进程 | 仅限本地同授权范围。缓存文本需有与对应原始记录一致的生命周期。原结果缺字段时不可把预览当作全集。输出、落账和读取校验仍计成本 |
| 分析图双份保存 | 提名 PNG 共 A 字节时，若可安全共享只读内容，最多省 A 字节的重复文件内容及一次复制。对这两份合计为 50%，对总存储比例更小 | 先确认耐久性和回收策略，改成本地共享内容后要保证两处失效一致。该方向本身不减少提名和原图解码 |

上述方案均未实施。速度收益不得来自减少采样率、修改窗口、限制回源、忽略弃权或用相似度替代证据校验。`V/if16_research/nominate.py:184–199` 的 disabled 在完成前景、运动和提名后才过滤返回项，单靠关闭维度也无法直接节省前述主要计算。

## 5. 独立的流式索引

`mcp_stdio.js:8–27` 以 streamDb 选择离线或流式插件。`python/live_ingest.py:54–159` 是从文件模拟到达的独立生产者。源摘要与 time base 绑定流，原图、统计量或 gap 事件与游标同一事务提交。160 宽灰度预览提取边缘密度、曝光和与上次连续接收帧的亮度差，缺口后第一帧的差值为空。`live_plugin.js:25–114` 在只读事务中取得已提交水位和数据，按顺序或指定 PTS 查询，读取 PNG 后校验摘要与传输尺寸。这里没有离线目录的 I/S、触发器或语义推理。

恢复时生产者仍从头读取至当前批次结尾，跳过已提交帧。若已提交源前缀长 L，改进定位的理想上限是免去 L 帧重复解码，实际仍需关键帧预卷及 PTS 核验。应保留显式 gap、单调水位、恢复事件和前驱统计量，禁止提前公开未来帧。该项只在长前缀频繁恢复时值得单列。

## 6. 可复核的合成检查

运行条件为 Node 24.22.3、Python 3.12.14、OpenCV 5.0.0、NumPy 2.5.5、Pillow 13.0.0、FFmpeg 7.1.5、Tesseract 5.5.0。在空临时目录生成单一无音轨、无字幕的输入，不提交素材、工作目录或完整回执。

```sh
ffmpeg -hide_banner -loglevel error -f lavfi \
  -i 'testsrc2=size=384x216:rate=10:duration=4' -c:v ffv1 t.mkv
```

**主入口。** 通过 `index.js:670 apply` 注册工具，使用同一临时缓存和同一空会话，交给注册的 execute 运行。仅给出 cacheDir 与 pythonPath，工具和压缩输出用默认配置。下面毫秒值来自一次顺序调用的 `performance.now()` 差值并四舍五入，含进程、源检查、存储与同时运行的其他任务影响。仅用于确认实际代码路径，不能视作稳定时延或各模块独占时间。

| 检查 | 观察值 |
|---|---|
| `video_open` 首次和重开 | 1,341 ms 和 13 ms，reused_index 从 false 到 true。40 帧，time base 1/1000，21 个采样点，13 个入库帧，44 条提名。核对池成员数、index 中的 PTS 和 timeline 顺序。checkpoints 和 analysis 的同名 PNG 逐字节一致，各 235,891 字节 |
| `evidence_search(page_size=12)` → `evidence_detail(path=["items"])` | 检索共 13 帧，预览 4 项，下一游标为 4，已保存页含 12 项。详情确认该数组长度为 12 |
| 最多观察项的首个时刻 PTS 1200 | `evidence_graph` 返回总边数 9，`evidence_routes(channel=graph)` 一跳和两跳分别为 10、48。两次 `relation_figure2` 用时 366、363 ms，引用相同，6 个节点、2 对关系，详情读取核对关系数。未交付目标时显式增量请求返回 original_required |
| `change_triggers` | [0,4] 和 [0,0.25] 秒各 538、447 ms，返回 13 和 0 条。另在测试进程中导入 `python/evidence.py` 以初始化路径后，以 cProfile 调用 `research_bridge.research(action=triggers)`。两次各执行 13 次 compare、10 次 pair_metrics、9 次 visual、13 次 translated。该窄区间理论上可省至多 10 次帧对测量，仍需目录和缺失端点处理 |
| 辅助通道 | 同锚 `appearance_search` 共 12 项，`frame_ocr` 执行完成，未验证文字正确性。字幕返回 unavailable。未配置本地 CLIP，`semantic_search` 返回 dependency_missing，Python 环境也没有 onnxruntime 和 tokenizers。直接运行 `regions` 与 `tensor`，13 帧生成 54 个形状为 3×224×224 的裁框输入。未运行模型、ASR 或语义质量验证 |

**断点和窗口。** 另用 `python/index_video.py` 指定同一素材、独立输出目录、`--window-seconds 2 --keep-analysis --interrupt-after-windows 1`。检查首窗收据落盘且尚无 manifest。去掉中断参数、另加 `--fps 4` 时因签名不同拒绝复用。恢复默认 5 fps 后复用 1/2 窗，再次重跑为 2/2 窗。恢复的 catalog、wave、index 与同配置空目录生成物逐字节一致。相同 21 个采样点在 2 秒窗下入库 18 帧，默认 30 秒窗下为 13 帧，改变窗长会改变提名。

**独立导航耗时。** 仅测 `python/navigation.py:77 build`，每档预热一次后取五次 `perf_counter` 差值的中位数。按 i 从 0 到 N−1 构造行，frame_id 为 i 的字符串，source_frame 与 pts 等于 i，time_base 为 1/5，每行仅一条 D2 观察，region_candidate 固定为 r，根为该帧 ID。源范围为 [0,N/5] 秒。每次断言 N 个点、N−1 个提示和空未知区间。这是无峰的目录计算检查，不含视频解码或 JSON 写盘。

| N | 500 | 1,000 | 2,000 | 4,000 |
|---|---:|---:|---:|---:|
| 中位数（ms） | 9.3 | 33.1 | 106.9 | 532.5 |

**流式恢复。** 用 `python/live_ingest.py --speed 0 --frames 6 --drop-frame 3` 后用同库 `--frames 0` 续传至末尾，两次均经 Node `mcp_stdio.js` 的 streamDb 路径调用 live_status、live_catalog、live_wave 和 live_read。水位从 500 变为 3900，可用原图从 5 增到 39，流 ID 保持相同。请求 PTS [200,300,400,700]，首轮缺少 300、700，续传后仅缺 300。两轮分别核对 2 和 3 张返回 PNG 的 SHA-256 与回执相符，400 的 delta_mad 为空。该检查只覆盖本地模拟生产者。

后续复核宜先分开统计源哈希、解码、窗口分析、检索、图构建、结果读写与序列化，再按真实请求的跨窗重叠率、相同输入命中率和内存预算决定投入。本次未测长片、可变帧率、多会话竞争、真实观察路径频率或识别准确率。
