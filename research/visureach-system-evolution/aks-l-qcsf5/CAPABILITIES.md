# QCSF-5 · 真实能力接线与数值边界

**仅研究，完整授权的本地单视频源，流号 0，固定尺寸和严格递增整数 PTS。** 没有在运行时下载代码、模型或视频。Q4 归档队列只作旧回归，以下适配器不读这些队列。入口见 [宿主程序](integrated.py)、[可选算法](adapters/__init__.py)、[实时语义路径](adapters/semantic.py)。

## 实际执行的最小能力

| 标识 | 实际代码与输入 | 不可越界 |
|---|---|---|
| overview / 原图 | 宿主独立调用既有 [VisuReach stdio](../../../video_observer_offline060/mcp_stdio.js)，提名之外另以独立回查核验原图。 | 不把发现阶段解码缓存当交付图或回执。 |
| delta | 直接解码、按 [Q3 规则](../aks-l-qcsf3/collect.py) 取 32×18 居中格点，比较相邻实测 RGB 的绝对差总和。 | 首点差值为 null；变化不等于语义或事件。 |
| ew | 同一组源 RGB 独立转灰度，调用 [EvidenWeft pair_metrics](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/p1/core.py#L52)、[R0 与 link_observation](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/relations.py)。相邻实测对按原始 MAD 提出后端点，保留前端点、两条精确源标识、光流状态及距离变化。 | 真实局部图像平面关系，包含纹理不足等弃权；宽间隔尤其不推断连续运动或物理身份。链接是测量出处，不是证据票。未接全量 D1–D6、R3/R4、跨时段演化。 |
| amr | [原始 refine_amr_scope](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/dacf_amr.py#L200) 枚举闭区间内真实 PTS、检查 ROI。调用方可传 bounds_pts、roi；显式 points 时再取交集，有限席位在合规候选内等时选取。 | 默认范围是本次网格首末时点，返回 support 为输入网格而非全部新合规时点；不自行读出 ROI 或附图，也不根据真值选范围。新细采样须另行付费调用。 |
| prediloom | [真实 PL03 Action 与 joint select](https://github.com/AporiFell/PrediLoom/blob/9e212088c930bce2e02d24ef74dbc337ab0a0726/pl03/planning.py#L26)；对启用的动作及声明的 goals 给出建议，按覆盖和操作集合规模决策。 | 只对有限声明成立；输入是能力声明、操作等权，不是实测时间预测、自动路由或实际发现。 |
| qcsf | 对真实图像和文本用 [Q2 CPU CLIP 编码器及 LRU](../aks-l-qcsf2/reuse/session.py)；[AKS-L/QCSF-1](../aks-l-qcsf/aks_l.py) 计算各问原始余弦、排名、竞争差和分散峰。 | 不用历史读数。每条文本作为各自的假设与对象维度，未测关系为空，居中裁剪外未知。并非原始 AKS，也不是 LAB 模板定位。 |
| events | 已绑定 QCSF 场和当前真实向量，执行 [Q2 事件组提名](../aks-l-qcsf2/events/__init__.py)；只在显式要求时使用。 | 此算法内部的提名分数不用于跨算法比较。视觉组不是已验证事件。 |
| aks | [原版 AKS 选择器](https://github.com/ncTimTang/AKS/blob/b0b8a58fedf1d05d78151e2969cecde60e83721d/frame_select.py) 对本次 CLIP 场执行一进程多问，通过 Q1 选择接口校验上游 SHA-256。深度取 min(2, floor(log₂(每问配额)))，防止小预算叶配额为 0；常数列归一化未定义时拒绝。 | 上游选择器是真实代码，但不是上游 BLIP 端到端、QA 或 LongVideoBench 重跑。输出按时间，不是置信度。 |

初始化只登记显式给定的外部根目录、模型目录。使用 `a.restrict(names)` 可在首次调用前进一步收窄，PrediLoom 的可选动作也收窄。宿主可给编排器传入 `a.algorithms()` 的任意子集、按相同契约换实现；调整可选集时应同步更新规划动作。根目录不存在、外部代码版本或完整性不符、推理失败时，不回退到归档、假向量或无目标结论。可关掉单一能力，保留其余路径。

## 三类预算与共享

- 每次调用经过宿主授权。任务、源 SHA-256、流、时基、范围、修订和授权世代由宿主绑定；单一实例限该任务这个完整媒体文件，独立持锁串行执行，不能宣称这些调用已在同一实例并行计算。每次调用前后重新校验源文件，错误清空缓存；撤权须由宿主拒绝并销毁实例。只适合受信任的本地独立文件、依赖和工具，不是针对不可信输入的沙箱。
- `query` 可传纯文本或 JSON：`{"grid":16,"texts":["a cat","a cup of coffee"]}`；也可将 grid 换成 `"points":[0,3,9]`（有序、无重复的展示序号）。两者不可并用；grid 保持首个真实点的严格等时箱，空箱不补。显式支持的 QCSF 在所给子时间线上运行，输出再绑定原始整数 PTS 和展示序号，不把新序号当成源地址。最多 256 个支持点，每批缺失 RGB 限 128 MiB，不接受不可靠的时间映射。AMR 的 bounds_pts 是闭区间。文本组内的总席位由每问 floor(limit / 问数) 保守分配，未用的余数不自动授予别的队列。重复地址只合并展示，保留各问原独立排名。跨不同算法保留独立输出。
- `a.costs()` 是发现预留上界：采样点数和语义帧问对数（PrediLoom 均 0），不是物理解码工作量或毫秒。全图回查、图像披露在宿主另计。输出候选只为 UNKNOWN 或未获取实际观察，不等于不存在。
- 逐地址复用固定配方的 RGB、视觉和文本；不共享不同模型的特征，不缓存证据、排名、后验结果或权限。显式 `reuse=False` 每次调用后清除时间线、模型和缓存，不卸载 Python 模块。已接 Q2 的编码器与只读特征行、分层 LRU，未原样嵌入 Q2 Session，因为整个实跑组必须复用同一套可计数的 FFmpeg 解码。当前仍会重新构造 QCSF 场、JSON 及事件分组；不缓存这些易受问题改变影响的结构。附加 AMR 时钟行转换和灰度转换也不是免费。
- `frames_walked` 来自 FFmpeg select **之前**的逐帧 showinfo，逐个比对 ffprobe 的整数序号与 PTS；含为到达目标而经过的展示帧，不是解码器内部 GOP 指令数。 `clock_frames` 为独立完整探测帧数；`decoded_frames` 为实际送回的 RGB 数；`read_bytes` 仅计探测和 RGB 标准输出；`diagnostic_bytes` 为诊断 stderr；`wire_bytes` 为添加 metrics 之前的适配器结果紧凑 JSON 大小。诊断和完整时钟会增加内存，缓存容量仅限常驻有效载荷，不是 RSS 上限。大分辨率、高密度、任意超长媒体的稳定性尚未证明。

## 反例：只看浮点误差会漏掉排序改变

对受控照片时间线中的同一源，在同一任务内问两句英文，执行严格 16→17→16。Q2 使用原 Session 和 decord，Q5 用共享 FFmpeg。每轮比较全部候选、逐一核对原始地址和 PTS，共 98 个帧问读数。使用完整队列配额以枚举读数，前四项是队列前缀，不是假定另一个 K 的结果。

- [本轮实测配方](adapters/compare.json)：三轮地址相同，视觉编码增量 16、15、0；31 个独立地址，18 次向量命中。中轮最大余弦差仅 4.47×10⁻⁸，却使猫维度队首从序号 16 换成 166；两问前四项地址集合都没变，**顺序变了**。因此拒绝把整批压紧的实现视为可无条件替换 Q2。不能凭这个比较断定单一根因。
- [对齐控制](adapters/aligned.json)：显式 `RuntimeAdapters(...,aligned=True)` 仍按需聚合一次源读取，但按 Q2 的每 8 行切片组织缺失视觉批与余弦矩阵乘法。98 个读数及三轮完整排序在此受控源上全部相同。图像批数从 4 变为 5。对齐是受限对照，不适用于推断所有输入、软硬件或冷热混合文本批都等价。对必须严格保持旧顺序的场景，不以默认研究配方替换前序版本。

## 最小复现

仅在已获许可的离线研究环境运行；见 [Q1 准备说明](../aks-l-qcsf/REPRODUCE.md) 的 CPU 包及八项权重哈希，**无需执行其中的视频获取命令**。本轮 Python 3.12.16、Linux、FFmpeg 7.1.6、NumPy 2.3.5、opencv-python-headless 5.1.0.95、torch 2.8.0+cpu、transformers 4.57.3、decord 0.6.0、Pillow 13.0.0、tokenizers 0.22.2、huggingface_hub 0.36.0。使用外部已授权洁净检出 EW 323df669bb806984e18c25b3a75756504d646491、PL 9e212088c930bce2e02d24ef74dbc337ab0a0726；上游 AKS 和 CLIP 引用见上。不分发这些资产。下面从本目录执行：

```sh
export Q5_EW=/path/to/EvidenWeft Q5_PL=/path/to/PrediLoom
export Q5_AKS=/path/to/AKS Q5_WEIGHTS=/path/to/clip-vit-base-patch32
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
python -B -m unittest -v adapters.test_live
# 摄影图序列只需已装好照片的 scikit-image 0.25.2；不读取历史提名。
python -B ../aks-l-qcsf4/bench/controlled_source.py /tmp/q5-photos.mp4
sha=923c74202209ac9d0db93bc554c670f3c0d898d1eb1694ba1754b2d8b9172045
python -B -m adapters.compare /tmp/q5-photos.mp4 "$sha"
python -B -m adapters.compare /tmp/q5-photos.mp4 "$sha" --aligned
```

[7 项测试](adapters/test_live.py)在依赖齐全时全部通过：错授权、改源、歧义请求、显式支持、缓存容量、真实 EW/AMR、PL 关闭与规划、实时 CLIP 多问切换及旧 AKS 选择器。缺少相应环境变量时会跳过外部项目，不能计为全部验证。
