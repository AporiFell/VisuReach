# QCSF-4 能力目录与执行边界

基于 [c2c03b4](https://github.com/AporiFell/dsh-visureach/tree/c2c03b40a813a354e9caab31c30799c2cc48cb3c) 的代码审计。这里的产品副本是 `video_observer_offline060`，不是 npm 最新版。**有实现、能在本轮运行、对这次询问有授权，是三件事。**

[机器可读目录](registry.py) 记录了 21 个独立条目或紧密相关的工具组。每项的 `code` 指向冻结提交中的实现或设计，另列职责、查询维度、输入、输出、必需条件、限制、不能作出的判断、成本、可共享材料与并行前提。成本是依赖说明，不是跨任务固定报价。进入本目录运行 `python -B registry.py` 即得 JSON。

- `status`：IMPLEMENTED 只承诺**该项所述范围**已有实现；PROTOTYPE 是研究实现；DESIGN 是尚未由整体可运行能力兑现的设计。
- `availability`：ARCHIVE_ADAPTER 表示在 Q3 归档上有适配器；HOST_ONLY 是产品宿主工具；FIXTURE_ONLY 限既有试验协议；EXTERNAL_ONLY 在别的仓库；BLOCKED 指本轮没有可用依赖或资产；NOT_DISPATCHABLE 为设计。不可用与未找到不是同一状态。
- `catalog(algorithms)` 给出传入键的分离副本，不安装依赖、不执行算法、不授予新权限。宿主应先按来源、范围、依赖、预算和时效建立可调用映射，再给决策者展示相应目录。即使有五种可用能力，也不要求一次调用五种。

## 本轮归档对照的可调用集合

| 键 | 输入、输出与复用 | 代价及边界 |
|---|---|---|
| `aks` | [上游原选择器](https://github.com/ncTimTang/AKS/blob/b0b8a58fedf1d05d78151e2969cecde60e83721d/frame_select.py) 在 Q3 实测 CLIP 列、序号上执行，回绑原 PTS。 | 外部进程，非重新提取特征；输出时序不是相关度排名。 |
| `overview` | 同一支持上镜像 [catalog_search 的 overview 取位](../../../video_observer_offline060/index.js#L881-L891)。 | 按池序号而非等时分箱，不是重新运行整个索引或全部 VisuReach 能力。 |
| `peaks` | Q3 A：按原查询读取 [AKS-L 余弦分散峰](../aks-l-qcsf/aks_l.py#L189-L207)。 | 不是原版 AKS。复用旧队列，不做新语义推理。 |
| `events` | Q3 B：读取 [视觉分组、竞争差与时间分散](../aks-l-qcsf2/events/__init__.py#L45-L108) 在指定 K 的原队列。 | 与 peaks 共享视觉特征，不是独立传感器。组跨度不是事件持续时间。 |
| `delta` | Q3 C：对归档相邻 [RGB 格点差](../aks-l-qcsf3/collect.py#L40-L78) 重新排序，首点无测量。 | 变化可来自机位；它不读问题语义、不能替代 EvidenWeft。 |

Q3 的 A/B/C 是提名器代号，**不等于 Q4 的实验组 A/B/C**。A 组隔离原版 AKS 选择阶段，B 组隔离 VisuReach 概览取位阶段。固定支持消除了重采样差异，却不能比较各自全栈或自有采样方式。D 的“全部”只指上表五个可调用适配器。一个通过 CLI 现算，两个读取历史提名，一个按预先测好的变化量排序，一个用池位置取位；这些代价不能外推为五条实时观察链的速度排名。

[适配层](adapters/__init__.py) 仅使用 `request/result/measured/fusion/support_sha256`，不把标签与历史时间放进算法或决策输入。六个规范投影锁定摘要；换序、改分、改流、替换提名或换源均不可静默重放。宿主仍须独立授权；摘要不是凭证。Q3 原有 [绑定和范围校验](../aks-l-qcsf3/scope.py#L124-L194) 保留。返回值的 `id` 是**本次绑定内**的展示序号字符串，`pts` 为整数，流、时基和范围见 `binding`；跨绑定不可仅按序号连接。选中仅代表提议，状态为 UNKNOWN，不能替代独立核验。未登记的归档查询或不支持的 K 只会得到 NOT_APPLICABLE。Q3 放弃项保留原始算法和局部原因，不从同源其他算法输入中扣除。

### 为什么不是默认深度

固定 K=4、ratio=1、t1=0.8、t2=−100。上游叶配额为 `floor(K / 2**depth)`。本次小预算继续用默认深度 5，六个条件 × 四问全部返回空列表；不能将这一配置失配记为 24 次“语义没找到”。因此对照明确指定深度 2，不改上游代码、不挑各片最优参数，24 行各返回 4 个地址。不能推广到所有预算或其他支持。此次未重跑 LongVideoBench 清单、BLIP 或 QA。

### 注册但不自动调用

- [AKS-L 原型](../aks-l-rust/lab1/locator.py) 依赖特定像素模板。[QCSF](../aks-l-qcsf/aks_l.py#L133-L220) 可表示多问、对手差和未测缺口，但有些关系字段仍为空。可复用的 [Session](../aks-l-qcsf2/reuse/session.py#L145-L223) 持锁串行，任务内按版本管理时钟、RGB、视觉向量和文本向量。归档没有任意新文本所需的模型、原图与向量组合，不能声称本轮重载了模型或免费新增语义维度。
- [产品 D1–D6、合并和导航](../../../video_observer_offline060/python/index_video.py#L26-L99) 与 [原图、关系、变化、外观、语义及文字通道](../../../video_observer_offline060/integration.js#L157-L336) 都有各自入口。ONNX 区域搜索要求所配置模型和分析图，不能借用 Q3 全图分数。证据核验沿用既有路径；提名不能取得交付权。
- [独立 EvidenWeft 运行时](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/capabilities.py#L19-L123) 有图像关系、演化、证据组织和 AMR。该仓库的 [AMR](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/dacf_amr.py#L200-L232) 枚举**闭区间**内实际 PTS，校验 ROI，自动附件为零；调用方仍须校验父域、授权、流和时间边界。不是 QCSF 的邻点细化。DACF 只是实验性间隙建议。本轮未绑定该运行时，产品副本不因此获得外部所有功能。
- [PrediLoom](https://github.com/AporiFell/PrediLoom/blob/9e212088c930bce2e02d24ef74dbc337ab0a0726/pl03/planning.py#L18-L105) 做有限声明下的离线预算与识别研究，不是本轮 Agent。[Rust 后端](../aks-l-rust/rust/pilot.rs#L65-L197) 保留；它处理既有整数协议及调度算术，不是通用提名器。本轮小队列不能直接替换为那个负载。

## 独立工程对照：四问能否少启动三个进程？

每份归档单独作为一个合成请求，四个问题、同一授权范围、同一时间支持，所有问题预先可知。比较四次独立上游 CLI 与一次四行 CLI。两边均由新 Python 工作进程读同一归档、核对投影和四个请求绑定、生成输入、运行原选择器、解析并回绑原地址与 PTS、返回 JSON。未合并实验组中独立任务，不改变主矩阵。每条件反转顺序各一次，共 12 对；不是 12 个独立视频。

| 同一四问请求，12 次中位数 | 四次启动 | 一次批量启动 |
|---|---:|---:|
| 外层墙钟，含工作进程启动、退出与回读 | 509.821 ms | 180.830 ms |
| 工作进程及已回收子进程 CPU | 509.190 ms | 180.255 ms |
| 内部 CLI 墙钟合计 | 418.005 ms | 95.970 ms |
| 工作进程峰值 / 单个子进程峰值（KiB，不能相加） | 24,956 / 20,480 | 24,956 / 20,480 |
| 两个选择器输入 JSON 总字节 | 11,967 | 11,961 |

[原始记录](adapters/batch.json) · [复现脚本](adapters/batch_control.py)。12/12 对的四问地址、顺序与 PTS 相同，批量墙钟更短；**逐对节省中位数为 317.680 ms**，不是两列中位数直接相减。输入只少 6 字节，因为仍按原版格式逐行重复序号。这个对照支持减少进程、重复导入和临时文件处理的组合开销，没有单独识别每项贡献。没有新增解码、模型加载、特征推理或在线决策，更未证明整条 Agent 链提速。不能为凑批等待未来问题，也不能跨任务、越过撤权或提前运行依赖前序观察的算法。

### 复现与校验

在本目录，Linux、Python 3.12.16、NumPy 2.3.5、Node 可用，`AKS_ROOT` 指向已获许可、只读的外部 AKS 代码目录。脚本以 [原 SHA-256 清单](../aks-l-qcsf/selector.py#L12-L29) 校验上游选择器；不分发其代码、权重或媒体。

```sh
export AKS_ROOT=/path/to/pinned/AKS OPENBLAS_NUM_THREADS=1
python -B -m unittest -v adapters.test_registry
python -B -m adapters.batch_control "$AKS_ROOT" > /tmp/q4-batch.json
```

本轮 7 项测试通过，含 Q3 原顺序和局部排除 144 项核对、Node 概览内核与 Python 镜像 9,030 种输入（池长 0–300；页长 1–30）、输入篡改、作用域错误、AKS 深度负控、批量请求摘要和汇总复算。未设置 AKS_ROOT 或没有 Node 时相关测试会明确跳过，不能算作完整通过。时间和峰值是单机样本；复现优先比对身份、输出和计数。
