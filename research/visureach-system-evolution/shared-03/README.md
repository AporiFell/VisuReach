# Shared-03 · 精确随机访问与融合首轮准备

[Shared-02 3871965](https://github.com/AporiFell/dsh-VisuReach/tree/387196564f1cfb7b6b3c15b2a8bf50c00f7c4737/research/visureach-system-evolution/shared-02) 的 D1 保持主架构。单任务、单进程、完整授权的本地研究。**QCSF-6 PARTIAL**。本目录以外的文件、默认插件和公开 main 保持不变。没有模型 API 调用。

[研究结果与局限](RESULTS.md) · [实现边界](ARCHITECTURE.md) · [五源计量及 Pareto](results/TABLES.md) · [联合检查点](CHECKPOINT.json)

**建议**　任务只要求局部观察时，保留按需准备。已经知道任务需要全帧 DACF 时，可显式选择融合扫描。#644 的短任务首先拿到核验结果需要约 49–52 秒，融合扫描约 65–76 秒。第 7 轮请求全帧分析后，融合路径累计更快。

![644 逐轮与累计耗时](results/644.svg)

**证据边界**　五份自然源各 7 臂的完整主轨迹均在运行时通过等价检查。执行环境在追加反序实验期间离线。已提交代码、源证书、负控、冷访问和插件原始记录，以及主对照打印汇总。主对照原始 JSONL 和额外反序记录没有同步。当前仅 #644 保留全部逐轮停点。下方命令可重新生成五源的完整日志和曲线。正式验收仍需保存完整复跑证据。

## 入口与策略

| 臂 | 时钟与全帧分析 | 关系缺页读取 | Gray 载荷上限 |
|---|---|---|---|
| A | 冻结 D1，收到 DACF 才扫描 | 原版顺序 | 96 MiB |
| B | 同 A，扫描时生成像素摘要 | 有界 Seek | 96 MiB |
| C | 冻结 D3，收到 DACF 才扫描 | 原版顺序 | 768 MiB 分带 |
| D | 同 C，扫描时生成像素摘要 | 有界 Seek | 768 MiB 分带 |
| E | 首轮完整 FFprobe 后单独全帧分析 | 有界 Seek | 96 MiB |
| F | 首轮单次源解码，同时生成精确时钟和 DACF | 有界 Seek | 扫描不驻留，查询时 96 MiB |
| G | 同 F | 有界 Seek | 从扫描开始 96 MiB |

A、C 直接调用冻结入口。其余策略通过 [joint03.py](joint03.py) 的 `joint(path, grant, authorize, mode)` 接入 D1，使用原有 `task.observe(op, lo, hi)`。B、D 在任务内尚无逐帧摘要时走顺序读取。受信宿主可以显式提供经校验的私有摘要目录加速首次随机访问，主矩阵未使用该选项。E、F、G 仅供宿主批准整源准备的任务。每个进程一次只能运行一个会话。

## 复现

无媒体检查只需要 Node。它验证现有控制记录、汇总字段和图表一致性。重新检查完整原始轨迹需要原片。

```bash
node checkpoint03.mjs
```

在本目录使用 [Shared-01 环境](../shared-01/README.md) 和干净的 [EvidenWeft 323df669](https://github.com/AporiFell/EvidenWeft/commit/323df669bb806984e18c25b3a75756504d646491)。原生工具树固定为 `3ab0ddd45badd4cc913182ca11a0706f5ea39953`。Linux、Python 3.12.16、FFmpeg/FFprobe 7.1.6、Node 24.24.0、OpenCV Python headless 5.1.0.95、NumPy 2.3.5、Pillow 13.0.0、psutil 7.2.2 与 **PyAV 14.2.0**。有界子进程检查 PyAV 版本，不兼容时回退。基准需要 CPU 0–8，每臂上限 7,600 MiB RSS 和 540 秒，监控每约 100 ms 采样一次。

原始媒体按 [URO-10](../uro-10/README.md) 与 [冻结来源](sources03.py) 校验。H02 和 H03 来自同一固定公开归档的不同自然片段。仅缺少已获授权的对应成员时，设置下列环境变量并在临时目录下启用 env.sh 后分别运行 `python -B ../shared-02/heldout02.py "$MEDIA"` 和 `python -B holdout03.py "$MEDIA"`。脚本拒绝覆盖已有原片。获取与执行分离，分析和核验全部离线。

```bash
umask 077
export Q5_EW=/absolute/clean/EvidenWeft
export MEDIA=/absolute/private/authorized/media
export P=/absolute/private/new-shared03
# P must be a new directory with an existing parent
bash replay03.sh
# For an additional reverse comparison, use another fresh directory
P=/absolute/private/new-shared03-extended EXTRA=1 bash replay03.sh
```

[复跑脚本](replay03.sh) 在新私有目录生成每源逐轮 JSONL、每源 SVG 和资源表，支持独立追加反序试验。它按组串行复测，主实验的两个 CPU 组曾有重叠。不得将私有 .hashes、.clock、图片或原片提交。若要复核新的完整日志，可在启用环境后执行 `python -B summarize03.py "$P"`。

## JSON-RPC

完成上述准备后，在本目录选择一种启动方式。第一条按需执行，第二条显式融合准备并批量交付，第三条允许读取已验证的独立校准摘要。

```bash
export TMPDIR="$P/tmp"
source env.sh
python -B mcp03.py "$MEDIA" 381 --profile B
python -B mcp03.py "$MEDIA" 381 --profile G --batch
python -B mcp03.py "$MEDIA" 644 --profile B --reference-dir "$P"
```

宿主经 stdio 发送每行一个 JSON-RPC 2.0 请求。以下地址仅适用于 #381。

```jsonl
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"frame_addresses","arguments":{"ordinals":[60,72]}}}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"observe","arguments":{"operation":"R0","lo":60060,"hi":72072,"limit":1}}}
{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"delivery_request","arguments":{"pts":[60060,72072]}}}
```

用交付响应中的实际 evidence_id 调用 claim_verify。完整调用示例见 [真实进程回归](mcp_test03.py)。每个运行实例单独绑定任务和证据账本。AKS-L 缺评分器时禁用，PrediLoom 只做宿主显式授权的离线检索。
