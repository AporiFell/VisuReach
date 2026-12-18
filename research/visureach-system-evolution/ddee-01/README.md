# DDEE-01 · Demand-Driven Evidence Execution

**PARTIAL：保留按需关系原型，不改默认。** 继承 [Demand Relationships @ 3dd7216](https://github.com/AporiFell/dsh-visureach/commit/3dd721649b9e883903dcf31596f9c94f769aae11)，其唯一父提交是 [URO-07 @ 53f754f](https://github.com/AporiFell/dsh-visureach/commit/53f754f691e735539892298868434145252441d1)。本研究比较减少计算范围的策略，与 URO 的等量完整请求优化分开。

[实测与负结果](RESULTS.md) · [查询/执行契约](executor.py) · [E 支持闭包](planner.py) · [JSONL 工具](tool_api.py) · [固定轨迹与采样](run.py)

## 执行链与责任

```mermaid
flowchart TD
  Host["宿主: 单任务授权、源修订、流、原生时钟"] --> Info["基础信息、精确地址及范围"]
  Info --> Policy["外部 Agent 或显式固定调用方：指出信息缺口"]
  Policy --> Nav["VisuReach 地址 / AMR 范围建议"]
  Policy --> DACF["DACF 输入：全支持变化；不受关系范围裁剪"]
  Policy --> Need["关系通道、闭区间与全图测量预算"]
  Need --> E["依赖展开、保留窗外见证与竞争"]
  E --> State["复用同任务、同通道、同配方的已测根"]
  State --> Native["原生根内计算 + 原始顺序连接"]
  Nav --> Check["独立原图交付与核验"]
  Native --> Policy
  DACF --> Policy
  Check --> Policy
  Policy -.不足可停止.-> Unknown["UNKNOWN；不删其他算法的候选或解释"]
```

- 查询包含原生闭区间或精确整数 PTS、通道、维度、对象提示、ROI、历史、竞争解释、证据要求、新根预算。范围、实际执行的根、依赖栅格及已经独立观察的地址分别返回。无局部源 PTS 仍可有跨界 E。收窄只筛有序结果，不重置全图边界也不改变首次成功。
- **能力边界：** 已接 EvidenWeft 原生测量；已运行全时间戳 DACF 输入扫描及 AMR 的原生范围记录（无自动附图）；导航是一条精确地址入口，不声称复刻所有生产目录方式；独立证据用产品现有交付与核验入口，研究工具只给一个封存控制绑定已知像素谓词。DACF 返回变化量而非语义；AMR ROI 是空间范围，不表示对象身份已测。AKS-L、PrediLoom 本轮只登记能力，未绑定在线。工具/调用方无统一评分、无跨算法候选删除接口；不同建议指向同一张原图不是多份独立证据。
- 候选、测量、原图回执分离。NOT_COMPUTED 为未执行或拒绝展开；NOT_OBSERVED 为未获取独立观察；NOT_FOUND 只对当前通道及覆盖有效；UNKNOWN 不隐藏反例。ROI、对象、非全图维度或非 E 历史没有充分原生语义，返回 UNKNOWN。零值、无结果、未测和不确定不可互换。
- E 输入是**原时钟**上的全部 near/long 边。先索引二段前缀的最早起点和三段可能终点，按闭区间选潜在相交的前缀。若任何第三段可能进入范围，纳入该端点的**全部**第三段，连范围前已成功的竞争者和失败路径也留。依次计算每根完整见证，再以原始顺序重建连接后投影。不能用时间裁剪替代闭包。时钟窗归属冲突或前向/窗界条件不能证明时，底层允许受信宿主执行原生全量投影；无宿主许可的 JSONL 入口只报告 UNKNOWN。
- 状态同一任务、授权代次、源、流、时钟、程序指纹和通道隔离。扩张只测新根；重复轮只重连或重新筛选。不同通道不交换根；源摘要在关键阶段重新查验。状态 128 MiB 的有效载荷限额，不限制工作数组/解释器/子进程真实峰值；DACF 缓存另设 4 MiB 运行上限。采样不能代替授权。生产撤回与并发隔离未验，不要将 `Grant` 当凭据。

## 离线复现

用干净研究 checkout 和 [URO-07 依赖版本](../uro-07/README.md)。单独设一个私有可写目录，不把生成的片段、原图、全量 manifest 或证明对象写进仓库。以下以本目录为工作目录。用对应主机可用 CPU 代替示例 1、2。不尝试下载缺失媒体、模型或私有输入。

```sh
umask 077
export Q5_EW=/absolute/clean/EvidenWeft-at-323df66
export TMPDIR=/absolute/private/scratch
mkdir -p "$TMPDIR"
source env.sh
test "$(git -C "$Q5_EW" rev-parse HEAD)" = 323df669bb806984e18c25b3a75756504d646491
python -B -m unittest -v test_ddee
python -B fixtures.py u4 "$TMPDIR/control.mkv"
taskset -c 1,2 python -B protocol_test.py "$TMPDIR/control.mkv"
taskset -c 1,2 python -B switch_test.py "$TMPDIR/control.mkv"
for fixture in u4 cfr vfr; do
  if [ "$fixture" = u4 ]; then proof=--proof; else proof=; fi
  taskset -c 1,2 python -B run.py matrix "$fixture" "$TMPDIR" "$TMPDIR/$fixture.jsonl" --repeat 2 $proof
done
```

原始测试使用 tmpfs（不是专用磁盘），应按实际机器注明；FFREPORT 的开销也计入实测。不需要读网络。运行 `tool_api.py --source "$TMPDIR/control.mkv" --authorized-sha256 "$(sha256sum "$TMPDIR/control.mkv" | cut -d ' ' -f 1)"` 后可用每行 JSON 指定动作（例如 `{"op":"info"}`；完整序列见 [协议测试](protocol_test.py)）。该参数只是可信宿主先授权整源后的字节绑定，不用于给未知文件授权。真实模型环境为空时，不将上述调用轨迹当作真实 Agent 评测。

## 下一阶段

先恢复并逐字节准入三份历史授权的 Video-MME 固定样本；独立标注短事件、反例、两条相似链及必要不同原图，封存查询及证据预算。按 URO 前置检查试短片，报告自然的帧支持、候选、足以改变结论的独立证据和真实成本；原始媒体不发到 GitHub。再测试长片/真实 VFR、多窗口、动态查询退出，以及同一预算下全量、原生局部、真正有模型驱动的按需运行；官方 QA 和没有模型的替代实验不能混在一起。收益指标优先为首次足够证据以及未解决解释，成本按新根、解码、源校验和存储分列。不建议默认 80% 切换，不设跨任务共享，不做语言迁移、生产集成、ASR/BM02/BM03 或付费请求。
