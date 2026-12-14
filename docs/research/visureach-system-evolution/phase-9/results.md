# Phase 9 · CDE-01 实测交接

**值得继续研究同一任务的字幕导出和同一请求的独立批量核源。保留产品现状。** 2026-12-14 在共享 Linux Cloud 上使用九个合成源。默认 rc.5 联合任务同样执行 12 个工具调用，八次查询、四张原图、四项核源均保留。启动 38→11，全程 6695→2657 ms，CPU 14296→5107 ms。每臂一条轨迹说明有可消除的工作，不能估计线上收益率、真实 Agent 自主性或 H1 的 50 ms 差异。

[预先约定](plan.md) · [版本与依赖图](computation-dag.md) · [时钟](clock-propagation.md) · [字幕](subtitle-dependencies.md) · [解码](decoding-organization.md) · [跨模块](cross-module-reuse.md) · [各臂成本与差值](performance-budget.md) · [架构决定与回退](roadmap.md) · [研究代码](../../../../research/visureach-system-evolution/phase-9/)

| 方向 | 实测与反证 | 决定 |
|---|---|---|
| 同任务字幕 | 两种长度各 16 次，抽取 16→1，启动 54→9。短轨留派生 SRT 全程 10624→2236 ms，长轨 14436→2755 ms。坏轨三次反而抽取六次 | 规范多次查询 PROMISING。坏轨原型 REJECTED，条目共享 CONDITIONAL |
| 原图与独立核源 | 密集八帧解码器 16→2，解码帧 7736→974，其中核源 7308→917。远距两帧无条件合批反从 1620 增到 2093 | 同批核源与密集原图 PROMISING，交付分窗 CONDITIONAL |
| 完整时钟 | 经典与 full 各少一次，默认按需原来就只有一次。1200 帧经典全程反增约 9 秒。依赖实验外的完整性承诺 | 传递 CONDITIONAL。额外按需层 REJECTED |
| 跨模块 | 任务没有重复的有向配准调用，旧实验对支撑变化已有反例 | 不追加微优化。重用最终结论 REJECTED |

继承[第七阶段 HOLD](../phase-7/results.md) 和[第八阶段 MEASUREMENT INADEQUATE](../phase-8/results.md)。执行入口为 [0.7.0-rc.5 源码](https://github.com/AporiFell/dsh-visureach/tree/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060) mcp_stdio.js，由真实 Node 子进程执行，原版从指定 Git 对象归档。所有改动只接入临时树。实验不覆盖历史私有 0.6.0 两个包、main 0.6.1、公开 npm 安装、发布物、Windows、DSH 或其他兼容任务。FSE 审议与 MIE-01 阻塞保持原状。

## 获取和语音的新增证据

- [stdio](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/mcp_stdio.js) 可将本地授权路径直接交给索引和后续工具。[下载入口](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/download.js) 另需显式允许及授权下载目录，每次 URL 打开新建目录并运行 yt-dlp，允许分轨合并和按配置嵌字幕。未见 URL 级成品复用。这里没有 yt-dlp 命令或模块，未请求外站、回环或凭据。传输、连接、重试、Range、分轨临时量及网络瓶颈均未知。
- [本地实验](../../../../research/visureach-system-evolution/phase-9/local.py) 两臂相同地记录 Node 源路径哈希调用和筛词分页。两次打开同一本地源，第一次新建、第二次复用索引，均只枚举一次全时钟。无下载进程，结束时运行目录均无 MKV 副本，不能据此排除瞬时 I/O。各有 7 次可见源哈希调用，保留全部核验。四次查询中前两次同任务，接着换目标，再原样重开。只合并一次，抽取 4→3，启动 21→18。关键词和分页区间累计约 0.32/0.15 ms，当前收益在上游。优先沿用已授权的本地修订，不能以路径或 URL 相同免除授权、最新性与字节核验。
- [ASR 基线](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/evidence.py#L165-L219) 选择 a:0，核时钟、区间与模型，硬链接或复制 GGML，按容器偏移裁切，重置时间后调用 FFmpeg Whisper，queue=15、CPU、语言默认 auto，回填估时 SRT。环境无 whisper 滤镜、所查 Whisper CLI 或 Python 后端，未配置获批模型。auto 空窗按原样报告 dependency_missing。未下载权重。
- 另以 44.1 kHz 合成纯音验证音频准备，0、1、2 秒开始各裁 2 秒，显式重采样到单声道 16 kHz s16le，各 32000 样本，分别 82.755、84.041、83.129 ms，摘要见主收据 audio。三个窗合计 6 秒，区间并集 4 秒。最多 2 秒重叠输入，不能推断边界滤波、VAD 或语境可以拼接。未测模型加载、识别、对齐、语言识别及质量，不能把纯音转换时间当作 ASR。语言路由只有在匹配的授权语音上同时计入识别语言、初始化或换模、推理、内存、错误率及端到端成本后才可判定。当前 BLOCKED。

## 证据与复核

1. [固定设计 a231789](https://github.com/AporiFell/dsh-visureach/commit/a231789e14f2c1109abe9c76e2afdba5f373c67f) 在原型之前。[主矩阵 51d20db](https://github.com/AporiFell/dsh-visureach/commit/51d20db8e2d238500a38e2dda0f947bf7fee5c8c) 包含 40 次时钟和字幕、27 次解码和联合、2 次本地流转。每格每臂一轮，按组轮换或反向顺序。共 27 组 69 次，含预期拒绝、重试与回退。124 个图像交付项逐项核对，数量含跨臂重复，绝非独立证据数。
2. 初版缺末帧时长虽拒绝却回显探针正文。保留该错误标记。[修正 d34d2fd](https://github.com/AporiFell/dsh-visureach/commit/d34d2fd901a6cfef666e84cd149ff7929a078fd4) 延后时钟输出，且无任务时不共享字幕。4 组 12 次定向复测含拒绝、VFR 三种退回、换源和换目标。原先错误正文消失，匹配字段、操作数和有效证据不变。没有重跑全部矩阵。
3. [补测 38fc0b4](https://github.com/AporiFell/dsh-visureach/commit/38fc0b49245d833fa7a323e304e7a46bef8e9a97) 另 3 组 7 次，固定首 PTS 和 GOP 相位。交付解码量在 6 秒打平，时间门槛仍未知。三份记录合计 **88 次研究运行**，各项之间有关联。未运行第七阶段矩阵。仅调用旧合成器函数和 stdio 客户端。
4. [主记录](measurements.json) SHA-256 为 `19ab7ba1b6a326ced62315b06d4b0489df03a4f41735c16902903459dcdaa901`。[复测](recheck.json) 为 `df9cb05da61149861a3b0b85b446215ed6569f14ef388b82c92e38973c7d9b01`。[间距](boundary.json) 为 `1afe15b1cd8c2f12a650438bb60b4620195b44fa0e6d9bdd22de59fcb244a2d7`。各自记录源字节、流、帧数、点表及 RGB 摘要，入口树摘要、执行顺序、退出码、操作数、逐工具计时与结果签名。receipts 按命令目录顺序对应私有 rows.jsonl。另取新目录重新生成九源，oracle.json 逐字节相同。

### 口径与局限

- Linux x86_64 6.18.64，cgroup CPU 配额 4 核当量，内存上限 16 GiB。Python 3.12.14，NumPy 2.5.5、opencv-python-headless 5.0.0.93、Pillow 13.0.0，Node v24.22.3，FFmpeg/ffprobe Debian 7.1.5。未独占、锁频或清 OS 页缓存。每臂独立进程和应用空目录，应用内重开例外。计时前准备插件、临时配置、合成媒体及离线判据。全程用 perf_counter 从启动 Node 前到末次工具结果返回，含初始化、发现、开片、目标、检索、附件传回和请求内核源。关闭、离线复核不计墙钟。CPU 是 wait4 的 user+system，含退出及已回收后代，不含外部驱动。单进程峰值为同次 ru_maxrss。初始 40 次因内核缺少 children 入口无有效聚合 RSS，记 null。其余约每 30 ms 采进程树 RSS，可能重计共享页、遗漏短峰。
- 启动计 1 个 Node 加经 exec 包装的 Python、ffprobe、FFmpeg，含版本命令，不推断未捕获进程。解码计数限带 -noautorotate 和 -frames:v 的交付与核源，排除分析建库。解码和联合组另开 FFREPORT，取消除外。仪器与采样成本留在各自路径。主测期间另有一次 FFREPORT 格式检查，可能加剧负载变化。各格样本不支持显著性、分位数或小差值归因。prefix_ms 两列依次为累计端到端和累计查询，解析次数据成功导出、解析和回退事件核算。cache 为最终文件逻辑字节。
- 离线复核读取真实附件、原图和账本。核验同源 SHA、时基、点序、原帧号、逐张 PNG 及独立全流 RGB，确认 claim_verify 逐 ID 对应、重解摘要、账本与 requires_independent_review。字幕比较完整请求和响应、逐调用 result_ref、轨道及状态。换源单核失败与重绑。headers 覆盖成功打开、目标及交付标题，归一动态 ID。signature 覆盖帧与核验项去掉动态 ID 后的内容和文本结果。操作日志、资源计数、临时路径和会话标识不要求字节相同。未证明所有输入等价。支持帧不增加观察，派生物不新增根，字幕不证明视觉发生，首见不等于初现，未观察间隙保持未知。固定脚本未检验真实 Agent 的补看、推翻或停止能力。

### 离线复跑

在本仓根执行。需要本地已含 rc.5 源对象及上述提交的 Git 仓库，使用兼容的已备 Python 环境、Node 和 FFmpeg。EW、PL 路径分别指向 [EW 323df66](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491) 和 [PL 9e21208](https://github.com/AporiFell/PrediLoom/tree/9e212088c930bce2e02d24ef74dbc337ab0a0726) 干净检出。下面既可只做公开收据自检，也可在空目录重跑。为复现初版主测使用独立的旧代码树，缺时长诊断仅可用这里的合成输入。

```sh
set -eu
umask 077
export PYTHONDONTWRITEBYTECODE=1
S=research/visureach-system-evolution/phase-9
python "$S/report.py"  # 公开收据结构与跨臂校验，到这里无需启动产品
T=$(mktemp -d)
git worktree add --detach "$T/first" 51d20db8e2d238500a38e2dda0f947bf7fee5c8c
git -C ../EvidenWeft worktree add --detach "$T/ew" 323df669bb806984e18c25b3a75756504d646491
git -C ../PrediLoom worktree add --detach "$T/pl" 9e212088c930bce2e02d24ef74dbc337ab0a0726
F="$T/first/$S"
python "$S/media.py" "$T/lab"
python "$F/matrix.py" primary "$T/lab" "$T/p" "$T/ew" "$T/pl"
python "$F/matrix.py" decoding "$T/lab" "$T/d" "$T/ew" "$T/pl"
python "$F/local.py" "$T/lab" "$T/l" "$T/ew" "$T/pl"
python "$S/report.py" "$T/lab" "$T/main.json" "$T/p" "$T/d" "$T/l"
python "$S/matrix.py" primary "$T/lab" "$T/checkp" "$T/ew" "$T/pl" --only clock-vfr-classic clock-noduration-classic sub-change
python "$S/local.py" "$T/lab" "$T/checkl" "$T/ew" "$T/pl"
python "$S/report.py" --recheck "$T/lab" "$T/recheck.json" "$T/checkp" "$T/checkl"
python "$S/matrix.py" boundary "$T/lab" "$T/gap" "$T/ew" "$T/pl"
python "$S/report.py" --boundary "$T/lab" "$T/boundary.json" "$T/gap"
```

上述阶段的等价执行、逐组汇总与校验均退出 0。主测脚本原名 run.py，归档前改名 matrix.py 以免与旧模块冲突。前期开发曾因 lab 与 run 同名导入冲突在启动前或汇总时退出 1，改名后恢复，另有六次开发冒烟未计入矩阵。控制台退出 0 包括符合预期的工具错误，不能当作所有内部命令成功。主测时用旧聚合探针，复跑采用修正后的 RSS 采样。时间、峰值、路径长度、随机 ID 及带计时的序列化字节数均可能变化。

原始数据仅临时保留在本机 /tmp/cde09 下的 lab、p、d、l、checkp、checkl、gap，对应上述 T 的同名目录。分臂 raw.json、counts、events、cache、FFREPORT 不入 Git。无参校验只复核公开摘要，像素和完整账本需要重建私有夹具再校验。禁止把运行目录作为发布物。
