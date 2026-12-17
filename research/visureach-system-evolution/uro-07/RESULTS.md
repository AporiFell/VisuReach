# URO-07 依赖计算研究 · PARTIAL

**自然完整请求验收 BLOCKED。QCSF-6 仍为 PARTIAL。** 当前工作区、挂载目录和已保存文件中没有找到可按 URO-03 历史 SHA 验证的三份授权媒体。[逐项状态](results/availability.jsonl) 中 #298、#381、#644 均为 missing。没有重新下载，没有用生成片替代自然输入。未执行自然 #298 ABBA、#381 等量 288 根和 510 s 截止、#644 BGR drain。自然配对观察数为 0。未改变产品默认值。

## 来源与入口

开始时本地 work 及远端研究 U6 均为 `59f975c95e2a599c48073014d188244888c01366`，其父提交及远端研究 U5 均为 `a4d4bfddc06f9798f0d14cf4dec61692d7397ffb`。远端 main 初值为 `5e3164f04aadc2af804716db575cd3b13f170987`。两个发布记录分别在正确 HEAD 用 --committed 验过 65 和 44 个文件。首次在 U6 HEAD 对 U5 使用该选项得到 wrong parent，改到 U5 独立工作树通过。核对 [U5 手册](../uro-05/RUN.md)、[U6 手册](../uro-06/RUN.md)、[此前的方法限制](../uro-06/METHOD.md) 和 [结果](../uro-06/RESULTS.md)。没有合并往届的时间数据。

同一 U4 window-native-hash 请求经 U5 profile 走原生比较及原生序列化，经 joint 使用 U5 lifecycle 和流式校验。A 用 U6 原始内存与联合计算路径。U7 保持 U6 driver 和 U5 受校验的 profiler，子进程在工作前固定 OpenCV 1、OpenCL 关闭，验证真实导入。EvidenWeft HEAD 为 `323df669bb806984e18c25b3a75756504d646491`，VisuReach 为本仓库 video_observer_offline060，Git tree 为 `3ab0ddd45badd4cc913182ca11a0706f5ea39953`。每条记录中 binding 列出 indexing.py、python/resumable.py、vendor/P2_24/if16_research/nominate.py 的实际相对路径与源码 SHA，以及 OpenCV build 摘要。原始 D1 字节检查仍执行，错误 SHA 反例被拒绝。

## 已证明的范围

下表仅描述 **U4 51 帧、三个离散 17 帧 burst 控制**。它有显著时间间隙，画面为 320×192，不能推断密集自然视频收益。先单独用 profile 归因，完整 10.810 s，source tracks 0.605 s、witness tracking 0.130 s、关系行 0.268 s、空间配对 1.532 s。时段相互嵌套。再对 A 作一次非计分入口检查。随后完成 21 个串行请求，含 4 个 U5/A、2 个诊断、5 个独立消融、4 个单/双窗口、4 个 A/组合、2 个 C 入口检查。没有停止或失败的计时请求。

每次都与独立 profile 完整比较了 16 项规范化检查、原生 routes.json / measurements.json.gz / relations-receipt.json 长度与 SHA、完整解压测量流、原图核验及 attestation、UNKNOWN 状态、时钟与全支持计数。保留 51 帧、50 DACF 边、93 根、R0/R1/R3/R4 行数 101/404/403/399、328 空间 C 和 52 E。独立原图交付和核验实际执行。候选和测量均不作事实证据。去除的差异仅沿用旧入口的小文档 receipt.json 和 scan.json 的 seconds、任务目录和源目录前缀、操作性 proof reference，性能计数独立记录。原生关系三文件无归一化。公开记录只留核验对象摘要。

**文件名反例。** control.mkv 的规范摘要为 `ef765b2aa8b647fccf61fd321ed976a7d1fa7c0dc0fff2e3306f2ec7e19da6f3`。初次对照旧控制有三项 catalog.json 差异。将同字节硬链接为历史文件名 bursts180.mkv，另跑组合臂，恢复 [U4 原值](../uro-04/relations/hash_check.json) `df84ea289f1718dde7df7361ab09f27450da6cf44922bb6453a48379245c0842`。没有删除目录字段来通过比较。见 [双名称及原生归因](results/reference.json)。

## 配对观察

[逐次原始记录](results/control.jsonl) 按 plan 和 index 读取，start/end 为外围进程时间戳，可排序检查无重叠。每行的 wall、cpu、monitor 单位秒，rss、pss、disk 与 task I/O 单位字节。表中每格按执行顺序，差值是对照减试验。第一组对照是 U5，第二组是 ordered-1，第三组是 A。

|控制组|顺序|完整 wall s|逐对差值 s|树 CPU s|采样 PSS MiB|
|---|---|---|---|---|---|
|baseline|U5 A A U5|10.320 / 11.315 / 9.984 / 10.708|−0.995 / +0.724|10.535 / 11.389 / 10.156 / 10.896|166.5 / 161.5 / 163.0 / 179.9|
|windows|1 2 2 1|9.226 / 8.749 / 8.881 / 9.979|+0.477 / +1.098|9.369 / 9.450 / 9.601 / 10.146|163.5 / 233.3 / 213.6 / 176.9|
|bundle|A U7 U7 A|9.722 / 9.369 / 9.839 / 9.475|+0.353 / −0.364|9.798 / 10.096 / 9.853 / 9.553|141.5 / 184.8 / 195.3 / 157.2|

**没有稳定的组合提速。** 首对组合更快但 CPU 更多，第二对更慢，两对采样内存都增加。单独消融 A / LK / spatial / views / A 为 10.092 / 9.865 / 9.720 / 9.725 / 9.476 s，参考臂自身波动已覆盖中间差异。一次 C 入口对照仅确认输出。不给各段节省求和，不把单次或截尾结果用于策略排名。

环境为 Linux 6.18.64，AMD EPYC 9V74，Python 3.12.14，NumPy 2.3.5，OpenCV headless 5.1.0.95，Pillow 13.0.0，SciPy 1.17.0，psutil 7.2.2，FFmpeg 7.1.5，Node 24.22.3。旧 Python / FFmpeg / Node 小版本不同。原 venv 缺 psutil，另建私有 venv 解决。可见 CPU 0–4，cgroup 配额 400000/100000，内存 16 GiB。工作 CPU 1,2，采样器 0，OMP、MKL、OpenBLAS 各 1，FFmpeg 原生线程配方未改，线程数含子进程采样峰 16–26。预检无其他可见实验，串行且同 TMPDIR 加锁。每次新进程、全文件预读、新 scratch，overlayfs 未清缓存，未测冷设备。负载 1 分钟值 0.25–1.14。无 cgroup throttle，宿主聚合 steal 每次增加 0.84–2.64 s，无法归到单请求。CPU/I/O PSI 不可读。不能保证云宿主独占。

墙钟计入 worker 启停和请求内清理，不计准备时独立 oracle、预读及外层临时目录最终删除。采样器 CPU 0.099–0.140 s。RSS 约 120 ms、PSS 和私有临时文件分配约 2 s 抽样，峰值可能漏报。task 的 rchar/wchar 包含缓存和管道，read_bytes/write_bytes 是 Linux 存储归属，保留 cancelled_write_bytes，不能解释成设备总量。控制中六条分析腿共输出 204 个三通道栅格，按 FFREPORT 输出数和布局推得 37,601,280 B，不含 MCP 或协议开销。U5 两次读归属均 0、写约 44.8 MiB，A 两次写约 24.1 MiB。临盘采样峰分别为 23.6/32.0、21.4/14.9 MiB。U6 #381 的 4.57 GB 是逻辑回读，未作为物理成本。

## 条件成立的原型

- **D1–D6。** 窗口使用原时钟及 30 秒分组。一个连续解码器、1 或 2 个在途槽、合计 384 MiB 原 RGB。完成结果按槽预留 512 MiB / 槽数，发布 future 前递归核算 Python 对象、数组及其 backing，过大即失败。它限制结果队列，计算过程、异常栈、分配器和已交给顺序写者的内容另占内存。串行消费原 forecasts、回执和 PNG。实测双窗 active 峰 2，RGB 峰 6,266,880 B，ready 峰 1、4,355,337 B。未加第三槽。full 阶段墙钟依次 2.788 / 2.080 / 2.150 / 2.933 s。独立 [检查点检查](results/checkpoints.jsonl) 中 A、ordered-1、ordered-2 的完整材料目录摘要、三份窗口回执、51 张留存 PNG 名称及字节一致。256 B 结果预算强制失败时检查取消请求、线程回收、无完整 manifest。没有声称取消一定抢占已在运行的任务。

- **关系根。** U6 A 既有 GFTT/SIFT、R3/R4 排序前缀和冗余编码消除未计新功。新增仅在同一根内短存 source 双向 LK，R0 仍以独立 240 上限执行 GFTT，source 上限 300。相同进程构建、同对象有向灰度端点、同完整图边界、float32 连续布局及全部输入点形状、步幅、顺序、字节、15×15、level 2、无初值、相同隐式参数才命中。点数不同不切短，反向用实际 moved 再核对，13×13 witness 路径不共享。原生几何、阈值、排序、首次成功、E 和历史读取保留。每个新根清空，最多两项。反例覆盖方向、参数族、顺序、截短与不同对象。不能推断纹理丰富的输入有同样命中率。

  [固定根诊断](results/prefix.json) 保留原生循环，离线预解码至最大必需序号，计时从根计算到见证构建，不含解码、E join 或空间。93 个有序根逐项比较候选 ID、精确分数 hex、顺序、完整 item 和 witness 路径摘要。四次均相等。原 / 复用 / 复用 / 原墙钟 1.505 / 1.221 / 1.341 / 1.331 s。首次 source 520 ms、witness 150 ms、relation_rows 263 ms（排序 1.31 ms）、帧列表访问 0.47 ms。R0 80 / 39 / 44 / 74 ms，每个复用臂命中 96 次。完整请求 diagnosis 另计 Pages.read、A 排序前缀、局部尾段和写者。未证明 LK 金字塔准备或缓存容量是瓶颈，未扩槽、未改变分页、未开发金字塔。

- **空间。** [隔离重放](results/spatial.json) 以源、流、精确时钟、所有 BGR 和 gray 字节封存内存输入。逐原生 30 秒窗口运行，完整 B/C/E、unknown、operations 及窗口内去重 PTS 对同摘要。六次都是 87 对、114 次方向调用、328 个 C。只在全量关系的私有调用点用 thin。经时差 gate 后、质量或配准弃权前留下 PTS 对，沿用原集合去重，不用 study 调用数代替。每个有效方向的 SpatialStudy 保持，删去该点没有消费者的 raw 差值归约、regions、D2/D3 提名及详细 trace，未改公开 paired_endpoints 或 D1。首次 A 的 registration / difference / study / derived 约 75 / 559 / 216 / 157 ms。A 两次整体回放 1.020、0.920 s，thin 0.729、0.852 s。difference 包括 warp、photo 获取及差分，derived 从 regions 开始，未含 raw。serialize 是隔离校验编码，真实 C 写入另在 diagnosis 的 write_C_ns 内，含于 study。未以历史 #298 数据替代空间验收。

- **转换。** U6 D1 直接 RGB、私有 median 和空间 max3 已存在。A views 仅接收完整连续、只读、独占整块 bytes 的 BGR 视图，保留新生成只读 gray，按 BGR、gray 顺序增量哈希，相比两次 tobytes 与拼接每次控制消除 25,067,520 B 显式拷贝载荷。没有省掉彩色输入、灰度算法、独立核验、跨进程解码管道，未做 luma 替换。未验证 #644 单通道交接。

- **准入。** [admission.py](admission.py) 为只读建议器。按绑定、单调时钟、320 宽实际舍入高度、最大原生窗口、全量栅格、状态上限、可用内存与盘、亲和性、配额和并发分摊。保留 A 的 384 MiB raster、768 MiB 状态和百万记录实际限制。1–2 GiB 加窗口倍数为保守试验余量，未经长片校准。估算不能约束内容相关的输出大小或硬限制内存。默认不选择实验双窗。控制输入以实测 4 CPU 配额、约 15.3 GiB 可用、29.4 GiB 盘，建议 A，显式 opt-in 才建议 two A。可降级至单窗、joint 或 BLOCKED，不改变帧支持。没有生产自动调度。

## 独立按需对照

[请求定义与首轮](demand.py) · [新增原生 scoped 差分入口](scoped.py) · [11 个控制项](results/scoped.jsonl)。不经过 paged，原适配器仍拒绝 scoped。输入为 SHA、流 0、time_base、有序整数闭区间及单通道。目标仅为相交根上的该通道测量，或两条 E pane 各自 chains、extended 内按原次序相交的完整记录。相交条件为首 PTS ≤ 请求上界且末 PTS ≥ 请求下界。没有用区间内端点数过滤链。

1. 固定投影函数，先生成未改动的全量 EW 输出，再做投影。
2. 独立执行冻结 compute_relations，传精确 source_binding、bounds_pts 和 enabled。E 显式启用 R3、R4 两个演化通道，保留对应见证与历史。
3. 另起调用验证按需分派。R0 仅取相交 near，R1/R3/R4 由原生 scoped 计算相交根及各自全图端点依赖。局部请求复用现有 EW 能力，没有独立发明新的跟踪器。未请求范围标 UNKNOWN/uncomputed。E 未证明一般闭包，分派一律执行全量再投影。没有从局部结果推断 E 或证据。

11 项均为三方有序字节摘要一致。800–2200 的 R0 有 9 个根，R1/R3/R4 各 19，E 有 28 条。901–902 无源 PTS，仍有一条 near 和另两条 long 跨界，E 为空。[首次测试](results/scoped-initial.jsonl) 错误地要求该区间每通道非空，三方已同为空时触发断言，保留 8 项后停止。修正控制断言并增加 1501–1502，此区间同样没有源 PTS，E 却有 28 条相交记录，逐段核对 30 次窗外中间 PTS 引用均在支持范围内（重复引用计次）。原生 scoped 输出栅格 17、任务保留 17，E 全量回退分别为 51、51。9000–9100 空隙下 R4 和 E 投影均空，原生 scoped 输出与保留均 0。emitted 来自 raster_emitted_by_decoder，retained 来自 raster_count。这里没有共享池命中，两者相同，不能据此推断解码器内部只解码这些帧。独立 E 内核反例调换竞争第三段后首次成功键由 8 变为 2。以上是测量投影实验，不计为完整请求加速。

## 回归与边界

[复现命令与开关](README.md)。8 项 U7 反例和回归、U5 lifecycle 10 项、audit 3 项、U6 A 6 项与 C 5 项通过。review.py 复核封存结果。本轮未验证自然收益、小时级全链路、更多槽位、单通道 DACF、通用 E 闭包或硬资源上界。没有开启新分页、数据库、Rust、ASR、BM02/BM03、GPU 或付费调用。
