# NER-02：区分调用合并和真正少算

研究分支仅添加本目录。继续维持 QCSF-6 **PARTIAL**。不改公开 main、产品默认、源证据流程，也不引入付费推理或新的依赖版本。

[实测结果与决策](RESULTS.md) · [聚合计量与可复核摘要](results/)

冻结 NER-01 `f4c0bb157ef9a4d4a5bc75eda3016134e3b00268`、URO-08 `20b36afb17f55b9e6302c75bbf8a16a44d3b2242`、URO-05 `a4d4bfddc06f9798f0d14cf4dec61692d7397ffb`、EW `323df669bb806984e18c25b3a75756504d646491`。宿主树 `3ab0ddd45badd4cc913182ca11a0706f5ea39953`。授权的 #298/#381/#644 已按历史 SHA 恢复，媒体与原始记录不写入 Git。实际跑过哪些输入和版本、哪些没跑，单列在结果中。

## 源码归因与假设

URO-05 [冻结历史 profile](../uro-05/results/298-profile.json) 的 `dispatch:relations` 合计 **8,225,784 次 `numpy.linalg.norm` API 调用 / 26.34 CPU 秒**，**35,074 次 LK API / 42.19 CPU 秒**。不是八百万个数学范数，也不是纯解释器开销。每次批量范数的向量数取实际返回元素数，二维笛卡尔积可以令一次调用产生数万结果。光流的输入点数是工作量代理，不等于内部金字塔、迭代或真正数值运算次数。

```mermaid
flowchart LR
 S["授权源 SHA、单流、原 PTS、原计划"] --> T["按有序根访问必要端点及全部中间帧"]
 T --> Q["GFTT / SIFT，端点特征已按帧重用"]
 Q --> L["15×15 双向 LK / R0；方向和点集不能互换"]
 L --> G["普通/一致运动分组：局部运动笛卡尔积"]
 L --> H["参考模型及支撑域"]
 G --> R["两组候选、同组运动量、距离、稳定排序"]
 H --> R
 R --> W["每根联合 R3+R4 见证，13×13 逐帧双向跟踪"]
 T --> W
 W --> E["末点距离判定 → 有序 E 首次成功"]
 T --> C["独立空间窗：配准、差分、度量"]
 E --> Z["原有输出、证据交付、独立核验"]
 C --> Z
```

|源码位置（EW 固定版本）|判定及守则|
|:--|:--|
|relations.py:441/445/448/452，`relation_rows`|G 个组先查运动量，再按 `G(G−1)/2` 枚举组间，首次距离筛选存活后每对重新读两个组的运动范数；相同组运动量是 A。R3/R4 同一 coherent 输入共享不依赖参考的前缀是 B；U6 A 已经跨两个消费者复用这整个排序，不能把这算 NER-02 收益。组对距离用于保留、分数及排序，不可用平方距离代替输出。|
|relations.py:263，`describe_groups`|coherent 在每个网格剩余运动点上做完整邻近矩阵，含对称和对角，随后以首个最大支持度做分组。潜在 B/C；非对称或有限精度/NaN 改变时不等价，未视作重复率。|
|relations.py:238–239，`source_tracks`|SIFT 与已有轨迹起点及终点分别求笛卡尔积，再阈值合并。两组输入不同，工作量大但属于独立 D/E，不再用统计 API 次数推定消除。|
|relations.py:159–174/219/327/406–420/487|回程误差、静点邻居、参考残差、输出几何等按当前 R0/参考路径保留。数值、顺序、阈值和 NaN/Inf 不能由代数式直接保证。|
|relations.py:544–573，`track_bank` / `witness_pair`|R3/R4 在原版已经联合去重起点并跟踪；仍可能为多个支撑项重复读取同一条轨迹和同一终点，在单根内等价 A。前向/反向、15×15/13×13、初值、点顺序、跨窗口及跨根全部不同键，缺乏精确证明则保留。|
|relations.py:592/619，`shared_paths`/兼容性|双组、两种交换、每个后继见证有明确数值/排序消费者；缺测不表示反证。不得提前停止比较或凭原始顺序缩小解释集合。|
|其他/没有消费者（F）|U6 A 已不编码没有读取方的 dirty tracks；本轮不另记贡献。尚未证明的同窗、跨根、反向距离对称和外围调用一律 UNKNOWN。|

## 实验与独立性

- [lane.py](lane.py) 按源码 SHA 克隆冻结关系根循环，按源、单流、窗和真实 PTS 绑定。完整根域无改序、无删帧；选取 96 根的控制按先、中、末固定 32 个连续根构成，在所有模式中保持相同。局部运行的 E 是所选根的独立诱导对照，**不是**整个视频的 E 或完整原生关系请求。独立核验从未被优化替代。PNG、空间分支、真实证据路径并不在这个根级计时边界。
- [attribute.py](attribute.py) 聚合原始模块、函数、行和指令偏移区分同一源码行的调用实例，首两个与每 127 次采 API CPU/墙钟、首四及每 997 次采形状、类型、步幅、参数和调用链。细追踪在预先指定的最多 12 根启用，字节检查限≤64 B 输入、每根≤4096 唯一指纹。指纹只作对象和输入复用诊断，不落结果；结果中的计数不能视为证明跨根可共享。分列插桩与无插桩开销、内核 I/O 和 RSS 高水、末次 PSS（不冒充峰值）。时间估算不精确分解到每个数学分类。
- [screen.py](screen.py) 在 **已复用的** URO-08 前缀外设置有界 P0。仅在有界有限 float64 中用坐标盒筛掉远离边界的组对，任一绝对坐标差 >128 必超原上限 112，两个分量都 ≤8 必低于原下限 15。对于中间 zone、精确浮点阈值、候选及排序，仍用冻结标量范数和原排序。维持组合顺序；超过 512 组、非有限或意外类型回原组合。保守门只在原距离分支必然拒绝时少执行标量范数，不计算或替换被消费的距离。
- [witness.py](witness.py) 在同一个 `witness_pair` 调用中，仅按已冻结轨迹起点及目标两浮点字段精确字节复用原范数谓词。NaN/Inf、格式异常或容量无效原路或整包拒绝；缓存只保存判定，仍生成独立完整路径列表，绝不跨根跨窗、减少 LK、减少竞争或复用证据。测试 0/64/1024 等容量，命中不等于收益。
- 验收先比候选顺序及分数十六进制、原生字段、所有分支与见证的完整有序摘要，再读时间。反序配对中不含插桩统计重跑，分别报告真实单位；不使用历史绝对时间当 A/B。输入始终是本任务内授权源，过程聚合结果之外不外发。

受控小规模正确性已通过：43 组生成的阈值、接近阈值、非有限回退及有限坐标上下限测试；86 个完整关系尾与冻结原版字节一致。另有见证首尾阈值、多次引用、上限以及输出列表不别名测试。同一 8 根 URO 控制的 witness 命中减少 929 次范数调用但光流和有序见证不变；候选预筛 8 根未减少调用，不能用这组生成控制代表自然视频性能。
探索性补充在 #298 的 96 根归因之后选择： [sift.py](sift.py) 针对 SIFT 去重时只消费“最小距离是否 ≥4”的逻辑。有限且同 float32/64 走有界 32 行批次，坐标绝对差 >8 的对不计算范数，其余保持原 NumPy 运算和阈值。任一格式、NaN/Inf、边界范围异常则原样执行。该路径保留全部原生特征点及轨迹，不替代光流，不移除被输出消费的距离；先过 126 个边界、步幅、尺寸和异常输入对照。

## 复现

使用冻结 EW 及 URO-08 运行时；原始素材只能从已授权目录读取。主机必须空出串行时段，注意共享机器，先检查 CPU、内存与磁盘。应用程序依赖 Python/NumPy/OpenCV 与 FFmpeg；`pkg-config opencv4` 无匹配 SDK 的环境不得宣称跨语言迁移成功。

```sh
# 从本目录，保留缓存，使用独立私有 TMPDIR。
set -eu
VSE=$(realpath ..)
export Q5_EW=/absolute/exact-clean-EvidenWeft
export PYTHONPATH="$Q5_EW:$VSE/uro-04/relations:$VSE/long-video/full:$VSE/uro-05/agent:$VSE/uro-07:$VSE/uro-06/run:$VSE/uro-06/a:${PYTHONPATH:-}"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONHASHSEED=0
umask 077
ulimit -Sv 4194304
python -B screen.py
python -B witness.py
# Separate attribution from speed and preserve logs outside Git.
media=/absolute/authorized-videomme
out=$(mktemp -d)
for action in plain audit-trace pair witness integration sift; do
  timeout --kill-after=10s 570s taskset -c "${NER_CPU:?one available CPU}" python -B lane.py "$media" --case 298 --roots 96 --action "$action" > "$out/$action.json"
done
timeout --kill-after=10s 570s taskset -c "$NER_CPU" python -B lane.py "$media" --case 298 --roots all --action audit-trace > "$out/all.json"
python -B summarize.py "$out"/*.json
```
