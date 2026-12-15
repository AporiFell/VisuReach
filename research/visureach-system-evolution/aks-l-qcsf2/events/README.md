# QCSF-2 · 事件提名：受控序列有收益，动态片不能替换原策略

**保持可选。** 相同支持点、每问 3 帧时，受控照片全扫的新提名从 5/9 提高到 9/9，单帧事件从 0/3 提高到 3/3。但 Apollo 的保守区间命中从 3/4 降到 2/4。在近十分钟的动画中，3 帧预算打平，4 帧预算反而少覆盖一个标注区间。结果不支持默认切换，也不能据此认为未命中的事件不存在。

## 运行与边界

在独立研究目录 `aks-l-qcsf2` 内，接 [Session](../reuse) 返回的**同一受信请求**：

```python
from events import nominate
result, field, stats, vectors = session.locate(video, req, return_vectors=True)
proposals = nominate(field, vectors, k=result["budget"]["per_query"], mode="fusion")
```

这是私有重排层，不改写 result、field、未知区间或证据账本；关闭即使用原 result。调用者负责检查原预算，且不得把私有向量或整张场发给模型。返回按查询分组的**支持性候选**；ordinal 与 pts 是实际采样地址，event_span 是该组首末样本 PTS 闭包，并非连续观察或真实起止。保留低读数、请求和评分器标识；这些哈希用于防串线，不构成授权。原图回查和证据核验照旧。空支持不产生候选。

- **adjacent**：相邻单位向量余弦小于 0.90 或 PTS 间距大于中位间距三倍时切分。返回同一视觉内容不自动合并非连续段。
- **event**：另检查组首锚点相似度低于 0.85，避免链式漂移。每轮先取未提名组中余弦最高的点，组用尽后才补同组。相邻高分不是合并条件。
- **fusion**：在 event 基础上，余弦加 0.15 倍截断到 ±0.06 的较弱竞争差，再加两项各不超过 0.012 的奖励：组边界变化 / √组内点数、距已选点最近的归一化时间距离 × K。边界变化取两端较大余弦距离除以 0.25，两个奖励均饱和。点数少不等于持续时间短。参数在评分前固定，未经跨片标定。
- 已有 EvidenWeft 关系变化可经受信宿主提供 `breaks={request_sha256, scorer_sha256, pairs:[[左序号,右序号],...]}`。仅接收同源同场相邻采样边、只加切分，不能强行合并或断言因果。实测没有绑定的关系轨迹，故**未使用关系信号**；注入测试仅验证接口，不证明关系收益。多问共用分段，时间 O(ND + QNK)，额外 O(ND + N + QK) 空间，主要为堆叠的 N×D 向量副本。未构造 N² 视觉矩阵。

## 统一比较

[原始地址与耗时](results.json) · [实验代码](compare.py) · [受控标签](../../aks-l-qcsf/fixture.py) · [Apollo 内区间](../../aks-l-qcsf/apollo.py) · [动画稀疏标注](bunny.py)

每行同源、同组四问、同 PTS、同 CLIP 向量与余弦、同每问上限 K。受控 128 秒、256 帧，正类三问各 3 段，茶只作竞争项。Apollo 约两分钟，四问各一个保守内区间。Big Buck Bunny（BBB，Blender Foundation，CC BY 3.0）是实际制作的动画片，不是自然实拍；取前 596 秒，每两秒一帧。评分前人工查看 2 秒缩略图，按相同查询的连续可见样本圈定 13 个正区间；同一次真实事件可能有多个区间。标签有遗漏，不是盲测，不把片外推为真实长视频普遍表现。

**K=4，各问实际 4 个候选**。格内为至少命中一次的正区间数；支持列是不看分数的可达上限。

|输入|支持|AKS 深度 2|Top-K|等时|EW 范围+排名|QCSF-1|相邻变化|锚点事件|融合|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|受控 128|6/9|6|6|3|4|6|6|6|6|
|受控 96+32|7/9|6|5|3|5|6|7|7|7|
|受控 256|9/9|7|6|3|5|6|9|9|9|
|Apollo 124|4/4|2|2|3|2|3|3|2|2|
|BBB 298|13/13|6|6|0|6|8|7|7|7|

- 直接用 [固定上游 CLI](https://github.com/ncTimTang/AKS/blob/b0b8a58fedf1d05d78151e2969cecde60e83721d/frame_select.py) 重排本次分数，不是重跑原采样器或发布分数审计。默认深度 5 在本组所有 K=3、4 输入均返回空：分到叶子的名额取整为 0。该臂保留在 JSON，**不能拿零输出宣称击败原版**。仅用原生参数设深度 2，K=4 时每问返回 4 个；未补齐或修补上游。
- [EvidenWeft 固定版](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/dacf_amr.py) 的 refine_amr_scope 是原生时间范围展开器，不是独立提名器。比较臂用前 ⌈K/2⌉ 个相隔超过两秒的余弦峰作种子，调用真实时间 AMR 在已核验原生时钟上展开 ±2 秒；仅在同一已测支持内轮流取各范围最高剩余分，不足全局补。种子、排名和补位是本实验适配层，**不等于完整 AMR 产品策略**。未追加解码、ROI 或核验。等时臂取等分区中心最近的剩余时点，保持有序。
- QCSF-1 用同一支持的实测行回放原 locate，要求完整结果和私有场逐项相同。K=3 取四名预算的前三；原分散算法为前缀稳定，其他策略按实际 K 运行。上游 CLI 时间为单次子进程（含启动），QCSF-1 计整个去模型后重排及建场，其余为场已就绪后 11 次进程内中位数，**不可跨边界作加速比**。

**原预算 K=3，QCSF-1 → 融合**。短区间定义为首末标注 PTS 差 ≤2 秒；受控中恰为三段单帧。重复率为同一问在同一正区间内首次之外的命中数 / 有正标注查询的全部提名数；空命中不是成功去重。定位距离为每个区间到该问最近提名的秒数（落入为零）取平均。

|输入|区间召回|短区间|重复|落入标注|距离 s|
|---|---|---|---|---|---|
|受控 128|6→6 /9|0→0 /3|3→0 /9|9→6 /9|5.94→5.83|
|受控 96+32|5→7 /9|0→1 /3|4→0 /9|9→7 /9|21.17→3.56|
|受控 256|5→9 /9|0→3 /3|4→0 /9|9→9 /9|21.17→0|
|Apollo|3→2 /4|无|3→0 /12|6→2 /12|0.52→0.55|
|BBB|6→6 /13|2→2 /5|1→1 /12|7→7 /12|50.92→46.15|

**反例与决策。** Apollo 的 wide 提名 3514 只超出标签最后一帧 4 帧，不能判语义失败；相邻变化臂 K=4 能保住 3456，锚点切分后不能。BBB K=4 的蝴蝶候选重复落入 186、188 秒，却丢失 106–110 秒。平均距离 33.54→23.69 秒并不意味着区间召回提升。受控片 event 与 fusion 召回相同，未证实额外竞争和新颖度奖励有独立增益。BBB K=4 融合额外约 2.06 ms，受控全扫约 1.91 ms；非端到端速度、内存或成本承诺。建议下一轮在新片标注上固定预算测试「保留原峰 + 剩余席位按事件补充」，单独分析跨切镜身份与视觉相似误并，暂不移植 Rust 或更改默认策略。

## 复现

从 [QCSF-1 输入准备](../../aks-l-qcsf/REPRODUCE.md) 的**第 1 节**准备 W、Q、独立 Python 环境、权重、AKS 和 Apollo。使用 [长片实验](../bench) 同一份 bbb.mp4 路径 BBB，校验值见 bunny.py。另取上面指定的干净 EvidenWeft 检出路径 EW，使用研究环境的 NumPy 2.3.5、opencv-python-headless 4.13.0.92（非 EW 完整生产环境）。不分发媒体、权重、外部源码或特征。

```sh
cd "$Q/../aks-l-qcsf2"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
python -m unittest events.test_events
PYTHONPATH="$Q" python -c 'from fixture import fixture; from pathlib import Path; import sys; fixture(Path(sys.argv[1]))' "$W/probe.mp4"
python -m events.collect "$W/model" "$W/probe.mp4" "$W/apollo.m4v" "$W/event-private"
python -m events.bunny "$W/model" "$BBB" "$W/event-private"
python -m events.compare "$W/AKS" "$EW" "$W/event-private" "$W/event-results.json"
```

collect 对基线 CLIP 视觉投影挂只读收集钩子，不另调用图像塔。只接收同次运行的私有临时目录，禁止混用、篡改或传入不受信任缓存。运行后核对 support_sha256、候选序号和各项分子分母；墙钟、CPU 和硬件相关浮点尾数可变。JSON 中相同输入两个 K 复用同一次 feature_collection，不可相加；feature_bytes_peak 来自原批次统计，不含收集向量副本。结果中的 [0,0] 表示分母空、指标不适用。
