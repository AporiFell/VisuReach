# URO-02 · 数值批次与复用边界

研究基线 960f806af62e8410dd8e60a48c29f384caa1001d；QCSF-6 仍为 **PARTIAL**。本目录不修改默认路径。

**CONDITIONAL。** 同一帧、同一时钟、同一模型不保证同一个浮点结果。缓存不仅改变哪些行需要计算，还改变其余行实际进入编码器的批次。对“与本次请求从零编码严格等价”的调用方，保留完整批次或重算；对要求重演历史 Q2 缓存轨迹的调用方，保留原 aligned 模式与原始缓存历史。两者不能混称等价。不要用容差掩盖并列处的排序变化。

## 三条比较线

* **历史复验。** [旧记录](../../aks-l-qcsf5/adapters/compare.json) 在 16→17→16 照片轨迹的中轮最大差 4.47e-8，cat 首位 16→166。重跑 Q5 原 compare，仍见 [packed](packed.json) 排名变化，但这次是 coffee 196→91，最大差 5.96e-8；[aligned](aligned.json) 与同轨迹有历史缓存的 Q2 在 98 个分值和队列上都相同。不能把具体差值、命中维度或设备可重复性泛化。
* **新反例。** 在真实 Q6 Checkpoint 中，默认 aligned 中轮复用编号 0、16。第一组 8 个位置只编码 6 张。对 coffee，逐轮全量编码时 91 和 196 均为 0.2883727550506592，按序号取 91；stock 中 91 为 0.2883727252483368，196 未变，首位改为 196。91 自己并不是缓存命中项。即使每个查询最终都按原始 8 行切块进行矩阵乘法，也不能消除上游编码漂移。固定 3 张图只变文本时，第二轮 stock 只编码 1 条新文本，6 个分值有 5 个改变。
* **严格对照。** fresh（表中 cold）是每个语义调用前清空视觉、文本向量，保留相同的模型驻留、时钟和 RGB 缓存；不是每轮重启。stock 是未改动的 Q6 默认 aligned。strict 是 [StrictCheckpoint](strict.py) 显式子类，要求任务内串行、未替换、aligned、reuse，保留 Q6 调度、授权、源检查与预算。视觉以原始有序 8 行切片（含尾组）为单位，要求组内全部在场且每行来路一致，否则让整组进入原编码器。文本按编码器实际去重后的**有序原文组**整组复用；换序、空格、变长或缺项均保守失效。无跨任务缓存，不缓存候选或证据，不预先合并独立队列。

**驱逐边界。** 此版本 Q5 [semantic.py](../../aks-l-qcsf5/adapters/semantic.py) 在写入任何视觉向量前先将本次所有命中强引用保存在 found，Q6 此路径 local=0，只有一次非空 scores。evict 先存 8–15，再请求 0–15，此时前组写入会驱逐后组 5 个向量，但本轮后组仍在 found。下轮后组只有 3 个命中，strict 重算全部 8 个。若换成逐组读写、开放并行或增加第二次非空 scores，必须重新证明，不能直接复用此实现。缓存容量限制的是向量载荷，不是临时强引用、元数据或进程 RSS。

## 实测

[结果](results.json) 为 24 个独立 CPU 进程，4 条轨迹 × 3 臂 × 2 次正反序，每次启动一个完整的发现请求（含解释器、源与权重校验、CPU CLIP、FFmpeg、Q6 调度及结果传输，**不含**独立原图核验）；每进程一次模型加载。仅一套受控照片和一套 12s testsrc2，不是自然长视频。没有模型 Agent 认知、语义正确性或独立证据实验。所有返回值均为 UNKNOWN / proposal_only，观察预算为零，未要求原图，回执为空。QCSF 队列完整返回，另含两轮独立事件提名。支持、帧序、PTS、各维竞争信息、来源及队列均保留。只剔除 metrics，对完整结果逐字节比较规范 JSON 并留 SHA-256；各臂两次结果均可复现。计数按单次重复，不视为独立样本。

|轨迹|向量容量|stock 对 cold 完全一致轮次|stock 改变分值|编码张数 cold/stock/strict|严格整轮一致|
|---|---:|---:|---:|---:|---:|
|photo：16→17→16、尾组、换序、事件|16 MiB|2/7|19/176|88/41/52|7/7|
|short：9 张、改词、重复、移位、事件|8 个向量|1/8|53/144|72/17/52|8/8|
|text：固定 0/30/59，改词、单问、空格、重复|16 MiB|4/7|13/39|21/3/3|7/7|
|evict：8–15 → 0–15 → 0–15 → 8–15|23,040 B|2/4|2/96|48/21/24|4/4|

每个单元按 **cold / stock / strict** 顺序，二次中位数。CPU 为子进程树累计，峰值为约 4ms 采样的 RSS 求和，可能漏尖峰或重复计共享页。照片和短片主序列串行；追加 text 控制与部分请求有重叠，evict 单独追加，云主机负载未隔离。重放脚本统一改为串行，勿要求时间逐值一致。

|轨迹|墙钟 s|CPU s|进程树峰值 MiB|
|---|---|---|---|
|photo|15.154 / 10.997 / 12.204|22.251 / 14.428 / 16.122|964 / 978 / 971|
|short|12.482 / 8.529 / 12.551|18.555 / 10.307 / 17.868|960 / 959 / 961|
|text|9.992 / 7.050 / 7.459|12.522 / 7.397 / 7.965|923 / 921 / 921|
|evict|11.934 / 9.108 / 9.394|16.572 / 11.078 / 11.892|960 / 960 / 960|

strict 对 cold 为 26/26 整轮、455/455 分值完全相同。stock 为 9/26 整轮相同，87 个分值不同，最大差 5.96e-8。strict 比 stock 在四个中位数中都更慢，short 甚至比 cold 略慢；不宜默认启用，也没有证实通用内存收益。下步可在生命周期预算内比较按原始批次键存多份向量与保守重算，必须计入复制、驻留及失效成本。其他 CPU/GPU、驱动、非固定线程、不同模型、并行、AKS 选择器与多次局部细化尚未验证。

## 重放

在本目录运行，使用 Q6 的 Python 环境、[锁定权重](../../aks-l-qcsf6/environment.lock.json) 和 [本次环境](env.json)。额外 scikit-image 及其辅助包仅用于离线生成照片，不下载素材。不要使用 python -O。对照只需本地已授权资产。固定输入、完整查询和预算见 [worker.py](worker.py)。结果中原始时钟与进程统计逐臂保存，完整工作进程返回值重放时保存在临时目录。

~~~sh
export Q5_WEIGHTS=/absolute/path/to/locked-clip
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
export TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
python -B checks.py -v  # 仅查已保存的回执
python -B verify_env.py
d=$(mktemp -d)
python -B ../../aks-l-qcsf4/bench/controlled_source.py "$d/photo.mp4"
sha=923c74202209ac9d0db93bc554c670f3c0d898d1eb1694ba1754b2d8b9172045
(cd ../../aks-l-qcsf5 && python -B -m adapters.compare "$d/photo.mp4" "$sha") > "$d/packed.json"
(cd ../../aks-l-qcsf5 && python -B -m adapters.compare "$d/photo.mp4" "$sha" --aligned) > "$d/aligned.json"
python -B bench.py "$d/photo.mp4" "$d/raw"
python -B summarize.py "$d/raw" "$d/results.json"
cp checks.py "$d/"
python -B "$d/checks.py" -v
~~~

若不同机器未重现相同漂移，请保留原始输出，区分“没有重现已知反例”和“严格模式出现不一致”。不要修改容差将两类情况混为一谈。
