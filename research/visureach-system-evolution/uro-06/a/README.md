# A · 任务内驻留、等价计算复用

仅供 URO-06 研究进程。父提交 `a4d4bfddc06f9798f0d14cf4dec61692d7397ffb`。沿用 URO-05 joint 的 whole-source、无持久 root cache 路径、固定查询、独立原图核验及逐字节审计。不是产品默认实现。完整请求与自然样本结果见上一级报告；这里的控制不证明长视频能够完成。

## 改变了什么

1. **像素**：BGR 和原版 OpenCV 灰度结果写入同一不可变 bytes 的只读 NumPy 视图。仍逐帧执行；保存完整时钟和栅格顺序。所有空间窗口返回后释放像素引用。沿用 U4 的空临时文件句柄和进度接口，但不给它写栅格。计数器 `capacity=8` 仍对应浮点变换页和跨页诊断，不是原始图像的容量；看 `resident_frames`、`raw_cache_peak_bytes`。
2. **关系**：沿用 U5 已单独测试的 `pair_probe.split`。R1 自行准备，R3/R4 仅共享同一对帧、同一个 coherent 集合的向量范数及稳定排序前缀。每个臂独立执行 reference、局部拟合、配额、几何和接受逻辑。下一对重新准备。原比较顺序、根、覆盖、E 的首次成功规则均不改。省去的 tracks base64 仅是无持久缓存时不会被读取的 dirty buffer 副本；跟踪、见证点及完整 measurements 仍生成。
3. **空间**：原 `max(abs(x), axis=2)` 对固定三通道图改为逐点两次 `maximum`。输入仍是原 `signed` 和同一 `signed-offsets`，原始三通道全部参与，不改变减法、方向、精度、阈值或窗口。有限信号取绝对值后最大值是相同的输入元素；不是把浮点求和改为另一种归约顺序。不是三通道则拒绝。
4. **状态/交付**：按原顺序把不可变 JSON 字节放入端点桶；proposal 两个端点共享同一 bytes 引用。E 的有序迭代器只在该起点的所有左记录处理完后退役该桶；右/第三端点必须严格在其后。proposal/spatial 则在完整输出消费者用完该桶后退役。Q6 只回查需要的页，紧凑索引每条两个 uint64 + SHA-256；仍检查文件长度和所读条目哈希，完整输出文件和独立审计不省略。没有 SQLite 或临时关系载荷文件，仍有最终 routes、gzip、PNG 等真实写入。内存中的临时 bytes 不逐次计算磁盘传输校验；它们不是证据、不是跨请求缓存，也不是可恢复检查点。

**准入**：原始像素载荷 ≤384 MiB；活跃编码状态预算 ≤768 MiB（同一 proposal 两个端点保守各记一次；含索引、去重键）；累计最多 1,000,000 次载荷/索引预留。不是 RSS 上限，未包含 Python 容器、OpenCV、临时对象等，仍需外部 supervisor。超出任一限制退出，不删帧、不把未完成输出算通过。对 320×180 分析图，1,156 帧需 266,342,400 B；8,112 帧需 1,869,004,800 B，因此这种配置不用于中长片全驻留。存储与算子一起改变，A 相对 joint 的净差不能全归因给驻留。

## 验证 / 独立消融

在上一级运行说明的锁定环境中，`URO5_RESEARCH` 指向 research/visureach-system-evolution，`Q5_EW` 指向锁定 EW。用单独的新进程，不与其他 monkeypatch 请求共享宿主：

```bash
cd "$URO5_RESEARCH/uro-06"
export PYTHONPATH="$PWD/a:$PWD/run:$URO5_RESEARCH/uro-04/relations:$URO5_RESEARCH/uro-05/agent:$URO5_RESEARCH/uro-05/diagnostics:$URO5_RESEARCH/long-video/full"
python -B a/test_a.py -v
```

- `Unit`：接入 U5 的首次成功反例、跨 30 秒历史依赖、未知、无效区间，另测只读像素、容量拒绝、页顺序/损坏、取消恢复、源码锁，以及 8 种开关组合的实际生成函数结构。开关结构检查不等于八轮视频实验。
- `Live`：51 帧生成控制，逐页比对所有 channel、routes 和 gzip 原始 SHA，完整请求 normalized 指纹与 U4 固定控制一致。测试专用全量 JSON 解析不进入计时路径。
- 主矩阵的 A 使用 `optimized_a.activate()`，不需要附加开关。跨 U5 joint/A/B/C 做独立消融时，在已进入存储适配器后**再**进入 `common_a.compute(prefix=True, spatial=True, tracks=True)`；三个布尔开关分别是排序前缀、三通道 max、无消费者 tracks 编码消除。可逐个关闭，不能重复套用。C + 三项开启已通过同一 51 帧 smoke 请求；不代表真实中视频整链通过。

## 可选 D1 顺序提交对照（不在主矩阵）

`d1_ordered.activate("joint")` 只在独立测量进程替代 `d1_fast.activate("joint")`。单个 FFmpeg 顺序解码器、最多两个完整原生窗口在途。线程只做私有 prepare、nominate 和线程局部中位数统计；按输入序在主线程执行原版 forecast/count、PNG、窗口回执与 absorb。没有合并窗口或拆分窗口内部测量。384 MiB 仅约束在途 RGB，放不下两个时先消费最早窗口；单窗也放不下则退出。额外灰度、BGR、工作区和对象未计入该载荷上限。OpenCV 单线程；并发与单线程结果仍须逐主机逐输入检查。

```bash
python -B a/d1_abba.py "$MEDIA" "$RUNTIME" "$OUT"  # 可附 --single 仅做一次 AB
```

复用 run/d1_pairs.py 的独立子进程和核验范围：顶层 JSON、窗口 JSON（规范化任务目录和耗时）、保留 PNG 文件名与字节。只测 D1–D6，不含关系、ROI、原图或证明，不拿子阶段收益替代完整请求。51 帧生成控制的三个窗口与串行 joint 各 47 次中位数、51 份保留 PNG，全部上述检查相等，在途 RGB 峰值 6,266,880 B；这是正确性控制，不是并发提速结论。
