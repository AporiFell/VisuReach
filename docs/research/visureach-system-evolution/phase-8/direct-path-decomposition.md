# C · 哪些进程真的参与已知 PTS 交付

[总结果](results.md) · [原审计入口](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/mcp_stdio.js) · [开片和取图](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/index.js) · [建库](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/python/resumable.py) · [核源](https://github.com/AporiFell/dsh-visureach/blob/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060/integration.js#L377)

## 实际调用图

实线结合源码与子进程、请求事件核对。进程内函数依据源码条件推导。虚线只表示注册。

```mermaid
flowchart TD
  P[Python client / Popen] --> N[Node mcp_stdio.js / apply / installExtensions]
  N -.注册 worker 回调.-> W[python/evidence.py 未进入]
  N --> I[dispatch initialize / tools-list]
  I --> O[video_open / trustedInputPath / indexVideo / sha256File]
  O -->|空目录| X[index_video.py main / scan / describe]
  X --> F[probe_video 和 ffprobe show_frames]
  F --> G[FFmpeg 选帧 / nominate / merge / 写检查点与索引]
  G --> H[核摘要与发布 / load / 绑定]
  O -->|重启| H
  H --> J[observation_goal]
  J --> K[delivery_request / sourceTimeline / ffprobe 全帧时钟]
  K --> L[nativeFrame 目录外帧 1]
  L -->|空目录| M[verifiedSeek 短片返回 false / decodeFrame / FFmpeg]
  L -->|重启复用 PNG| R[readFile / attachPng / saveImage / 记账]
  M --> R
  R --> A[base64 / JSON / stdio / 客户端收图]
  A --> V[claim_verify / verifyOriginal / exact / 已有 timeline]
  V --> Z[backend.decode / decodeFrame / FFmpeg 独立重解]
  Z --> Q[比对原图哈希 帧号 尺寸 / 回传完整性与语义限制]
```

原生读图按 v:0 解码序号选择。取到 3050 依赖完整源时钟。建库 describe 已看到所有帧，但 source.json 存的是抽样帧，不能拿六帧目录替代完整时钟。核源总是重解，不能省作缓存命中。实际检查顺序含源绑定、活动日志与发布，图省略了并发的归档维护。

## 探针和干扰

仅在审计安装上，各条件六次，每次新空目录再重启。b 是无子进程包装的基线，保留相同客户端、计时和校验。w 是第七阶段 shell 计数。d 再加 [Node preload](../../../../research/visureach-system-evolution/phase-8/probe.mjs) 和仅对其子进程可见的 [Python 探针](../../../../research/visureach-system-evolution/phase-8/probe/sitecustomize.py)。未改已装文件。每个三元组的全程汇总如下，数值列顺序固定为 b/w/d，单位 ms。

| 轮 | 执行顺序 | 空 b/w/d | 重启 b/w/d |
|---|---|---:|---:|
| 1 | bwd | 4377.42/3422.44/1772.55 | 842.94/552.56/664.45 |
| 2 | bdw | 2115.92/2444.06/3048.68 | 562.46/791.50/735.24 |
| 3 | wbd | 3406.94/4183.12/3737.46 | 878.58/1089.70/472.24 |
| 4 | wdb | 1718.19/1395.29/2143.99 | 478.92/339.42/423.37 |
| 5 | dbw | 1974.50/1541.10/1658.14 | 491.81/441.32/408.45 |
| 6 | dwb | 3354.42/2254.69/2109.05 | 812.04/471.05/495.18 |

| 对内差 | 空中位数 [范围] | 重启中位数 [范围] |
|---|---:|---:|
| w−b | −378.150 [−1099.73, 776.18] | −94.995 [−340.99, 229.04] |
| d−b | +7.080 [−2604.87, 932.76] | −130.925 [−406.34, 172.78] |
| d−w | −14.300 [−1649.89, 748.70] | −4.370 [−617.46, 111.89] |

原计数器两层及详细探针重启层相对裸入口触及 25 ms 干扰线。差值正负混杂，无法分离真实包装开销，负值不能解释成加速。负载 0.835–1.861，cgroup 节流增量最高 737.915 ms，wait4 被动切换最高 52700 次，全部保留。36/36 正常退出并通过核查，共 144 工具调用，目标墙钟 57609.19 ms，CPU 73081.54 ms，最大 RSS 70108 KiB。w、d 每次空/重启为 8/3 次启动，b 未插计数器。

## 边界表

中位数，单位 ms。Python perf_counter、monotonic_ns 与 Linux Node hrtime 统一到单调毫秒，检查每次事件顺序。Node performance.now 与 nodeTiming 作运行时相对时标。单项中位数不可相加。内部列嵌套在父行内。首先给出相同客户端的完整分母。

| 组 | 首图 | 首核 | 全程 | CPU | RSS KiB | 缓存 B |
|---|---:|---:|---:|---:|---:|---:|
| 空 b | 2386.005 | 2735.135 | 2735.170 | 3568.640 | 69752 | 153526 |
| 空 w | 2100.535 | 2349.330 | 2349.375 | 3190.360 | 69916 | 153526 |
| 空 d | 1915.185 | 2126.380 | 2126.520 | 2820.545 | 69262 | 153526 |
| 重启 b | 456.310 | 687.200 | 687.250 | 655.545 | 38722 | 167144 |
| 重启 w | 355.130 | 511.770 | 511.805 | 525.570 | 38778 | 167144 |
| 重启 d | 295.065 | 483.680 | 483.710 | 490.010 | 38546 | 167144 |

| 边界 | 裸空 / 重启 | 探针空 / 重启 | 包含和遗漏 |
|---|---:|---:|---|
| 启动至 Popen 返回 | 1.323 / 1.291 | 2.116 / 1.472 | 含 stderr 打开，不表示 Node 已就绪 |
| Popen 返回至 initialize 返回 | 103.042 / 138.207 | 109.819 / 94.852 | 同时等待 Node、插件与握手 |
| tools/list 往返 | 11.820 / 4.509 | 7.827 / 3.009 | 之后才计算工具表摘要 |
| video_open 往返 | 1748.995 / 68.685 | 1300.535 / 29.015 | 新建或验证复用 |
| observation_goal | 9.980 / 12.180 | 5.225 / 8.125 | 含日志 |
| delivery_request | 406.720 / 166.090 | 334.945 / 136.930 | 含时钟、原图、附件、传输 |
| claim_verify | 288.120 / 237.460 | 191.055 / 180.455 | 独立重解与回执。另行全流 RGB 核对在计时外 |

仅 d 可见的嵌套时间如下。

| 范围 | 空 / 重启 ms | 主要边界 |
|---|---:|---|
| 计时起点至 Node 时钟原点估值 | 8.314 / 7.703 | preload 时 hrtime 减 performance.now 再减起点，有采样误差 |
| Node bootstrapComplete | 47.200 / 37.787 | 相对运行时原点，不含全部用户模块 |
| preload 记录到解析首请求 | 42.781 / 37.963 | 含挂钩、导入、配置、注册及等待 |
| 首末文件加载跨度 | 23.568 / 22.045 | load 回调自身合计 1.112 / 1.076，不能代表模块求值耗时 |
| initialize 解析后至响应编码前 | 0.225 / 0.340 | MCP dispatch 区间 |
| index_video.py | 1261.626 / 无 | spawn 至 close。首个探测前 441.701，含解释器、依赖、源校验与准备 |
| 视频探测、帧时钟两次子进程 | 110.867、106.187 / 无 | 封装至 wait，解析和采样决策未单测 |
| 建库 FFmpeg 生命周期 | 560.327 / 无 | 管道同时处理帧，含等待和提名重叠 |
| delivery 的 ffprobe | 178.954 / 124.513 | 每个新绑定都取完整时钟 |
| 交付 FFmpeg | 129.760 / 无 | 重启已命中原图 |
| 交付解码关闭至 base64 开始 | 16.758 / 不适用 | 含核源、持久化、PNG 结构筛选、附件、账本等，无法单拆 saveImage |
| base64、响应 JSON | 0.027、0.010 / 0.025、0.012 | 小图编码，未推及大帧 |
| 编码结束到客户端读回 | 0.392 / 0.253 | 含 stdout、调度、解析和舍入，非纯传输 |
| 核源重解 FFmpeg | 165.114 / 153.706 | 两层均实际运行 |

## 变更文件与因果范围

两份旧包各 212 个安装文件的逐文件比较只差 [evidence.py](https://github.com/AporiFell/dsh-visureach/commit/459ac68276af6b6b4d2435c730c163340dcd6bb9)。变更将顶层依赖与协议读取移入 inspect_pair、semantic 或 crop。index.js 初始化时构造路径并注册回调，只有调用 backend.worker 才启动它。stdio 加载 index.js 和 live_plugin.js，经典 apply 处理这四个工具。无开片时扫描或导入该 Python 文件的调用边。

12 条 d 轨迹均核对模块加载、6 个请求/响应及子进程返回。6 条空目录各只启动一次 Python，脚本为 index_video.py，审计钩子没有观察到 evidence.py 的 exec，退出模块表中也无 evidence。均有 cv2、NumPy、PIL 和 resumable，属于索引器自身依赖。其余 6 条没有 Python。没有看到 worker 初始化、变更函数执行或由它触发的依赖初始化。Python 钩子覆盖 sitecustomize 之后，不能证明所有平台或所有动态加载形式。历史 C 的计数、建库与命中状态吻合同一条路径，未对 C 做新追踪。打包和安装在计时外，文件布局、页缓存或调度的间接影响不可排除。没有依据把开片差额分摊给变更文件，也没有直接修补依据。
