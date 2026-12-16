# A · 已知精确 PTS 回查与独立核验

基线：URO-03 研究提交 `58498f7b24a74d7e12626f4229573b99a6ffd5dd`，
产品 0.6 主机源码树保持原样。将限定补丁打到验证用临时真实 stdio 插件；不修改安装包、
不注册产品工具、不向模型开放文件入口。地址来自同任务、同流、单调完整时钟的精确
PTS，不是模型推测。A 由受信测试驱动先跑 Q6 的显式地址计划，再直接经同一授权会话调用真实 MCP 交付与核验，逐项限制固定地址数并复查授权；不把此路径冒充模型可调用接口或 Q6 自主决策试验。媒体为已冻结的 [Video-MME v1 发布](https://github.com/MME-Benchmarks/Video-MME/tree/06c2315b892f88578f81d73205d07cf576f292b9)，不随档案分发。

## A1. 打开、交付与错误回退

- 四臂：`full` 先建真实默认的 5 fps VisuReach 导航索引（有别于 B 的全帧 D1–D6）；
  `lazy` 只绑定全时钟；`shared` 直接从可信地址计划器复用等价整表；
  `key` 再为 input seek 提供前一个关键帧提示。近开头按原逻辑顺序解码。
- 三地址序列为第 1、正中、倒数第 2（0 基编号），每个独立交付原图、逐项核验。
  对于故障臂，保留目标 PTS 不变，令 seek 越过目标或令滤镜确实产生下一帧。
  原值不匹配时拒绝并清理失败产物，旧顺序路径获得真正目标后再独立核验。
- 记录中 `seek_attempt / seek_accepted` 用于交付成功率；起始正常顺序读取未调用 seek，
  不算失败，也不算在成功率分母。原图 PTS/原始 PNG/附件/流/时基逐项绑定，计时外
  再全新从头 FFmpeg 输出原 RGB 验收。PNG 与附件哈希分别匹配，不要求两个哈希相同。
  这些是原图完整性，不是语义结论，不声称 24 个回执等于 24 个独立测试视频。

## A2. 隔离重复扫描和 Seek

沿用 URO-03 644 的八个原地址（原轨迹：开头/正中/末尾、固定种子的两个
分散地址、四分之三位置三个相邻点）。交付路径在所有对照臂**完全相同**，
每个臂都从已授权源重新打开并交付原图。核验工作在独立目录重新做，严禁读取
交付 PNG 作证明。固定 ABCCBA：
1. `stock`：实际原生 `claim_verify` 对每个独立原图做单独的从头 ordinal 重解码。
2. `forward`：独立启动 FFmpeg，只做一遍从头按序号的选择，输出 8 张原 PNG。
3. `grouped`：按候选 PTS 把跨度 ≤3 秒的组放在同一次读取，同组从可信关键帧提示
   回查，早段保留顺序；逐张核对筛选输出的 PTS、时基、顺序、尺寸、原 PNG 哈希。
   若该组输出错误或缺失，所有未通过的项仍走原来的独立顺序核验。

原始引用顺序不因把 ordinal 排序解码而改变。原图批处理只用于 2–16 个可解析
同任务原图引用；未核验、派生/字幕/其他类型继续用原路径，不能升级到原图。
拒绝近似匹配；一组校验不等于把原来未核验的项自动标已核验。
Phase 9 的 rc.5 密集批量及远间隔负结果是先例，不能用于替代 0.6 的这组实跑。

## 指标与限制

- 完整父级计时从冷建实验子进程到退出并回收，记录工作进程树 CPU 和墙钟。
  `one_core_cpu_percent = 100 × CPU / elapsed` 可以大于 100%。CPU 亲和性 0–4，
  全帧通道使用另一组亲和性核；不声称整台机器无后台负载。
- Linux [proc I/O](https://www.man7.org/linux/man-pages/man5/proc_pid_io.5.html)：
  `read_bytes` 是存储层记账，`rchar` 是进程和已回收子进程的 read 字节，含 pipe、
  元数据、反复授权哈希，不是源文件字节或磁盘吞吐。定时外预热读源文件，主要
  输入在 tmpfs 上，低存储读取是该实验条件而非生产盘性能。另做私有 overlay 副本
  的 advised-cold 对照，Linux DONTNEED 是提示，不清共享 OS 的全部缓存。
- 每任务阻塞 I/O 等待不可用：`task_delayacct=0`，不把宿主机 /proc/stat iowait
  或定时采样的 D 状态当作单请求 I/O 等待。按 [Linux 延迟记账](https://docs.kernel.org/accounting/delay-accounting.html)
  与 [proc 文档](https://docs.kernel.org/filesystems/proc.html)的口径保留诊断原值与 null。
- FFmpeg verbose 的 decoded/encoded 来自实际视频流；传给下游的只有交付槽位数。
  这些 FFmpeg 计数不含 FFprobe 的内部解码、原默认视觉索引内部 Python 子阶段或计时
  外的 RGB oracle。按 [FFmpeg](https://ffmpeg.org/ffmpeg.html#Main-options) 意义，
  input seek 也可能预解码并丢弃 preroll。采样峰值线程数含辅助线程，不等于有效并发
  解码器线程；另列同时活跃 FFmpeg 实例。RSS 是约 12 ms 树求和采样，不等于 PSS。
- 所有复现必须有同一授权源。预热读取和裁剪两个词不能混用：没有裁剪长片，也不删帧。

```sh
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
taskset -c 0-4 python -B paired.py --video 068.mp4 \
  --sha 615749322254b066f3f9009bef2790313fb7f579e4eb643edef09671c9fa35dd \
  --mode opening --out repeat-opening.json
python -B paired.py --video 644.mp4 \
  --sha 0d316d8cde6beeabb7a118036221f3a98855765a46e2660c1127218048c51073 \
  --mode proof --out repeat-proof.json
python -B recount.py
```

补充机制检查与实际磁盘对照：

```sh
python -B proof_controls.py > repeat-proof-controls.json
python -B neighbor.py --video 068.mp4 --sha \
  615749322254b066f3f9009bef2790313fb7f579e4eb643edef09671c9fa35dd --out repeat-neighbor.json
python -B cache_pair.py --video 068.mp4 --sha \
  615749322254b066f3f9009bef2790313fb7f579e4eb643edef09671c9fa35dd \
  --storage /absolute/path/to/scratch-on-block-filesystem --out repeat-cache-pair.json
```

邻帧和磁盘对照原始记录使用 CPU 5–8（不同于主实验）；不要把这两组绝对耗时和
主实验直接归因比较。独立故障注入只改核验批次的输出选择或像素，警戒条件照旧；
导致一次批次尝试加每个地址的后备独立解码。计量中不能只保留后备解码、遗漏失败的批次。
