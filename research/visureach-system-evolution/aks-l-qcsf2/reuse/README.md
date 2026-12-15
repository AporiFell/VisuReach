# QCSF-2 · 同一受信任务内跨轮复用

在研究调用方保留 **一个** Python 进程和 Session；不为每问重新开 CLI。默认不启动它，不改生产 MCP 或 QCSF-1。下例从本目录的上级 `aks-l-qcsf2` 执行。按[原版离线环境](../../aks-l-qcsf/REPRODUCE.md)准备模型、Python 3.12、FFmpeg 与依赖。仅验证本地 CLIP 路径，不运行上游 LongVideoBench。

```sh
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python -m unittest -v reuse.test_reuse
python -m reuse.verify_clip "$W/model"
```

第一条测试只用 NumPy 和替身检查失效、并发与错误边界，**不**证明语义能力。第二条用项目原有实照序列构造器，或加第二个参数传入 QCSF-1 的原 `photo/probe.mp4`。它检查四问组 → 改写一问 → 同组加密采样，与未改的 QCSF-1 Clip 冷算对比末轮的原始地址、未知序号、余弦（误差 ≤ 1e-5）、提名地址及低值标志。混合批次和 NumPy/Torch 乘法不保证浮点逐位一致；接近并列时名次和阈值可能翻转。这是受控回归，不是自然长视频性能测试。

## 调用与隔离

```python
from reuse import Session
from aks_l import disclose, locate

# req1、req2 沿用 QCSF-1 请求格式，宿主固定授权源与版本，不接受模型任意传入路径。
with Session(weights, batch=8, feature_bytes=16 << 20, text_bytes=1 << 20,
             clock_bytes=8 << 20, rgb_bytes=0) as worker:
    for req in [req1, req2]:
        result, field, stats, vectors = worker.locate(
            movie, req, source_revision="host-revision-1", return_vectors=True)
        page = disclose(result, field, "samples", limit=2)
        # 同一轮内交给可选 events.nominate(field, vectors, ...)，不要把向量回传 Agent。
off, _ = locate(req1)  # 原有关闭路径
```

- 同一 Session 每次调用串行，首次有效请求延迟加载一份固定 CPU 模型。无全局缓存、共享磁盘或常驻后台服务。每个授权任务、租户、权限代次各用独立实例；撤权先在宿主停止接纳请求、等待在途调用并丢弃其结果，关闭并销毁实例。close 等待活动请求并释放内部引用，不承诺立即归还 RSS、清除调用方持有的数据或取消在途计算。要隔离内存寿命可退出专用进程；跨进程不复用。调用方负责限制并发任务总数。
- 仅支持宿主控制的不可变独立媒体、固定模型目录与受信工具链，继承原 Scorer 的单视频流、单调整数 PTS、尺寸及跨解码器半个 tick 检查。拒绝不可靠时钟；不推断帧率。源每次前后均读 SHA-256，快照包含文件身份及时间戳；加载时校验所有固定模型文件摘要，每轮前后比较文件状态。探测、模型、打分或最终校验异常则清空 Session 状态并抛出错误，调用方按不可用处理，不能视为未发现目标。并非任意可写/恶意文件的 TOCTOU 防护，也不是主机授权机制。
- 矢量输出默认关闭。显式请求时返回按展示序号索引的只读 float32 行，附请求和打分器摘要，避免误用其他轮次。映射和明细只交给同一受信任务；副本与摘要不是授权、原图或证据。提名只建议回看，裁剪外、未测帧及帧间保持未知。原图请求与核验仍走独立宿主路径。

## 可复用对象与代价

|层|绑定和失效|默认保留上限|
|---|---|---|
|时钟|路径、文件快照、源 SHA、宿主修订、流、时基、ffprobe 身份与时钟代次|8 MiB 逻辑量，64 + 8 × 帧数/源|
|打分器输入 RGB|时钟键 + 解码版本/代次、格式、展示序号、整数 PTS|0，默认不留原始像素；按需单独启用|
|视觉向量|RGB 键 + 模型锁、数值与软件版本、预处理代次、批量|16 MiB，512 维 FP32 可保留 8,192 行|
|文本向量|模型及分词器代次、精确文本摘要；不按查询 ID 缓存|1 MiB，512 维 FP32 可保留 512 行|
|查询结果|**不缓存**：每次按当前问题、支持点、阈值和预算重新算余弦、竞争关系、覆盖、排名与候选|0|

每层独立 LRU，超大单项直接跳过；超过容量时循环扫描可能零命中。预算仅约束保留的数组有效载荷或逻辑时钟量，不含 Python 对象、模型、请求内批次、FFmpeg/解码器、调用方保留向量与明细。对比题数多时须另测 RSS。所有轮次仍有两次全文件哈希、时钟遍历与私有场序列化成本；无缓存命中时仍沿用按批随机访问，不保证缩短冷调用。解码器只在需要新 RGB 时创建，用完释放，不保存可变游标。

`worker.reconfigure(Recipe(...))` 可显式滚动模型、分词器、预处理、时钟或解码代次，按依赖清空相应层。这些是额外失效标志，**不能**加载任意权重或绕过 QCSF-1 的版本锁；实际升级应新建验证过的 Scorer。文件路径和快照经摘要进入 source_binding，跨机器重放不要比较私有场哈希作为数值等价指标。

`stats` 是本轮计数及计时：`decoded_frames` 为 decord 输出到打分器的 RGB 帧数，不含 GOP 内部解码或 ffprobe 内部扫描；`image_encodings`、`text_encodings` 计行而非前向次数；`feature_hits/(feature_hits+feature_misses)` 仅统计实际采样，空集无命中率。每层 `*_bytes` 是轮末存量。首次 `probe_s` 包含初次源校验，`model_s` 含首次模型摘要检查、导入、加载，`hash_s` 包括剩余源校验与末尾状态检查。墙钟包括锁等待和前后源检查；进程 CPU 不含外部 ffprobe，不是整个主机或真实 Agent 耗时。
